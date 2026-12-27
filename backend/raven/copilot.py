"""Raven's analyst copilot: answers "why" questions with citations from Meko.

Every answer is grounded in a live Meko `context_search` across the two Raven
datapacks (signals + intel). With no LLM configured it returns an extractive answer
listing the records and their sources; with an LLM provider configured it asks the
model to answer *only* from the numbered passages and cite them.
"""
from __future__ import annotations

import re
import time

from . import config, llm
from .meko_client import Hit, normalize_kb_search
from .meko_setup import connect, ensure_workspace

COPILOT_SYSTEM = (
    "You are Raven's fraud-operations analyst copilot. Answer the question using ONLY the "
    "numbered passages provided, which come from the bank's Meko datapacks (risk signals, "
    "decision traces, confirmed patterns and playbooks). Cite the passages you use as [n]. "
    "Be concise (at most 110 words), name accounts, devices, decision ids and amounts exactly "
    "as they appear, and say plainly if the passages do not contain the answer."
)


def _copilot_conversation(client, ws) -> str:
    """One persistent copilot conversation (session_id dedupes on Meko)."""
    return client.conversation_create(
        datapack_id=ws.signals_id,
        agent_id=config.AGENT_COPILOT,
        title="Raven analyst copilot",
        session_id="raven-copilot",
        metadata={"source": "raven-copilot"},
    )


def _citation(n: int, h: Hit) -> dict:
    return {
        "n": n,
        "id": h.id,
        "source": h.source,
        "datapack": h.datapack,
        "agent": h.agent,
        "score": round(float(h.score), 3),
        "text": (h.text or "").strip(),
        "metadata": {
            k: v
            for k, v in (h.metadata or {}).items()
            if k in ("type", "signal_types", "account", "pattern", "incident", "severity", "decision_id", "action")
        },
    }


def _template_answer(question: str, citations: list[dict]) -> str:
    if not citations:
        return (
            "I could not find anything in the Raven datapacks for that question. "
            "Try naming an account (e.g. A-1025), a device (dev-…), a beneficiary (B-…), "
            "a decision id (D-…) or a pattern name."
        )
    lines = [
        f"Meko returned {len(citations)} relevant record(s). The strongest evidence:",
    ]
    for c in citations[:3]:
        who = c.get("agent") or ("intel" if c["datapack"] == "intel" else "shared")
        label = {"memory": "memory", "knowledge": "knowledge base", "conversation": "conversation"}.get(
            c["source"], c["source"]
        )
        snippet = re.sub(r"\s+", " ", c["text"]).strip()[:280]
        lines.append(f"[{c['n']}] {snippet} — {who}, {label}, score {c['score']:.2f}")
    lines.append(
        "Cited from Meko datapacks: "
        + ", ".join(f"[{c['n']}] {c['datapack']}/{c['source']}" for c in citations[:3])
    )
    return "\n".join(lines)


def ask(
    question: str,
    settings: config.Settings | None = None,
    *,
    use_llm: bool = False,
    client=None,
    limit: int = 10,
) -> dict:
    """Answer an analyst question from Meko evidence, with citations."""
    settings = settings or config.load_settings()
    question = (question or "").strip()
    if not question:
        return {"answer": "Ask a question about an account, decision, device or pattern.", "citations": [], "calls": []}
    client = client or connect(settings)
    ws = ensure_workspace(client, settings, reset=False, seed=False, log=lambda m: None)
    conv = _copilot_conversation(client, ws)

    calls: list[dict] = []
    hits: list[Hit] = []
    tokens_saved = tokens_sent = baseline = 0
    for tag, dp_id, lim in (("signals", ws.signals_id, limit), ("intel", ws.intel_id, max(4, limit // 2))):
        t0 = time.time()
        if tag == "signals":
            res = client.context_search(
                datapack_id=dp_id,
                conversation_id=conv,
                agent_id=config.AGENT_COPILOT,
                query=question,
                limit=lim,
                tag=tag,
                allow_error=True,
            )
            tool_name = "context_search"
        else:
            res = client.intel_search(
                datapack_id=dp_id,
                conversation_id=conv,
                agent_id=config.AGENT_COPILOT,
                query=question,
                limit=lim,
                allow_error=True,
            )
            tool_name = "context_search" if client.is_local else "knowledgebase_search"
        hits.extend(res.hits)
        tokens_saved += res.tokens_saved
        tokens_sent += res.tokens_sent
        baseline += res.baseline_tokens
        calls.append(
            {
                "tool": tool_name,
                "datapack": tag,
                "query": question,
                "hits": len(res.hits),
                "top_score": round(max([h.score for h in res.hits], default=0.0), 3),
                "tokens_saved": res.tokens_saved,
                "ms": int((time.time() - t0) * 1000),
            }
        )

    seen: set[str] = set()
    ranked: list[Hit] = []
    for h in sorted(hits, key=lambda x: -x.score):
        key = f"{h.source}:{h.id}"
        if key in seen or not (h.text or "").strip():
            continue
        seen.add(key)
        ranked.append(h)
        if len(ranked) >= 8:
            break

    citations = [_citation(i + 1, h) for i, h in enumerate(ranked)]
    provider = llm.get_provider(settings) if use_llm else llm.TemplateProvider()
    answer = ""
    used = {"provider": "template", "model": "extractive", "input_tokens": 0, "output_tokens": 0}
    llm_error = None
    if provider.name != "template" and citations:
        passages = "\n\n".join(
            f"[{c['n']}] ({c['datapack']}/{c['source']}, score {c['score']:.2f}) {c['text'][:700]}"
            for c in citations
        )
        prompt = f"Question: {question}\n\nPassages from Meko:\n{passages}\n\nAnswer with citations [n]."
        res = provider.complete(COPILOT_SYSTEM, prompt)
        if res.text:
            answer = res.text
            used = {
                "provider": res.provider,
                "model": res.model,
                "input_tokens": res.input_tokens,
                "output_tokens": res.output_tokens,
            }
        else:
            llm_error = res.error
    if not answer:
        answer = _template_answer(question, citations)

    # record the session turn in Meko so the copilot's Q&A is part of the datapack's trace
    try:
        client.conversation_add_message(
            datapack_id=ws.signals_id,
            conversation_id=conv,
            agent_id=config.AGENT_COPILOT,
            input_text=question,
            output_text=answer[:4000],
            reasoning="Answered from context_search across signals + intel; citations attached.",
            plan=[
                f"context_search(signals): {question[:120]}",
                f"context_search(intel): {question[:120]}",
                "compose answer with citations",
            ],
            metadata={"type": "copilot_answer", "provider": used["provider"], "citations": [c["id"] for c in citations]},
        )
    except Exception:  # noqa: BLE001 - the answer still stands if logging the turn fails
        pass

    return {
        "question": question,
        "answer": answer,
        "citations": citations,
        "provider": used["provider"],
        "model": used["model"],
        "usage": {"input_tokens": used["input_tokens"], "output_tokens": used["output_tokens"]},
        "llm_error": llm_error,
        "calls": calls,
        "tokens_saved": tokens_saved,
        "tokens_sent": tokens_sent,
        "baseline_tokens": baseline,
    }
