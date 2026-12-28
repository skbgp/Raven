# Judge Q&A — the short, honest answers

> The example IDs, scores and results refer to the December 27 recording. Verify them against a fresh run before presenting the updated build.

Prep for Demo Day / review questions. If you can say these in your own words, nothing about how
the project was built matters more than the fact that it works and you understand it.

## "Was this built with AI?"

Say it plainly: *"Yes — I used AI coding assistance, like most solo builds this year; the design
choices, the runs and the numbers are mine, and I can demo or explain any part of it."* There is no
rule against AI-assisted development in ContextCon, and the product itself is deliberately
agentic. What judges penalise is not AI assistance but unverifiable claims — so back every claim
with a run, a test or a file.

## "Why is the decision brain a deterministic policy and not an LLM?"

*"Fraud decisions have to be reproducible and auditable: same evidence → same score, with every
factor and its weight recorded. The benchmark holds the decision policy constant so it measures
the context architecture, not model noise. And the LLM is there too: `run --llm-decide` and the
Case Room's 'review this decision' let Claude propose an action from the same Meko evidence, with
the policy as a guardrail — the stricter action always stands."*

## "How is this more than RAG / a vector database?"

- Two datapacks with **governance**: `raven-signals` (tactical, 24 h TTL, risk signal memories and
  decision traces) vs `raven-intel` (durable playbooks + confirmed patterns promoted to
  collective knowledge with `memory_promote`).
- **Learning loop**: the curator distils confirmed cases into named `CONFIRMED PATTERN`s; later
  decisions cite them by name and by entity (e.g. the same device fingerprint days later).
- **Traces and artifacts**: every decision has its factors, the exact retrieval with scores, the
  tool calls, a conversation trace and a trace. Flagged payments also have a bundle stored with `artifact_put`.
- **Sharing across agents and tools**: Claude Code reads the same datapack over MCP
  (`scripts/cross_tool.sh`), and Meko datapacks can be shared with teammates on Cloud.

## "Is the benchmark fair?"

- Same simulator, same rule table, same 10 seeds; **only the context differs**.
- The main baseline is the brief's *"same agents without shared memory"*: each channel agent sees
  only its own channel; the payment agent gets the playbook and its own history stuffed in.
- We also report a **stronger ablation** (`baseline_raw`) that stuffs the account's raw
  cross-channel logs into the prompt: it reaches 90/90 too, but reads **2,539 tokens/decision
  (3.1× Raven)** and learns 0 patterns — no cross-account memory, no intel. It is in
  `docs/BENCHMARK.md` and the Benchmark view.
- 812 and 2,436 are estimated decision prompt tokens. The historical report lacks complete
  agent overhead. The raw-log baseline matched detection with fewer false positives (9 vs 34).

## "Why 5.5% false positives?"

The historical mean across shifts is 5.5%. Pooling all legitimate payments gives 34/607 (5.6%).
In the recorded demo three legitimate payments were blocked and one passed a challenge.
The simulator assumes attackers fail step-ups. Only confirmed fraud reaches the revised curator.

## "Does it really run on Meko Cloud / YugabyteDB?"

*"Yes — the same signature shift on Meko Cloud gives identical detection results: 9/9 caught,
F1 0.889, 4 false positives, 3 patterns learned, 47 signals, 20 artifacts."* Raw record:
`backend/raven/data/demo_run_cloud.json`. Mention what Cloud forced us to handle:
`context_search` has no metadata `filters` (signals fall back to `memory_search` with a full
window, gated on metadata in the policy), Cloud's `context_search` drops promoted chunks (intel
goes through `knowledgebase_search`), `metadata` is a JSON string, KB uploads use the presigned
multipart flow, and a Cloud reset clears memories instead of re-creating datapacks (lifetime
quota).

## "What would you build next / where does it break?"

- Human approval gate before promotion (today the curator auto-promotes confirmed cases);
- real event streaming and case-management integration instead of the simulator;
- per-end-user auth/RBAC and PII handling for regulated data;
- learning to score signals (model-based) while keeping the policy as the guardrail;
- a campaign whose only clue is cross-account (e.g. reused mule beneficiary) — the strong
  baseline would miss it; Raven's shared-memory factors would catch it.

## "What's the LLM actually doing?"

Two optional places, both behind the policy guardrail: the **decision review** (Claude proposes
`allow / step_up / block` + confidence + reasoning + cited evidence from the same Meko briefing;
the stricter of LLM and policy stands; cached) and the **analyst copilot** (answers only from the
numbered Meko passages with citations; extractive template is the default). The benchmark numbers
use no LLM.

## "How is context shared with other tools or teammates?"

One MCP endpoint, many clients. `scripts/cross_tool.sh` connects Claude Code to the same Meko
endpoint; it used `conversation_create → datapack_search → context_search` and found all five
confirmed patterns — transcript in `docs/cross_tool_demo.md`. On Meko Cloud, inviting a teammate
(viewer / contributor / maintainer) is a datapack share.

## The 60-second pitch (rehearse this)

> "Account takeover is a chain: a SIM-swap ticket, a password reset, a new device, a new
> beneficiary. Each signal lands in a different agent that forgets everything. Raven gives four
> channel agents one shared memory in Meko: every risk signal is written to one datapack and read
> by the transaction agent before it approves a payment; every decision keeps its factors,
> evidence and an artifact bundle; a curator turns confirmed cases into patterns promoted to a
> second intel datapack, so the next takeover is caught at the probe transfer with a citation. I
> measured it over 10 seeds: 90/90 takeovers caught vs 20/90 for the same agents without shared
> memory, at two-thirds fewer estimated decision prompt tokens — and the same shift runs identically on
> Meko Cloud."

## Things to know cold (for live questions)

- Policy thresholds: step-up ≥ 4, block ≥ 8; signals hot for 24 h.
- The demo run: 72 decisions, 9/9 attacks caught, 7 early (probe), F1 0.889, 4 false positives,
  3 patterns learned (`NEW-DEVICE-ATO`, `DEVICE-FARM-ATO`, `ATO-PROFILE-RESET`, plus prior
  `ATO-SIMSWAP`, `CARD-TESTING` in intel).
- Key decisions to open in the Case Room: `D-0014` (SIM-swap probe block),
  `D-0011` (device farm, known entity from a pattern learned 50 minutes earlier),
  `D-0057` (same device fingerprint days later, cites `DEVICE-FARM-ATO`),
  `D-0018` (card-testing cash-out), `D-0019` (honest false positive — legit new phone).
- Commands: `./scripts/dev.sh --rebuild` (console), `./scripts/meko.sh start` (engine),
  `python3 -m raven.cli run --arm meko --mode demo --speed 0` (a full shift),
  `python3 -m raven.cli bench --n 10 --strong` (benchmark), `python3 -m pytest -q` (offline tests plus a live integration test).
