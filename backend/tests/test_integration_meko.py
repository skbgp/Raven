"""Integration test against a running local Meko (skipped when Meko is not up).

Uses throw-away datapacks `raven-test-signals` / `raven-test-intel` and removes them at the end.
"""
from __future__ import annotations

import os
import uuid

import httpx
import pytest

from raven import config, meko_setup

BASE = os.environ.get("RAVEN_TEST_MEKO_URL", "http://127.0.0.1:7777")


def _meko_up() -> bool:
    try:
        r = httpx.get(f"{BASE}/healthz", timeout=2)
        return r.status_code == 200
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _meko_up(), reason="local Meko is not running (./scripts/meko.sh start)")


@pytest.fixture(scope="module")
def settings() -> config.Settings:
    s = config.load_settings()
    s.mcp_url = f"{BASE}/mcp"
    prefix = f"raven-test-{uuid.uuid4().hex[:12]}"
    s.signals_datapack = f"{prefix}-signals"
    s.intel_datapack = f"{prefix}-intel"
    s.mcp_token = (config.ROOT / ".meko-data" / "client.token").read_text().strip()
    return s


def test_workspace_lifecycle_and_primitives(settings):
    client = meko_setup.connect(settings)
    try:
        ws = meko_setup.ensure_workspace(client, settings, reset=False, seed=True, log=lambda m: None)
        assert ws.signals_id and ws.intel_id and ws.signals_id != ws.intel_id

        conv = client.conversation_create(
            datapack_id=ws.signals_id, agent_id="raven-login", title="pytest", session_id=f"pytest-{uuid.uuid4().hex[:6]}"
        )
        text = "RISK SIGNAL [pytest] on A-7777 · sim_swap · device dev-test-1"
        mid = client.memory_add(
            datapack_id=ws.signals_id,
            conversation_id=conv,
            agent_id="raven-login",
            text=text,
            metadata={"type": "risk_signal", "signal_types": ["sim_swap"], "account": "A-7777", "ts": "2026-11-03T10:00:00Z"},
        )
        assert mid

        res = client.context_search(
            datapack_id=ws.signals_id,
            conversation_id=conv,
            agent_id="raven-transaction",
            query="risk signal account A-7777 device dev-test-1",
            limit=8,
            filters={"account": "A-7777"},
        )
        assert any(h.id == mid for h in res.hits), "written memory must be retrievable through Meko context_search"

        # intel seed: prior incidents are stored as promoted collective knowledge
        intel = client.context_search(
            datapack_id=ws.intel_id,
            conversation_id=conv,
            agent_id="raven-transaction",
            query="confirmed pattern sim swap password reset new device",
            limit=4,
            tag="intel",
        )
        assert any("CONFIRMED PATTERN ATO-SIMSWAP" in h.text for h in intel.hits)

        # evidence artifact round-trip
        art = client.artifact_put(
            datapack_id=ws.signals_id,
            conversation_id=conv,
            agent_id="raven-transaction",
            filename="evidence_test.json",
            content=b'{"case":"C-1"}',
            content_type="application/json",
        )
        got = client.artifact_get(
            datapack_id=ws.signals_id,
            conversation_id=conv,
            agent_id="raven-transaction",
            content_hash=art["content_hash"],
        )
        assert "content_base64" in got

        # conversation turn (decision trace) is accepted
        turn = client.conversation_add_message(
            datapack_id=ws.signals_id,
            conversation_id=conv,
            agent_id="raven-login",
            input_text="in",
            output_text="out",
            reasoning="because",
            plan=["context_search", "memory_add"],
        )
        assert turn.get("status") == "accepted"
    finally:
        for name in (settings.signals_datapack, settings.intel_datapack):
            for d in client.list_datapacks():
                if d.get("datapack_name") == name:
                    client.delete_datapack(d["datapack_id"])
        client.close()
