"""Meko MCP client normalization + benchmark aggregation tests (no network needed)."""
from __future__ import annotations

from raven import benchmark
from raven.meko_client import normalize_context_search

LOCAL_REPLY = {
    "results": {
        "knowledge_base": [
            {
                "id": "chunk-1",
                "chunk_text": "CONFIRMED PATTERN ATO-SIMSWAP: ...",
                "distance": 0.4,
                "rerank_score": 0.97,
                "match_type": "hybrid",
            }
        ],
        "memory": [
            {
                "id": "mem-1",
                "memory": "RISK SIGNAL [raven-support] on A-1025 · sim_swap",
                "score": 0.71,
                "metadata": {"type": "risk_signal", "account": "A-1025", "signal_types": ["sim_swap"]},
                "agent_id": "raven-support",
            }
        ],
        "conversation": {
            "hits": [
                {
                    "id": "msg-1",
                    "score": 0.5,
                    "text": "past turn about A-1025",
                    "conversation_id": "conv-1",
                    "agent_id": "raven-transaction",
                }
            ],
            "thread": [],
        },
    },
    "token_savings": {"total_tokens": 12000, "tokens_sent": 1800, "tokens_saved": 10200},
}

CLOUD_REPLY = {
    "results": {
        "memory": [],
        "knowledge_base": [{"id": "c", "chunk_text": "playbook text", "distance": 0.66}],
        "conversation": {"hits": [], "thread": []},
    },
    "token_savings": {"total_tokens": 8000, "memory": {"tokens_sent": 200, "tokens_saved": 7800}},
}


def test_normalize_local_shape():
    r = normalize_context_search(LOCAL_REPLY, "q", datapack="signals")
    assert len(r.hits) == 3
    by_src = {h.source: h for h in r.hits}
    assert by_src["memory"].score == 0.71
    assert by_src["memory"].agent == "raven-support"
    assert by_src["memory"].metadata["signal_types"] == ["sim_swap"]
    assert by_src["knowledge"].score == 0.97  # rerank_score preferred
    assert by_src["conversation"].agent == "raven-transaction"
    assert r.tokens_saved == 10200 and r.tokens_sent == 1800 and r.baseline_tokens == 12000


def test_normalize_cloud_fallback_shapes():
    r = normalize_context_search(CLOUD_REPLY, "q", datapack="intel")
    assert r.hits[0].source == "knowledge"
    assert abs(r.hits[0].score - 0.34) < 1e-6  # 1 - distance when no rerank/rank
    assert r.tokens_saved == 7800 and r.tokens_sent == 200


def test_normalize_garbage_is_safe():
    assert normalize_context_search({}, "q").hits == []
    assert normalize_context_search("nope", "q").hits == []  # type: ignore[arg-type]


def _row(arm: str, seed: int, **over):
    base = {
        "seed": seed,
        "arm": arm,
        "run_id": f"{arm}-{seed}",
        "status": "complete",
        "seconds": 1.0,
        "attacks_total": 9,
        "attacks_caught": 9 if arm == "meko" else 2,
        "attack_catch_rate": 1.0 if arm == "meko" else 0.2222,
        "early_detections": 7 if arm == "meko" else 0,
        "mean_steps_early": 0.78 if arm == "meko" else 0.0,
        "fraud_f1": 0.9 if arm == "meko" else 0.22,
        "precision": 0.83 if arm == "meko" else 1.0,
        "recall": 1.0 if arm == "meko" else 0.125,
        "false_positive_rate": 0.05 if arm == "meko" else 0.0,
        "false_positives": 3 if arm == "meko" else 0,
        "fraud_saved_pct": 100.0 if arm == "meko" else 36.0,
        "fraud_saved": 4400.0 if arm == "meko" else 1600.0,
        "fraud_loss": 0.0 if arm == "meko" else 2800.0,
        "fraud_amount_total": 4400.0,
        "tokens_per_decision": 810.0 if arm == "meko" else 2430.0,
        "tokens_total": 73000 if arm == "meko" else 187000,
        "tokens_decision_prompts": 58000 if arm == "meko" else 187000,
        "tokens_channel_agents": 14000 if arm == "meko" else 0,
        "decisions": 80,
        "meko_tool_calls": 480 if arm == "meko" else 0,
        "meko_tokens_saved": 3000000 if arm == "meko" else 0,
        "patterns_learned": 3 if arm == "meko" else 0,
    }
    base.update(over)
    return base


def test_aggregate_computes_totals_and_reduction():
    rows = []
    for seed in (1, 2):
        rows.append(_row("baseline", seed))
        rows.append(_row("meko", seed))
    summary = benchmark.aggregate(rows, [1, 2])
    base = summary["arms"]["baseline"]
    meko = summary["arms"]["meko"]
    assert base["totals"]["attacks_caught"] == 4
    assert meko["totals"]["attacks_caught"] == 18
    assert meko["totals"]["fraud_saved"] == 8800.0
    assert base["totals"]["attack_catch_rate"] == round(4 / 18, 4)
    assert meko["totals"]["fraud_saved_pct"] == 100.0
    # tokens per decision: 810 vs 2430 -> 66.7% reduction
    assert 60 < summary["context_token_reduction_pct"] < 70
    assert summary["fraud_f1_gain"] > 0.6
    assert meko["metrics"]["fraud_f1"]["mean"] == 0.9


def test_format_table_smoke():
    rows = []
    for seed in (1,):
        rows.append(_row("baseline", seed))
        rows.append(_row("meko", seed))
    out = {"summary": benchmark.aggregate(rows, [1]), "seeds": [1]}
    text = benchmark.format_table(out)
    assert "Attacks caught before drain" in text
    assert "Context-token reduction" in text
