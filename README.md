# Raven — the flock remembers

**Collective memory for fraud defense, built on [Meko](https://mekodata.ai).**
Submission for **ContextCon 2026 — Theme 03 · Agentic Fraud Detection: Remember the Attacker.**

[![Meko context](https://raw.githubusercontent.com/yugabyte/meko/main/assets/badges/meko-context-dark.svg)](https://mekodata.ai)

Most fraud agents start every session from zero. One agent sees a SIM-swap ticket, another sees a
password reset, another sees a new-device enrolment, another sees a first-time beneficiary — and
none of them see each other. Raven is a team of channel agents that **share every risk signal
through Meko**, fuse the signals into a single payment decision with a full trace, and **learn**:
confirmed cases are distilled into attacker patterns and promoted to a second, curated intel
datapack so later decisions can reuse evidence from confirmed cases.

Everything is runnable end-to-end in this repo: a synthetic bank event stream (~1,000 events, 10
days, 24 accounts, 8 planted takeover campaigns), the agent team, two live Meko datapacks, a web
console, an analyst copilot, and a reproducible benchmark against the same agents running without
shared memory.

## The console

A quiet, paper-and-ink operations console — serif headings, ink accents, no neon.

| | |
|---|---|
| ![Live Operations](docs/screenshots/live-operations.jpg) **Live Operations** — the shift streams in: events, channel agents at work, shared signals, decision cards and learned patterns. | ![Case Room](docs/screenshots/case-room-trace.jpg) **Case Room** — every decision with its weighted factors, retrieved evidence and tool calls. Flagged payments also have evidence bundles. |
| ![LLM review](docs/screenshots/case-room-llm-review.jpg) **LLM decision brain** — Claude proposes an action from the same evidence; the deterministic policy is the guardrail. | ![Flock Memory](docs/screenshots/flock-memory.jpg) **Flock Memory** — live `context_search` across both datapacks, with relevance scores and datapack metrics. |
| ![Benchmark](docs/screenshots/benchmark.jpg) **Benchmark** — 10 seeds, Raven vs the context-stuffing baseline, plus the stronger raw-log ablation. | ![Ask Raven](docs/screenshots/ask-raven.jpg) **Ask Raven** — analyst copilot answers grounded in Meko evidence with citations. |


---

## What's in the box

| | |
|---|---|
| **A Raven shift** | 4 channel agents (login · device · support · transaction) + a curator, working one synthetic bank shift together on Meko. 996 events, 72 payment decisions, 9 planted takeovers per shift. |
| **Shared memory** | `raven-signals` — raw risk signals, conversation traces and evidence artifacts, one datapack per shift. |
| **Shared knowledge** | `raven-intel` — fraud playbooks in the knowledge base, prior incidents, and **confirmed patterns promoted to collective knowledge** by the curator. |
| **Explainability** | Every block, step-up and allow records its factors (with weights), the exact Meko retrieval with relevance scores, the tool calls, a Meko conversation trace and, for flagged payments, an evidence-bundle artifact. |
| **Analyst copilot** | "Why was A-1025's transfer blocked?" → answer grounded in a live `context_search` across both datapacks, with citations (extractive by default, optional Claude / OpenAI-compatible LLM). |
| **Web console** | Live Operations (streaming run), Case Room (decision traces), Flock Memory (datapack explorer + live Meko search), Benchmark, Ask Raven. |
| **Benchmark** | Same simulator, same policy, same 10 seeds; baseline stuffs the playbook + own history into every prompt, Raven uses Meko. Includes a stronger raw-log-stuffing ablation. |
| **Agentic brain** | Decision policy `raven-policy-v1` is deterministic and auditable (benchmark brain). An **optional LLM brain** lets Claude (or any OpenAI-compatible model) propose action + rationale from the same Meko evidence, with the policy as a **guardrail** — on-demand in the Case Room, via CLI, or with `run --llm-decide`. |
| **Cross-tool** | Any MCP client can read the same datapack: `scripts/cross_tool.sh` connects **Claude Code** to Meko's endpoint and it queries `raven-intel` with Meko's tools (transcript in [docs/cross_tool_demo.md](docs/cross_tool_demo.md)). |
| **Meko Cloud verified** | The same signature shift run against **Meko Cloud (YugabyteDB)** gives identical detection results: 9/9 caught, F1 0.889, 4 FPs, 3 patterns learned, 47 signals, 20 artifacts (`backend/raven/data/demo_run_cloud.json`). |

### Recorded benchmark · 27 December 2026

This snapshot predates the latest changes to scoring, confirmation and agent accounting.
The [report](docs/BENCHMARK.md) covers 10 synthetic shifts and 767 payment decisions per variant.

| Metric | Siloed history | Raw account logs | Raven + Meko |
|---|---:|---:|---:|
| Final drain payments stopped | 20/90 | 90/90 | 90/90 |
| Victims flagged before the drain | 0/90 | 70/90 | 70/90 |
| Simulated fraud value stopped | 36.8% | 100% | 100% |
| Mean fraud F1 | 0.222 | 0.973 | 0.906 |
| False positives out of 607 legitimate payments | 0 | 9 | 34 |
| Estimated tokens per decision prompt | 2,436 | 2,539 | 812 |
| Pattern promotions across shifts | 0 | 0 | 30 |

In that recording the raw-log variant matched Raven's detection rate with fewer false positives.
After fixing the midnight window, an offline replay of the raw-log variant on those seeds
stopped 90 drains and flagged 32 legitimate payments. Rerun all variants together for a current comparison.
Raven's estimated decision prompts were 66.7% smaller than the siloed baseline's.
No model was billed for benchmark scoring. The original logs omit some agent overhead.
New runs report all-agent estimates separately and show whether removing learned cases
from the retrieved evidence changes the policy decision.

---

## Architecture at a glance

```mermaid
flowchart LR
  subgraph SIM["Synthetic bank shift"]
    S["Simulator<br/>996 events · 10 days · 8 planted campaigns<br/>ground truth never shown to agents"]
  end

  subgraph AGENTS["Raven agent team"]
    L["Login agent"]
    D["Device agent"]
    SU["Support agent"]
    T["Transaction agent<br/>(decision owner)"]
    C["Curator agent"]
  end

  subgraph MEKO["Meko (one MCP endpoint)"]
    SIG[("raven-signals<br/>risk signals<br/>conversation traces · artifacts")]
    INT[("raven-intel<br/>playbooks (KB) + confirmed patterns<br/>promoted to collective knowledge")]
  end

  S -->|events| L & D & SU & T
  L & D & SU -->|memory_add · context_search| SIG
  T -->|context_search| SIG
  T -->|context_search| INT
  T -->|blocked / step-up failed| C
  C -->|memory_add + memory_promote| INT
  T -->|decisions + traces| UI["Raven Console<br/>Live Ops · Case Room · Flock Memory<br/>Benchmark · Ask Raven"]
  SIG & INT -->|context_search| COP["Analyst copilot"]
```

- **Signals datapack** (`raven-signals`): tactical, high-volume, **expires after 24 h** for scoring
  (the playbook's correlation window). Only risk signals are written as operational memories. Decisions live in conversation traces.
- **Intel datapack** (`raven-intel`): durable. Seeded with five fraud playbooks and two prior
  incidents; the curator writes `CONFIRMED PATTERN …` memories here and calls `memory_promote`, so
  the pattern becomes a searchable knowledge-base chunk for every agent.
- **Two-step retrieval on every payment**: `context_search` on signals for the account's hot
  signals → build an intel query from the signal types actually found → `context_search` on intel
  for confirmed patterns and playbook rules. Short, entity-dense queries; on local Meko the signals
  search also uses Meko's metadata filters (`account` / `device_hash` / `beneficiary_id`) with a
  wider candidate window as the fallback for Meko Cloud (which does not accept `filters`).

Full detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Quickstart

Requirements: macOS 14+ on Apple Silicon (the Meko release's platform), Python 3.12, Node 22+ for
rebuilding the frontend. The project-local Meko binary is downloaded on first run (Apache-2.0,
~140 MB) into `.tools/meko`.

```bash
git clone https://github.com/skbgp/Raven.git && cd Raven
python3.12 -m venv .venv && source .venv/bin/activate
python3 -m pip install -r backend/requirements.txt      # starlette · uvicorn · httpx (+ pytest)
./scripts/dev.sh --rebuild                              # starts Meko, builds the UI, serves :8080
```

Open **http://127.0.0.1:8080**. The first screen is **Live Operations**; click
**Start signature shift** to watch a run stream in, or **Load latest run** if one exists.

`./scripts/dev.sh` does three things (each step is also usable alone):

```bash
./scripts/meko.sh start         # downloads/configures/starts local Meko at 127.0.0.1:7777
(cd frontend && npm ci && npm run build)   # builds the console into frontend/dist
(cd backend && python3 -m raven.cli serve --port 8080)
```

### Run against Meko Cloud instead (verified)

Raven speaks the same MCP tool surface on [Meko Cloud](https://cloud.mekodata.ai) (which runs on
YugabyteDB). The same signature shift was run against Cloud with identical detection results
(9/9 caught, F1 0.889, 4 false positives, 3 patterns learned, 47 signals, 20 artifacts — see
`backend/raven/data/demo_run_cloud.json` and [docs/BENCHMARK.md](docs/BENCHMARK.md)).

```bash
cp .env.example .env
# .env:
# MEKO_MCP_URL=https://mcp.mekodata.ai/mcp
# MEKO_API_KEY=mko_tkn_…        (Settings › API Keys)
```

Cloud differences the client handles automatically:
- `context_search` on Cloud has no metadata `filters` → Raven's signals search falls back to
  `memory_search` with a full candidate window and gates on exact account metadata in the policy;
- Cloud's `context_search` does not return promoted-memory chunks → Cloud intel is searched with
  `knowledgebase_search` (documents **and** promoted patterns, both engines);
- `metadata` is sent as a JSON string (Cloud's schema), and knowledge-base files upload through the
  presigned multipart flow (`knowledgebase_upload_document` → POST → poll status);
- a Cloud "reset" clears the signals datapack's memories instead of recreating datapacks, because
  Meko Cloud's free tier counts every datapack ever created against its lifetime quota.

Meko Cloud's free tier has one-time quotas (1,000 context searches, 1,000 memory searches, 1,000
conversation turns, 10,000 memory adds, 10 datapacks), so the 10-seed benchmark runs against the
local open-source engine (unlimited). One demo shift + copilot fit comfortably in the free tier
(this workspace's Cloud verification used part of it).

### CLI

```bash
cd backend
python3 -m raven.cli status                       # Meko connection + workspace
python3 -m raven.cli seed --reset                 # (re)create raven-signals / raven-intel and seed intel
python3 -m raven.cli run --arm meko               # one shift, prints metrics  (--arm baseline for the siloed arm)
python3 -m raven.cli run --arm meko --mode demo --speed 0    # persisted demo run (auto-loaded by the console)
python3 -m raven.cli ask "Why was A-1025's transfer blocked?"
python3 -m raven.cli llm-review --decision D-0014 # LLM brain review (Claude) + policy guardrail, cached
python3 -m raven.cli run --arm meko --mode demo --llm-decide   # opt-in LLM brain on suspicious decisions
python3 -m raven.cli bench --n 10 --strong        # two-arm benchmark + raw-log ablation (≈7 min)
cd .. && ./scripts/bench.sh --n 10 --strong       # same, against throw-away raven-bench-* datapacks
./scripts/cross_tool.sh                           # Claude Code queries raven-intel over Meko MCP (~2 min)
(cd backend && python3 -m pytest -q)                 # unit + live-Meko integration tests
```

---

## Using the console

| View | What it is for |
|---|---|
| **Live Operations** | Start / replay a signature shift (Raven + Meko, or the siloed baseline). Streams every event, agent action, shared signal, decision card and learned pattern over SSE. The agent floor shows each agent's counters and last action; the Meko panel counts tool calls, traces, artifacts and Meko's own token-savings estimate. |
| **Case Room** | All 72 decisions with filters (blocked, step-up, allowed, missed fraud, false positives). Selecting one opens the full "why": weighted factors, the exact Meko evidence with scores and source agents, the Meko tool calls, conversation trace id, the evidence-bundle artifact — and an **Ask Claude to review this decision** button (LLM brain vs policy guardrail, cached). |
| **Flock Memory** | Live Meko explorer: `context_search` across both datapacks with relevance scores and Meko's token-savings estimate, datapack metrics (context size, efficiency, relevance), every stored memory and promoted collective-knowledge pattern, and the artifacts stored per run. |
| **Benchmark** | The 10-seed two-arm results, per-seed table, methodology — and a button to re-run it. |
| **Ask Raven** | Analyst copilot. Every answer comes from a live Meko search and carries citations you can expand. |

---

## How Raven uses Meko

| Meko capability | Where Raven uses it |
|---|---|
| **Collective memory (private → shared)** | Channel agents write `risk_signal` memories to `raven-signals`; the transaction agent reads every agent's signals through `context_search`. Signals are account-tagged, severity-tagged, time-stamped, and scored for 24 h. |
| **Hybrid retrieval** | Short entity-dense queries hit memory semantically + by keyword/entity; local Meko metadata `filters` guarantee complete account/device/beneficiary recall; knowledge chunks are reranked by the cross-encoder (observed rerank scores 0.99+ for the right pattern). |
| **Knowledge base** | `raven-intel` holds five Meridian Bank fraud playbooks (`01_ato_playbook.md` … `05_decision_policy_and_step_up.md`), uploaded with `knowledgebase_upload_file` (local) / presigned `knowledgebase_upload_document` (Cloud). |
| **Learning & promotion** | The curator writes `CONFIRMED PATTERN …` memories into `raven-intel` and calls `memory_promote`, which moves them into the datapack's collective knowledge as a searchable KB chunk. Two prior incidents (`IR-2026-0412`, `IR-2026-0318`) are seeded the same way. |
| **Decision traces** | Every agent action appends a `conversation_add_message` turn to its own Meko conversation, with `input`, `output`, the reasoning, and the `plan` (the tool calls it made). The console reconstructs the trace from those turns + tool-call records. |
| **Artifacts** | Every block or step-up stores an evidence bundle JSON (`evidence_D-xxxx_ACCOUNT.json`) with the payment, factors, and the top evidence (ids, scores, texts) via `artifact_put`; retrievable by hash in the console and via `artifact_get`. |
| **Token savings** | `context_search` replies carry Meko's `token_savings`; the console sums them per run and per decision. The benchmark separately estimates briefing sizes at four characters per token. |
| **Separate datapacks** | Raw signals (`raven-signals`) and confirmed patterns + playbooks (`raven-intel`) live in separate datapacks with separate lifecycles and writer agents — per the challenge brief. |
| **Explainability** | The copilot runs `context_search` / `knowledgebase_search` on both datapacks for any question and returns citations (extractive by default; Claude or OpenAI-compatible LLM on request); the same evidence backs the Case Room trace. |
| **Agentic LLM brain (optional)** | `llm_review.py`: Claude (via `claude -p` or an OpenAI-compatible API) proposes `allow / step_up / block` + confidence + reasoning + cited evidence from the same Meko briefing; the deterministic policy is the **guardrail** (stricter action stands). Surfaced in the Case Room ("Ask Claude to review"), CLI `llm-review`, and opt-in `run --llm-decide`. |

### Meko tools used

`context_search` · `memory_add` · `memory_search` (via context_search) · `memory_get_all` ·
`memory_promote` · `conversation_create` · `conversation_add_message` ·
`knowledgebase_upload_file` / `knowledgebase_upload_document` · `knowledgebase_search` ·
`artifact_put` · `artifact_get` · `datapack_create` / `datapack_delete` / `datapack_list` /
`datapack_describe` / `datapack_metrics`

No other data store is involved: memories, documents, conversations, artifacts and traces are all
Meko. (Run records in `.raven/runs/*.json` are the console's own replay log, not agent state.)

---

## Theme 03 objectives → where they are met

| Brief objective | How Raven meets it |
|---|---|
| **Share signals** — several detection agents write to and read from shared memory | Login, device, support and transaction agents each `memory_add` risk signals to `raven-signals` and read shared memory before acting. See `backend/raven/engine.py` (`_handle_*`). |
| **Connect the dots** — spot a takeover across signals before it completes | Fusion happens at payment time: the transaction agent scores signals across channels + pattern combos. 7 of 9 victims are flagged at the attacker's **probe** transfer (one step before the drain); 9/9 drains are stopped. |
| **Remember past attacks** — reuse known attacker patterns | Prior incidents in intel, plus the curator's in-run `CONFIRMED PATTERN`s (NEW-DEVICE-ATO, DEVICE-FARM-ATO, ATO-PROFILE-RESET). Repeat campaigns cite them by name (rerank score 1.0) and by known entity (`dev-ab3250` re-used days later → blocked at probe in `D-0057`). |
| **Explain every decision** — every block, step-up or allow explained through traces | Every Meko decision has a conversation trace and factors. Blocks and step-ups also have evidence bundles. See [docs/WALKTHROUGHS.md](docs/WALKTHROUGHS.md). |
| **Expected outcome: synthetic stream ≤ ~2,000 events with planted takeovers** | 996–1,038 events per seed, 8 campaigns / 9 victims, 10 days, 24 accounts (`backend/raven/sim.py`). |
| **Expected outcome: detection results (caught, false positives, steps early)** | Per-run and benchmark metrics: attacks caught before drain, early detections, mean steps early, precision/recall/F1, false-positive rate, fraud $ saved (`backend/raven/benchmark.py`, Benchmark view). |
| **Expected outcome: trace walkthroughs for ≥ 3 decisions** | Six walkthroughs in [docs/WALKTHROUGHS.md](docs/WALKTHROUGHS.md). |
| **Encouraged: comparison without shared memory** | The `baseline` arm runs the same policy without Meko; 10-seed benchmark in [docs/BENCHMARK.md](docs/BENCHMARK.md). |

---

## Repository layout

```
Raven/
├── backend/
│   ├── raven/
│   │   ├── sim.py            # synthetic bank world + planted takeover campaigns (deterministic)
│   │   ├── policy.py         # raven-policy-v1: weights, thresholds, combos, raw-log ablation
│   │   ├── engine.py         # agents, shift loop, Meko calls, curator, LLM brain hook, metrics, SSE
│   │   ├── meko_client.py    # MCP Streamable-HTTP client (local + Cloud shapes, KB upload, artifacts)
│   │   ├── meko_setup.py     # two-datapack workspace bootstrap, intel seeding, Cloud-safe reset
│   │   ├── copilot.py        # analyst Q&A grounded in Meko evidence
│   │   ├── llm.py            # optional providers: template · claude-cli · OpenAI-compatible
│   │   ├── llm_review.py     # LLM decision brain: Claude proposes, policy is the guardrail (+cache)
│   │   ├── benchmark.py      # two-arm benchmark + stronger raw-log ablation + aggregation
│   │   ├── server.py         # Starlette API + SSE + static console
│   │   ├── cli.py            # run · bench · ask · llm-review · seed · serve · status
│   │   └── data/             # playbooks, prior incidents, benchmark_latest.json, demo runs (local+cloud)
│   └── tests/                # pytest: sim, policy, client, benchmark, llm review, live Meko
├── frontend/                 # React + TypeScript + Tailwind console (Vite)
├── docs/
│   ├── ARCHITECTURE.md       # design, data model, retrieval, LLM brain, fairness of the benchmark
│   ├── BENCHMARK.md          # results, per-seed table, strong-baseline ablation, methodology, limits
│   ├── WALKTHROUGHS.md       # six real decision traces from the demo shift
│   ├── cross_tool_demo.md    # Claude Code reading raven-intel over Meko MCP (transcript)
│   ├── DEMO_SCRIPT.md        # < 5 minute video script + recording checklist
│   └── SUBMISSION.md         # copy/paste form fields + judging-criteria map
├── scripts/
│   ├── meko.sh               # start/stop the project-local Meko engine
│   ├── dev.sh                # build + serve the console
│   ├── bench.sh              # benchmark on throw-away datapacks, then clean up
│   ├── cross_tool.sh         # Claude Code -> Meko MCP cross-tool query
│   └── gen_benchmark_doc.py  # regenerate docs/BENCHMARK.md from benchmark_latest.json
├── .env.example
└── LICENSE (MIT)
```

---

## How confirmation works

Raven strips simulator labels before scoring. After a payment decision the simulator supplies
instant case feedback. Only flagged payments confirmed as fraud reach the curator.
A production integration would need independently verified feedback. The curator classifies
cases into predefined pattern families and records new entities. The Case Room compares
policy scores with and without retrieved curator cases, holding other evidence fixed.

## Honest notes & limitations

- **The event stream is synthetic** (by the brief). The fraud scenarios are modelled on real
  account-takeover playbooks (SIM swap, device farm, support vishing, card testing) and surrounded
  by benign look-alikes (legit new phones, password resets, rent transfers, travel, big purchases).
- **Decision brain**: the default is the deterministic policy (`raven-policy-v1`), so the benchmark
  is reproducible and every factor is auditable. An **optional LLM brain** (`llm_review.py` /
  `run --llm-decide` / Case Room button) lets Claude propose action + reasoning from the same Meko
  evidence while the policy stays the guardrail (the stricter action stands). The copilot can also
  answer with Claude on request. The benchmark numbers use the policy brain (no LLM in scoring).
- **Step-up outcomes are assumed**: in the simulator an attacker fails the challenge and a real
  customer passes. That is what makes a step-up a fraud stop for attacks and friction for benign
  payments (counted as a false positive).
- The recorded shift contains three legitimate payments blocked and one legitimate step-up.
  Across ten seeds the mean false-positive rate was 5.5%, and the pooled rate was 34/607 (5.6%).
- The UI, CLI and script use fresh benchmark datapacks per seed. Use local Meko for the
  benchmark because creating two datapacks per seed can exhaust Cloud quota. A failed shift
  leaves the last published benchmark intact.
- **Meko Cloud vs local**: developed and benchmarked on the open-source local Meko
  (`1.20261215.0`); the same signature shift was **verified on Meko Cloud (YugabyteDB)** with
  identical detection results (`backend/raven/data/demo_run_cloud.json`). The 10-seed benchmark
  itself ran locally for speed and because Cloud's free-tier quotas are one-time. Cloud-specific
  behaviors handled: no metadata `filters` (memory_search window fallback), `context_search` not
  returning promoted chunks (intel via `knowledgebase_search`), string-typed `metadata`, presigned
  KB uploads, and a memory-clearing reset that preserves the lifetime datapack quota.
- **Metadata filters are local-Meko-only** (`filters` on `context_search`); on Cloud Raven falls
  back to a wider candidate window (limit 25) and the same rule table.

## License

MIT — see [LICENSE](LICENSE). Meko itself is Apache-2.0 by Yugabyte.
