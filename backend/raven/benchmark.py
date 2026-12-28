"""Two-arm benchmark harness.

Runs the same synthetic shifts for the same seeds through both arms:

  baseline — same payment agent, no shared memory (playbooks + own transaction
             history stuffed into every prompt)
  meko     — the Raven agent team sharing memory through Meko

and aggregates detection quality, fraud loss, false positives and context tokens.
Results are written to `backend/raven/data/benchmark_latest.json`, which the web
console's Benchmark view reads.
"""
from __future__ import annotations

import json
import statistics
import time
import uuid
from dataclasses import replace
from tempfile import NamedTemporaryFile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from . import config, engine, meko_setup

BENCH_METRIC_KEYS = [
    "attack_catch_rate",
    "attacks_caught",
    "attacks_total",
    "early_detections",
    "mean_steps_early",
    "fraud_f1",
    "precision",
    "recall",
    "false_positive_rate",
    "false_positives",
    "benign_decisions",
    "benign_blocked",
    "benign_step_ups",
    "tokens_curator",
    "all_agent_tokens_per_decision",
    "fraud_saved_pct",
    "fraud_saved",
    "fraud_loss",
    "fraud_amount_total",
    "tokens_per_decision",
    "tokens_total",
    "tokens_decision_prompts",
    "tokens_channel_agents",
    "decisions",
    "meko_tool_calls",
    "meko_tokens_saved",
    "patterns_learned",
    "curation_action_changes",
]

DEFAULT_SEEDS = [101, 102, 103, 104, 105, 106, 107, 108, 109, 110]


def _mean(xs: list[float]) -> float:
    return round(sum(xs) / len(xs), 4) if xs else 0.0


def _stdev(xs: list[float]) -> float:
    return round(statistics.pstdev(xs), 4) if len(xs) > 1 else 0.0


def aggregate(runs: list[dict], seeds: list[int]) -> dict:
    arms = sorted({r["arm"] for r in runs})
    summary: dict = {"arms": {}, "seeds": len(seeds)}
    for arm in arms:
        rows = [r for r in runs if r["arm"] == arm and r.get("status") == "complete"]
        arm_sum: dict = {"runs": len(rows), "metrics": {}}
        for k in BENCH_METRIC_KEYS:
            vals = [float(r[k]) for r in rows if r.get(k) is not None]
            if not vals:
                continue
            arm_sum["metrics"][k] = {
                "mean": _mean(vals),
                "std": _stdev(vals),
                "min": round(min(vals), 4),
                "max": round(max(vals), 4),
            }
        # totals across every seed (what a fraud ops lead actually cares about)
        arm_sum["totals"] = {
            "attacks_caught": int(sum(r.get("attacks_caught") or 0 for r in rows)),
            "attacks_total": int(sum(r.get("attacks_total") or 0 for r in rows)),
            "fraud_saved": round(sum(r.get("fraud_saved") or 0 for r in rows), 2),
            "fraud_loss": round(sum(r.get("fraud_loss") or 0 for r in rows), 2),
            "fraud_amount_total": round(sum(r.get("fraud_amount_total") or 0 for r in rows), 2),
            "false_positives": int(sum(r.get("false_positives") or 0 for r in rows)),
            "decisions": int(sum(r.get("decisions") or 0 for r in rows)),
            "tokens_total": int(sum(r.get("tokens_total") or 0 for r in rows)),
            "patterns_learned": int(sum(r.get("patterns_learned") or 0 for r in rows)),
        }
        tot = arm_sum["totals"]
        tot["attack_catch_rate"] = round(tot["attacks_caught"] / tot["attacks_total"], 4) if tot["attacks_total"] else 0.0
        tot["fraud_saved_pct"] = (
            round(100.0 * tot["fraud_saved"] / tot["fraud_amount_total"], 1) if tot["fraud_amount_total"] else 0.0
        )
        for key in ("benign_decisions", "benign_blocked", "benign_step_ups", "curation_action_changes"):
            if rows and all(row.get(key) is not None for row in rows):
                tot[key] = sum(row[key] for row in rows)
        # Historical rows may lack denominators. Do not infer them from rounded rates.
        if tot.get("benign_decisions"):
            tot["false_positive_rate"] = round(tot["false_positives"] / tot["benign_decisions"], 4)
        if tot["decisions"] and "all_agent_tokens_per_decision" in arm_sum["metrics"]:
            tot["all_agent_tokens_per_decision"] = round(tot["tokens_total"] / tot["decisions"], 1)
        summary["arms"][arm] = arm_sum

    base = summary["arms"].get("baseline", {}).get("metrics", {})
    meko = summary["arms"].get("meko", {}).get("metrics", {})
    if base.get("tokens_per_decision") and meko.get("tokens_per_decision"):
        b = base["tokens_per_decision"]["mean"]
        mm = meko["tokens_per_decision"]["mean"]
        summary["context_token_reduction_pct"] = round(100.0 * (1.0 - mm / b), 1) if b else 0.0
    totals = {arm: data["totals"] for arm, data in summary["arms"].items()}
    if all(totals.get(a, {}).get("all_agent_tokens_per_decision") is not None for a in ("baseline", "meko")):
        base_total, meko_total = totals["baseline"], totals["meko"]
        if base_total["tokens_total"]:
            ratio = (meko_total["tokens_total"] / meko_total["decisions"]) / (
                base_total["tokens_total"] / base_total["decisions"]
            )
            summary["all_agent_reduction_pct"] = round(100 * (1 - ratio), 1)
    if base.get("fraud_f1") and meko.get("fraud_f1"):
        summary["fraud_f1_gain"] = round(meko["fraud_f1"]["mean"] - base["fraud_f1"]["mean"], 4)
    return summary


def _cleanup_workspace(settings: config.Settings, ws: dict) -> None:
    """Delete only this seed's two IDs, with exact name checks."""
    expected = {settings.signals_datapack: ws["signals_id"], settings.intel_datapack: ws["intel_id"]}
    client = meko_setup.connect(settings)
    try:
        for row in client.list_datapacks():
            name = row.get("datapack_name") or row.get("name")
            if name in expected and row.get("datapack_id") == expected[name]:
                client.delete_datapack(expected[name])
    finally:
        client.close()


def run_benchmark(
    seeds: Iterable[int] | None = None,
    *,
    arms: tuple[str, ...] = ("baseline", "meko"),
    settings: config.Settings | None = None,
    progress: Callable[[dict], None] | None = None,
    out_path: Path | None = None,
    keep_runs: bool = False,
    include_strong: bool = False,
) -> dict:
    settings = settings or config.load_settings()
    seed_list = [int(s) for s in (seeds if seeds is not None else DEFAULT_SEEDS)]
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t0 = time.time()
    if not seed_list or len(set(seed_list)) != len(seed_list):
        raise ValueError("Benchmark requires a nonempty list of unique seeds")
    runs: list[dict] = []
    strong_rows: list[dict] = []
    variants = (*arms, "baseline_raw") if include_strong else arms
    for seed in seed_list:
        for arm in variants:
            rs = time.time()
            run_settings = settings
            if arm == "meko":
                # All entry points use fresh names. Never reset a demo or another run.
                prefix = f"raven-bench-{uuid.uuid4().hex[:12]}"
                run_settings = replace(settings, signals_datapack=f"{prefix}-signals", intel_datapack=f"{prefix}-intel")
            run = engine.run_shift(
                {"mode": "bench", "arm": arm, "seed": seed, "speed_ms": 0, "reset": False},
                run_settings,
            )
            ws = run.get("meko", {}).get("workspace")
            if arm == "meko" and ws:
                _cleanup_workspace(run_settings, ws)
            if run.get("status") != "complete":
                raise RuntimeError(f"{arm} seed {seed} failed: {run.get('error') or 'incomplete shift'}")
            m = run["metrics"]
            if m["decisions"] != run["scenario"]["decisions"]:
                raise RuntimeError(f"{arm} seed {seed} did not score all payments")
            row = {
                "seed": seed, "arm": arm, "run_id": run["run_id"], "status": run["status"],
                "seconds": round(time.time() - rs, 1), "error": None,
                **{k: m.get(k) for k in BENCH_METRIC_KEYS},
            }
            (strong_rows if arm == "baseline_raw" and include_strong else runs).append(row)
            if progress:
                progress(row)
            if not keep_runs:
                (settings.run_dir / "runs" / f"{run['run_id']}.json").unlink(missing_ok=True)
                with engine.RUNS_LOCK:
                    engine.RUNS.pop(run["run_id"], None)

    summary = aggregate(runs, seed_list)
    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "started_at": started,
        "duration_s": round(time.time() - t0, 1),
        "seeds": seed_list,
        "arms": list(arms),
        "meko": {
            "url": settings.mcp_url,
            "mode": "local" if settings.mcp_is_local else "cloud",
            "engine": "Meko (open-source local)" if settings.mcp_is_local else "Meko Cloud",
        },
        "summary": summary,
        "runs": runs,
    }
    if include_strong and strong_rows:
        strong_summary = aggregate(strong_rows, seed_list)["arms"].get("baseline_raw", {})
        out["strong_baseline"] = {
            "description": "context stuffing + the account's own raw cross-channel events (last 24h); no cross-account signals, no intel, no learning",
            "generated_at": out["generated_at"],
            "summary": {"arms": {"baseline_raw": strong_summary}, "seeds": len(seed_list)},
            "runs": strong_rows,
        }
    path = out_path or (config.DATA_DIR / "benchmark_latest.json")
    # Readers should see either the previous complete report or the new one.
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        json.dump(out, stream, indent=2)
    tmp.replace(path)
    return out


def format_table(out: dict) -> str:
    arms = out["summary"]["arms"]
    arms = dict(arms)
    arms.update(out.get("strong_baseline", {}).get("summary", {}).get("arms", {}))
    cols = [arm for arm in ("baseline", "baseline_raw", "meko") if arm in arms]
    rows = [
        ("Attacks caught before drain completion", "totals", "attacks_caught"),
        ("Attack catch rate", "totals", "attack_catch_rate"),
        ("Fraud $ saved", "totals", "fraud_saved"),
        ("Fraud $ lost", "totals", "fraud_loss"),
        ("Fraud saved %", "totals", "fraud_saved_pct"),
        ("False positives (total)", "totals", "false_positives"),
        ("False blocks", "totals", "benign_blocked"),
        ("Passed step-ups", "totals", "benign_step_ups"),
        ("Action changes from learned cases", "totals", "curation_action_changes"),
        ("Patterns learned (total)", "totals", "patterns_learned"),
    ]
    mean_rows = [
        ("Early detections / seed", "early_detections"),
        ("Mean steps early", "mean_steps_early"),
        ("Fraud F1 (mean)", "fraud_f1"),
        ("Precision (mean)", "precision"),
        ("Recall (mean)", "recall"),
        ("False-positive rate (mean)", "false_positive_rate"),
        ("Est. decision prompt tokens", "tokens_per_decision"),
        ("Est. all-agent tokens / decision", "all_agent_tokens_per_decision"),
        ("Est. all-agent tokens / seed", "tokens_total"),
    ]
    lines = []
    header = f"{'metric':<42}" + "".join(f"{c:>16}" for c in cols)
    lines.append(header)
    lines.append("-" * len(header))
    for label, section, key in rows:
        vals = []
        for c in cols:
            tot = arms.get(c, {}).get(section, {})
            v = tot.get(key)
            vals.append(f"{v:>16,.2f}" if isinstance(v, float) else f"{str(v):>16}")
        lines.append(f"{label:<42}" + "".join(vals))
    for label, key in mean_rows:
        vals = []
        for c in cols:
            m = arms.get(c, {}).get("metrics", {}).get(key, {})
            mean = m.get("mean")
            if key in {"false_positive_rate", "recall", "precision", "fraud_f1"} and isinstance(mean, float):
                vals.append(f"{mean:>16.4f}")
            else:
                vals.append(f"{mean:>16,.1f}" if isinstance(mean, float) else f"{str(mean):>16}")
        lines.append(f"{label:<42}" + "".join(vals))
    red = out["summary"].get("context_token_reduction_pct")
    if red is not None:
        lines.append("")
        lines.append(f"Context-token reduction (decision prompts only): {red:.1f}%")
    return "\n".join(lines)


if __name__ == "__main__":
    out = run_benchmark(progress=lambda r: print(f"  seed {r['seed']} {r['arm']:<8} {r['seconds']:>5}s caught={r.get('attacks_caught')}/{r.get('attacks_total')} f1={r.get('fraud_f1')} tok/dec={r.get('tokens_per_decision')}"))
    print()
    print(format_table(out))
