# Raven recording sheet

Use the [seed 101 setup](DEMO_SCRIPT.md#prepare-seed-101). Click **Load latest run** in the console, then open the
[saved comparisons](learned-cases.json) and the [results table](BENCHMARK.md).
The signature shift uses different payments.

| Time | Screen | What to point out |
|---|---|---|
| 0:00 | Case Room, `D-0010` | Why did Raven block $106 on A-1041? |
| 0:35 | `D-0009`, then the first saved case | $75.21 at 14:25 UTC. Score 7. The attacker failed verification. The simulator confirmed fraud. Show the case ID ending in `D-0009`. |
| 1:25 | `D-0010`, learned case comparison | 14:45 UTC. The same device, beneficiary and IP matched. The case added 3 points once. Without it, 7 means step-up. With it, 10 means block. The cutoff is 8. |
| 2:35 | Evidence and Flock Memory | Find `NEW-DEVICE-ATO` and point to the earlier decision ID. Both actions stop this simulated attacker. |
| 3:10 | Benchmark and report | History stopped 20/90 drains. Raw logs and Raven each stopped 90/90 and flagged 32/607 legitimate payments. |
| 3:40 | All-agent row | Raw logs used 2,593.6 estimated tokens per payment. Raven used 980, down 62.2%. All ten action changes were challenges that became blocks. |
| 4:05 | Stop | Check the audio and the readability of both decision IDs. |

The console's main savings card uses transaction history as its reference.
Use the report for the comparison with raw logs. The 62.2% figure includes agent work.
The 67.3% figure covers payment prompts alone.
