# ContextCon submission — copy/paste fields

> The example IDs, scores and results refer to the December 27 recording. Verify them against a fresh run before presenting the updated build.

**Hackathon**: ContextCon — Remember Everything (HackerEarth · Yugabyte)
**Theme**: 03 · Agentic Fraud Detection — *Remember the Attacker*
**Team**: solo (1) · Virtual / online

## Project name

Raven — the flock remembers

## One-line pitch

A team of fraud-detection agents that share every risk signal through Meko, stop account takeovers
before the money leaves, and turn confirmed cases into attacker patterns the whole flock reuses.

## Short description (for the submission form)

Most fraud agents start every session from zero. One agent sees a SIM-swap ticket, another sees a
password reset, another sees a new-device enrolment, another sees a first-time beneficiary — and
none of them see each other. Raven gives four channel agents (login, device, support, transaction)
one shared memory through Meko: every risk signal is written to `raven-signals` and retrieved by the
transaction agent before it approves a payment. Every decision records its factors, the exact Meko
evidence with relevance scores, and the tool calls. Flagged payments also have evidence bundles. When a case is
confirmed, a curator agent distils it into a `CONFIRMED PATTERN` in a second, curated datapack
(`raven-intel`), promotes it to collective knowledge, and later decisions can cite it. Raven also ships an analyst copilot that explains any alert with citations, and a
reproducible 10-seed benchmark against the same agents without shared memory.

## What was built (highlights)

- **Synthetic stream**: 996 events / 10 days / 24 accounts / 8 planted takeover campaigns (SIM
  swap, device farm, support vishing, card testing) + benign look-alikes, deterministic per seed.
- **Two Meko datapacks**: `raven-signals` (risk signals, conversation traces,
  artifacts; signals scored for 24 h) and `raven-intel` (fraud playbooks + prior incidents +
  curator-learned confirmed patterns promoted to collective knowledge).
- **Agents**: Login · Device · Support · Transaction (decision owner: allow / step_up / block) ·
  Curator (learning) · Analyst copilot. All via one Meko MCP endpoint.
- **Explainability**: every decision carries weighted factors with evidence ids/agents/scores, a
  Meko conversation trace, the `context_search` calls and, for flagged payments, an evidence bundle artifact.
- **Console**: Live Operations (SSE stream), Case Room (trace walker), Flock Memory (datapack
  explorer + live Meko search), Benchmark, Ask Raven (copilot with citations).
- **Agentic LLM brain (optional)**: Claude proposes an action + reasoning from the same Meko
  evidence; the deterministic policy is the guardrail (stricter action stands). On-demand in the
  Case Room, via CLI (`llm-review`, `run --llm-decide`) and the review API.
- **Cross-tool sharing**: Claude Code reads the same `raven-intel` datapack over Meko's MCP
  endpoint (`scripts/cross_tool.sh`, transcript in `docs/cross_tool_demo.md`).
- **Verified on Meko Cloud (YugabyteDB)**: the same signature shift gives identical results on
  Cloud (9/9 caught, F1 0.889, 3 patterns learned — `backend/raven/data/demo_run_cloud.json`).
- **Historical benchmark from 27 December 2026 (10 seeds, 767 decisions per arm)**:
  - final drain payments stopped **90/90 (100%)** vs 20/90 (22%) for the context-stuffing baseline
  - fraud dollars saved **100%** ($44,083) vs 36.8% ($16,233)
  - fraud F1 **0.906** vs 0.222 · recall 1.00 vs 0.125 · false-positive rate 5.5% vs 0%
  - estimated decision prompt tokens **812 vs 2,436 (−66.7%)**
  - attacker patterns learned **30 vs 0**
  - robustness: a stronger baseline that stuffs the account's raw cross-channel logs reaches
    90/90 with F1 0.973, 9 false positives vs Raven’s 34, and 2,539 estimated tokens per decision prompt

## Links to attach

- **GitHub repository**: https://github.com/skbgp/Raven (public)
- **Demo video (under 5 minutes)**: record with `docs/DEMO_SCRIPT.md`
- **Project presentation** — upload the deck explaining the approach and implementation.
- **Working demo link** — supply a judge-accessible URL and verify it in a fresh browser.
- **Documentation** (in the repo): `README.md`, `docs/ARCHITECTURE.md`,
  `docs/WALKTHROUGHS.md`, `docs/BENCHMARK.md`

## Demo checklist (for the recording)

1. `./scripts/dev.sh --rebuild` → open http://127.0.0.1:8080
2. Live Operations → **Start signature shift** (Raven + Meko) — narrate the learning moments
   (see `docs/DEMO_SCRIPT.md` for timings and exact talking points)
3. Case Room → `D-0014` (or `D-0011`, `D-0057`, `D-0018`) → factors, evidence, tool calls, artifact
4. Ask Raven → “Why was A-1025's transfer blocked?”
5. Benchmark → read the six cards + methodology

## Judges' criteria → evidence

| criterion | where to look |
|---|---|
| Use of Meko (30%) | `backend/raven/meko_client.py` (MCP client, local + Cloud shapes), `meko_setup.py` (two datapacks, KB seeding, promotion, Cloud-safe reset), `engine.py` (signals → context_search/knowledgebase_search → traces → artifacts → curator promotes to intel); verified on Meko Cloud (YugabyteDB); cross-tool read by Claude Code; `docs/ARCHITECTURE.md` §3–§7; Flock Memory view |
| Impact & usefulness (25%) | Account-takeover fraud pattern grounded in real playbooks; 9/9 takeovers caught before the drain, $44k of $44k exposure saved across 10 shifts; explain-any-decision in one screen; copilot |
| Technical execution (20%) | Working end-to-end app, automated tests and a separate live-Meko integration test, reproducibility of the benchmark, verified on Meko Cloud, LLM brain with guardrail, cross-tool MCP read, docs |
| Innovation (15%) | Collective memory as a fraud-control plane: two-datapack governance (hot signals vs durable intel), automatic case distillation + `memory_promote`, entity-level "remember the attacker", receipts in every decision, LLM brain with a deterministic guardrail, cross-tool MCP sharing |
| Presentation (10%) | Console UI, walkthrough doc with six real traces, demo script, benchmark report |
