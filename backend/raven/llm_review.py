"""LLM decision review — Claude proposes a payment decision, the policy is the guardrail.

Raven's default decision brain is the deterministic `raven-policy-v1` rule table (fast,
reproducible, used for the benchmark). This module adds an optional LLM brain for the
same decision:

  1. the LLM is given the payment, the numbered Meko evidence, and the policy context,
     and must answer with a JSON decision (action / confidence / reasoning / cited ids);
  2. the policy's deterministic action is kept as a **guardrail**: the final action is the
     stricter of the two (`allow < step_up < block`), so an LLM can never weaken a block
     or step-up that the evidence requires, while it *can* escalate or explain;
  3. both actions and the guardrail outcome are recorded next to the decision trace.

Every call goes through a small on-disk cache (`.raven/llm_cache.json`) keyed by the
exact prompt, so demo re-runs and repeated clicks are instant.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any

from . import config, llm

ACTION_RANK = {"allow": 0, "step_up": 1, "block": 2}
VALID_ACTIONS = ("allow", "step_up", "block")

REVIEW_SYSTEM = (
    "You are Raven's transaction agent: a fraud analyst that decides payments from shared "
    "bank evidence. You answer with ONE JSON object and nothing else."
)

JSON_INSTRUCTION = (
    'Reply with only this JSON shape: {"action":"allow|step_up|block","confidence":0.0-1.0,'
    '"reasoning":"one or two sentences explaining the decision","cited":["evidence ids you relied on"]}'
)


def stricter(a: str, b: str) -> str:
    return a if ACTION_RANK.get(a, 0) >= ACTION_RANK.get(b, 0) else b


def _cache_path(settings: config.Settings):
    return settings.ensure_run_dir() / "llm_cache.json"


def _cache_get(settings: config.Settings, key: str) -> dict | None:
    try:
        data = json.loads(_cache_path(settings).read_text())
        entry = data.get(key)
        if isinstance(entry, dict):
            return entry
    except (OSError, json.JSONDecodeError):
        pass
    return None


def _cache_put(settings: config.Settings, key: str, value: dict) -> None:
    try:
        path = _cache_path(settings)
        data = json.loads(path.read_text()) if path.is_file() else {}
        if not isinstance(data, dict):
            data = {}
        data[key] = value
        path.write_text(json.dumps(data, indent=1))
    except OSError:
        pass


def build_review_prompt(
    payment: dict,
    evidence: list[dict],
    policy_action: str,
    policy_score: int,
    policy_factors: list[dict] | None = None,
) -> str:
    """Prompt for the LLM decision brain. `payment` and `evidence` use the decision-record shapes."""
    lines = [
        "Decide this payment for the bank's fraud desk.",
        JSON_INSTRUCTION,
        "",
        "Policy context (raven-policy-v1): joint risk score; STEP_UP at 4, BLOCK at 8; "
        "risk signals are hot for 24 hours; a first-time beneficiary or unrecognised device alone is not enough.",
        "",
        f"PAYMENT: account {payment.get('account')} | ${float(payment.get('amount') or 0):,.2f} | "
        f"{payment.get('merchant') or 'merchant'} | channel {payment.get('channel_type') or 'n/a'} | "
        f"device {payment.get('device_id') or 'n/a'} | beneficiary {payment.get('beneficiary_id') or 'n/a'} | "
        f"ts {payment.get('ts') or 'n/a'}",
        "",
        "EVIDENCE retrieved from Meko (cite ids you rely on):",
    ]
    for e in evidence[:10]:
        who = e.get("agent") or ("intel" if e.get("datapack") == "intel" else "shared")
        lines.append(
            f"- [{e.get('id')}] ({e.get('datapack')}/{e.get('source')}, {who}, score {float(e.get('score') or 0):.2f}) "
            f"{(e.get('text') or '').strip()[:420]}"
        )
    if not evidence:
        lines.append("- (no evidence returned)")
    lines.append("")
    top_factors = [f for f in (policy_factors or []) if f.get("weight", 0) > 0]
    if top_factors:
        lines.append(
            "Deterministic policy already scored this payment: "
            + f"{policy_score} → {policy_action.upper()} ("
            + "; ".join(f"{f.get('label')} +{f.get('weight')}" for f in top_factors[:8])
            + "). You may agree or escalate; the stricter action stands."
        )
    else:
        lines.append(
            f"Deterministic policy already scored this payment: {policy_score} → {policy_action.upper()} "
            "(no risk factors). You may agree or escalate; the stricter action stands."
        )
    return "\n".join(lines)


def parse_llm_json(text: str) -> dict:
    """Extract the first JSON object from model output and normalise its fields."""
    if not text:
        raise ValueError("empty response")
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError(f"no JSON object in response: {text[:120]}")
    obj = json.loads(m.group(0))
    action = str(obj.get("action") or "").strip().lower().replace("-", "_").replace(" ", "_")
    if action in ("stepup", "step_up"):
        action = "step_up"
    if action not in VALID_ACTIONS:
        raise ValueError(f"invalid action {obj.get('action')!r}")
    try:
        conf = float(obj.get("confidence", 0.5))
    except (TypeError, ValueError):
        conf = 0.5
    cited = obj.get("cited") or obj.get("cited_evidence") or []
    if isinstance(cited, str):
        cited = [cited]
    return {
        "action": action,
        "confidence": max(0.0, min(1.0, conf)),
        "reasoning": str(obj.get("reasoning") or "").strip()[:600],
        "cited": [str(c) for c in cited][:8],
    }


def combine_with_guardrail(llm_action: str, policy_action: str) -> tuple[str, str]:
    """Return (final_action, guardrail_note)."""
    final = stricter(llm_action, policy_action)
    if final == llm_action == policy_action:
        return final, "agree"
    if final == policy_action and llm_action != policy_action:
        return final, "policy_escalated"
    return final, "llm_escalated"


def review_decision(
    payment: dict,
    evidence: list[dict],
    policy_action: str,
    policy_score: int,
    policy_factors: list[dict] | None = None,
    *,
    settings: config.Settings | None = None,
    provider=None,
    force: bool = False,
) -> dict:
    """Run the LLM brain on a decision's briefing; never raises on model failure."""
    settings = settings or config.load_settings()
    provider = provider or llm.get_provider(settings)
    prompt = build_review_prompt(payment, evidence, policy_action, policy_score, policy_factors)
    model_tag = getattr(provider, "model", "")
    cache_key = hashlib.sha1(f"{provider.name}:{model_tag}:{prompt}".encode()).hexdigest()
    base: dict[str, Any] = {
        "provider": provider.name,
        "model": model_tag,
        "policy_action": policy_action,
        "policy_score": policy_score,
        "prompt_chars": len(prompt),
    }
    if provider.name == "template":
        return {**base, "error": "no LLM provider configured (set RAVEN_LLM_PROVIDER or install claude-cli / OPENAI_API_KEY)",
                "llm_action": None, "final_action": policy_action, "guardrail": "unavailable", "agrees_with_policy": None}

    cached = None if force else _cache_get(settings, cache_key)
    if cached:
        out = dict(cached)
        out.update({"cached": True, "provider": provider.name, "model": model_tag,
                    "policy_action": policy_action, "policy_score": policy_score})
        return out

    t0 = time.time()
    res = provider.complete(REVIEW_SYSTEM, prompt)
    latency_ms = int((time.time() - t0) * 1000)
    if not res.text:
        return {**base, "error": res.error or "empty LLM response", "latency_ms": latency_ms,
                "llm_action": None, "final_action": policy_action, "guardrail": "unavailable",
                "agrees_with_policy": None}
    try:
        parsed = parse_llm_json(res.text)
    except Exception as e:  # noqa: BLE001
        return {**base, "error": f"could not parse LLM JSON: {e}", "latency_ms": latency_ms,
                "raw_text": res.text[:400], "llm_action": None, "final_action": policy_action,
                "guardrail": "unavailable", "agrees_with_policy": None}

    final, guardrail = combine_with_guardrail(parsed["action"], policy_action)
    out = {
        **base,
        "latency_ms": latency_ms,
        "input_tokens": res.input_tokens,
        "output_tokens": res.output_tokens,
        "llm_action": parsed["action"],
        "llm_confidence": parsed["confidence"],
        "llm_reasoning": parsed["reasoning"],
        "cited": parsed["cited"],
        "final_action": final,
        "guardrail": guardrail,
        "agrees_with_policy": parsed["action"] == policy_action,
        "error": None,
        "cached": False,
    }
    if provider.name != "template":
        _cache_put(settings, cache_key, {k: v for k, v in out.items() if k not in ("cached", "provider")})
    return out


def review_decision_record(record: dict, *, settings: config.Settings | None = None, provider=None, force: bool = False) -> dict:
    """Review a saved decision record (from a run) with the LLM brain."""
    payment = {
        "account": record.get("account"),
        "amount": record.get("amount"),
        "merchant": record.get("merchant"),
        "channel_type": record.get("channel_type"),
        "device_id": record.get("device_id"),
        "beneficiary_id": record.get("beneficiary_id"),
        "ts": record.get("ts"),
    }
    return review_decision(
        payment,
        record.get("evidence") or [],
        record.get("action") or "allow",
        int(record.get("score") or 0),
        record.get("factors") or [],
        settings=settings,
        provider=provider,
        force=force,
    )
