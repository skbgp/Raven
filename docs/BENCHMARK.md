# Raven fraud benchmark

Recorded 2027-01-01T06:29:51Z · Meko (open-source local) · 10 seeds · 290.1 seconds.

## Results

| Metric | Siloed | Raw account logs | Raven + Meko |
|---|---:|---:|---:|
| Decisions | 767 | 767 | 767 |
| Final drains stopped | 20/90 | 90/90 | 90/90 |
| Victims flagged before the drain per shift | 0.00 | 7.00 | 7.00 |
| Mean steps early | 0.00 | 0.78 | 0.78 |
| Simulated fraud value stopped | $16,232.94 (36.8%) | $44,083.29 (100.0%) | $44,083.29 (100.0%) |
| Simulated fraud loss | $27,850.35 | $0.00 | $0.00 |
| F1 (mean ± SD) | 0.2222 ± 0.0000 | 0.9115 ± 0.0466 | 0.9115 ± 0.0466 |
| Precision (mean ± SD) | 1.0000 ± 0.0000 | 0.8408 ± 0.0779 | 0.8408 ± 0.0779 |
| Recall (mean ± SD) | 0.1250 ± 0.0000 | 1.0000 ± 0.0000 | 1.0000 ± 0.0000 |
| False positives / legitimate payments | 0/607 | 32/607 | 32/607 |
| Mean false-positive rate across seeds | 0.00% | 5.19% | 5.19% |
| Pooled false-positive rate | 0.00% | 5.27% | 5.27% |
| Legitimate payments blocked / challenged | 0 / 0 | 23 / 9 | 23 / 9 |
| Mean estimated decision prompt tokens | 2,436.0 | 2,592.5 | 848.0 |
| Estimated all-agent tokens per decision (pooled) | 2,437.8 | 2,593.6 | 980.0 |
| Pattern promotions across shifts | 0 | 0 | 30 |
| Policy actions changed by learned cases | 0 | 0 | 10 |

Estimated decision prompt reduction vs siloed history is 65.2%.
Estimated all-agent reduction is 59.8%.

Compared with raw account logs, Raven used 67.3% fewer estimated tokens per decision prompt and 62.2% fewer across all agents per payment.

The prompt row averages the seed means. The all-agent row divides total estimated tokens by total payments.

## Per-seed observations

| Seed | Variant | Final drains stopped | Flagged early | False positives | F1 | Est. prompt tokens | Action changes |
|---:|---|---:|---:|---:|---:|---:|---:|
| 101 | baseline | 2/9 | 0 | 0 | 0.222 | 2,476.0 | 0 |
| 101 | baseline_raw | 9/9 | 7 | 6 | 0.842 | 2,640.2 | 0 |
| 101 | meko | 9/9 | 7 | 6 | 0.842 | 889.3 | 1 |
| 102 | baseline | 2/9 | 0 | 0 | 0.222 | 2,426.4 | 0 |
| 102 | baseline_raw | 9/9 | 7 | 3 | 0.914 | 2,577.4 | 0 |
| 102 | meko | 9/9 | 7 | 3 | 0.914 | 834.9 | 1 |
| 103 | baseline | 2/9 | 0 | 0 | 0.222 | 2,413.7 | 0 |
| 103 | baseline_raw | 9/9 | 7 | 2 | 0.941 | 2,589.2 | 0 |
| 103 | meko | 9/9 | 7 | 2 | 0.941 | 919.9 | 1 |
| 104 | baseline | 2/9 | 0 | 0 | 0.222 | 2,431.1 | 0 |
| 104 | baseline_raw | 9/9 | 7 | 6 | 0.842 | 2,595.2 | 0 |
| 104 | meko | 9/9 | 7 | 6 | 0.842 | 880.1 | 1 |
| 105 | baseline | 2/9 | 0 | 0 | 0.222 | 2,451.4 | 0 |
| 105 | baseline_raw | 9/9 | 7 | 5 | 0.865 | 2,599.8 | 0 |
| 105 | meko | 9/9 | 7 | 5 | 0.865 | 879.6 | 1 |
| 106 | baseline | 2/9 | 0 | 0 | 0.222 | 2,432.8 | 0 |
| 106 | baseline_raw | 9/9 | 7 | 1 | 0.970 | 2,586.4 | 0 |
| 106 | meko | 9/9 | 7 | 1 | 0.970 | 803.2 | 1 |
| 107 | baseline | 2/9 | 0 | 0 | 0.222 | 2,403.1 | 0 |
| 107 | baseline_raw | 9/9 | 7 | 2 | 0.941 | 2,550.4 | 0 |
| 107 | meko | 9/9 | 7 | 2 | 0.941 | 794.4 | 1 |
| 108 | baseline | 2/9 | 0 | 0 | 0.222 | 2,444.6 | 0 |
| 108 | baseline_raw | 9/9 | 7 | 2 | 0.941 | 2,599.9 | 0 |
| 108 | meko | 9/9 | 7 | 2 | 0.941 | 818.2 | 1 |
| 109 | baseline | 2/9 | 0 | 0 | 0.222 | 2,446.8 | 0 |
| 109 | baseline_raw | 9/9 | 7 | 4 | 0.889 | 2,601.4 | 0 |
| 109 | meko | 9/9 | 7 | 4 | 0.889 | 797.2 | 1 |
| 110 | baseline | 2/9 | 0 | 0 | 0.222 | 2,434.5 | 0 |
| 110 | baseline_raw | 9/9 | 7 | 1 | 0.970 | 2,584.7 | 0 |
| 110 | meko | 9/9 | 7 | 1 | 0.970 | 863.6 | 1 |

## Method and limits

Each seed generates a synthetic bank with 24 accounts and 8 campaigns affecting 9 victims. The same campaign templates recur across seeds. Performance on unseen fraud is unknown.

The siloed variant uses the playbooks and up to 40 prior transactions. The raw-log variant also sees the account's last 24 hours of cross-channel events. Raven retrieves shared signals, playbooks and promoted cases. All use the same thresholds of 4 for step-up and 8 for block. The benchmark uses no LLM.

A stopped drain includes a block or failed step-up at the final payment. Early detection requires a prior flag. The simulator assumes attackers fail challenges and legitimate customers pass. Both legitimate blocks and legitimate step-ups count as false positives. Pooled rates weight each legitimate payment equally. The mean rate weights each seed equally.

Prompt estimates use the ceiling of briefing characters divided by four. They exclude other agents. The all-agent figure adds signal handling and curation and divides by total decisions. Neither measures provider billing.

Raven rescores each payment without retrieved curator cases, keeping other retrieved evidence fixed. This measures direct policy changes before LLM review. It does not simulate an independent retrieval run. Promotion counts can include the same pattern type across different seeds.

## Saved decision examples

The [seed 101 walkthrough](WALKTHROUGHS.md#seed-101) and [ten saved comparisons](learned-cases.json) cover the January 1 recording. In that run, one challenge became a block per seed. Both actions stopped the simulated attacker. Use the run IDs to identify the original traces.

## Reproduce

Run `./scripts/bench.sh --seeds 101,102,103,104,105,106,107,108,109,110 --strong` against local Meko, then `python3 scripts/gen_benchmark_doc.py`. This replaces the saved benchmark JSON and report. The runner allocates two isolated datapacks per seed. Cloud runs consume datapack quota even after cleanup. See the [saved results](../backend/raven/data/benchmark_latest.json) for each run ID and its metrics.
