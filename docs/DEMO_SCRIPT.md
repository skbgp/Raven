# Demo recording script (under 5 minutes) + checklist

> The example IDs, scores and results refer to the December 27 recording. Verify them against a fresh run before presenting the updated build.

> One-page, click-by-click version for the actual recording: [RECORDING_SHEET.md](RECORDING_SHEET.md).

Goal of the video: show, in one unbroken story, that **four agents share signals through Meko,
catch takeovers together, learn a named attacker pattern, and reuse it days later — with a traced
"why" for every decision and a measured comparison against context stuffing.**

Everything needed is on this machine. Record the browser window (1280×800+), full-screen console at
http://127.0.0.1:8080.

## Before you hit record

```bash
cd Raven
./scripts/dev.sh --rebuild          # Meko on :7777 + console on :8080 (leave it running)
```

- Open http://127.0.0.1:8080 → **Live Operations**.
- Have the latest demo shift loaded: `Load latest run` (or run once: `cd backend && python3 -m
  raven.cli run --arm meko --seed 4217 --mode demo --speed 0`).
- In the console, pre-select **Normal** speed and **Raven (Meko)** arm.
- Optional second tab: `meko ui` → http://127.0.0.1:7777 → raven-signals → Conversations (to show
  the Meko-native trace if you want 5 extra seconds).
- Do a silent test run once to confirm `Start signature shift` streams (about 60 s at Normal).
- Pre-warm the LLM review cache for the decision you will open in Case Room:
  `cd backend && python3 -m raven.cli llm-review --run <latest demo run id> --decision D-0014`
  (or click the button once before recording — the second click is instant from cache).
- Optional 10-second cross-tool insert: `./scripts/cross_tool.sh` takes ~2 minutes live, so either
  record it separately, or show `docs/cross_tool_demo.md` in the repo for 5 seconds instead.
- Optional Cloud note: the same shift was verified on Meko Cloud with identical results — point at
  `backend/raven/data/demo_run_cloud.json` or the Highlight in README if you mention it.

## Script (≈ 4:45)

### 0:00 – 0:35 · The problem (talking over the Live Operations empty/loaded screen)

> "Account takeover rarely happens in one step. Attackers probe across channels: a SIM-swap ticket
> on support, a password reset on login, a new device enrolment, a first-time beneficiary. Each
> signal looks harmless on its own, and today each one lands in a different agent that forgets
> everything. Fraud gets through — and when you block an account, nobody can say exactly why.
> This is Raven: a team of agents that share every risk signal through Meko — the context engine
> built on YugabyteDB — and turn confirmed cases into knowledge the whole flock reuses."

### 0:35 – 1:05 · Architecture in one breath

> "Two Meko datapacks. `raven-signals` holds raw risk signals, decision traces and evidence
> artifacts for one shift. `raven-intel` is durable: fraud playbooks, two prior incidents, and
> confirmed attacker patterns the curator agent promotes to collective knowledge. Four channel
> agents write signals, the transaction agent combines them into a scored allow / step-up / block,
> and every decision leaves a full trace."

(Optionally point at the sidebar: Meko connected · local, raven-intel, raven-signals.)

### 1:05 – 3:15 · The live shift (click **Start signature shift**, Normal speed)

Let it stream. Narrate the moments as they appear on the feed (the status strip counts blocks,
step-ups, shared signals, patterns learned):

- ~0:10 into the run, day 2 starts: **A-1048** — device enrolled → reset → login → beneficiary →
  **STEP-UP $67.44** on the probe transfer. *"A step-up challenge — the attacker fails it, so this
  case is confirmed."*
- Straight after: **“Learned pattern → intel: NEW-DEVICE-ATO”** appears in the feed. *"The curator
  wrote a new confirmed pattern into raven-intel and promoted it to collective knowledge."*
- Moments later **A-1001** — **BLOCK $82.96, score 20** on the probe: *"Same device fingerprint, same
  beneficiary — and it cites the pattern we learned 50 minutes ago as a known attacker entity."*
- **A-1025** — SIM-swap ticket at 21:32, reset 21:35, device 21:39, beneficiary 21:52, **BLOCK $69.38
  score 15** at 22:03, *"flagged at the probe, one step before the $806 drain — and that one is
  blocked too."*
- **A-1017** — card testing: micro-transactions this morning, **BLOCK $918.42** at the GiftHub
  cash-out.
- **A-1019** — support vishing: phone change through the call centre → **BLOCK $59.02**, and the
  curator learns `ATO-PROFILE-RESET`.
- Around day 8, **A-1046** — *"the attackers reused the same device six days later — this one is
  blocked at the probe citing DEVICE-FARM-ATO and the device fingerprint."*

(If the run is too fast to narrate, use Slow (demo) speed or pause on the feed items; the same
decisions are all in Case Room afterwards.)

### 3:15 – 3:55 · Case Room: the "why" in one screen

- Run finishes → click **Review decisions** (or **Case Room** → filter **Blocked**).
- Click **`D-0014` — A-1025 $69.38 SIMSWAP-1**. Show:
  - risk score **15**, band, true label "fraud · probe 6/7";
  - **Why this decision**: the weighted factors — sim swap (+2, Support, 0.70), password reset
    (+2, Login, 0.79), new device (+2, Device, 0.82), beneficiary (+1, Transaction, 0.76), complete
    ATO sequence (+3), confirmed pattern ATO-SIMSWAP (+2), playbook rule (+1), payment facts (+2);
  - scroll to **Shared context retrieved from Meko** (scores 0.99+ on the pattern) and the
    **Meko tool calls** table (two `context_search` calls, tokens saved);
  - click the **evidence bundle** filename → the stored artifact JSON (`evidence_D-0014_A-1025.json`);
  - scroll to **LLM decision brain** → click **Ask claude-cli to review this decision** (cached →
    instant): *"Claude independently proposes BLOCK with 97% confidence from the same Meko
    evidence — the deterministic policy stays the guardrail, so the stricter action always holds."*
  - mention the conversation trace id + reasoning block: *"every block, step-up and allow is
    explainable in under two minutes."*

### 3:55 – 4:20 · Ask Raven

- Click **Ask Raven** → chip **“Why was A-1025's transfer blocked?”** (or "What do we know about
  device dev-ab3250?").
- Show the answer citing `D-0015` / the decision record and signals, with the expandable
  **citations** (datapack, source, agent, score, text) and the `context_search` footer.
- Optionally open **Flock Memory** → *Confirmed intel* → show the three promoted patterns and search
  "device farm" to show playbook + `CONFIRMED PATTERN DEVICE-FARM-ATO` at score 1.0.

### 4:20 – 4:45 · Benchmark

- Click **Benchmark** (the 10-seed results are already there).
- Read the six cards: **90/90 attacks caught vs 20/90**, **100% fraud dollars saved vs 36.8%**,
  **812 estimated decision prompt tokens vs 2,436 (−66.7%)**, **F1 0.906 vs 0.222**, false-positive rate
  5.5% (the honest trade), **30 attacker patterns learned vs 0**.
- One line on method: *"same simulator, same policy, same 10 seeds — only the context architecture
  changes; the baseline stuffs the playbook and its own history into every prompt. Even a stronger
  ablation that stuffs the account's raw cross-channel logs catches 9/9 — at 3.1× the estimated prompt size, with fewer false positives."*

### 4:45 – 4:55 · Close

> "Raven is on GitHub with the full benchmark, six trace walkthroughs and the setup. Built on
> Meko for ContextCon, theme three: Remember the Attacker. One agent's learning becomes every
> agent's advantage."

## Backup plans

- If the live stream is too slow on the recording machine, use **Fast** speed (18 ms/event, ~25 s)
  and let the feed skim; then do the Case Room / Benchmark parts slowly.
- If Meko is not running: `./scripts/meko.sh start` and reload the page (sidebar pill turns green).
- If a run is already in progress, wait or reload — the console re-attaches to the live stream.
- Everything shown is reproducible offline after the first run (Meko binary is cached in `.tools/`).
