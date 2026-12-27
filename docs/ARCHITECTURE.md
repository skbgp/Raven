# Raven — Architecture

Raven is a multi-agent fraud-defense system whose only shared state layer is **Meko**. This
document describes how a shift runs, what each agent does, exactly what is stored in the two Meko
datapacks, how retrieval and scoring work, and how the benchmark keeps the comparison honest.

## 1. The shift at a glance

```
sim.generate(seed)                    engine.Shift.execute()                  Meko
┌──────────────────────┐   events   ┌────────────────────────────────┐   tool calls   ┌──────────────────────────┐
│ 24 accounts          │ ─────────▶ │ route each event to its channel │ ─────────────▶ │ raven-signals (per shift) │
│ 10 simulated days    │            │ agent or the transaction agent  │                │  risk signals, decisions, │
│ ~1,000 events        │            │                                 │ ◀───────────── │  traces, artifacts        │
│ 8 takeover campaigns │            │ transaction agent:              │   retrieved    ├──────────────────────────┤
│ 9 victims, 50 fraud  │            │  1. context_search(signals)     │   context      │ raven-intel (durable)     │
│ events               │            │  2. build intel query from hits │                │  playbooks (KB) + prior   │
│ + benign look-alikes │            │  3. context_search(intel)       │ ◀───────────── │  incidents + learned      │
│ ground truth hidden  │            │  4. policy → allow/step_up/block│   patterns     │  CONFIRMED PATTERNs       │
└──────────────────────┘            │  5. trace + evidence artifact   │ ─────────────▶ │  (promoted to collective  │
                                    │ curator: learn confirmed case   │   promote      │   knowledge)              │
                                    └────────────────────────────────┘                └──────────────────────────┘
```

One `Shift` object processes a scenario in simulated-time order. For each event it decides which
agent(s) see it, appends the agent's Meko conversation turn(s), and emits a structured event on an
in-process bus that the console follows over SSE (`GET /api/runs/{id}/stream`). Runs are persisted
as JSON in `.raven/runs/` for replay.

Key files: `backend/raven/sim.py`, `policy.py`, `engine.py`, `meko_client.py`, `meko_setup.py`.

## 2. Agent roster

| Agent (`agent_id`) | Channel | Sees | Writes to Meko | Decides |
|---|---|---|---|---|
| **Login agent** `raven-login` | login | password resets (all), logins from a device that is not the account's usual device or from an unusual city | `password_reset` / `password_reset_anomaly`, `new_device_login`, `unusual_login` risk signals; conversation turn per signal | — |
| **Device agent** `raven-device` | device | device enrolments | `new_device_enrollment` and — when shared memory already has the fingerprint on another account — `shared_device` risk signals | links one fingerprint across accounts |
| **Support agent** `raven-support` | support | SIM-swap tickets, profile changes, high-risk support tickets | `sim_swap`, `profile_change` risk signals (severity high) | — |
| **Transaction agent** `raven-txn` | payments | payment decisions (`amount ≥ $250`, or `p2p`/`ach`/`wire`), plus new beneficiaries, plus sub-$5 card-not-present transactions on unrecognised devices | `new_beneficiary` / `shared_beneficiary`, `card_testing_micro` (burst of ≥2 micro-transactions on one device within 30 min), `decision_record` memories, evidence-bundle artifacts, conversation traces | **ALLOW / STEP_UP / BLOCK** + risk score |
| **Curator agent** `raven-curator` | learning | confirmed cases (block, or step-up the attacker failed) | `CONFIRMED PATTERN …` memories in `raven-intel` + `memory_promote` into collective knowledge; conversation traces | learns reusable attacker patterns |
| **Archive** `raven-archive` | seed | — | uploads the 5 playbooks to the intel KB; adds and promotes the 2 prior incidents | — |
| **Copilot** `raven-copilot` | explanation | analyst questions | `context_search` + a conversation turn per answer | — |

Every agent action is a Meko `conversation_add_message` turn in that agent's own conversation for
the shift, carrying `input`, `output`, the reasoning, and the `plan` (the tool calls it made). All
MCP calls carry `conversation_id`, `datapack_id` and `agent_id` so the call log, traces and usage
are attributed correctly.

In the **baseline arm** only the transaction agent runs (see §8).

## 3. What lives in the two datapacks

### `raven-signals` — one shift's operational memory

| Memory type (`metadata.type`) | Written by | Example text | Metadata |
|---|---|---|---|
| `risk_signal` | channel agents + transaction agent | `RISK SIGNAL [raven-support] on A-1025 · sim_swap · 2026-11-03T21:32:00Z · Support channel: SIM-swap ticket: phone ending 3440 via support — "Caller reports lost handset and requests SIM swap."` | `signal_types[]`, `account`, `device_hash`, `ip`, `beneficiary_id`, `accounts[]`, `severity`, `agent`, `ts` |
| `decision_record` | transaction agent | `DECISION [raven-transaction] D-0014 on A-1025 · BLOCK · score 15 · $69.38 to Transfer to J. Dlamini · 2026-11-03T22:03:00Z — BLOCK …` | `action`, `score`, `account`, `decision_id`, `amount`, `ts` |

Rules:

- **Only risk signals and confirmed patterns are stored as memories — never raw events.** Routine
  logins and transactions never touch memory.
- Signals are **hot for 24 h** (`policy.SIGNAL_TTL_HOURS`): `policy.evaluate_payment` ignores older
  signals for scoring (the playbook's correlation window). Confirmed patterns in intel are durable.
- Every agent conversation (traces) and every evidence bundle artifact from the shift lives here
  too; a fresh shift starts by deleting and recreating the datapack (`reset=True`).

### `raven-intel` — durable, curated collective knowledge

- **Knowledge base** — five playbooks seeded at setup: `01_ato_playbook.md` (rules ATO-1…4),
  `02_card_testing_playbook.md`, `03_device_farm_and_rings.md`,
  `04_support_social_engineering_playbook.md`, `05_decision_policy_and_step_up.md`.
- **Prior incidents** (`IR-2026-0412` → `CONFIRMED PATTERN ATO-SIMSWAP`, `IR-2026-0318` →
  `CONFIRMED PATTERN CARD-TESTING`), added as memories by `raven-archive` and promoted.
- **In-run learned patterns** — written by `raven-curator` when a case is confirmed and the pattern
  is not already present (dedupe via a `context_search` on intel). The curator classifies the case
  from the signals its decision cited:

  | signals cited | pattern | description |
  |---|---|---|
  | `card_testing_micro` | `CARD-TESTING` | micro card-not-present burst then cash-out |
  | `shared_device` | `DEVICE-FARM-ATO` | one fingerprint across accounts, each adding a beneficiary |
  | `sim_swap` | `ATO-SIMSWAP` | SIM swap → reset → new device → beneficiary → transfer |
  | `profile_change` | `ATO-PROFILE-RESET` | support phone change → reset → new device → beneficiary |
  | `new_device_enrollment` + `new_device_login` | `NEW-DEVICE-ATO` | unrecognised device + login + beneficiary |
  | anything else | `SUSPICIOUS-PAYMENT` | fallback |

  Each pattern carries its **entities** (device id, beneficiary id, IP) in metadata and text, and
  is promoted with `memory_promote` so it becomes a searchable knowledge-base chunk.

## 4. Retrieval strategy

The transaction agent never stuffs context. For each payment decision it makes exactly two
`context_search` calls:

1. **Signals search** — query built from entities only:
   `"risk signal account A-1025 device dev-c8ba9e beneficiary B-9795"`.
   On local Meko this is combined with metadata `filters` (`{"account": acct}`; device and
   beneficiary agents filter on `device_hash` / `beneficiary_id`), which returns the complete,
   exact set of memories for that entity in milliseconds and is immune to ranking noise.
   **Meko Cloud accepts no `filters`** on `context_search` — the first filtered call raises
   `unexpected_keyword_argument`, the client flips its `filters` capability off, and from then on
   signals are retrieved with `memory_search(limit=400)`: `memory_search` returns the caller's
   memories **with metadata** and honours a large limit, so the policy gets the same complete,
   exact account-scoped evidence set with real Meko scores. (Verified on Cloud: identical shift
   outcomes.)
2. **Intel search** — built **from what the signals search actually returned**:
   `"confirmed pattern playbook <signal types in words> device … beneficiary …"`. For a SIM-swap
   case this is e.g. `confirmed pattern playbook sim swap password reset new device new
   beneficiary device dev-c8ba9e beneficiary B-9795`, which returns `CONFIRMED PATTERN
   ATO-SIMSWAP` and the ATO playbook at rerank scores 0.99+.

Why short entity-dense queries: with a long query the same account signals scored ~0.30 and fell
out of the candidate window; with the entity-only query the same memories score 0.52–0.85 and the
relevant chunk ranks first. This was measured and tuned during development (see
`backend/tests/` for the regression guard on the policy side).

`SearchResult` normalises local and Cloud reply shapes (`memory`, `knowledge_base`,
`conversation`, `token_savings` with top-level or per-source counters) into one `Hit` type with a
0–1 relevance score (`rerank_score` for KB chunks, fused memory score for memories).

**Intel retrieval across engines**: Meko Cloud's `context_search` does not return
promoted-memory chunks, while `knowledgebase_search` returns documents **and** promoted memories
on both engines. `MekoClient.intel_search()` therefore uses `context_search` on local Meko and
`knowledgebase_search` on Cloud, normalised into the same knowledge `Hit`s; the curator, copilot,
console search and seeder all go through it.

## 5. Decision policy — `raven-policy-v1`

One rule table (`backend/raven/policy.py`), evaluated over whatever context the agent has.

### Weights

| Source | Factor | Weight |
|---|---|---|
| shared signal | `sim_swap`, `profile_change`, `password_reset_anomaly`, `new_device_enrollment`, `shared_device`, `shared_beneficiary`, `card_testing_micro` | +2 each |
| shared signal | `new_device_login`, `unusual_login`, `password_reset`, `new_beneficiary` | +1 each |
| shared signals | sum capped at 7 across distinct types | — |
| pattern combo | `combo:ato_sequence` (support change/reset → new device → first-time beneficiary) | +3 |
| pattern combo | `combo:device_farm` (shared device signal present) | +3 |
| pattern combo | `combo:card_testing` (card-testing micro burst signal present) | +3 |
| pattern combo | `combo:shared_beneficiary` (shared mule beneficiary + first-time beneficiary) | +2 |
| intel | `intel:known_entity` — payment/account entity appears in a `CONFIRMED PATTERN` text | +3 (once) |
| intel | `intel:pattern_match` — `CONFIRMED PATTERN` whose distinctive signal terms match signals held | +2 (max 2 patterns) |
| intel | `intel:playbook_rule` — playbook chunk matching the signals held | +1 (once) |
| payment (visible in both arms) | amount > 2.8× account average | +1 |
| payment | device ≠ account's usual device | +1 |
| payment | first-time beneficiary flag on the payment | +1 |
| payment | amount ≥ max($2,500, 4× average) | +2 |
| own history (baseline only) | ≥2 sub-$5 card-not-present transactions on the same device in the last 24 h (from the agent's stuffed history) | +2 |

Thresholds: **STEP_UP at ≥ 4, BLOCK at ≥ 8**. Every factor stores its detail string, the evidence
memory ids, the source agent names and the relevance scores, so every decision is explainable and
auditable.

Two correctness rules worth calling out:

- A chunk only counts as a **confirmed pattern** if its text starts with `CONFIRMED PATTERN <NAME>`
  (a playbook chunk that merely mentions the phrase is handled as a playbook rule).
- A pattern match requires at least one **distinctive** signal (`sim_swap`, `profile_change`,
  `shared_device`, `shared_beneficiary`, `card_testing_micro`); a routine new-beneficiary payment
  does not "match" every ATO pattern just because it shares the word beneficiary.

### Step-up outcomes

The policy brain decides the action; the **simulator's ground truth resolves what happens next**
(and only that):

| action | ground truth | outcome | accounting |
|---|---|---|---|
| allow | fraud | `completed` | loss = amount, false negative |
| allow | benign | `completed` | true negative |
| step_up | fraud | `saved_by_step_up` — attacker fails the challenge, payment stopped | funds saved, true positive |
| step_up | benign | `completed_with_friction` — real customer passes | false positive (friction) |
| block | fraud | `blocked` | funds saved, true positive |
| block | benign | `blocked` | false positive |

A confirmed case is a block, or a step-up the attacker failed → `_curate()` is called.

## 5b. Optional LLM decision brain (Claude proposes, policy is the guardrail)

The benchmark and the default demo run use the deterministic policy brain above. For the
"is it agentic?" question Raven ships an optional **LLM decision brain** (`backend/raven/llm_review.py`):

```
payment + numbered Meko evidence + policy context
        │  provider: claude-cli (`claude -p`) · OpenAI-compatible · template
        ▼
LLM returns one JSON object: {"action": "...", "confidence": .., "reasoning": "...", "cited": [ids]}
        │  strict JSON parse & validation (markdown fences tolerated)
        ▼
final action = stricter(llm_action, policy_action)      allow < step_up < block
        │
        ├── "agree"           — same action
        ├── "policy_escalated"— LLM was less strict; the policy's action stands
        └── "llm_escalated"   — LLM is stricter; its action is taken
```

- **Guardrail**: the LLM can never weaken a step-up or block that the deterministic evidence
  requires; it can escalate or explain.
- **Where it shows up**:
  - Case Room → any decision → **LLM decision brain** card → *Ask claude-cli to review this
    decision*: shows Claude's proposed action, confidence, reasoning, cited evidence ids, the
    guardrail outcome, latency and token usage. Reviews are **cached** on disk
    (`.raven/llm_cache.json`, keyed by exact prompt) so demo re-clicks are instant.
  - CLI: `python3 -m raven.cli llm-review --decision D-0014` (uses the latest run; `--force`
    bypasses the cache).
  - Opt-in runs: `python3 -m raven.cli run --arm meko --mode demo --llm-decide` runs the LLM brain
    on suspicious decisions (score ≥ 3, up to 6 per shift by default via `llm_max_calls`), records
    each review on the decision (`decision["llm_review"]`) and uses the guardrailed action.
  - API: `POST /api/runs/{run_id}/decisions/{decision_id}/llm-review`.
- **Example** (real call on `D-0014`, 22.1 s, 33k prompt / 378 output tokens): Claude proposed
  `block` (confidence 0.97) — *"The account shows a complete account-takeover sequence — SIM-swap
  ticket, password reset from a new device, new-device enrolment, and a first-time beneficiary that
  has appeared on another account — matching the confirmed NEW-DEVICE-ATO and ATO-SIMSWAP
  patterns…"* — guardrail: `agree`.
- The **analyst copilot** also accepts `use_llm: true` (checkbox "Use claude-cli for the answer"):
  Claude writes the answer strictly from the numbered Meko passages and must cite them; the
  extractive template remains the default.

## 6. Decision trace & artifacts

For every payment decision the transaction agent:

1. records its reasoning and `plan` (the two `context_search` calls, the policy version and score,
   the artifact write, the trace write) via `conversation_add_message` in its own conversation;
2. stores a `decision_record` memory in `raven-signals`;
3. for every block or step-up, stores an **evidence bundle** artifact
   (`evidence_D-0014_A-1025.json`, 5–8 KB) containing the payment, the factors, and the top 10
   evidence items (datapack, source, agent, score, text) via `artifact_put`;
4. appends the decision to the run record, which the console renders as the Case Room detail view
   (header, score bar, factors with evidence ids/agents/scores, evidence cards, Meko tool-call
   table, trace ids, artifact link, full reasoning).

Case Room → Blocked → any decision shows the same trace the agent saw. Six worked examples with
real numbers are in [WALKTHROUGHS.md](WALKTHROUGHS.md).

## 7. Curator: learning loop

```
decision with outcome blocked | saved_by_step_up
        │
        ▼
classify signals → pattern key (table in §3)
        │
        ▼
context_search(intel, "confirmed pattern <PATTERN> device … beneficiary …")
        │
   exists (score ≥ 0.45 and text contains CONFIRMED PATTERN <PATTERN>)?
        ├── yes → cite it in an agent_action "curation" + curator trace turn (no duplicate memory)
        └── no  → memory_add(raven-intel, "CONFIRMED PATTERN <PATTERN> (case …): …",
                              metadata {type, pattern, case_id, accounts, entities, signals, severity})
                 → memory_promote(raven-intel, [id])  → collective knowledge KB chunk
                 → curator conversation turn + "pattern" event in the console
```

The next decision for any account that shares a signal type or an entity (device, beneficiary, IP)
now retrieves the learned pattern from intel: `intel:known_entity` (+3) and/or
`intel:pattern_match` (+2). That is the "remember the attacker" loop, and the benchmark shows it
generalising across seeds (30 patterns learned, 0 baseline).

## 8. The baseline arm (same agents, no shared memory)

`arm="baseline"` runs the same scenario and the same `evaluate_payment` rule table, but the
transaction agent has **no Meko**:

- no channel agents run (there is no shared memory for them to write to);
- the briefing is **stuffed**: the full text of all five playbooks (~8.5 KB ≈ 2.1k tokens) plus the
  account's last 40 transactions from the agent's own channel, plus the payment;
- the only extra detector available is `history:micro_burst`, computed from its own transaction
  history (card-testing micro-transactions are visible on the payment channel);
- it cannot see login, device or support-channel signals, prior incidents or learned patterns, so
  the ATO combos, intel matches and shared-entity factors never fire.

### Stronger ablation — `baseline_raw`

To preempt the "the baseline is a strawman" critique there is a third, stronger arm:
`arm="baseline_raw"` stuffs the full playbook **plus the account's raw login, device, support,
beneficiary and payment events from the last 24 h** into the prompt (the "just dump every
channel's logs in the context" architecture). `policy._raw_event_signals()` derives the same
signal vocabulary from those raw events, so single-account signals are recoverable — but there is
still **no cross-account memory** (shared devices, shared beneficiaries, known attacker entities),
**no intel** and **no curator learning**. Results over the same 10 seeds are reported in
[docs/BENCHMARK.md](BENCHMARK.md): 90/90 caught, F1 0.973, 9 false positives, **2,539 context tokens
per decision (3.1× Raven)**, 0 patterns learned.

Fairness notes:

- **Same policy, same thresholds, same seeds, same simulator.** Only the context differs.
- **Tokens are counted identically** with `policy.estimate_tokens` (ceil(len/4)) over the exact
  briefing text each agent would send a model. Raven's count **includes** every channel agent's
  context and the curator's; the baseline's silent channel agents are not charged anything. The
  reduction is therefore conservative.
- The baseline is blind to ground truth exactly like Raven.
- Determinism: the policy, simulator and token estimator are deterministic; the same seed gives the
  same decisions twice (verified during development).

## 9. Server, console and events

`backend/raven/server.py` (Starlette, no FastAPI dependency):

| Route | Purpose |
|---|---|
| `GET /api/state` · `/api/health` | Meko connection + datapacks + LLM provider, scenario meta, latest run, benchmark meta |
| `POST /api/runs` | start a shift (`arm`, `speed_ms`, `seed`, `mode`); 409 if a shift is already running |
| `GET /api/runs/{id}/stream` | SSE: snapshot first, then live `event`, `signal`, `decision`, `pattern`, `agent_action`, `run_complete`, `stream_end`; each carries a monotonic `seq` and live `agent_stat` / `meko_totals` counters |
| `GET /api/runs` · `/api/runs/{id}` | run list / full run snapshot |
| `POST /api/ask` | copilot (live `context_search` / `knowledgebase_search` over both datapacks + citations; optional LLM answer) |
| `POST /api/runs/{id}/decisions/{did}/llm-review` | LLM decision brain review of one decision (Claude proposes, policy guardrail, cached) |
| `GET /api/meko/search` | the console's Flock Memory search (same `context_search` the agents use) |
| `GET /api/meko/overview` | datapack metrics + memories (REST paging on local Meko, MCP on Cloud) + promoted collective knowledge |
| `GET /api/meko/artifact?hash=` | evidence bundle content |
| `GET/POST /api/benchmark` · `/api/benchmark/latest` · `/api/benchmark/status` | run/read the benchmark |

The React console (`frontend/`) has five views — Live Operations, Case Room, Flock Memory,
Benchmark, Ask Raven — and is served as static files from `/` by the same server.

## 10. Operational details

- **Local Meko**: `scripts/meko.sh` downloads the release into `.tools/meko` and runs
  `meko serve --data-dir .meko-data --port 7777` with `[secrets] store = "file"` (no Keychain
  interaction, useful in sandboxes) and call-home disabled. `meko_client.connect()` reads
  `.meko-data/client.token` when no token env var is set.
- **Workspace reset**: on local Meko `ensure_workspace(reset=True)` deletes and recreates both
  Raven datapacks and re-seeds intel (~1 s locally). On **Cloud** a reset instead clears the
  signals datapack's memories (`memory_delete_all` per agent namespace discovered from
  `memory_get_all`) and keeps the datapacks, because Meko Cloud's free tier counts every datapack
  ever created against its lifetime quota. The benchmark uses separate `raven-bench-*` datapacks so
  the live demo workspace is untouched.
- **Cloud differences handled & verified**: no metadata filters → `memory_search(limit=400)`
  fallback with exact-metadata gating; Cloud's `context_search` drops promoted chunks → intel via
  `knowledgebase_search`; `metadata` sent as a JSON string (Cloud's schema); `datapack_create`
  retries without `description` if Cloud rejects it; KB upload via presigned multipart
  (`knowledgebase_upload_document` → POST → poll `knowledgebase_document_status`);
  `datapack_metrics` is local-only → treated as optional. The same signature shift was run against
  Meko Cloud (YugabyteDB) with **identical detection results** (9/9 caught, F1 0.889, 4 FPs, 3
  patterns learned, 47 signals, 20 artifacts — `backend/raven/data/demo_run_cloud.json`).
- **Cross-tool sharing**: Meko's single MCP endpoint is not Raven-only. `scripts/cross_tool.sh`
  connects **Claude Code** to the same endpoint (`claude -p --mcp-config … --allowedTools
  mcp__meko`) and Claude Code searches `raven-intel` with `conversation_create` →
  `datapack_search` → `context_search`, finding all five confirmed patterns — transcript in
  `docs/cross_tool_demo.md`. Switching the MCP URL to Meko Cloud makes other agents read the same
  Cloud datapacks.
- **LLM usage** (`llm.py`): `template` (default; extractive answer from evidence, no external call),
  `claude-cli` (the locally installed Claude Code CLI, `claude -p --output-format json`),
  `openai` (any OpenAI-compatible `/chat/completions`). Used only by the copilot when the analyst
  opts in.
- **Failure behaviour**: Meko errors during a shift are emitted as `error` events and the run
  continues; a Meko outage at start surfaces on the Live Ops screen with the command to start it.
