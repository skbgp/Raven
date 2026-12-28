# Raven fraud benchmark

Recorded 2026-12-27T12:51:38Z · Meko (open-source local) · 10 seeds · 397.2 seconds.

**Historical run.** This recording predates the changes to confirmation, signal timing and context accounting. The saved rows omit some agent work. Only decision prompt estimates are comparable. Benign counts were reconstructed from the seeded simulator and checked against every recorded rate.

## Results

| Metric | Siloed | Raw account logs | Raven + Meko |
|---|---:|---:|---:|
| Decisions | 767 | 767 | 767 |
| Drains stopped | 20/90 | 90/90 | 90/90 |
| Victims flagged before the drain per shift | 0.00 | 7.00 | 7.00 |
| Mean steps early | 0.00 | 0.78 | 0.78 |
| Simulated fraud value stopped | $16,232.94 (36.8%) | $44,083.29 (100.0%) | $44,083.29 (100.0%) |
| Simulated fraud loss | $27,850.35 | $0.00 | $0.00 |
| F1 (mean ± SD) | 0.222 ± 0.000 | 0.973 ± 0.025 | 0.906 ± 0.046 |
| Precision (mean ± SD) | 1.000 ± 0.000 | 0.949 ± 0.046 | 0.832 ± 0.077 |
| Recall (mean ± SD) | 0.125 ± 0.000 | 1.000 ± 0.000 | 1.000 ± 0.000 |
| False positives / legitimate payments | 0/607 | 9/607 | 34/607 |
| Mean false-positive rate across seeds | 0.0% | 1.5% | 5.5% |
| Pooled false-positive rate | 0.0% | 1.5% | 5.6% |
| False blocks / passed step-ups | — | — | — |
| Mean estimated decision prompt tokens | 2,436.0 | 2,539.2 | 812.4 |
| Estimated all-agent tokens per decision (pooled) | — | — | — |
| Pattern promotions across shifts | 0 | 0 | 30 |
| Policy actions changed by learned cases | — | — | — |

Estimated decision prompt reduction vs siloed history is 66.7%.

## Per-seed observations

| Seed | Variant | Drains stopped | Flagged early | False positives | F1 | Est. prompt tokens |
|---:|---|---:|---:|---:|---:|---:|
| 101 | baseline | 2/9 | 0 | 0 | 0.222 | 2,476.0 |
| 101 | baseline_raw | 9/9 | 7 | 2 | 0.941 | 2,575.9 |
| 101 | meko | 9/9 | 7 | 6 | 0.842 | 821.3 |
| 102 | baseline | 2/9 | 0 | 0 | 0.222 | 2,426.4 |
| 102 | baseline_raw | 9/9 | 7 | 1 | 0.970 | 2,530.5 |
| 102 | meko | 9/9 | 7 | 4 | 0.889 | 830.3 |
| 103 | baseline | 2/9 | 0 | 0 | 0.222 | 2,413.7 |
| 103 | baseline_raw | 9/9 | 7 | 1 | 0.970 | 2,544.7 |
| 103 | meko | 9/9 | 7 | 2 | 0.941 | 844.2 |
| 104 | baseline | 2/9 | 0 | 0 | 0.222 | 2,431.1 |
| 104 | baseline_raw | 9/9 | 7 | 2 | 0.941 | 2,536.7 |
| 104 | meko | 9/9 | 7 | 6 | 0.842 | 833.8 |
| 105 | baseline | 2/9 | 0 | 0 | 0.222 | 2,451.4 |
| 105 | baseline_raw | 9/9 | 7 | 2 | 0.941 | 2,544.2 |
| 105 | meko | 9/9 | 7 | 5 | 0.865 | 825.2 |
| 106 | baseline | 2/9 | 0 | 0 | 0.222 | 2,432.8 |
| 106 | baseline_raw | 9/9 | 7 | 0 | 1.000 | 2,533.5 |
| 106 | meko | 9/9 | 7 | 1 | 0.970 | 793.3 |
| 107 | baseline | 2/9 | 0 | 0 | 0.222 | 2,403.1 |
| 107 | baseline_raw | 9/9 | 7 | 0 | 1.000 | 2,504.3 |
| 107 | meko | 9/9 | 7 | 3 | 0.914 | 794.2 |
| 108 | baseline | 2/9 | 0 | 0 | 0.222 | 2,444.6 |
| 108 | baseline_raw | 9/9 | 7 | 0 | 1.000 | 2,544.0 |
| 108 | meko | 9/9 | 7 | 2 | 0.941 | 812.6 |
| 109 | baseline | 2/9 | 0 | 0 | 0.222 | 2,446.8 |
| 109 | baseline_raw | 9/9 | 7 | 1 | 0.970 | 2,545.8 |
| 109 | meko | 9/9 | 7 | 4 | 0.889 | 781.4 |
| 110 | baseline | 2/9 | 0 | 0 | 0.222 | 2,434.5 |
| 110 | baseline_raw | 9/9 | 7 | 0 | 1.000 | 2,532.4 |
| 110 | meko | 9/9 | 7 | 1 | 0.970 | 787.8 |

## Method and limits

Each seed generates a synthetic bank with 24 accounts and 8 campaigns affecting 9 victims. The same campaign templates recur across seeds. Performance on unseen fraud is unknown.

The siloed policy sees transaction history. The raw-log variant also sees the account's last 24 hours of cross-channel events. Raven retrieves shared signals, playbooks and promoted cases. All use the same thresholds of 4 for step-up and 8 for block. The benchmark uses no LLM.

A stopped drain includes a block or failed step-up at the final payment. Early detection requires a prior flag. The simulator assumes attackers fail challenges and legitimate customers pass. Both legitimate blocks and legitimate step-ups count as false positives. Pooled rates weight each legitimate payment equally. The mean rate weights each seed equally.

Prompt estimates use the ceiling of briefing characters divided by four. They exclude other agents. The all-agent figure adds signal handling and curation and divides by total decisions. Neither measures provider billing.

New runs rescore each payment without retrieved curator cases, keeping other retrieved evidence fixed. This measures direct policy changes before LLM review. It does not simulate an independent retrieval run. Promotion counts can include the same pattern type across different seeds. A dash means unavailable.

## Reproduce

Run `./scripts/bench.sh --seeds 101,102,103,104,105,106,107,108,109,110 --strong` against local Meko, then `python3 scripts/gen_benchmark_doc.py`. The runner allocates two isolated datapacks per seed. Cloud runs consume datapack quota even after cleanup. See `backend/raven/data/benchmark_latest.json` for the underlying records.
