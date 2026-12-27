# Benchmark — Raven + Meko vs the same agents without shared memory

Generated 2026-12-27T12:51:38Z · 10 seeds · 397.2s wall time · engine: Meko (open-source local) (`http://127.0.0.1:7777/mcp`)

Reproduce: `./scripts/bench.sh --n 10 --strong` or `cd backend && python3 -m raven.cli bench --n 10 --strong`. Raw rows: `backend/raven/data/benchmark_latest.json`.

## Headline — Raven vs the siloed baseline (same agents, no shared memory)

| metric | baseline (context stuffing) | **Raven + Meko** |
|---|---:|---:|
| Attacks caught before the drain (all seeds) | 20 / 90 (22.2%) | **90 / 90 (100.0%)** |
| Fraud dollars saved | $16,232.94 (36.8%) | **$44,083.29 (100.0%)** |
| Fraud dollars lost | $27,850.35 | **$0.00** |
| Early detections per shift | 0.00 ± 0.00 | **7.00 ± 0.00** |
| Mean steps early | 0.00 ± 0.00 | **0.78 ± 0.00** |
| Fraud F1 (payment decisions) | 0.222 ± 0.000 | **0.906 ± 0.046** |
| Precision | 1.000 ± 0.000 | 0.832 ± 0.077 |
| Recall | 0.125 ± 0.000 | **1.000 ± 0.000** |
| False positives per shift | 0.00 ± 0.00 | 3.40 ± 1.80 |
| False-positive rate | 0.000 ± 0.000 | 0.055 ± 0.027 |
| Context tokens per decision | 2,436.0 ± 19.3 | **812.4 ± 20.7** |
| Context tokens per shift | 186,982 ± 29,916 | **73,418 ± 9,777** |
| Attacker patterns learned (all seeds) | 0 | **30** |

**Context-token reduction: 66.7%** (per-decision mean 2,436.0 → 812.4). **Fraud F1 gain: +0.684.**

Totals across the 10 seeds: 767 decisions scored per arm; 90 planted takeovers (8 campaigns × 9 victims); $44,083.29 of fraud exposed per arm; Raven flagged 34 benign payments out of 767 decisions.

## Per-seed results

| seed | caught baseline | caught Raven | F1 baseline | F1 Raven | tokens/decision baseline | tokens/decision Raven | FP Raven | patterns learned |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 101 | 2/9 | 9/9 | 0.222 | 0.842 | 2,476 | 821 | 6 | 3 |
| 102 | 2/9 | 9/9 | 0.222 | 0.889 | 2,426 | 830 | 4 | 3 |
| 103 | 2/9 | 9/9 | 0.222 | 0.941 | 2,414 | 844 | 2 | 3 |
| 104 | 2/9 | 9/9 | 0.222 | 0.842 | 2,431 | 834 | 6 | 3 |
| 105 | 2/9 | 9/9 | 0.222 | 0.865 | 2,451 | 825 | 5 | 3 |
| 106 | 2/9 | 9/9 | 0.222 | 0.970 | 2,433 | 793 | 1 | 3 |
| 107 | 2/9 | 9/9 | 0.222 | 0.914 | 2,403 | 794 | 3 | 3 |
| 108 | 2/9 | 9/9 | 0.222 | 0.941 | 2,445 | 813 | 2 | 3 |
| 109 | 2/9 | 9/9 | 0.222 | 0.889 | 2,447 | 781 | 4 | 3 |
| 110 | 2/9 | 9/9 | 0.222 | 0.970 | 2,434 | 788 | 1 | 3 |

Every seed is an independent synthetic world (24 accounts, 10 days, 8 campaigns, 9 victims). The siloed baseline catches 2/9 on every seed — the two card-testing cash-outs visible from its own transaction history (micro-transaction burst); every cross-channel takeover is invisible to it because the login/device/support signals never reach the payment agent. Raven catches 9/9 on every seed.

## Robustness: a stronger context-stuffing baseline

The main baseline is the brief's "same agents, without shared memory" — each agent sees only its own channel. A judge could ask: *what if the payment agent simply reads every channel's raw logs?* The `baseline_raw` arm does exactly that: it stuffs the full playbook **plus the account's raw login, device, support, beneficiary and payment events from the last 24 h** into the prompt, and derives signals from them with the same rule table. It still has no cross-account memory (shared devices, shared beneficiaries, known attacker entities) and no curator learning.

| metric | siloed baseline | strong baseline (raw logs stuffed) | **Raven + Meko** |
|---|---:|---:|---:|
| Attacks caught (all seeds) | 20/90 | 90/90 | **90/90** |
| Fraud dollars saved | 36.8% | 100.0% | **100.0%** |
| Fraud F1 (mean) | 0.222 | 0.973 | **0.906** |
| False positives (total) | 0 | 9 | 34 |
| Context tokens per decision | 2,436 | 2,539 | **812** |
| Attacker patterns learned | 0 | 0 | **30** |

**How to read this honestly**

- With raw cross-channel logs stuffed into the prompt, single-account detection matches Raven in this stream (90/90 caught) and the strong baseline has *fewer* false positives (9 vs Raven's 34 over 10 shifts) — it never trips on the victims' own follow-on payments because it cannot see the cross-account signals that trip Raven's step-ups.
- But that costs **2,539 context tokens per decision vs Raven's 812** (3.1× more — the raw log grows with every channel and every sign-in), and it still cannot learn: 0 confirmed patterns, no shared-device / shared-beneficiary / known-attacker-entity evidence, and nothing survives the end of the shift.
- Raven's cross-account factors did fire in the decisions (e.g. `shared_device`, `shared_beneficiary`, `intel:known_entity` in walkthroughs 2–3); this stream simply also contains enough account-local signals that the strong baseline gets the same catch rate. A campaign whose only clue is cross-account (e.g. a reused mule beneficiary with no new device) is where the strong baseline would miss and Raven would not — future work to add such a campaign type.

## What each number means

| metric | definition |
|---|---|
| **Attacks caught before the drain** | planted victims whose main drain payment (`stage=drain`/`cash_out`) was blocked or stopped by a failed step-up. |
| **Early detections / steps early** | victims whose first flagged payment happened before the drain (typically the $50–$90 probe transfer) and how many attack-sequence steps remained at that point. |
| **Fraud F1** | F1 over payment decisions flagged (step-up or block) against the planted fraud label. A step-up on a benign payment counts as a false positive (friction). |
| **Context tokens** | deterministic estimate (`ceil(chars/4)`) of the exact briefing text an agent would send a model — for Raven the payment + retrieved evidence + policy header; for the baseline the full playbook + own history (+ raw logs in the strong arm). Raven's count **includes** every channel agent's and the curator's context; the baselines' silent channel agents are charged nothing. |
| **Patterns learned** | confirmed cases distilled by `raven-curator` into new `CONFIRMED PATTERN` memories in `raven-intel` and promoted to collective knowledge. |

## Method

- **Same world, same policy, same seeds.** Both arms run the identical deterministic simulator (`sim.generate(seed)`) and the identical rule table (`raven-policy-v1`: step-up ≥ 4, block ≥ 8, 24 h signal TTL). Only the context architecture differs.
- **Baseline = same agents, no shared memory**: playbook text and its own channel history stuffed into the prompt; no Meko calls, no cross-channel signals, no prior incidents, no learned patterns; one advantage — its own micro-transaction burst detector.
- **Raven**: channel agents write risk signals to `raven-signals`; the transaction agent retrieves signals + intel via Meko (`context_search` + `knowledgebase_search`) and cites what it used; the curator promotes confirmed patterns to `raven-intel`.
- **Step-up outcomes** are resolved by the simulator: an attacker fails the challenge (fraud stopped), a legitimate customer passes (friction, counted as a false positive).
- **No LLM is used for scoring** in these runs: the deterministic policy is the brain (the optional LLM review is a separate, non-benchmark mode — `docs/ARCHITECTURE.md` §6).
- **Meko-reported savings** (separate from our accounting): Meko's own `token_savings.tokens_saved` summed to **33,487,200** estimated tokens across the 10 Raven shifts.
- **Verified on Meko Cloud as well**: the same signature shift run against Meko Cloud (YugabyteDB) gives identical detection results — 9/9 caught, F1 0.889, 4 false positives, 3 patterns learned, 47 signals, 20 artifacts (`backend/raven/data/demo_run_cloud.json`). The benchmark itself runs on the local open-source engine for speed and quota.

## Interpretation

- **Detection**: Raven catches **90/90** takeovers vs **20/90** for the siloed baseline and stops **$44,083** of fraud vs **$16,233**. 7 of 9 victims are flagged at the attacker's probe transfer, one step before the drain.
- **Quality**: fraud F1 rises from **0.222** to **0.906**; recall 0.125 → 1.000. The cost is a 5.5% false-positive rate — mostly the victims' own follow-on payments inside the 24 h signal window and one legitimate new-phone purchase per shift.
- **Cost**: every Raven decision reads **812** context tokens vs **2,436** for the siloed baseline (66.7% fewer) — and still ~3× fewer than even the raw-log-stuffing baseline.
- **Learning**: 3 patterns learned per shift and reused by later campaigns in the same shift; no baseline can learn.

## Threats to validity (what we would want to test next)

- **Synthetic stream**: generated, not real bank data; scenarios follow real ATO playbooks with benign look-alikes, but real fraud is messier.
- **Deterministic policy brain**: transparent and reproducible by design; an optional LLM brain exists with the policy as guardrail, but is not part of the benchmark numbers.
- **Step-up assumption**: attackers failing and customers passing is baked into the simulator.
- **Baseline strength**: the siloed baseline is the brief's 'same agents without shared memory'. The strong-baseline ablation closes the detection gap when the whole account's raw logs are stuffed in, at 3.1× tokens and without cross-account memory or learning.
- **Meko Cloud not benchmarked across seeds**: the 10-seed run uses local open-source Meko for speed and because Cloud free-tier quotas are one-time; the single-shift Cloud verification matches.

