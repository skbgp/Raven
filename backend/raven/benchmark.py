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
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from . import config, engine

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
        tot["false_positive_rate"] = (
            round(tot["false_positives"] / tot["decisions"], 4) if tot["decisions"] else 0.0
        )
        summary["arms"][arm] = arm_sum

    base = summary["arms"].get("baseline", {}).get("metrics", {})
    meko = summary["arms"].get("meko", {}).get("metrics", {})
    if base.get("tokens_per_decision") and meko.get("tokens_per_decision"):
        b = base["tokens_per_decision"]["mean"]
        mm = meko["tokens_per_decision"]["mean"]
        summary["context_token_reduction_pct"] = round(100.0 * (1.0 - mm / b), 1) if b else 0.0
    if base.get("fraud_f1") and meko.get("fraud_f1"):
        summary["fraud_f1_gain"] = round(meko["fraud_f1"]["mean"] - base["fraud_f1"]["mean"], 4)
    return summary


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
    runs: list[dict] = []
    for seed in seed_list:
        for arm in arms:
            rs = time.time()
            run = engine.run_shift(
                {"mode": "bench", "arm": arm, "seed": seed, "speed_ms": 0, "reset": arm == "meko"},
                settings,
            )
            m = run.get("metrics") or {}
            row = {
                "seed": seed,
                "arm": arm,
                "run_id": run.get("run_id"),
                "status": run.get("status"),
                "seconds": round(time.time() - rs, 1),
                "error": run.get("error"),
            }
            for k in BENCH_METRIC_KEYS:
                row[k] = m.get(k)
            runs.append(row)
            if progress:
                progress(row)
            if not keep_runs:
                # bench run JSONs are large; the benchmark file keeps what the console needs
                try:
                    (settings.run_dir / "runs" / f"{row['run_id']}.json").unlink(missing_ok=True)
                except OSError:
                    pass
    strong_rows: list[dict] = []
    if include_strong:
        for seed in seed_list:
            rs = time.time()
            run = engine.run_shift(
                {"mode": "bench", "arm": "baseline_raw", "seed": seed, "speed_ms": 0, "reset": False},
                settings,
            )
            m = run.get("metrics") or {}
            row = {
                "seed": seed,
                "arm": "baseline_raw",
                "run_id": run.get("run_id"),
                "status": run.get("status"),
                "seconds": round(time.time() - rs, 1),
                "error": run.get("error"),
            }
            for k in BENCH_METRIC_KEYS:
                row[k] = m.get(k)
            strong_rows.append(row)
            if progress:
                progress(row)
            if not keep_runs:
                try:
                    (settings.run_dir / "runs" / f"{row['run_id']}.json").unlink(missing_ok=True)
                except OSError:
                    pass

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
    try:
        path.write_text(json.dumps(out, indent=2))
    except OSError:
        pass
    return out


def format_table(out: dict) -> str:
    arms = out["summary"]["arms"]
    cols = ["baseline", "meko"]
    rows = [
        ("Attacks caught before drain (total)", "totals", "attacks_caught"),
        ("Attack catch rate", "totals", "attack_catch_rate"),
        ("Fraud $ saved", "totals", "fraud_saved"),
        ("Fraud $ lost", "totals", "fraud_loss"),
        ("Fraud saved %", "totals", "fraud_saved_pct"),
        ("False positives (total)", "totals", "false_positives"),
        ("Patterns learned (total)", "totals", "patterns_learned"),
    ]
    mean_rows = [
        ("Early detections / seed", "early_detections"),
        ("Mean steps early", "mean_steps_early"),
        ("Fraud F1 (mean)", "fraud_f1"),
        ("Precision (mean)", "precision"),
        ("Recall (mean)", "recall"),
        ("False-positive rate (mean)", "false_positive_rate"),
        ("Context tokens / decision", "tokens_per_decision"),
        ("Context tokens / seed", "tokens_total"),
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
            vals.append(f"{mean:>16,.1f}" if isinstance(mean, float) else f"{str(mean):>16}")
        lines.append(f"{label:<42}" + "".join(vals))
    red = out["summary"].get("context_token_reduction_pct")
    if red is not None:
        lines.append("")
        lines.append(f"Context-token reduction (Raven vs context-stuffing baseline): {red:.1f}%")
    return "\n".join(lines)


if __name__ == "__main__":
    out = run_benchmark(progress=lambda r: print(f"  seed {r['seed']} {r['arm']:<8} {r['seconds']:>5}s caught={r.get('attacks_caught')}/{r.get('attacks_total')} f1={r.get('fraud_f1')} tok/dec={r.get('tokens_per_decision')}"))
    print()
    print(format_table(out))
