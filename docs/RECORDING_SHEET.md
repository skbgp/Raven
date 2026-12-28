# Recording sheet — ContextCon demo video (target 4:30–4:50)

> The example IDs, scores and results refer to the December 27 recording. Verify them against a fresh run before presenting the updated build.

One page, screen by screen. Read the **say** lines in your own words — don't read them robotically.
Total hard limit: **under 5:00**.

## Before you hit record (2 minutes)

```bash
cd ~/Documents/Raven
./scripts/dev.sh --rebuild      # starts Meko on :7777 + console on :8080; Ctrl-C the console is fine if already running
```

1. Open **http://localhost:8080** in a browser window (1280×800 or larger). It auto-loads the last
   shift. Confirm the sidebar says **Meko connected · local** and **LLM: claude-cli · copilot & review**.
2. Do **one dry run** (not recorded): click **Start signature shift**, let it finish (~60 s at
   Normal). This warms the Meko datapacks and the LLM review cache for the next run.
3. Refresh the page so you start from a clean, loaded console.
4. Record with **Cmd+Shift+5 → Record Selected Portion** over the browser window, or QuickTime
   Player → File → New Screen Recording. Pick your microphone. Do **not** show `.env` or any key.
5. Speak slowly; pause half a second after each click.

## 0:00–0:25 · Open on the product, not a title card

**Screen**: Live Operations with the previous completed shift visible (72 decisions, 9/9 caught).

**Say**: "This is Raven — a fraud operations team that remembers. Account takeover is a chain:
a SIM-swap ticket, a password reset, a new device, a first-time beneficiary. Today each signal
lands in a different agent that forgets everything. Here, four agents share one memory in Meko."

## 0:25–0:50 · The architecture in one breath

**Screen**: point at the sidebar (Meko connected, `raven-signals`, `raven-intel`) and the agent floor.

**Say**: "Two Meko datapacks: `raven-signals` holds the shift's risk signals,
traces and evidence artifacts. `raven-intel` is durable — the fraud playbooks, two prior
incidents, and confirmed attacker patterns the curator promotes to collective knowledge. Login,
device, support and transaction agents write and read signals there; the curator learns."

## 0:50–2:45 · The live shift (click **Start signature shift**)

Leave speed on **Normal**. Talk over the stream; don't wait for silence.

- *(~0:10 in)* **Say**: "Day two. A device enrols on A-1048, logs in from Karachi, adds a
  beneficiary, and tries to transfer $67.44."
  → **Say**: "The transaction agent steps it up. The attacker can't pass the challenge — so the
  case is confirmed, and the curator writes a new pattern into intel: NEW-DEVICE-ATO."
- *(pattern card appears)* **Say**: "That pattern exists only because of what the flock just
  learned."
- *(A-1001 block appears)* **Say**: "Seconds later, the same device and the same beneficiary show
  up on A-1001. Score 20, blocked at the probe transfer — and the decision cites the pattern we
  learned fifty minutes ago as a known attacker entity."
- *(A-1025 appears)* **Say**: "A-1025 is the classic case: SIM-swap ticket on support at 21:32,
  password reset at 21:35, new device at 21:39, beneficiary at 21:52, and a $69.38 probe at 22:03.
  Blocked with score 15 — one step before the $806 drain, which is blocked too."
- *(A-1017 appears)* **Say**: "A-1017 is card testing — two micro-transactions this morning, then
  the $918 cash-out at GiftHub. Blocked."
- *(stretch)* **Say**: "None of these signals look dangerous alone. It's the shared memory that
  makes them a chain."
- *(run completes)* **Say**: "Nine of nine takeovers caught, seven of them at the probe transfer,
  before the money leaves."

## 2:45–3:35 · Case Room — the "why" in one screen

Click **Review decisions** (or sidebar **Case Room** → filter **Blocked** → row **A-1025 … $69.38**,
it's `D-0014`).

- **Say**: "Every block, step-up and allow is explainable in one screen."
- Point at the **factors** list: **Say**: "SIM-swap ticket plus two, password reset plus two, new
  device plus two, beneficiary plus one — a complete takeover sequence, and it matches the
  confirmed pattern ATO-SIMSWAP."
- Scroll to **Shared context retrieved from Meko**: **Say**: "This is the actual evidence Meko
  returned with its relevance scores — and the two tool calls behind the decision."
- Click the **evidence bundle** (`evidence_D-0014_A-1025.json`): **Say**: "The whole bundle is
  stored as a Meko artifact — the receipt."
- Close it; scroll to **LLM decision brain**, click **Ask claude-cli to review this decision**
  (cached → instant; if it spins, keep talking — it takes ~20 s).
  **Say**: "Claude reads the same evidence and independently proposes block at 95% confidence.
  The deterministic policy stays the guardrail — the stricter action always stands."

## 3:35–4:00 · Ask Raven

Sidebar **Ask Raven**, click the question **"Why was A-1025's transfer blocked?"** (or type
“What do we know about device dev-ab3250?”).

**Say**: "The analyst copilot answers only from a live Meko search across both datapacks — with
citations you can open, and the token savings."

## 4:00–4:30 · Benchmark

Sidebar **Benchmark**.

**Say**: "Ten seeds, same simulator, same policy, only the context architecture changes:
90 of 90 takeovers caught versus 20 of 90 for the same agents without shared memory; 100% of
exposed dollars saved versus 37%; F1 0.906 versus 0.222; and 812 estimated decision prompt tokens
versus 2,436 — two-thirds fewer. Even a stronger baseline that stuffs the whole raw channel log
catches them all — at three times the estimated prompt size, with fewer false positives."

## 4:30–4:45 · Close

**Say**: "Raven — built on Meko for ContextCon, theme three: Remember the Attacker. The repo has
the benchmark, six trace walkthroughs, and it runs against Meko Cloud with identical results.
One agent's learning becomes every agent's advantage."

Stop recording.

## If something goes wrong

- **Run already in progress**: reload — the console re-attaches to the live stream.
- **Meko offline in sidebar**: run `./scripts/meko.sh start`, then reload.
- **LLM review takes ~20 s**: fine — either keep talking or cut the wait in the recording.
- **You go past 4:50**: remember you can trim the live-run stretch in any editor; the Case Room +
  Benchmark parts are the ones judges remember.
- **Quick reset between takes**: just click Start again (it resets the datapacks), or
  `python3 -m raven.cli run --arm meko --mode demo --speed 0` from `backend/`.
