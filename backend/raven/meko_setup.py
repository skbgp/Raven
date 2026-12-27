"""Raven's Meko workspace: two datapacks, seeded intel.

  raven-signals  — operational datapack for one shift: raw risk signals written by the
                   channel agents, their conversations/decision traces and evidence
                   artifacts. High volume, lives per shift.
  raven-intel    — curated, durable datapack: fraud playbooks (knowledge base) and
                   confirmed attacker patterns (promoted to collective knowledge). Every
                   agent reads it; only the curator writes to it.

The split is the governance boundary from the hackathon brief: raw signals and confirmed
patterns never mix in one place.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from . import config
from .meko_client import MekoClient, MekoError, MekoToolError

SIGNALS_DESC = (
    "Raven operational signals: raw risk signals written by the login, device, support and "
    "transaction agents, their decision traces and evidence artifacts. One datapack per shift."
)
INTEL_DESC = (
    "Raven confirmed-fraud intel: fraud playbooks in the knowledge base and confirmed "
    "attacker patterns promoted to collective knowledge. Read by every agent; written by "
    "raven-curator."
)


@dataclass
class Workspace:
    signals_id: str
    intel_id: str
    signals_name: str = config.SIGNALS_DATAPACK
    intel_name: str = config.INTEL_DATAPACK
    mode: str = "local"

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def ids(self) -> dict[str, str]:
        return {"signals": self.signals_id, "intel": self.intel_id}


def connect(settings: config.Settings) -> MekoClient:
    return MekoClient(
        settings.mcp_url,
        settings.mcp_token,
        timeout=45.0,
        user_agent=settings.user_agent,
    )


def health(client: MekoClient) -> dict:
    try:
        dps = client.list_datapacks()
        return {"connected": True, "datapacks": len(dps), "error": None}
    except Exception as e:  # noqa: BLE001 - surfaced to the UI
        return {"connected": False, "datapacks": 0, "error": str(e)[:300]}


def _find(datapacks: list[dict], name: str) -> dict | None:
    for d in datapacks:
        if (d.get("datapack_name") or d.get("name")) == name:
            return d
    return None


def _clear_datapack_memories(client: MekoClient, datapack_id: str, log=print) -> int:
    """Delete every memory in a datapack without deleting the datapack itself.

    Meko Cloud's free tier counts every datapack ever created against its lifetime quota,
    so on Cloud a "reset" clears memories instead of re-creating datapacks.
    """
    conv = client.conversation_create(
        datapack_id=datapack_id,
        agent_id=config.AGENT_ARCHIVE,
        title="Raven workspace reset",
        session_id=f"raven-reset-{datapack_id}",
        metadata={"source": "raven-setup"},
    )
    agents: set[str] = {
        config.AGENT_LOGIN,
        config.AGENT_DEVICE,
        config.AGENT_SUPPORT,
        config.AGENT_TRANSACTION,
        config.AGENT_CURATOR,
        config.AGENT_COPILOT,
        config.AGENT_ARCHIVE,
        "meko_agent",
    }
    # discover every agent that wrote memories (includes Meko's automatic extraction agent)
    for page in range(1, 5):
        r = client.memory_get_all(
            datapack_id=datapack_id, conversation_id=conv, agent_id=config.AGENT_ARCHIVE, promoted=False, page=page, page_size=100
        )
        rows = (r or {}).get("memories") or []
        for m in rows:
            if m.get("agent_id"):
                agents.add(str(m["agent_id"]))
        if page >= int((r or {}).get("total_pages") or 1):
            break
    deleted = 0
    for agent in sorted(agents):
        try:
            out = client.memory_delete_all(datapack_id=datapack_id, conversation_id=conv, agent_id=agent)
            if isinstance(out, dict):
                deleted += int(out.get("deleted_count") or 0)
        except MekoError:
            pass
    log(f"[meko] cleared {deleted} memories in datapack {datapack_id[:8]}… ({len(agents)} agent namespaces)")
    return deleted


def ensure_workspace(
    client: MekoClient,
    settings: config.Settings,
    *,
    reset: bool = False,
    seed: bool = True,
    log=print,
) -> Workspace:
    """Find (or create) the two Raven datapacks; optionally reset and seed intel."""
    client.initialize()
    existing = client.list_datapacks()

    signals_row = _find(existing, settings.signals_datapack)
    if reset:
        if client.is_local:
            for name in (settings.signals_datapack, settings.intel_datapack):
                row = _find(existing, name)
                if row:
                    client.delete_datapack(row["datapack_id"])
                    log(f"[meko] deleted datapack {name}")
            existing = client.list_datapacks()
        else:
            # Cloud: keep datapacks (lifetime quota); clear this shift's operational memories.
            if signals_row:
                _clear_datapack_memories(client, signals_row["datapack_id"], log=log)

    signals = _find(existing, settings.signals_datapack)
    if not signals:
        dp_id = client.create_datapack(settings.signals_datapack, SIGNALS_DESC)
        log(f"[meko] created datapack {settings.signals_datapack} ({dp_id})")
        signals = {"datapack_id": dp_id, "datapack_name": settings.signals_datapack}

    intel = _find(existing, settings.intel_datapack)
    if not intel:
        dp_id = client.create_datapack(settings.intel_datapack, INTEL_DESC)
        log(f"[meko] created datapack {settings.intel_datapack} ({dp_id})")
        intel = {"datapack_id": dp_id, "datapack_name": settings.intel_datapack}

    ws = Workspace(
        signals_id=signals["datapack_id"],
        intel_id=intel["datapack_id"],
        signals_name=settings.signals_datapack,
        intel_name=settings.intel_datapack,
        mode="local" if client.is_local else "cloud",
    )
    if seed:
        seed_intel(client, ws, log=log)
    return ws


def _load_prior_incidents() -> list[dict]:
    path = config.DATA_DIR / "intel_seed.json"
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return []


def seed_intel(client: MekoClient, ws: Workspace, *, log=print) -> dict:
    """Upload playbooks to the intel knowledge base and seed prior-incident patterns.

    Idempotent: files already present are skipped by Meko (`already_uploaded`) and a prior
    incident whose pattern text is already stored is not added twice.
    """
    summary = {"playbooks": 0, "playbooks_skipped": 0, "patterns": 0, "patterns_skipped": 0}
    conv = client.conversation_create(
        datapack_id=ws.intel_id,
        agent_id=config.AGENT_ARCHIVE,
        title="Raven intel seeding",
        session_id=f"raven-seed-{ws.intel_id}",
        metadata={"source": "raven-setup"},
    )

    # 1) playbooks → knowledge base
    for path in sorted(config.PLAYBOOK_DIR.glob("*.md")):
        try:
            r = client.knowledgebase_upload_file(
                datapack_id=ws.intel_id,
                conversation_id=conv,
                path=path,
                agent_id=config.AGENT_ARCHIVE,
            )
        except MekoError as e:
            log(f"[meko] playbook upload failed for {path.name}: {e}")
            continue
        if isinstance(r, dict) and r.get("already_uploaded"):
            summary["playbooks_skipped"] += 1
        else:
            summary["playbooks"] += 1

    # 2) prior incidents → confirmed pattern memories, promoted to collective knowledge
    existing_texts: list[str] = []
    for promoted in (False, True):
        page = 1
        while True:
            r = client.memory_get_all(
                datapack_id=ws.intel_id,
                conversation_id=conv,
                agent_id=config.AGENT_ARCHIVE,
                promoted=promoted,
                page=page,
                page_size=100,
            )
            if not isinstance(r, dict):
                break
            rows = r.get("memories") if not promoted else r.get("promoted_memories")
            for m in rows or []:
                existing_texts.append(str(m.get("data") or m.get("memory") or ""))
            total_pages = int(r.get("total_pages") or 1)
            if page >= total_pages or page >= 20:
                break
            page += 1

    for item in _load_prior_incidents():
        marker = f"CONFIRMED PATTERN {item['pattern']}"
        if any(marker in t for t in existing_texts):
            summary["patterns_skipped"] += 1
            continue
        mid = client.memory_add(
            datapack_id=ws.intel_id,
            conversation_id=conv,
            agent_id=config.AGENT_ARCHIVE,
            text=item["text"],
            metadata={
                "type": "confirmed_pattern",
                "pattern": item["pattern"],
                "incident": item.get("incident", ""),
                "severity": item.get("severity", "high"),
                "source": "prior_incident",
                "entities": item.get("entities", []),
            },
        )
        if mid:
            client.memory_promote(
                datapack_id=ws.intel_id,
                conversation_id=conv,
                agent_id=config.AGENT_ARCHIVE,
                memory_ids=[mid],
            )
            summary["patterns"] += 1

    # let the KB indexing finish so the first search sees the playbooks
    deadline = time.time() + 45
    while time.time() < deadline:
        try:
            probe = client.knowledgebase_search(
                datapack_id=ws.intel_id,
                conversation_id=conv,
                agent_id=config.AGENT_ARCHIVE,
                query="account takeover new device password reset playbook",
                limit=1,
            )
            if probe.get("results"):
                break
        except MekoError:
            pass
        time.sleep(1.5)
    return summary
