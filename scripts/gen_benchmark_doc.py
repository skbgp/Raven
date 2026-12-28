#!/usr/bin/env python3
"""Render the saved benchmark report without assuming a particular seed count or outcome."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "raven" / "data" / "benchmark_latest.json"
OUT = ROOT / "docs" / "BENCHMARK.md"


def render(data: dict) -> str:
    summary = data["summary"]
    variants = {"Siloed": summary["arms"]["baseline"]}
    raw = data.get("strong_baseline", {}).get("summary", {}).get("arms", {}).get("baseline_raw")
    if raw:
        variants["Raw account logs"] = raw
    raven = variants["Raven + Meko"] = summary["arms"]["meko"]
    seeds = data["seeds"]
    options = "--seeds " + ",".join(map(str, seeds)) + (" --strong" if raw else "")
    lines = [
        "# Raven fraud benchmark", "",
        f"Recorded {data['generated_at']} · {data['meko']['engine']} · {len(seeds)} seeds · {data['duration_s']} seconds.",
        "",
    ]
    if "all_agent_tokens_per_decision" not in raven["totals"]:
        lines.extend([
            "**Historical run.** This recording predates the changes to confirmation, signal timing and context accounting. "
            "The saved rows omit some agent work. Only decision prompt estimates are comparable. "
            "Benign counts were reconstructed from the seeded simulator and checked against every recorded rate.",
            "",
        ])
    lines.extend([
        "## Results", "",
        "| Metric | " + " | ".join(variants) + " |",
        "|---|" + "---:|" * len(variants),
    ])

    def row(label, function):
        lines.append(f"| {label} | " + " | ".join(function(a["totals"], a["metrics"]) for a in variants.values()) + " |")

    row("Decisions", lambda t, m: str(t["decisions"]))
    row("Drains stopped", lambda t, m: f"{t['attacks_caught']}/{t['attacks_total']}")
    row("Victims flagged before the drain per shift", lambda t, m: f"{m['early_detections']['mean']:.2f}")
    row("Mean steps early", lambda t, m: f"{m['mean_steps_early']['mean']:.2f}")
    row("Simulated fraud value stopped", lambda t, m: f"${t['fraud_saved']:,.2f} ({t['fraud_saved_pct']:.1f}%)")
    row("Simulated fraud loss", lambda t, m: f"${t['fraud_loss']:,.2f}")
    for key, name in [("fraud_f1", "F1"), ("precision", "Precision"), ("recall", "Recall")]:
        row(name + " (mean ± SD)", lambda t, m: f"{m[key]['mean']:.3f} ± {m[key]['std']:.3f}")
    row("False positives / legitimate payments", lambda t, m: f"{t['false_positives']}/{t.get('benign_decisions', '—')}")
    row("Mean false-positive rate across seeds", lambda t, m: f"{m['false_positive_rate']['mean']:.1%}")
    row("Pooled false-positive rate", lambda t, m: f"{t['false_positive_rate']:.1%}" if "false_positive_rate" in t else "—")
    row("False blocks / passed step-ups", lambda t, m: f"{t['benign_blocked']} / {t['benign_step_ups']}" if "benign_blocked" in t else "—")
    row("Mean estimated decision prompt tokens", lambda t, m: f"{m['tokens_per_decision']['mean']:,.1f}")
    row("Estimated all-agent tokens per decision (pooled)", lambda t, m: f"{t['all_agent_tokens_per_decision']:,.1f}" if "all_agent_tokens_per_decision" in t else "—")
    row("Pattern promotions across shifts", lambda t, m: str(t["patterns_learned"]))
    row("Policy actions changed by learned cases", lambda t, m: str(t.get("curation_action_changes", "—")))
    lines += ["", f"Estimated decision prompt reduction vs siloed history is {summary['context_token_reduction_pct']:.1f}%."]
    if "all_agent_reduction_pct" in summary:
        lines.append(f"Estimated all-agent reduction is {summary['all_agent_reduction_pct']:.1f}%.")
    lines += [
        "", "## Per-seed observations", "",
        "| Seed | Variant | Drains stopped | Flagged early | False positives | F1 | Est. prompt tokens |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    runs = data["runs"] + data.get("strong_baseline", {}).get("runs", [])
    for r in sorted(runs, key=lambda item: (item["seed"], item["arm"])):
        lines.append(f"| {r['seed']} | {r['arm']} | {r['attacks_caught']}/{r['attacks_total']} | "
                     f"{r['early_detections']} | {r['false_positives']} | {r['fraud_f1']:.3f} | {r['tokens_per_decision']:,.1f} |")
    lines += [
        "", "## Method and limits", "",
        "Each seed generates a synthetic bank with 24 accounts and 8 campaigns affecting 9 victims. "
        "The same campaign templates recur across seeds. Performance on unseen fraud is unknown.",
        "",
        "The siloed policy sees transaction history. The raw-log variant also sees the account's last 24 hours of "
        "cross-channel events. Raven retrieves shared signals, playbooks and promoted cases. "
        "All use the same thresholds of 4 for step-up and 8 for block. The benchmark uses no LLM.",
        "",
        "A stopped drain includes a block or failed step-up at the final payment. Early detection requires a prior flag. "
        "The simulator assumes attackers fail challenges and legitimate customers pass. Both legitimate blocks and "
        "legitimate step-ups count as false positives. Pooled rates weight each legitimate payment equally. "
        "The mean rate weights each seed equally.",
        "",
        "Prompt estimates use the ceiling of briefing characters divided by four. They exclude other agents. "
        "The all-agent figure adds signal handling and curation and divides by total decisions. Neither measures provider billing.",
        "",
        "New runs rescore each payment without retrieved curator cases, keeping other retrieved evidence fixed. "
        "This measures direct policy changes before LLM review. It does not simulate an independent retrieval run. "
        "Promotion counts can include the same pattern type across different seeds. A dash means unavailable.",
        "",
        "## Reproduce", "",
        f"Run `./scripts/bench.sh {options}` against local Meko, then `python3 scripts/gen_benchmark_doc.py`. "
        "The runner allocates two isolated datapacks per seed. Cloud runs consume datapack quota even after cleanup. "
        "See `backend/raven/data/benchmark_latest.json` for the underlying records.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(json.loads(SRC.read_text())))
