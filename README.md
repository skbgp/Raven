# Raven

Submission for **ContextCon 2026, Theme 03 · Agentic Fraud Detection: Remember the Attacker.**

**[Watch the Raven demo on YouTube (3:40)](https://youtu.be/NKFi-5I1ENw)** · **[Replay the decision](https://skbgp.github.io/Raven/)**

Why did Raven block a $106 transfer? Twenty minutes earlier, someone had tried to send
$75.21 to the same beneficiary from the same device. The attacker failed verification,
and the simulator confirmed fraud.

I ran the $106 transfer through Raven twice. Without the earlier case, Raven gave it
7 points and asked for verification. When I added the case back, the score rose to 10.
Raven blocks transfers at 8 points or more.

[Check both decisions and see where the extra three points came from.](docs/WALKTHROUGHS.md#seed-101)

Raven simulates a bank shift. Login, device, support and transaction agents share
signals through [Meko](https://mekodata.ai). When the simulator confirms fraud, a curator
saves the case for later payments. The console shows the evidence behind each decision.

## Benchmark

On January 1, 2027, Raven replayed ten simulated shifts with three sources of evidence.
Each variant scored the same 767 payments, including 607 legitimate ones.

| Metric | Transaction history | Raw account logs | Raven + Meko |
|---|---:|---:|---:|
| Final drains stopped | 20/90 | 90/90 | 90/90 |
| Victims flagged before the drain | 0/90 | 70/90 | 70/90 |
| Legitimate payments flagged | 0/607 | 32/607 | 32/607 |
| Mean fraud F1 | 0.2222 | 0.9115 | 0.9115 |
| Estimated tokens per decision prompt | 2,436 | 2,592.5 | 848 |
| Estimated tokens per payment across all agents | 2,437.8 | 2,593.6 | 980 |

Giving the payment agent the account's last 24 hours of raw logs was enough to match
Raven's detection results. Raven used **62.2% fewer estimated tokens across all agents**
than the raw log variant. The benchmark estimates tokens from text length. A fixed policy
scores every payment without calling a language model.

Across ten shifts, the curator saved 30 cases. To see which ones mattered, Raven scored each
payment again with the learned cases removed. All other evidence stayed fixed.
Including the cases changed [ten decisions](docs/learned-cases.json) from a challenge to
an immediate block. The simulator assumes attackers fail challenges, so either action
stopped the payment.

[Full results and method](docs/BENCHMARK.md) · [Raw results](backend/raven/data/benchmark_latest.json) · [Demo script](docs/DEMO_SCRIPT.md)

[See the seed 101 score comparison](docs/screenshots/seed101.jpg) · [Open the benchmark screenshot](docs/screenshots/benchmark.jpg)

## The console

The console images below show the archived signature shift (seed 4217). For the $106 example, [load seed 101](docs/DEMO_SCRIPT.md).

| | |
|---|---|
| ![Live Operations](docs/screenshots/live-operations.jpg) **Live Operations** shows incoming events and payment decisions. | ![Case Room](docs/screenshots/case-room-trace.jpg) **Case Room** lists the rules and evidence behind a payment. |
| ![Model review](docs/screenshots/case-room-llm-review.jpg) **Model review** shows a second opinion on the payment. | ![Flock Memory](docs/screenshots/flock-memory.jpg) **Flock Memory** shows live `context_search` across both datapacks, with relevance scores and datapack metrics. |

---

## Inside a shift

| | |
|---|---|
| **Signature shift** | The console defaults to seed 4217 with 996 events, 72 payments and nine victims. The benchmark uses seeds 101 through 110. |
| **Shared memory** | Agents write risk signals, decision traces and evidence bundles to `raven-signals`. |
| **Shared knowledge** | The curator adds confirmed cases to `raven-intel` alongside the playbooks and prior incidents. |
| **Explainability** | Every block, step-up and allow records its factors (with weights), the exact Meko retrieval with relevance scores, the tool calls, a Meko conversation trace and, for flagged payments, an evidence-bundle artifact. |
| **Analyst copilot** | "Why was A-1025's transfer blocked?" → answer grounded in a live `context_search` across both datapacks, with citations (extractive by default, optional Claude / OpenAI-compatible LLM). |
| **Web console** | Live Operations (streaming run), Case Room (decision traces), Flock Memory (datapack explorer + live Meko search), Benchmark, Ask Raven. |
| **Benchmark** | Compare all three variants on the same seeds. [View the per-seed results](docs/BENCHMARK.md). |
| **Optional model review** | Claude can recommend a stricter action. The benchmark uses the fixed policy alone. |
| **Cross-tool** | [Claude Code queried the same cases](docs/cross_tool_demo.md) over MCP. Reproduce it with `scripts/cross_tool.sh`. |
| **Cloud recording** | The [Cloud signature shift](backend/raven/data/demo_run_cloud.json) stopped all nine drains and flagged four legitimate payments. The ten-seed benchmark ran locally. |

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

### Replay the recorded decisions

Serve the [replay page](docs/index.html) from a clone of this repository. It reads the ten
saved comparisons and shows how the score changes when the earlier fraud case is included.
It needs Python 3 and a browser. You can run it without Meko or any external API.

```bash
python3 -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open **http://127.0.0.1:8000** and select a case. Seed 101 is the $106 transfer from the video.

### Run the full console locally

On an Apple Silicon Mac running macOS 14 or later, install Python 3.12 and Node 22+.
The first run downloads the [Meko 1.20261215.0 archive](https://github.com/skbgp/Raven/releases/tag/meko-runtime-1.20261215.0)
from this repository (138 MB), verifies its SHA-256 and starts the engine on loopback.
Meko creates a local token for this checkout. You can leave `.env` alone.
The demo and benchmark run without a Cloud account or model key.

```bash
git clone https://github.com/skbgp/Raven.git && cd Raven
python3.12 -m venv .venv && source .venv/bin/activate
python3 -m pip install -r backend/requirements.txt
./scripts/dev.sh --rebuild
```

If you downloaded the same tarball separately, set `MEKO_ARCHIVE` to its absolute path
before starting the console. The installer checks it against the same digest. The archive
is the unchanged Apache-2.0 distribution used for the benchmark, including its licenses.
The original release URL returned 404.

On other platforms, use the [browser replay](https://skbgp.github.io/Raven/) for the
ten saved cases or follow the Cloud setup below with your own workspace.

Open **http://127.0.0.1:8080**. The first screen is **Live Operations**; click
**Start signature shift** to watch a run stream in, or **Load latest run** if one exists.

`./scripts/dev.sh` does three things (each step is also usable alone):

```bash
./scripts/meko.sh start         # downloads/configures/starts local Meko at 127.0.0.1:7777
(cd frontend && npm ci && npm run build)   # builds the console into frontend/dist
(cd backend && python3 -m raven.cli serve --port 8080)
```

### Run against Meko Cloud instead (verified)

Raven uses the same MCP tools on [Meko Cloud](https://cloud.mekodata.ai) (which runs on
YugabyteDB). The archived Cloud signature shift matched the local signature run
(9/9 caught, F1 0.889, 4 false positives, 3 patterns learned, 47 signals, 20 artifacts. See
`backend/raven/data/demo_run_cloud.json` and [the local recording](backend/raven/data/demo_run.json)).

In a checkout with the Python dependencies installed, create a private `.env` with
`MEKO_MCP_URL=https://mcp.mekodata.ai/mcp` and `MEKO_API_KEY` set to your own Cloud
key from **Settings → API Keys**. Remove the leading `#` if you start from
`.env.example`. Use datapacks reserved for this demo. A reset can clear their memories.

```bash
./scripts/dev.sh --skip-local-meko --rebuild
```

The live console is intended for local use. Keep it bound to loopback because its API
can write or reset datapacks. The archived replay is safe to serve as static files.

Cloud differences the client handles automatically:
- `context_search` on Cloud has no metadata `filters` → Raven's signals search falls back to
  `memory_search` with a full candidate window and gates on exact account metadata in the policy;
- Cloud's `context_search` does not return promoted-memory chunks → Cloud intel is searched with
  `knowledgebase_search` (documents **and** promoted patterns, both engines);
- `metadata` is sent as a JSON string (Cloud's schema), and knowledge-base files upload through the
  presigned multipart flow (`knowledgebase_upload_document` → POST → poll status);
- a Cloud "reset" clears the signals datapack's memories instead of recreating datapacks, because
  Meko Cloud's free tier counts every datapack ever created against its lifetime quota.

Cloud usage is limited by the workspace's quotas. Check the remaining searches, writes and
datapacks in the Cloud dashboard before starting a new shift. The ten-seed benchmark ran locally.
Raven uses the template copilot by default. Enable Claude or an OpenAI-compatible provider
explicitly if you want model review.

### CLI

The benchmark command replaces the saved report in the console. Run `python3 scripts/gen_benchmark_doc.py` from the repo root to refresh the Markdown tables.

```bash
cd backend
python3 -m raven.cli status                       # Meko connection + workspace
python3 -m raven.cli seed --reset                 # (re)create raven-signals / raven-intel and seed intel
python3 -m raven.cli run --arm meko               # one shift, prints metrics  (--arm baseline for the siloed arm)
python3 -m raven.cli run --arm meko --mode demo --speed 0    # persisted demo run (auto-loaded by the console)
python3 -m raven.cli ask "Why was A-1025's transfer blocked?"
python3 -m raven.cli llm-review --decision D-0014 # model review (Claude) + policy guardrail, cached
python3 -m raven.cli run --arm meko --mode demo --llm-decide   # opt-in LLM review on suspicious decisions
python3 -m raven.cli bench --n 10 --strong        # three variants on the same seeds (≈7 min)
cd .. && ./scripts/bench.sh --n 10 --strong       # same, against throw-away raven-bench-* datapacks
./scripts/cross_tool.sh                           # Claude Code queries raven-intel over Meko MCP (~2 min)
(cd backend && python3 -m pytest -q)                 # unit + live-Meko integration tests
```

---

## Using the console

| View | What it is for |
|---|---|
| **Live Operations** | Start / replay a signature shift (Raven + Meko, or the siloed baseline). Streams every event, agent action, shared signal, decision card and learned pattern over SSE. The agent floor shows each agent's counters and last action; the Meko panel counts tool calls, traces, artifacts and Meko's own token-savings estimate. |
| **Case Room** | Select a payment to inspect its score, evidence and tool calls. If Raven retrieved a learned case, compare the action with and without that evidence. |
| **Flock Memory** | Live Meko explorer: `context_search` across both datapacks with relevance scores and Meko's token-savings estimate, datapack metrics (context size, efficiency, relevance), every stored memory and promoted collective-knowledge pattern, and the artifacts stored per run. |
| **Benchmark** | Compare all three variants on the same seeds. [View the per-seed results](docs/BENCHMARK.md). |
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
| **Token estimates** | `context_search` replies carry Meko's `token_savings`; the console sums them per run and per decision. The benchmark separately estimates briefing sizes at four characters per token. |
| **Separate datapacks** | Channel agents write to `raven-signals`. The curator promotes confirmed cases to `raven-intel`. |
| **Explainability** | The copilot runs `context_search` / `knowledgebase_search` on both datapacks for any question and returns citations (extractive by default; Claude or OpenAI-compatible LLM on request); the same evidence backs the Case Room trace. |
| **Optional review** | `llm_review.py`: Claude (via `claude -p` or an OpenAI-compatible API) proposes `allow / step_up / block` + confidence + reasoning + cited evidence from the same Meko briefing; the deterministic policy is the **guardrail** (stricter action stands). Surfaced in the Case Room ("Ask Claude to review"), CLI `llm-review`, and opt-in `run --llm-decide`. |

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
| **Share signals** | Login, device, support and transaction agents read and write signals in `raven-signals`. See [engine.py](backend/raven/engine.py). |
| **Connect the dots** | Raven flagged 70 of 90 victims before the final drain. It stopped all 90 final drains across ten shifts. |
| **Remember past attacks** | In seed 101, the pattern from `D-0009` adds three points to `D-0010` and changes the action to block. [Inspect the trace](docs/WALKTHROUGHS.md#seed-101). |
| **Explain every decision** | The [walkthroughs](docs/WALKTHROUGHS.md) show how to check a score against the evidence Raven retrieved. |
| **Expected outcome: synthetic stream ≤ ~2,000 events with planted takeovers** | 996–1,038 events per seed, 8 campaigns / 9 victims, 10 days, 24 accounts (`backend/raven/sim.py`). |
| **Expected outcome: detection results (caught, false positives, steps early)** | Per-run and benchmark metrics: attacks caught before drain, early detections, mean steps early, precision/recall/F1, false-positive rate, fraud $ saved (`backend/raven/benchmark.py`, Benchmark view). |
| **Expected outcome: trace walkthroughs for ≥ 3 decisions** | A benchmark case and six signature examples in [docs/WALKTHROUGHS.md](docs/WALKTHROUGHS.md). |
| **Encouraged: comparison without shared memory** | The `baseline` arm runs the same policy without Meko; 10-seed benchmark in [docs/BENCHMARK.md](docs/BENCHMARK.md). |

---

## Repository layout

```
Raven/
├── backend/
│   ├── raven/
│   │   ├── sim.py            # synthetic bank world + planted takeover campaigns (deterministic)
│   │   ├── policy.py         # raven-policy-v1: weights, thresholds, combos, raw-log ablation
│   │   ├── engine.py         # agents, shift loop, Meko calls, curator, LLM review hook, metrics, SSE
│   │   ├── meko_client.py    # MCP Streamable-HTTP client (local + Cloud shapes, KB upload, artifacts)
│   │   ├── meko_setup.py     # two-datapack workspace bootstrap, intel seeding, Cloud-safe reset
│   │   ├── copilot.py        # analyst Q&A grounded in Meko evidence
│   │   ├── llm.py            # optional providers: template · claude-cli · OpenAI-compatible
│   │   ├── llm_review.py     # Model review: Claude proposes, policy is the guardrail (+cache)
│   │   ├── benchmark.py      # runs and compares all three variants
│   │   ├── server.py         # Starlette API + SSE + static console
│   │   ├── cli.py            # run · bench · ask · llm-review · seed · serve · status
│   │   └── data/             # playbooks, prior incidents, benchmark_latest.json, demo runs (local+cloud)
│   └── tests/                # pytest: sim, policy, client, benchmark, llm review, live Meko
├── frontend/                 # React + TypeScript + Tailwind console (Vite)
├── docs/
│   ├── ARCHITECTURE.md       # design, data model, retrieval, LLM review, fairness of the benchmark
│   ├── BENCHMARK.md          # results, per-seed table, raw account logs, methodology, limits
│   ├── WALKTHROUGHS.md       # seed 101 and six archived traces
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

## Limits of the simulation

- **Synthetic events**. The fraud scenarios are modelled on real
  account-takeover playbooks (SIM swap, device farm, support vishing, card testing) and surrounded
  by benign look-alikes (legit new phones, password resets, rent transfers, travel, big purchases).
- **Decision policy**. Raven records the rules and weights behind every score. An **optional LLM review** (`llm_review.py` /
  `run --llm-decide` / Case Room button) lets Claude propose action + reasoning from the same Meko
  evidence while the policy stays the guardrail (the stricter action stands). The copilot can also
  answer with Claude on request. The fixed policy handles benchmark scoring.
- **Verification challenges**. The simulator assumes an attacker fails and a legitimate
  customer passes. Every challenge on a legitimate payment counts as a false positive.
- Across all ten shifts, Raven blocked 23 legitimate payments and challenged nine more.
  That comes to 32/607 (5.27%) overall. The average of the ten shift rates was 5.19%.

- The UI, CLI and script use isolated benchmark datapacks per seed. Use local Meko for the
  benchmark because creating two datapacks per seed can exhaust Cloud quota. A failed shift
  leaves the last published benchmark intact.
- **Cloud and local runs**: developed and benchmarked on the open-source local Meko
  (`1.20261215.0`); the archived signature shift was **verified on Meko Cloud (YugabyteDB)** with
  identical detection results (`backend/raven/data/demo_run_cloud.json`). The 10-seed benchmark
  itself ran locally for speed and because Cloud's free-tier quotas are one-time. Cloud-specific
  behaviors handled: no metadata `filters` (memory_search window fallback), `context_search` not
  returning promoted chunks (intel via `knowledgebase_search`), string-typed `metadata`, presigned
  KB uploads, and a memory-clearing reset that preserves the lifetime datapack quota.
- **Metadata filters are local-Meko-only** (`filters` on `context_search`); on Cloud Raven falls
  back to a wider candidate window (limit 25) and the same rule table.

## License

MIT. See [LICENSE](LICENSE). Meko itself is Apache-2.0 by Yugabyte.
