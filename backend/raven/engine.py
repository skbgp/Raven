"""Raven shift engine: runs one synthetic event stream through the agent team.

Two arms share the same simulator, the same policy and the same metrics:

  arm="meko"      every channel agent reads and writes shared Meko memory (signals
                  datapack), searches the intel datapack (playbooks + confirmed
                  patterns), records its reasoning as Meko conversation turns, and
                  attaches evidence-bundle artifacts. The curator promotes confirmed
                  cases to the intel datapack so later shifts reuse them.

  arm="baseline"  the same payment agent with no shared memory: the fraud playbooks are
                  stuffed into every prompt together with the account's own transaction
                  history; other channels' signals never reach it.

A run is a plain JSON-serialisable dict; live runs also publish every step on an
in-process EventBus that the web console follows over SSE.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config, llm, llm_review, policy, sim
from .meko_client import (
    Hit,
    MekoClient,
    MekoError,
    MekoToolError,
    SearchResult,
    normalize_kb_search,
    normalize_memory_search,
)
from .meko_setup import Workspace, connect, ensure_workspace

AGENT_META: dict[str, dict[str, str]] = {
    config.AGENT_LOGIN: {
        "name": "Login agent",
        "role": "Channel · login",
        "desc": "Watches logins and credential resets; turns anomalies into shared risk signals.",
    },
    config.AGENT_DEVICE: {
        "name": "Device agent",
        "role": "Channel · device",
        "desc": "Watches device enrolments and links one device across accounts.",
    },
    config.AGENT_SUPPORT: {
        "name": "Support agent",
        "role": "Channel · support",
        "desc": "Watches SIM-swap, profile-change and support requests.",
    },
    config.AGENT_TRANSACTION: {
        "name": "Transaction agent",
        "role": "Channel · payments · decision owner",
        "desc": "Scores every payment decision from shared memory, intel and payment facts.",
    },
    config.AGENT_CURATOR: {
        "name": "Curator agent",
        "role": "Learning · intel",
        "desc": "Confirms cases and promotes reusable attacker patterns to the intel datapack.",
    },
    config.AGENT_ARCHIVE: {
        "name": "Archive",
        "role": "Seed · prior incidents",
        "desc": "Loads fraud playbooks and prior confirmed incidents into intel.",
    },
    config.AGENT_COPILOT: {
        "name": "Analyst copilot",
        "role": "Explainability",
        "desc": "Answers questions about decisions with citations from Meko.",
    },
}


# --------------------------------------------------------------------------- event bus
class EventBus:
    """Per-run pub/sub; the SSE endpoint subscribes to live runs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: dict[str, list[queue.Queue]] = {}

    def subscribe(self, run_id: str) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=2000)
        with self._lock:
            self._subs.setdefault(run_id, []).append(q)
        return q

    def unsubscribe(self, run_id: str, q: queue.Queue) -> None:
        with self._lock:
            subs = self._subs.get(run_id, [])
            if q in subs:
                subs.remove(q)

    def publish(self, run_id: str, payload: dict) -> None:
        with self._lock:
            subs = list(self._subs.get(run_id, []))
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                pass


BUS = EventBus()

RUNS: dict[str, dict] = {}
RUNS_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _playbook_text() -> str:
    """The full operations playbook, as the baseline (context-stuffing) agent reads it."""
    parts = []
    for path in sorted(config.PLAYBOOK_DIR.glob("*.md")):
        try:
            parts.append(path.read_text())
        except OSError:
            continue
    return "\n\n---\n\n".join(parts)


# --------------------------------------------------------------------------- run object
class Shift:
    """Mutable state for one run (thread-safe enough: one runner thread per shift)."""

    def __init__(self, cfg: dict, settings: config.Settings):
        self.cfg = cfg
        self.settings = settings
        self.run_id = cfg.get("run_id") or uuid.uuid4().hex[:12]
        self.arm = cfg.get("arm", "meko")
        self.seed = int(cfg.get("seed", 4217))
        self.speed_ms = int(cfg.get("speed_ms", 0 if cfg.get("mode", "demo") == "bench" else 60))
        self.mode = cfg.get("mode", "demo")
        self.reset = bool(cfg.get("reset", self.mode != "bench"))
        self.llm_brain = bool(cfg.get("llm_brain", False))
        self.llm_min_score = int(cfg.get("llm_min_score", policy.STEP_UP_AT - 1))
        self.llm_max_calls = int(cfg.get("llm_max_calls", 6))
        self._llm_calls = 0
        self.created_at = _now_iso()
        self.t0 = time.time()
        self.bus = BUS
        self.client: MekoClient | None = None
        self.ws: Workspace | None = None
        self.convs: dict[str, str] = {}
        self.run: dict[str, Any] = {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "mode": self.mode,
            "arm": self.arm,
            "seed": self.seed,
            "speed_ms": self.speed_ms,
            "status": "running",
            "config": {k: v for k, v in cfg.items() if k != "reset"},
            "events": [],
            "decisions": [],
            "signals": [],
            "patterns": [],
            "artifacts": [],
            "agent_stats": {},
            "meko": {
                "url": settings.mcp_url,
                "mode": "local" if settings.mcp_is_local else "cloud",
                "workspace": None,
                "tool_calls": 0,
                "context_searches": 0,
                "memory_adds": 0,
                "conversation_turns": 0,
                "artifacts_put": 0,
                "tokens_saved": 0,
                "tokens_sent": 0,
                "baseline_tokens": 0,
            },
            "metrics": {},
            "error": None,
        }
        self._playbook = _playbook_text()
        # transaction channel's own short-lived micro-txn buffer (per shift, not shared)
        self._micro_seen: dict[str, list[dict]] = {}
        self._hist: dict[str, list[dict]] = {}
        self._raw_log: dict[str, list[dict]] = {}
        self._filters_supported = True
        self._llm_provider = None
        self._decision_seq = 0
        self._signal_seq = 0
        self._ev_seq = 0
        self._artifact_cache: dict[str, dict] = {}

    # ------------------------------------------------------------------ emit helpers
    def emit(self, kind: str, **fields: Any) -> dict:
        self._ev_seq += 1
        ev = {"kind": kind, "at": _now_iso(), "run_id": self.run_id, "seq": self._ev_seq, **fields}
        self.run["events"].append(ev)
        self.bus.publish(self.run_id, ev)
        return ev

    def _stat(self, agent: str) -> dict:
        stats = self.run["agent_stats"].setdefault(
            agent,
            {
                "agent": agent,
                "actions": 0,
                "signals": 0,
                "searches": 0,
                "decisions": 0,
                "patterns": 0,
                "tokens_context": 0,
                "last_at": None,
            },
        )
        return stats

    def _live_state(self, agent: str) -> dict:
        """Counters sent with live events so the console can update without re-fetching."""
        return {
            "agent_stat": dict(self._stat(agent)),
            "meko_totals": {
                k: self.run["meko"].get(k, 0)
                for k in (
                    "tool_calls",
                    "context_searches",
                    "memory_adds",
                    "conversation_turns",
                    "artifacts_put",
                    "tokens_saved",
                    "tokens_sent",
                    "baseline_tokens",
                )
            },
        }

    # ------------------------------------------------------------------ meko helpers
    def connect_meko(self) -> None:
        if self.arm != "meko":
            return
        self.client = connect(self.settings)
        self.ws = ensure_workspace(
            self.client,
            self.settings,
            reset=self.reset,
            seed=True,
            log=lambda msg: None,
        )
        self.run["meko"]["workspace"] = self.ws.to_dict()
        for agent in (
            config.AGENT_LOGIN,
            config.AGENT_DEVICE,
            config.AGENT_SUPPORT,
            config.AGENT_TRANSACTION,
            config.AGENT_CURATOR,
        ):
            self.convs[agent] = self.client.conversation_create(
                datapack_id=self.ws.signals_id,
                agent_id=agent,
                title=f"Raven shift {self.run_id} · {AGENT_META[agent]['name']}",
                session_id=f"{self.run_id}:{agent}",
                metadata={"run_id": self.run_id, "seed": self.seed},
            )

    def conv(self, agent: str) -> str:
        assert self.client is not None
        return self.convs[agent]

    def _count_tool(self, **deltas: int) -> None:
        for k, v in deltas.items():
            self.run["meko"][k] = int(self.run["meko"].get(k, 0)) + int(v)

    def _search_one(self, agent: str, datapack: str, query: str, limit: int, filters: dict | None = None):
        assert self.client is not None and self.ws is not None
        dp_id = self.ws.signals_id if datapack == "signals" else self.ws.intel_id
        t0 = time.time()
        use_filters = filters if (self._filters_supported and filters and datapack == "signals") else None
        tool_name = "context_search"
        if use_filters:
            try:
                # allow_error=False so an unsupported `filters` argument raises and we can fall back
                res = self.client.context_search(
                    datapack_id=dp_id,
                    conversation_id=self.conv(agent),
                    agent_id=agent,
                    query=query,
                    limit=limit,
                    tag=datapack,
                    allow_error=False,
                    filters=use_filters,
                )
            except MekoToolError:
                self._filters_supported = False
                use_filters = None
                res = None
        else:
            res = None
        if res is None and self._filters_supported:
            # unfiltered context_search on an engine that supports filters (e.g. intel comes via
            # its own method; this branch handles signals calls without filters)
            res = self.client.context_search(
                datapack_id=dp_id,
                conversation_id=self.conv(agent),
                agent_id=agent,
                query=query,
                limit=max(limit, 25),
                tag=datapack,
                allow_error=False,
            )
        if res is None:
            # Meko Cloud: context_search takes no metadata filters. memory_search returns the
            # caller's memories *with their metadata* and honours a large limit, so we pull the
            # full candidate window and gate on exact metadata in the policy instead.
            tool_name = "memory_search"
            raw = self.client.memory_search(
                datapack_id=dp_id,
                conversation_id=self.conv(agent),
                agent_id=agent,
                query=query,
                limit=400,
                allow_error=False,
            )
            if isinstance(raw, dict) and raw.get("error"):
                raise MekoError("Signal search failed")
            else:
                res = normalize_memory_search(raw, query, datapack=datapack)
        if datapack == "intel" and res is None:
            res = SearchResult(query=query, raw={})
        call = {
            "tool": tool_name,
            "datapack": datapack,
            "query": query,
            "hits": len(res.hits),
            "top_score": round(max([h.score for h in res.hits], default=0.0), 3),
            "tokens_saved": res.tokens_saved,
            "tokens_sent": res.tokens_sent,
            "ms": int((time.time() - t0) * 1000),
            "filtered": bool(use_filters),
        }
        self._count_tool(
            tool_calls=1,
            context_searches=1,
            tokens_saved=res.tokens_saved,
            tokens_sent=res.tokens_sent,
            baseline_tokens=res.baseline_tokens,
        )
        self._stat(agent)["searches"] += 1
        savings = {"saved": res.tokens_saved, "sent": res.tokens_sent, "baseline": res.baseline_tokens}
        return res.hits, [call], savings

    def search_signals(self, agent: str, query: str, limit: int = 12, filters: dict | None = None):
        return self._search_one(agent, "signals", query, limit=limit, filters=filters)

    def search_intel(self, agent: str, query: str, limit: int = 4):
        """Search raven-intel through Meko (context_search locally; knowledgebase_search on Cloud)."""
        assert self.client is not None and self.ws is not None
        t0 = time.time()
        res = self.client.intel_search(
            datapack_id=self.ws.intel_id,
            conversation_id=self.conv(agent),
            agent_id=agent,
            query=query,
            limit=limit,
            allow_error=False,
        )
        call = {
            "tool": "context_search" if self.client.is_local else "knowledgebase_search",
            "datapack": "intel",
            "query": query,
            "hits": len(res.hits),
            "top_score": round(max([h.score for h in res.hits], default=0.0), 3),
            "tokens_saved": res.tokens_saved,
            "tokens_sent": res.tokens_sent,
            "ms": int((time.time() - t0) * 1000),
            "filtered": False,
        }
        self._count_tool(
            tool_calls=1,
            context_searches=1,
            tokens_saved=res.tokens_saved,
            tokens_sent=res.tokens_sent,
            baseline_tokens=res.baseline_tokens,
        )
        self._stat(agent)["searches"] += 1
        savings = {"saved": res.tokens_saved, "sent": res.tokens_sent, "baseline": res.baseline_tokens}
        return res.hits, [call], savings

    def search(self, agent: str, query: str, *, limit: int = 12, intel_limit: int = 4, intel_query: str | None = None, filters: dict | None = None):
        """Signals search followed by an intel search (same query unless given its own)."""
        hits, calls, s1 = self.search_signals(agent, query, limit=limit, filters=filters)
        hits2, calls2, s2 = self.search_intel(agent, intel_query or query, limit=intel_limit)
        return (
            hits + hits2,
            calls + calls2,
            {k: s1[k] + s2[k] for k in ("saved", "sent", "baseline")},
        )

    _INTEL_TERMS = {
        "sim_swap": "sim swap",
        "profile_change": "profile change",
        "password_reset_anomaly": "password reset",
        "password_reset": "password reset",
        "new_device_enrollment": "new device",
        "new_device_login": "new device",
        "shared_device": "device farm shared device",
        "shared_beneficiary": "shared mule beneficiary",
        "new_beneficiary": "new beneficiary",
        "card_testing_micro": "card testing micro transactions",
        "unusual_login": "unusual login",
    }

    def _intel_query_for_payment(self, event: dict, signal_hits: list[Hit]) -> str:
        """Build the intel query from the signals actually found for this account."""
        acct = event.get("account_id")
        types: set[str] = set()
        for h in signal_hits:
            meta = h.metadata or {}
            if h.source == "memory" and meta.get("account") == acct and h.score >= policy.MEMORY_SIGNAL_MIN:
                for t in policy.signal_types_of(h):
                    if t in policy.SIGNAL_WEIGHTS:
                        types.add(t)
        words = " ".join(self._INTEL_TERMS.get(t, t) for t in sorted(types))
        query = f"confirmed pattern playbook {words}".strip()
        if not types:
            query += " payment account"
        if event.get("device_id"):
            query += f" device {event['device_id']}"
        if event.get("beneficiary_id"):
            query += f" beneficiary {event['beneficiary_id']}"
        return query.strip()

    def add_memory(self, agent: str, datapack: str, text: str, metadata: dict) -> str | None:
        assert self.client is not None and self.ws is not None
        dp_id = self.ws.signals_id if datapack == "signals" else self.ws.intel_id
        mid = self.client.memory_add(
            datapack_id=dp_id,
            conversation_id=self.conv(agent),
            agent_id=agent,
            text=text,
            metadata=metadata,
        )
        if not mid:
            raise MekoError(f"Missing memory receipt for {agent}")
        self._count_tool(tool_calls=1, memory_adds=1)
        return mid

    def add_turn(
        self,
        agent: str,
        *,
        input_text: str,
        output_text: str,
        reasoning: str,
        plan: list[str],
        metadata: dict | None = None,
    ) -> dict:
        assert self.client is not None and self.ws is not None
        t0 = time.time()
        reply = self.client.conversation_add_message(
            datapack_id=self.ws.signals_id,
            conversation_id=self.conv(agent),
            agent_id=agent,
            input_text=input_text,
            output_text=output_text,
            reasoning=reasoning,
            plan=plan,
            metadata=metadata,
        )
        self._count_tool(tool_calls=1, conversation_turns=1)
        return {"ms": int((time.time() - t0) * 1000), "reply": reply}

    def put_artifact(self, agent: str, filename: str, content: bytes, content_type: str) -> dict | None:
        assert self.client is not None and self.ws is not None
        try:
            r = self.client.artifact_put(
                datapack_id=self.ws.signals_id,
                conversation_id=self.conv(agent),
                agent_id=agent,
                filename=filename,
                content=content,
                content_type=content_type,
            )
            self._count_tool(tool_calls=1, artifacts_put=1)
            return r
        except MekoError:
            return None

    # ------------------------------------------------------------------ shared actions
    def _evidence_preview(self, hits: list[Hit], limit: int = 6) -> list[dict]:
        out = []
        for h in sorted(hits, key=lambda h: -h.score)[:limit]:
            out.append(
                {
                    "id": h.id,
                    "source": h.source,
                    "datapack": h.datapack,
                    "agent": h.agent,
                    "score": round(h.score, 3),
                    "text": (h.text or "")[:320],
                    "metadata": {
                        k: v
                        for k, v in (h.metadata or {}).items()
                        if not str(k).startswith("meko_") and k in ("type", "signal_types", "signal_type", "account", "pattern", "incident", "severity", "device_hash", "beneficiary_id")
                    },
                }
            )
        return out

    def _record_signal(
        self,
        *,
        agent: str,
        event: dict,
        types: list[str],
        text: str,
        metadata: dict,
        memory_id: str | None,
        evidence: list[Hit],
        calls: list[dict],
        reasoning: str,
        tokens_context: int,
    ) -> dict:
        self._signal_seq += 1
        sig = {
            "signal_id": f"S-{self._signal_seq:04d}",
            "memory_id": memory_id,
            "agent": agent,
            "event_id": event.get("id"),
            "ts": event.get("ts"),
            "account": event.get("account_id"),
            "types": types,
            "severity": metadata.get("severity", "medium"),
            "text": text,
            "evidence_ids": [h.id for h in evidence[:5]],
        }
        self.run["signals"].append(sig)
        self._stat(agent)["signals"] += 1
        self._stat(agent)["actions"] += 1
        self._stat(agent)["tokens_context"] += tokens_context
        self.emit(
            "signal",
            signal=sig,
            evidence=self._evidence_preview(evidence, 4),
            meko_calls=calls,
            reasoning=reasoning,
            tokens_context=tokens_context,
            **self._live_state(agent),
        )
        return sig

    def _record_action(
        self,
        *,
        agent: str,
        action: str,
        title: str,
        detail: str,
        event: dict | None = None,
        evidence: list[Hit] | None = None,
        calls: list[dict] | None = None,
        tokens_context: int = 0,
        extra: dict | None = None,
        with_state: bool = True,
    ) -> None:
        self._stat(agent)["actions"] += 1
        self._stat(agent)["tokens_context"] += tokens_context
        self._stat(agent)["last_at"] = _now_iso()
        payload = {
            "agent": agent,
            "action": action,
            "title": title,
            "detail": detail,
            "event_id": (event or {}).get("id"),
            "account": (event or {}).get("account_id"),
            "evidence": self._evidence_preview(evidence or [], 4),
            "meko_calls": calls or [],
            "tokens_context": tokens_context,
        }
        if extra:
            payload.update(extra)
        if with_state:
            payload.update(self._live_state(agent))
        self.emit("agent_action", **payload)

    # ------------------------------------------------------------------ channel agents (Meko arm)
    def _handle_login_event(self, event: dict, account: dict) -> None:
        agent = config.AGENT_LOGIN
        acct = account["account_id"]
        dev = event.get("device_id")
        usual_dev = account["usual_device"]["device_id"]
        ip = event.get("ip")
        home_ip = account["home_ip"]
        types: list[str] = []
        details: list[str] = []
        if event["type"] == "password_reset":
            anomaly = dev != usual_dev or ip != home_ip
            types.append("password_reset_anomaly" if anomaly else "password_reset")
            details.append(
                f"password reset via {event.get('via')} from device {dev} (ip {ip}, {event.get('city')}) — "
                + ("not the account's usual device/IP" if anomaly else "usual device")
            )
        else:  # login
            if dev != usual_dev:
                types.append("new_device_login")
                details.append(f"login from device {dev}, not the usual device {usual_dev}")
            if event.get("city") and event.get("city") != account.get("city"):
                types.append("unusual_login")
                details.append(f"login from {event.get('city')} (home city {account.get('city')})")
        if not types:
            return
        query = f"risk signal account {acct} device {dev} password reset login"
        hits, calls, savings = self.search_signals(agent, query, limit=15, filters={"account": acct})
        related = [h for h in hits if h.source == "memory" and (h.metadata or {}).get("account") == acct]
        severity = "high" if any(t in ("password_reset_anomaly", "new_device_login") for t in types) else "medium"
        text = (
            f"RISK SIGNAL [{agent}] on {acct} · {', '.join(types)} · {event.get('ts')} · "
            f"device {dev} · ip {ip} · {event.get('city')} — " + "; ".join(details) + "."
        )
        if related:
            text += f" Linked to {len(related)} earlier shared signal(s) on this account."
        metadata = {
            "type": "risk_signal",
            "signal_types": types,
            "account": acct,
            "device_hash": dev,
            "ip": ip,
            "severity": severity,
            "agent": agent,
            "event_type": event["type"],
            "source_event": event.get("id"),
            "ts": event.get("ts"),
        }
        memory_id = self.add_memory(agent, "signals", text, metadata)
        reasoning = (
            f"Saw {sim.event_summary(event)}. {('; '.join(details)).capitalize()}. "
            + (f"Shared memory already holds {len(related)} related signal(s) on {acct}." if related else "No earlier signal on this account in shared memory.")
            + f" Wrote a {severity} risk signal so the transaction agent can use it before approving payments."
        )
        plan = [
            f"context_search(signals): \"{query}\"",
            f"memory_add(signals): RISK SIGNAL {','.join(types)} on {acct}",
            "conversation_add_message: trace",
        ]
        tokens = estimate_briefing_tokens(query, hits, payment=None)
        self.add_turn(
            agent,
            input_text=sim.event_summary(event),
            output_text=f"signal {'+'.join(types)} written to shared memory ({severity})",
            reasoning=reasoning,
            plan=plan,
            metadata={"event_id": event.get("id"), "account": acct, "signal_types": types, "signal_memory_id": memory_id},
        )
        sig = self._record_signal(
            agent=agent,
            event=event,
            types=types,
            text=text,
            metadata=metadata,
            memory_id=memory_id,
            evidence=related or hits,
            calls=calls,
            reasoning=reasoning,
            tokens_context=tokens,
        )
        self.emit(
            "agent_action",
            agent=agent,
            action="signal",
            title=f"Wrote signal · {', '.join(types)}",
            detail=details[0],
            event_id=event.get("id"),
            account=acct,
            signal_id=sig["signal_id"],
            evidence=self._evidence_preview(hits, 4),
            meko_calls=calls,
            tokens_context=tokens,
            **self._live_state(agent),
        )

    def _handle_device_event(self, event: dict, account: dict) -> None:
        agent = config.AGENT_DEVICE
        acct = account["account_id"]
        dev = event.get("device_id")
        query = f"risk signal device {dev} account {acct} enrolled shared"
        hits, calls, _ = self.search_signals(agent, query, limit=20, filters={"device_hash": dev})
        # accounts already linked to this device in shared memory
        linked: set[str] = set()
        related: list[Hit] = []
        for h in hits:
            if h.source == "memory" and (h.metadata or {}).get("device_hash") == dev:
                other = (h.metadata or {}).get("account")
                if other and other != acct:
                    linked.add(other)
                    related.append(h)
                for a in (h.metadata or {}).get("accounts") or []:
                    if a and a != acct:
                        linked.add(a)
                        related.append(h)
        types = ["shared_device", "new_device_enrollment"] if linked else ["new_device_enrollment"]
        severity = "high" if linked else "medium"
        extra = ""
        if linked:
            extra = (
                f" Same device fingerprint already seen on {', '.join(sorted(linked))} — "
                f"device-farm indicator (Rule ATO-2)."
            )
        text = (
            f"RISK SIGNAL [{agent}] on {acct} · {', '.join(types)} · {event.get('ts')} · "
            f"device {dev} ({event.get('model')}) enrolled from {event.get('city')} ip {event.get('ip')} — "
            f"new device enrolment not matching the account's usual device {account['usual_device']['device_id']}.{extra}"
        )
        metadata = {
            "type": "risk_signal",
            "signal_types": types,
            "account": acct,
            "device_hash": dev,
            "ip": event.get("ip"),
            "accounts": sorted(linked | {acct}),
            "severity": severity,
            "agent": agent,
            "event_type": "device_enroll",
            "source_event": event.get("id"),
            "ts": event.get("ts"),
        }
        memory_id = self.add_memory(agent, "signals", text, metadata)
        reasoning = (
            f"Saw {sim.event_summary(event)}. "
            + (
                f"Searching shared memory for device {dev} returned {len(linked)} other account(s): {', '.join(sorted(linked))}. "
                "One fingerprint across multiple accounts is a device-farm indicator (playbook Rule ATO-2), so I wrote a high-severity shared-device signal."
                if linked
                else f"No other account has used device {dev} yet. Wrote a new-device enrolment signal; if the same fingerprint appears on another account, it will link automatically."
            )
        )
        plan = [
            f"context_search(signals): \"{query}\"",
            f"memory_add(signals): RISK SIGNAL {','.join(types)} on {acct} device {dev}",
            "conversation_add_message: trace",
        ]
        tokens = estimate_briefing_tokens(query, hits, payment=None)
        self.add_turn(
            agent,
            input_text=sim.event_summary(event),
            output_text=f"signal {'+'.join(types)} written ({severity})",
            reasoning=reasoning,
            plan=plan,
            metadata={"event_id": event.get("id"), "account": acct, "device_hash": dev, "signal_types": types, "signal_memory_id": memory_id},
        )
        sig = self._record_signal(
            agent=agent,
            event=event,
            types=types,
            text=text,
            metadata=metadata,
            memory_id=memory_id,
            evidence=related or hits,
            calls=calls,
            reasoning=reasoning,
            tokens_context=tokens,
        )
        self.emit(
            "agent_action",
            agent=agent,
            action="signal",
            title=("Linked device across accounts" if linked else "Wrote signal · new_device_enrollment"),
            detail=(f"device {dev} now on {', '.join(sorted(linked | {acct}))}" if linked else f"device {dev} enrolled on {acct}"),
            event_id=event.get("id"),
            account=acct,
            signal_id=sig["signal_id"],
            evidence=self._evidence_preview(related or hits, 4),
            meko_calls=calls,
            tokens_context=tokens,
            **self._live_state(agent),
        )

    def _handle_support_event(self, event: dict, account: dict) -> None:
        agent = config.AGENT_SUPPORT
        acct = account["account_id"]
        if event["type"] == "sim_swap":
            types = ["sim_swap"]
            detail = f"SIM-swap ticket: phone ending {event.get('phone_last4')} via {event.get('via')} — \"{event.get('ticket_text')}\""
        elif event["type"] == "profile_change":
            types = ["profile_change"]
            detail = f"profile change ({event.get('field')}) via {event.get('via')} — \"{event.get('ticket_text')}\""
        else:  # support_ticket with a high-risk topic
            topic = event.get("topic")
            types = ["sim_swap"] if topic == "sim_swap" else ["profile_change"]
            detail = f"support ticket ({event.get('via')}): {event.get('text')}"
        query = f"risk signal account {acct} sim swap profile change support"
        hits, calls, _ = self.search_signals(agent, query, limit=15, filters={"account": acct})
        related = [
            h
            for h in hits
            if h.source == "memory"
            and (h.metadata or {}).get("account") == acct
            and (h.metadata or {}).get("agent") != agent
        ]
        severity = "high"
        text = (
            f"RISK SIGNAL [{agent}] on {acct} · {', '.join(types)} · {event.get('ts')} · "
            f"Support channel: {detail}. High-risk support request; correlate with login and device signals."
        )
        if related:
            text += f" Linked to {len(related)} earlier shared signal(s) on this account."
        metadata = {
            "type": "risk_signal",
            "signal_types": types,
            "account": acct,
            "device_hash": None,
            "ip": None,
            "severity": severity,
            "agent": agent,
            "event_type": event["type"],
            "source_event": event.get("id"),
            "ts": event.get("ts"),
        }
        memory_id = self.add_memory(agent, "signals", text, metadata)
        reasoning = (
            f"Saw {sim.event_summary(event)}. A high-risk support request on {acct} is the first visible step of a social-engineering takeover (playbook Rule SE-1). "
            + (f"Shared memory already has {len(related)} signal(s) on this account." if related else "No earlier signals on this account yet.")
            + " Wrote a high-severity support signal so login and transaction agents correlate against it."
        )
        plan = [
            f"context_search(signals): \"{query}\"",
            f"memory_add(signals): RISK SIGNAL {','.join(types)} on {acct}",
            "conversation_add_message: trace",
        ]
        tokens = estimate_briefing_tokens(query, hits, payment=None)
        self.add_turn(
            agent,
            input_text=sim.event_summary(event),
            output_text=f"signal {'+'.join(types)} written to shared memory ({severity})",
            reasoning=reasoning,
            plan=plan,
            metadata={"event_id": event.get("id"), "account": acct, "signal_types": types, "signal_memory_id": memory_id},
        )
        sig = self._record_signal(
            agent=agent,
            event=event,
            types=types,
            text=text,
            metadata=metadata,
            memory_id=memory_id,
            evidence=related or hits,
            calls=calls,
            reasoning=reasoning,
            tokens_context=tokens,
        )
        self.emit(
            "agent_action",
            agent=agent,
            action="signal",
            title=f"Wrote signal · {', '.join(types)}",
            detail=detail[:200],
            event_id=event.get("id"),
            account=acct,
            signal_id=sig["signal_id"],
            evidence=self._evidence_preview(related or hits, 4),
            meko_calls=calls,
            tokens_context=tokens,
            **self._live_state(agent),
        )

    def _handle_beneficiary_event(self, event: dict, account: dict) -> None:
        agent = config.AGENT_TRANSACTION
        acct = account["account_id"]
        ben = event.get("beneficiary_id")
        query = f"risk signal beneficiary {ben} account {acct} new beneficiary"
        hits, calls, _ = self.search_signals(agent, query, limit=15, filters={"beneficiary_id": ben})
        others: set[str] = set()
        related: list[Hit] = []
        for h in hits:
            if h.source == "memory" and (h.metadata or {}).get("beneficiary_id") == ben:
                other = (h.metadata or {}).get("account")
                if other and other != acct:
                    others.add(other)
                    related.append(h)
        types = ["shared_beneficiary", "new_beneficiary"] if others else ["new_beneficiary"]
        severity = "high" if others else "medium"
        extra = f" Same beneficiary already used on {', '.join(sorted(others))} — mule indicator." if others else ""
        text = (
            f"RISK SIGNAL [{agent}] on {acct} · {', '.join(types)} · {event.get('ts')} · "
            f"beneficiary {ben} ({event.get('beneficiary_name')}, {event.get('bank')}) added as a first-time beneficiary.{extra}"
        )
        metadata = {
            "type": "risk_signal",
            "signal_types": types,
            "account": acct,
            "beneficiary_id": ben,
            "accounts": sorted(others | {acct}),
            "severity": severity,
            "agent": agent,
            "event_type": "beneficiary_add",
            "source_event": event.get("id"),
            "ts": event.get("ts"),
        }
        memory_id = self.add_memory(agent, "signals", text, metadata)
        reasoning = (
            f"Saw {sim.event_summary(event)}. "
            + (
                f"Meko already has beneficiary {ben} on another account: {', '.join(sorted(others))}. Shared beneficiary is a mule/ring indicator (Rule RING-1)."
                if others
                else f"Beneficiary {ben} is new to the datapack. Recorded it so a later first-time payment can be scored with context."
            )
        )
        plan = [
            f"context_search(signals): \"{query}\"",
            f"memory_add(signals): RISK SIGNAL {','.join(types)} on {acct}",
            "conversation_add_message: trace",
        ]
        tokens = estimate_briefing_tokens(query, hits, payment=None)
        self.add_turn(
            agent,
            input_text=sim.event_summary(event),
            output_text=f"signal {'+'.join(types)} written to shared memory ({severity})",
            reasoning=reasoning,
            plan=plan,
            metadata={"event_id": event.get("id"), "account": acct, "beneficiary_id": ben, "signal_types": types, "signal_memory_id": memory_id},
        )
        sig = self._record_signal(
            agent=agent,
            event=event,
            types=types,
            text=text,
            metadata=metadata,
            memory_id=memory_id,
            evidence=related or hits,
            calls=calls,
            reasoning=reasoning,
            tokens_context=tokens,
        )
        self.emit(
            "agent_action",
            agent=agent,
            action="signal",
            title=("Shared beneficiary detected" if others else "Wrote signal · new_beneficiary"),
            detail=(f"beneficiary {ben} also used on {', '.join(sorted(others))}" if others else f"beneficiary {ben} added on {acct}"),
            event_id=event.get("id"),
            account=acct,
            signal_id=sig["signal_id"],
            evidence=self._evidence_preview(related or hits, 4),
            meko_calls=calls,
            tokens_context=tokens,
            **self._live_state(agent),
        )

    def _handle_micro_transaction(self, event: dict, account: dict) -> None:
        """A small card-not-present transaction on an unrecognised device (card-testing watch)."""
        agent = config.AGENT_TRANSACTION
        acct = account["account_id"]
        dev = event.get("device_id")
        minute = policy.event_minute(event)
        seen = self._micro_seen.setdefault(dev, [])
        seen.append({"minute": minute, "account": acct, "amount": event.get("amount"), "event_id": event.get("id")})
        recent = [m for m in seen if 0 <= minute - m["minute"] <= 30]
        if len(recent) < 2:
            # first micro-transaction: keep it in the channel's short-lived buffer, no memory yet
            self._emit_micro_observation(event, account, recent)
            return
        query = f"risk signal device {dev} micro card testing account {acct}"
        hits, calls, _ = self.search_signals(agent, query, limit=15, filters={"device_hash": dev})
        amounts = ", ".join(f"${m['amount']:.2f}" for m in recent)
        accounts = sorted({m["account"] for m in recent})
        signal_type = "card_testing_micro"
        text = (
            f"RISK SIGNAL [{agent}] on {acct} · {signal_type} · {event.get('ts')} · device {dev} · "
            f"ip {event.get('ip')} — {len(recent)} card-not-present micro-transactions ({amounts}) "
            f"within 30 minutes across account(s) {', '.join(accounts)}. Card-testing indicator (Rule CT-1)."
        )
        metadata = {
            "type": "risk_signal",
            "signal_types": [signal_type],
            "account": acct,
            "device_hash": dev,
            "ip": event.get("ip"),
            "accounts": accounts,
            "severity": "high",
            "agent": agent,
            "event_type": "transaction",
            "source_event": event.get("id"),
            "ts": event.get("ts"),
        }
        memory_id = self.add_memory(agent, "signals", text, metadata)
        reasoning = (
            f"Saw {len(recent)} sub-$5 card-not-present transactions on device {dev} within 30 minutes "
            f"({amounts}) across {', '.join(accounts)}. That is a card-testing signal (Rule CT-1); the next high-value "
            "purchase from this device is likely the cash-out (Rule CT-2)."
        )
        plan = [
            f"context_search(signals): \"{query}\"",
            f"memory_add(signals): RISK SIGNAL card_testing_micro device {dev}",
            "conversation_add_message: trace",
        ]
        tokens = estimate_briefing_tokens(query, hits, payment=None)
        self.add_turn(
            agent,
            input_text=f"micro transaction ${event.get('amount'):.2f} on {acct} from device {dev}",
            output_text="signal card_testing_micro written to shared memory (high)",
            reasoning=reasoning,
            plan=plan,
            metadata={"event_id": event.get("id"), "account": acct, "signal_types": [signal_type], "signal_memory_id": memory_id},
        )
        sig = self._record_signal(
            agent=agent,
            event=event,
            types=[signal_type],
            text=text,
            metadata=metadata,
            memory_id=memory_id,
            evidence=hits,
            calls=calls,
            reasoning=reasoning,
            tokens_context=tokens,
        )
        self.emit(
            "agent_action",
            agent=agent,
            action="signal",
            title="Card-testing burst detected",
            detail=f"{len(recent)} micro-transactions on {dev} across {', '.join(accounts)}",
            event_id=event.get("id"),
            account=acct,
            signal_id=sig["signal_id"],
            evidence=self._evidence_preview(hits, 4),
            meko_calls=calls,
            tokens_context=tokens,
            **self._live_state(agent),
        )

    def _emit_micro_observation(self, event: dict, account: dict, recent: list[dict]) -> None:
        self._record_action(
            agent=config.AGENT_TRANSACTION,
            action="observe",
            title="Micro-transaction observed",
            detail=f"${event.get('amount'):.2f} on {event.get('account_id')} from unrecognised device {event.get('device_id')} — buffering until a burst forms",
            event=event,
            tokens_context=0,
        )

    # ------------------------------------------------------------------ payment decisions
    def _payment_query(self, event: dict) -> str:
        """Short, entity-dense query: hybrid search anchors on the account, device, beneficiary."""
        parts = [f"risk signal account {event.get('account_id')}"]
        if event.get("device_id"):
            parts.append(f"device {event['device_id']}")
        if event.get("beneficiary_id"):
            parts.append(f"beneficiary {event['beneficiary_id']}")
        return " ".join(parts)

    def _briefing_shared_text(self, event: dict, hits: list[Hit]) -> str:
        """What the shared-memory payment agent sends to a model for one decision."""
        lines = [
            "You are the Raven transaction agent. Decide ALLOW, STEP_UP or BLOCK for this payment using only the shared context below.",
            "Policy: step-up at score 4, block at score 8 (raven-policy-v1).",
            "",
            f"PAYMENT: account {event.get('account_id')} | ${float(event.get('amount') or 0):,.2f} | "
            f"{event.get('merchant_name') or event.get('category')} | channel {event.get('channel_type')} | "
            f"device {event.get('device_id')} | beneficiary {event.get('beneficiary_id') or 'n/a'} | ts {event.get('ts')}",
            "",
            "SHARED CONTEXT RETRIEVED FROM MEKO:",
        ]
        for h in hits[:10]:
            lines.append(
                f"- [{h.datapack}/{h.source}] score={h.score:.2f} agent={h.agent or 'intel'} :: {(h.text or '')[:420]}"
            )
        if not hits:
            lines.append("- (no results)")
        return "\n".join(lines)

    def _briefing_siloed_text(self, event: dict, account: dict, history: list[dict], raw_events: list[dict] | None = None) -> str:
        """What an agent without shared memory has to read for one decision."""
        lines = [
            "You are the Raven transaction agent. Decide ALLOW, STEP_UP or BLOCK for this payment using only the context below.",
            "Policy: step-up at score 4, block at score 8 (raven-policy-v1).",
            "",
            "FRAUD OPERATIONS PLAYBOOK (full text):",
            self._playbook,
            "",
            f"PAYMENT: account {event.get('account_id')} | ${float(event.get('amount') or 0):,.2f} | "
            f"{event.get('merchant_name') or event.get('category')} | channel {event.get('channel_type')} | "
            f"device {event.get('device_id')} | beneficiary {event.get('beneficiary_id') or 'n/a'} | "
            f"beneficiary_new {event.get('beneficiary_new')} | ts {event.get('ts')}",
            f"ACCOUNT PROFILE: usual device {account['usual_device']['device_id']} | home city {account['city']} | avg transaction ${account['avg_txn']:.2f}",
            "",
            "ACCOUNT TRANSACTION HISTORY (last 40, from this agent's own channel):",
        ]
        for t in history[-40:]:
            lines.append(
                f"- {t.get('ts')} ${float(t.get('amount') or 0):,.2f} {t.get('merchant_name') or t.get('category')} "
                f"device {t.get('device_id')} beneficiary {t.get('beneficiary_id') or 'n/a'}"
            )
        if raw_events:
            lines.append("")
            lines.append("RAW CHANNEL LOGS — every login, device, support, beneficiary and payment event for this account in the last 24h (stuffed):")
            for e in raw_events[-120:]:
                lines.append(f"- {e.get('ts')} {sim.event_summary(e)}")
        return "\n".join(lines)

    def decide_payment(self, event: dict, account: dict, history: list[dict] | None = None) -> dict:
        self._decision_seq += 1
        decision_id = f"D-{self._decision_seq:04d}"
        acct = account["account_id"]
        amount = float(event.get("amount") or 0.0)
        gt = event.get("gt") or {}
        event = sim.strip_gt(event)
        agent = config.AGENT_TRANSACTION

        comparison = None
        if self.arm == "meko":
            query = self._payment_query(event)
            sig_hits, calls, savings = self.search_signals(agent, query, limit=15, filters={"account": event.get("account_id")})
            intel_query = self._intel_query_for_payment(event, sig_hits)
            intel_hits, intel_calls, intel_savings = self.search_intel(agent, intel_query, limit=4)
            calls = calls + intel_calls
            savings = {k: savings[k] + intel_savings[k] for k in ("saved", "sent", "baseline")}
            hits = sig_hits + intel_hits
            dec = policy.evaluate_payment(event, account, evidence=hits, history_txns=None, allow_history_features=False)
            # Hold the retrieved signals and seeded knowledge fixed. This comparison
            # measures the direct score contribution, not a new retrieval or LLM call.
            without_cases = [h for h in hits if not policy.is_curated_pattern(h)]
            if len(without_cases) != len(hits):
                prior = policy.evaluate_payment(event, account, evidence=without_cases)
                comparison = {
                    "without_score": prior.score, "without_action": prior.action,
                    "with_score": dec.score, "with_action": dec.action,
                }
            briefing_tokens = policy.estimate_tokens(self._briefing_shared_text(event, hits))
            relevant_hits = hits
        else:
            hist = list(history or [])
            raw_events: list[dict] | None = None
            if self.arm == "baseline_raw":
                ev_min = policy.event_minute(event)
                raw_events = [
                    e
                    for e in self._raw_log.get(acct, [])
                    if e.get("id") != event.get("id")
                    and 0 <= ev_min - policy.event_minute(e) <= 24 * 60
                ]
            dec = policy.evaluate_payment(
                event,
                account,
                evidence=[],
                history_txns=hist,
                allow_history_features=True,
                raw_events=raw_events,
            )
            briefing_tokens = policy.estimate_tokens(self._briefing_siloed_text(event, account, hist, raw_events))
            hits, calls, savings, query = [], [], {"saved": 0, "sent": 0, "baseline": 0}, ""

        # -------- optional LLM decision brain: Claude proposes, the policy is the guardrail
        llm_review_rec: dict | None = None
        if (
            self.llm_brain
            and self._llm_calls < self.llm_max_calls
            and (dec.action != "allow" or dec.score >= self.llm_min_score)
        ):
            if self._llm_provider is None:
                self._llm_provider = llm.get_provider(self.settings)
            if self._llm_provider.name != "template":
                payment = {
                    "account": acct,
                    "amount": amount,
                    "merchant": event.get("merchant_name") or event.get("category"),
                    "channel_type": event.get("channel_type"),
                    "device_id": event.get("device_id"),
                    "beneficiary_id": event.get("beneficiary_id"),
                    "ts": event.get("ts"),
                }
                ev_list = self._evidence_preview(relevant_hits, 10) if self.arm == "meko" else []
                review = llm_review.review_decision(
                    payment,
                    ev_list,
                    dec.action,
                    dec.score,
                    [f.to_dict() for f in dec.factors],
                    settings=self.settings,
                    provider=self._llm_provider,
                )
                llm_review_rec = review
                self._llm_calls += 1
                if not review.get("error") and review.get("llm_action"):
                    final_action = review.get("final_action") or dec.action
                    if final_action != dec.action:
                        dec.reasoning += (
                            f"\n\nLLM review ({review.get('provider')}): proposed {str(review.get('llm_action')).upper()} "
                            f"(confidence {review.get('llm_confidence')}); guardrail → {str(final_action).upper()} "
                            f"({review.get('guardrail')})."
                        )
                        dec.action = final_action
                        dec.summary = policy._summary(dec.action, dec.score, dec.factors)
                    else:
                        dec.reasoning += (
                            f"\n\nLLM review ({review.get('provider')}): {str(review.get('llm_action')).upper()} "
                            f"(confidence {review.get('llm_confidence')}) — {review.get('guardrail')}."
                        )

        # -------- resolve the outcome (step-up challenge: attacker fails, real customer passes)
        action = dec.action
        # Simulated post-decision adjudication. Never feed labels to the scoring policy.
        is_fraud = bool(gt.get("is_fraud"))
        confirmed = is_fraud and action in ("block", "step_up")
        if action == "block":
            outcome = "blocked"
        elif action == "step_up":
            outcome = "saved_by_step_up" if is_fraud else "completed_with_friction"
        else:
            outcome = "completed"
        funds_saved = amount if (is_fraud and action in ("block", "step_up")) else 0.0
        loss = amount if (is_fraud and outcome == "completed") else 0.0

        record: dict[str, Any] = {
            "decision_id": decision_id,
            "event_id": event.get("id"),
            "ts": event.get("ts"),
            "day": event.get("day"),
            "account": acct,
            "holder": account.get("holder"),
            "amount": amount,
            "merchant": event.get("merchant_name") or event.get("category"),
            "channel_type": event.get("channel_type"),
            "device_id": event.get("device_id"),
            "beneficiary_id": event.get("beneficiary_id"),
            "action": action,
            "score": dec.score,
            "signal_score": dec.signal_score,
            "risk_band": dec.risk_band,
            "summary": dec.summary,
            "reasoning": dec.reasoning,
            "factors": [f.to_dict() for f in dec.factors],
            "policy_version": dec.policy_version,
            "outcome": outcome,
            "is_fraud": is_fraud,
            "confirmation_source": "simulator" if confirmed else None,
            "campaign_id": gt.get("campaign"),
            "stage": gt.get("stage"),
            "step_index": gt.get("step_index"),
            "steps_total": gt.get("steps_total"),
            "funds_saved": funds_saved,
            "loss": loss,
            "tokens_context": briefing_tokens,
            "meko_calls": calls,
            "meko_token_savings": savings if self.arm == "meko" else None,
            "evidence": self._evidence_preview(relevant_hits, 6) if self.arm == "meko" else [],
            "evidence_all": [
                {
                    "id": h.id,
                    "source": h.source,
                    "datapack": h.datapack,
                    "account": (h.metadata or {}).get("account"),
                    "types": (h.metadata or {}).get("signal_types") or (h.metadata or {}).get("type"),
                    "score": round(h.score, 3),
                }
                for h in sorted(relevant_hits, key=lambda h: -h.score)[:40]
            ]
            if self.arm == "meko"
            else [],
            "artifact": None,
            "conversation_id": self.convs.get(agent) if self.arm == "meko" else None,
            "run_id": self.run_id,
            "llm_review": llm_review_rec,
            "curation_comparison": comparison,
        }

        if self.arm == "meko":
            assert self.client is not None and self.ws is not None
            # evidence bundle for any non-allow decision (artifact in the signals datapack)
            case_id = f"CASE-{self.run_id}-{decision_id}"
            record["case_id"] = case_id
            if action in ("block", "step_up"):
                bundle = {
                    "case_id": case_id,
                    "run_id": self.run_id,
                    "generated_at": _now_iso(),
                    "policy_version": dec.policy_version,
                    "payment": {
                        "event_id": event.get("id"),
                        "ts": event.get("ts"),
                        "account": acct,
                        "holder": account.get("holder"),
                        "amount": amount,
                        "merchant": event.get("merchant_name"),
                        "beneficiary_id": event.get("beneficiary_id"),
                        "device_id": event.get("device_id"),
                    },
                    "decision": {"action": action, "score": dec.score, "summary": dec.summary},
                    "factors": [f.to_dict() for f in dec.factors],
                    "evidence": [
                        {
                            "id": h.id,
                            "datapack": h.datapack,
                            "source": h.source,
                            "agent": h.agent,
                            "score": round(h.score, 3),
                            "text": h.text[:600],
                        }
                        for h in sorted(relevant_hits, key=lambda h: -h.score)[:10]
                    ],
                }
                content = json.dumps(bundle, indent=2).encode()
                art = self.put_artifact(agent, f"evidence_{decision_id}_{acct}.json", content, "application/json")
                if art:
                    record["artifact"] = {
                        "filename": f"evidence_{decision_id}_{acct}.json",
                        "content_hash": art.get("content_hash"),
                        "size_bytes": art.get("size_bytes"),
                        "case_id": case_id,
                    }
                    self.run["artifacts"].append(
                        {
                            "filename": record["artifact"]["filename"],
                            "content_hash": art.get("content_hash"),
                            "size_bytes": art.get("size_bytes"),
                            "case_id": case_id,
                            "decision_id": decision_id,
                            "account": acct,
                            "action": action,
                            "created_at": _now_iso(),
                        }
                    )
            # Keep decisions searchable in conversations without polluting signal memory.
            plan = [
                *(f"{call['tool']}({call['datapack']}): {call['query']}" for call in calls),
                f"policy {dec.policy_version}: score {dec.score} → {action}",
            ]
            if record["artifact"]:
                plan.append(f"artifact_put(signals): {record['artifact']['filename']}")
            plan.append("conversation_add_message: decision trace")
            self.add_turn(
                agent,
                input_text=f"{decision_id} on {acct} · {sim.event_summary(event)}",
                output_text=f"{action.upper()} (score {dec.score}) — {dec.summary}",
                reasoning=dec.reasoning,
                plan=plan,
                metadata={
                    "decision_id": decision_id,
                    "event_id": event.get("id"),
                    "account": acct,
                    "amount": amount,
                    "action": action,
                    "score": dec.score,
                },
            )
        self._stat(agent)["actions"] += 1
        self._stat(agent)["decisions"] += 1
        self._stat(agent)["tokens_context"] += briefing_tokens
        self._stat(agent)["last_at"] = _now_iso()

        self.run["decisions"].append(record)
        self.emit("decision", decision=record, **self._live_state(agent))

        # -------- curator: confirm the case and learn a reusable pattern
        if self.arm == "meko" and confirmed:
            self._curate(record, event, account, relevant_hits)

        return record

    # ------------------------------------------------------------------ curator
    def _curate(self, decision: dict, event: dict, account: dict, hits: list[Hit]) -> None:
        agent = config.AGENT_CURATOR
        assert self.client is not None and self.ws is not None
        acct = account["account_id"]
        sig_types = {
            f["name"].split(":", 1)[1]
            for f in decision.get("factors", [])
            if f["name"].startswith("signal:")
        }
        if "card_testing_micro" in sig_types:
            pattern, desc = "CARD-TESTING", "Card testing: micro card-not-present transactions from one device followed by a high-value purchase on the same device."
        elif "shared_device" in sig_types:
            pattern, desc = "DEVICE-FARM-ATO", "Device-farm account takeover: one device fingerprint enrolled across multiple accounts, each adding a first-time beneficiary and transferring out."
        elif "sim_swap" in sig_types:
            pattern, desc = "ATO-SIMSWAP", "Account takeover via SIM swap: SIM-swap ticket, password reset, new device, first-time beneficiary, P2P transfer."
        elif "profile_change" in sig_types:
            pattern, desc = "ATO-PROFILE-RESET", "Account takeover via support profile change: phone change through the support channel, password reset, new device, first-time beneficiary, P2P transfer."
        elif "new_device_enrollment" in sig_types and "new_device_login" in sig_types:
            pattern, desc = "NEW-DEVICE-ATO", "New-device account takeover: an unrecognised device is enrolled and used to log in, a first-time beneficiary is added, and a transfer follows within the same session."
        else:
            pattern, desc = "SUSPICIOUS-PAYMENT", "Suspicious payment pattern confirmed by the transaction agent."

        entities = [x for x in (event.get("device_id"), event.get("beneficiary_id"), event.get("ip")) if x]
        query = f"confirmed pattern {pattern} device {event.get('device_id') or ''} beneficiary {event.get('beneficiary_id') or ''}".replace("CONFIRMED", "confirmed")
        intel_hits, calls, _ = self.search_intel(agent, query, limit=3)
        existing = [
            h for h in intel_hits
            if h.datapack == "intel" and f"CONFIRMED PATTERN {pattern}" in (h.text or "").upper() and h.score >= 0.45
        ]
        case_id = decision.get("case_id") or f"CASE-{self.run_id}-{decision['decision_id']}"
        if existing:
            detail = f"Pattern {pattern} already in intel (\"{existing[0].text[:110]}…\") — cited for this case instead of duplicating it."
            self._record_action(
                agent=agent,
                action="curation",
                title=f"Pattern already confirmed · {pattern}",
                detail=detail,
                event=event,
                evidence=existing[:2],
                calls=calls,
                tokens_context=estimate_briefing_tokens(query, intel_hits, payment=None),
                extra={"pattern": pattern, "decision_id": decision["decision_id"]},
            )
            self.add_turn(
                agent,
                input_text=f"Case {case_id}: {decision['action'].upper()} on {acct} scored {decision['score']}",
                output_text=f"pattern {pattern} already confirmed in intel — reused, no new memory",
                reasoning=detail,
                plan=[
                    f"context_search(intel): \"{query}\"",
                    "compare against existing confirmed patterns",
                    "conversation_add_message: trace",
                ],
                metadata={"decision_id": decision["decision_id"], "pattern": pattern, "new": False},
            )
            return

        text = (
            f"CONFIRMED PATTERN {pattern} (case {case_id}, {event.get('ts')}): {desc} "
            f"Confirmed on account {acct} after a {decision['action']} of ${decision['amount']:,.2f} "
            f"(score {decision['score']}). Entities: {', '.join(entities) or 'n/a'}. "
            f"Signals: {', '.join(sorted(sig_types))}. "
            f"Action: step-up or block payments on accounts showing these signals or entities; cite this pattern in the decision trace."
        )
        metadata = {
            "type": "confirmed_pattern",
            "pattern": pattern,
            "case_id": case_id,
            "accounts": [acct],
            "entities": entities,
            "signals": sorted(sig_types),
            "severity": "critical" if decision["score"] >= policy.BLOCK_AT else "high",
            "created_by": agent,
            "run_id": self.run_id,
        }
        memory_id = self.add_memory(agent, "intel", text, metadata)
        promoted = False
        if memory_id:
            r = self.client.memory_promote(
                datapack_id=self.ws.intel_id,
                conversation_id=self.conv(agent),
                agent_id=agent,
                memory_ids=[memory_id],
            )
            promoted = bool(isinstance(r, dict) and r.get("inserted_ids"))
            self._count_tool(tool_calls=1)
        if not promoted:
            raise MekoError(f"No promotion receipt for {pattern} ({case_id})")
        pat_rec = {
            "pattern": pattern,
            "case_id": case_id,
            "decision_id": decision["decision_id"],
            "account": acct,
            "memory_id": memory_id,
            "promoted": promoted,
            "promoted_memory_id": (r.get("inserted_ids") or [None])[0] if promoted else None,
            "text": text,
            "entities": entities,
            "signals": sorted(sig_types),
            "created_at": _now_iso(),
            "new": True,
        }
        self.run["patterns"].append(pat_rec)
        self._stat(agent)["actions"] += 1
        self._stat(agent)["patterns"] += 1
        reasoning = (
            f"Case {case_id}: the transaction agent {decision['action']}ed a ${decision['amount']:,.2f} payment on {acct} "
            f"(score {decision['score']}). The confirmed signals ({', '.join(sorted(sig_types))}) form a reusable pattern "
            f"not yet in intel. I wrote CONFIRMED PATTERN {pattern} to the intel datapack and promoted it to collective "
            f"knowledge so every agent's next search finds it."
        )
        tokens = estimate_briefing_tokens(query, intel_hits, payment=None)
        self._stat(agent)["tokens_context"] += tokens
        self.add_turn(
            agent,
            input_text=f"Case {case_id}: {decision['action'].upper()} on {acct} scored {decision['score']}",
            output_text=f"confirmed pattern {pattern} written to intel and promoted to collective knowledge",
            reasoning=reasoning,
            plan=[
                f"context_search(intel): \"{query}\"",
                f"memory_add(intel): CONFIRMED PATTERN {pattern}",
                "memory_promote(intel): collective knowledge",
                "conversation_add_message: trace",
            ],
            metadata={"decision_id": decision["decision_id"], "pattern": pattern, "new": True},
        )
        self.emit(
            "pattern",
            pattern=pat_rec,
            evidence=self._evidence_preview(intel_hits, 3),
            meko_calls=calls,
            reasoning=reasoning,
            **self._live_state(agent),
        )
        self.emit(
            "agent_action",
            agent=agent,
            action="learn",
            title=f"Learned pattern · {pattern}",
            detail=f"Promoted CONFIRMED PATTERN {pattern} to intel (case {case_id})",
            event_id=event.get("id"),
            account=acct,
            evidence=self._evidence_preview(intel_hits, 3),
            meko_calls=calls,
            tokens_context=tokens,
            extra={"decision_id": decision["decision_id"], "pattern": pattern},
            with_state=False,
        )

    # ------------------------------------------------------------------ main loop
    def execute(self) -> dict:
        try:
            return self._execute()
        except Exception as exc:
            # The HTTP and CLI paths must both terminate a failed run.
            self.run.update(status="error", error=f"{type(exc).__name__}: {exc}")
            self.emit("error", message=self.run["error"])
            self._persist()
            return self.run
        finally:
            if self.client is not None:
                self.client.close()

    def _execute(self) -> dict:
        scenario = sim.generate(self.seed, profile=str(self.cfg.get("profile", "bench")))
        self.run["scenario"] = {
            "seed": self.seed,
            "days": scenario["days"],
            "start": scenario["start"],
            "accounts": len(scenario["accounts"]),
            "events": len(scenario["events"]),
            "decisions": scenario["stats"]["decisions"],
            "fraud_events": scenario["stats"]["fraud_events"],
            "campaigns": [
                {
                    "campaign_id": c["campaign_id"],
                    "type": c["type"],
                    "day": c["day"],
                    "victims": c["victims"],
                    "pattern": c.get("prior_pattern"),
                }
                for c in scenario["campaigns"]
            ],
            "stats": scenario["stats"],
            "holders": {k: v["holder"] for k, v in scenario["accounts"].items()},
        }
        try:
            if self.arm == "meko":
                self.connect_meko()
        except Exception as e:  # noqa: BLE001
            self.run["status"] = "error"
            self.run["error"] = f"Meko unavailable: {e}"
            self.emit("error", message=self.run["error"])
            self._persist()
            return self.run

        self.emit(
            "run_started",
            arm=self.arm,
            mode=self.mode,
            seed=self.seed,
            scenario=self.run["scenario"],
            agents=[
                {"agent": a, **AGENT_META[a]}
                for a in (
                    config.AGENT_LOGIN,
                    config.AGENT_DEVICE,
                    config.AGENT_SUPPORT,
                    config.AGENT_TRANSACTION,
                    config.AGENT_CURATOR,
                )
            ],
            meko=self.run["meko"],
        )

        accounts = scenario["accounts"]
        last_day = None
        for event in scenario["events"]:
            if self.speed_ms > 0:
                time.sleep(self.speed_ms / 1000.0)
            if event["day"] != last_day:
                last_day = event["day"]
                self.emit("day", day=last_day)
            account = accounts.get(event["account_id"])
            if account is None:
                continue
            public = sim.strip_gt(event)
            summary = sim.event_summary(event)
            public_summary = {**public, "summary": summary}
            original = event
            event = public
            routed_to, notable = self._route(event, account)
            self.emit("event", event=public_summary, routed_to=routed_to)
            try:
                if self.arm == "baseline_raw":
                    self._raw_log.setdefault(event["account_id"], []).append(event)
                if event["type"] == "transaction":
                    # keep the agent's own transaction history up to date for the siloed arm
                    hist = self._hist.setdefault(event["account_id"], [])
                    if event.get("requires_decision"):
                        self.decide_payment(original, account, history=hist)
                    elif self.arm == "meko" and notable == "micro":
                        self._handle_micro_transaction(event, account)
                    hist.append(event)
                elif self.arm == "meko":
                    if event["type"] == "password_reset" or (event["type"] == "login" and notable == "login"):
                        self._handle_login_event(event, account)
                    elif event["type"] == "device_enroll":
                        self._handle_device_event(event, account)
                    elif event["type"] in ("sim_swap", "profile_change") or (
                        event["type"] == "support_ticket" and notable == "support"
                    ):
                        self._handle_support_event(event, account)
                    elif event["type"] == "beneficiary_add":
                        self._handle_beneficiary_event(event, account)
            except MekoError as e:
                self.run.update(status="error", error=str(e)[:300])
                self.emit("error", message=self.run["error"], event_id=event.get("id"))
                self._persist()
                return self.run

        self._finalize(scenario)
        return self.run

    def _route(self, event: dict, account: dict) -> tuple[str | None, str | None]:
        """Decide which agent sees an event, or None for routine background activity."""
        usual_dev = account["usual_device"]["device_id"]
        etype = event["type"]
        if etype == "transaction":
            if event.get("requires_decision"):
                return config.AGENT_TRANSACTION, "decision"
            if event.get("device_id") != usual_dev and float(event.get("amount") or 0) <= 5.0:
                return config.AGENT_TRANSACTION, "micro"
            return None, None
        if etype == "password_reset":
            return config.AGENT_LOGIN, "reset"
        if etype == "login":
            if event.get("device_id") != usual_dev or event.get("city") != account["city"]:
                return config.AGENT_LOGIN, "login"
            return None, None
        if etype == "device_enroll":
            return config.AGENT_DEVICE, "enroll"
        if etype in ("sim_swap", "profile_change"):
            return config.AGENT_SUPPORT, "support"
        if etype == "support_ticket" and event.get("topic") in ("sim_swap", "profile_change", "lost_device"):
            return config.AGENT_SUPPORT, "support"
        if etype == "beneficiary_add":
            return config.AGENT_TRANSACTION, "beneficiary"
        return None, None

    # ------------------------------------------------------------------ metrics + persistence
    def _finalize(self, scenario: dict) -> None:
        run = self.run
        decisions = run["decisions"]
        campaigns = scenario["campaigns"]
        victims = sorted({v for c in campaigns for v in c["victims"]})
        victim_steps: dict[str, int] = {}
        victim_type: dict[str, str] = {}
        for c in campaigns:
            for v in c["victims"]:
                victim_type[v] = c["type"]
                victim_steps[v] = max(
                    (e["gt"]["steps_total"] for e in scenario["events"] if (e.get("gt") or {}).get("victim") == v),
                    default=0,
                )

        fraud_decisions = [d for d in decisions if d["is_fraud"]]
        benign_decisions = [d for d in decisions if not d["is_fraud"]]
        tp = [d for d in fraud_decisions if d["action"] in ("block", "step_up")]
        fn = [d for d in fraud_decisions if d["action"] == "allow"]
        fp = [d for d in benign_decisions if d["action"] in ("block", "step_up")]
        tn = [d for d in benign_decisions if d["action"] == "allow"]

        caught = 0
        early = 0
        steps_early_list: list[int] = []
        per_victim: list[dict] = []
        for v in victims:
            vdecs = [d for d in decisions if d["account"] == v and d["is_fraud"]]
            flagged = [d for d in vdecs if d["action"] in ("block", "step_up")]
            drain = [d for d in vdecs if d["stage"] in ("drain", "cash_out")]
            drain_caught = bool(drain and drain[0]["action"] != "allow")
            if drain_caught:
                caught += 1
            first = min(flagged, key=lambda d: (d.get("step_index") or 99)) if flagged else None
            s_early = max(0, (victim_steps.get(v, 0) - int(first.get("step_index") or 0))) if first else 0
            if first and first["stage"] != "drain" and first["stage"] != "cash_out":
                early += 1
            steps_early_list.append(s_early)
            per_victim.append(
                {
                    "account": v,
                    "holder": run["scenario"]["holders"].get(v),
                    "attack_type": victim_type.get(v),
                    "caught_before_drain": drain_caught,
                    "first_flag_stage": first["stage"] if first else None,
                    "first_flag_action": first["action"] if first else None,
                    "steps_early": s_early,
                    "loss": sum(d["loss"] for d in vdecs),
                    "saved": sum(d["funds_saved"] for d in vdecs),
                }
            )

        total_fraud_amount = sum(d["amount"] for d in fraud_decisions)
        total_saved = sum(d["funds_saved"] for d in fraud_decisions)
        total_loss = sum(d["loss"] for d in fraud_decisions)
        precision = len(tp) / (len(tp) + len(fp)) if (tp or fp) else 1.0
        recall = len(tp) / (len(tp) + len(fn)) if (tp or fn) else 1.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        tokens = [d["tokens_context"] for d in decisions]
        # The transaction agent also handles beneficiary and micro-payment signals.
        # Its counter contains those actions AND the decision prompts.
        total_tokens = sum(s["tokens_context"] for s in run["agent_stats"].values())
        curator_tokens = run["agent_stats"].get(config.AGENT_CURATOR, {}).get("tokens_context", 0)
        channel_tokens = total_tokens - sum(tokens) - curator_tokens
        metrics = {
            "decisions": len(decisions),
            "fraud_decisions": len(fraud_decisions),
            "benign_decisions": len(benign_decisions),
            "attacks_total": len(victims),
            "attacks_caught": caught,
            "attack_catch_rate": round(caught / len(victims), 4) if victims else 0.0,
            "early_detections": early,
            "mean_steps_early": round(sum(steps_early_list) / len(steps_early_list), 2) if steps_early_list else 0.0,
            "true_positives": len(tp),
            "false_positives": len(fp),
            "false_negatives": len(fn),
            "true_negatives": len(tn),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "fraud_f1": round(f1, 4),
            "false_positive_rate": round(len(fp) / len(benign_decisions), 4) if benign_decisions else 0.0,
            "benign_blocked": sum(1 for d in fp if d["action"] == "block"),
            "benign_step_ups": sum(1 for d in fp if d["action"] == "step_up"),
            "fraud_amount_total": round(total_fraud_amount, 2),
            "fraud_saved": round(total_saved, 2),
            "fraud_loss": round(total_loss, 2),
            "fraud_saved_pct": round(100.0 * total_saved / total_fraud_amount, 1) if total_fraud_amount else 0.0,
            "tokens_total": total_tokens,
            "all_agent_tokens_per_decision": round(total_tokens / len(decisions), 1) if decisions else 0.0,
            "tokens_decision_prompts": int(sum(tokens)),
            "tokens_channel_agents": int(channel_tokens),
            "tokens_curator": int(curator_tokens),
            "tokens_per_decision": round(sum(tokens) / len(decisions), 1) if decisions else 0.0,
            "meko_tokens_saved": int(run["meko"].get("tokens_saved", 0)),
            "meko_tokens_sent": int(run["meko"].get("tokens_sent", 0)),
            "meko_baseline_tokens": int(run["meko"].get("baseline_tokens", 0)),
            "meko_tool_calls": int(run["meko"].get("tool_calls", 0)),
            "meko_context_searches": int(run["meko"].get("context_searches", 0)),
            "meko_memory_adds": int(run["meko"].get("memory_adds", 0)),
            "meko_conversation_turns": int(run["meko"].get("conversation_turns", 0)),
            "artifacts": len(run["artifacts"]),
            "curation_action_changes": sum(
                1 for d in decisions if (c := d.get("curation_comparison"))
                and c["with_action"] != c["without_action"]
            ),
            "patterns_learned": len([p for p in run["patterns"] if p.get("new") and p.get("promoted")]),
            "per_victim": per_victim,
            "wall_time_ms": int((time.time() - self.t0) * 1000),
        }
        run["metrics"] = metrics
        for a, s in run["agent_stats"].items():
            s["last_at"] = s.get("last_at") or _now_iso()
        run["status"] = "complete"
        run["finished_at"] = _now_iso()
        self.emit("run_complete", metrics=metrics)
        self._persist()

    def _persist(self) -> None:
        try:
            path = self.settings.ensure_run_dir() / "runs"
            path.mkdir(parents=True, exist_ok=True)
            out = dict(self.run)
            if self.mode == "bench":
                out["events"] = [e for e in self.run["events"] if e.get("kind") != "event"]
            (path / f"{self.run_id}.json").write_text(json.dumps(out))
        except OSError:
            pass


def estimate_briefing_tokens(query: str, hits: list[Hit], payment: dict | None) -> int:
    """Context tokens a channel agent reads for one action (query + retrieved evidence)."""
    parts = [query]
    for h in hits[:8]:
        parts.append((h.text or "")[:420])
    if payment:
        parts.append(json.dumps(payment, default=str)[:800])
    return policy.estimate_tokens("\n".join(parts))


# --------------------------------------------------------------------------- module API
def run_shift(cfg: dict, settings: config.Settings | None = None) -> dict:
    settings = settings or config.load_settings()
    shift = Shift(cfg, settings)
    with RUNS_LOCK:
        RUNS[shift.run_id] = shift.run
    return shift.execute()


def start_shift_async(cfg: dict, settings: config.Settings | None = None) -> str:
    settings = settings or config.load_settings()
    shift = Shift(cfg, settings)
    with RUNS_LOCK:
        RUNS[shift.run_id] = shift.run
    t = threading.Thread(target=shift.execute, name=f"raven-shift-{shift.run_id}", daemon=True)
    t.start()
    return shift.run_id


def get_run(run_id: str, settings: config.Settings | None = None) -> dict | None:
    with RUNS_LOCK:
        if run_id in RUNS:
            return RUNS[run_id]
    settings = settings or config.load_settings()
    path = settings.run_dir / "runs" / f"{run_id}.json"
    if path.is_file():
        try:
            data = json.loads(path.read_text())
            with RUNS_LOCK:
                RUNS.setdefault(run_id, data)
            return data
        except (OSError, json.JSONDecodeError):
            return None
    return None


def list_runs(settings: config.Settings | None = None, limit: int = 30) -> list[dict]:
    settings = settings or config.load_settings()
    rows: dict[str, dict] = {}
    with RUNS_LOCK:
        for rid, r in RUNS.items():
            rows[rid] = r
    runs_dir = settings.run_dir / "runs"
    if runs_dir.is_dir():
        for p in sorted(runs_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:60]:
            rid = p.stem
            if rid in rows:
                continue
            try:
                rows[rid] = json.loads(p.read_text())
            except (OSError, json.JSONDecodeError):
                continue
    summaries = []
    for rid, r in rows.items():
        summaries.append(
            {
                "run_id": rid,
                "created_at": r.get("created_at"),
                "finished_at": r.get("finished_at"),
                "mode": r.get("mode"),
                "arm": r.get("arm"),
                "seed": r.get("seed"),
                "status": r.get("status"),
                "metrics": r.get("metrics") or {},
                "scenario": {
                    k: (r.get("scenario") or {}).get(k)
                    for k in ("seed", "days", "accounts", "events", "decisions", "campaigns")
                },
            }
        )
    summaries.sort(key=lambda s: s.get("created_at") or "", reverse=True)
    return summaries[:limit]
