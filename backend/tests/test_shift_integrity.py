"""Offline tests of the complete simulator and policy with a small in-memory MCP double."""
import pytest

from raven import benchmark, config, engine, meko_setup, policy
from raven.meko_client import Hit, SearchResult
from raven.meko_setup import Workspace


class MemoryClient:
    is_local = True

    def __init__(self):
        self.memories = []
        self.promoted = []
        self.deleted = []
        self.datapacks = [{"datapack_name": "other-bench", "datapack_id": "untouched"}]
        self.fail_promote = False

    def memory_add(self, *, text, metadata, agent_id, **kwargs):
        key = str(len(self.memories))
        self.memories.append(Hit("memory", key, text, 1.0, metadata, agent_id))
        return key

    def memory_promote(self, *, memory_ids, **kwargs):
        if self.fail_promote:
            return {"error": "not accepted"}
        item = self.memories[int(memory_ids[0])]
        self.promoted.append(Hit("knowledge", item.id, item.text, 1.0, datapack="intel"))
        return {"inserted_ids": memory_ids}

    def context_search(self, *, query, filters=None, **kwargs):
        return SearchResult(query, hits=[
            h for h in self.memories if h.metadata["type"] == "risk_signal"
            and all(h.metadata.get(k) == v for k, v in (filters or {}).items())
        ])

    def intel_search(self, *, query, **kwargs):
        return SearchResult(query, hits=list(self.promoted))

    def conversation_add_message(self, **kwargs):
        return {"status": "accepted"}

    def conversation_create(self, **kwargs):
        return "trace"

    def artifact_put(self, **kwargs):
        return {"content_hash": "test"}

    def list_datapacks(self):
        return self.datapacks

    def delete_datapack(self, dp_id):
        self.deleted.append(dp_id)

    def close(self):
        pass


@pytest.fixture
def local(monkeypatch, tmp_path):
    client = MemoryClient()

    def workspace(c, settings, **kwargs):
        assert not kwargs["reset"]
        names = settings.signals_datapack, settings.intel_datapack
        ids = [f"id-{name}" for name in names]
        c.datapacks.extend(dict(datapack_name=name, datapack_id=i) for name, i in zip(names, ids))
        return Workspace(*ids, *names)

    monkeypatch.setattr(engine, "connect", lambda s: client)
    monkeypatch.setattr(meko_setup, "connect", lambda s: client)
    monkeypatch.setattr(engine, "ensure_workspace", workspace)
    return client, config.Settings(run_dir=tmp_path)


def test_feedback_is_post_decision_and_costs_reconcile(local, monkeypatch):
    client, settings = local
    checked = []
    original = policy.evaluate_payment
    curate = engine.Shift._curate

    def check_inputs(event, account, **kwargs):
        assert "gt" not in event
        for key in ("history_txns", "raw_events"):
            assert all("gt" not in e for e in kwargs.get(key) or [])
        return original(event, account, **kwargs)

    def check_curator(self, decision, *args):
        checked.append(decision["decision_id"])
        return curate(self, decision, *args)

    monkeypatch.setattr(policy, "evaluate_payment", check_inputs)
    monkeypatch.setattr(engine.Shift, "_curate", check_curator)
    run = engine.run_shift({"mode": "bench", "seed": 4217, "arm": "meko"}, settings)
    assert run["status"] == "complete", run["error"]
    assert checked and checked == [d["decision_id"] for d in run["decisions"] if d["is_fraud"] and d["action"] != "allow"]
    assert {h.metadata["type"] for h in client.memories} == {"risk_signal", "confirmed_pattern"}
    m = run["metrics"]
    assert m["benign_blocked"] > 0
    assert m["false_positives"] == m["benign_blocked"] + m["benign_step_ups"]
    assert m["patterns_learned"] == len(client.promoted) > 0
    assert any(d["curation_comparison"] for d in run["decisions"])
    assert m["tokens_total"] == sum(a["tokens_context"] for a in run["agent_stats"].values())
    assert m["tokens_total"] == m["tokens_channel_agents"] + m["tokens_decision_prompts"] + m["tokens_curator"]
    assert m["tokens_curator"] > 0
    assert m["all_agent_tokens_per_decision"] > m["tokens_per_decision"]
    assert engine.run_shift({"mode": "bench", "arm": "baseline_raw"}, settings)["status"] == "complete"


def test_failed_promotion_keeps_previous_report_and_cleans_only_owned_datapacks(local, tmp_path):
    client, settings = local
    client.fail_promote = True
    path = tmp_path / "report.json"
    path.write_text("previous")
    with pytest.raises(RuntimeError, match="promotion receipt"):
        benchmark.run_benchmark([4217], settings=settings, out_path=path)
    assert path.read_text() == "previous"
    assert len(client.deleted) == 2
    assert all(key.startswith("id-raven-bench-") for key in client.deleted)
    assert not client.promoted


def test_aggregate_uses_benign_denominator_and_includes_both_baselines(local, tmp_path):
    client, settings = local
    report = benchmark.run_benchmark([4217], settings=settings, out_path=tmp_path / "result.json", include_strong=True)
    assert report["strong_baseline"]["runs"][0]["arm"] == "baseline_raw"
    t = report["summary"]["arms"]["meko"]["totals"]
    assert t["benign_decisions"] == 56
    assert t["false_positive_rate"] == round(t["false_positives"] / 56, 4)
    assert t["all_agent_tokens_per_decision"] == round(t["tokens_total"] / 72, 1)
    assert "all_agent_reduction_pct" in report["summary"]
    assert len(client.deleted) == 2 and "untouched" not in client.deleted


def test_console_serves_archived_data_without_network():
    from starlette.testclient import TestClient
    from raven.server import app

    with TestClient(app) as client:
        response = client.get("/api/benchmark/latest")
        assert response.status_code == 200
        assert "meko" in response.json()["summary"]["arms"]
        if (config.FRONTEND_DIST / "index.html").is_file():
            assert 'id="root"' in client.get("/").text
