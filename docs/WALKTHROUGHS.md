# Payment walkthroughs

<a id="seed-101"></a>

## Seed 101: the $106 transfer

![The score comparison in Case Room](screenshots/seed101.jpg)

Open the first entry in [the ten saved comparisons](learned-cases.json). Its run ID
`f4421b06ced2` matches the Meko row for seed 101 in the [benchmark data](../backend/raven/data/benchmark_latest.json).
The timestamps below are simulated UTC times on November 3, 2026.

| Time | Decision | What happened on A-1041 |
|---|---|---|
| 14:25 | `D-0009` | The $75.21 probe scored 7. The attacker failed verification. The simulator confirmed fraud and the curator promoted `NEW-DEVICE-ATO` to Meko. |
| 14:45 | `D-0010` | The $106 transfer reused the device, beneficiary and IP address. The transaction agent retrieved the case from `D-0009` and blocked the payment. |

### Check the arithmetic

The enrollment contributed two points. The new login, unusual location and new
beneficiary contributed one each. Paying from a new device and paying a first-time
beneficiary added one point each. That gives **7**, enough to request verification.

The retrieved case matched `dev-99647b, B-9643, 203.0.113.102`. Raven counted those matches
once under `intel:known_entity` for **+3**. The new score of **10** cleared the block threshold of 8.

In the JSON, compare `citation` with `case_id`, then check `comparison`. Raven scored the
same transfer again with the learned cases removed and all other retrieved evidence fixed.
The simulator stops fraud under either action. All ten changes followed this same sequence
on the probe account. [Recording instructions](DEMO_SCRIPT.md) show how to open it in Case Room.

## Six decisions from the signature shift

The next six examples come from the archived [signature run](../backend/raven/data/demo_run.json)
with seed 4217. Decision numbers start over each shift. Use the account and amount to
identify the right payment. The [ten-seed report](BENCHMARK.md) uses seeds 101 through 110.

How to read a decision record:

- **factors** lists the weighted rules that fired, each with the evidence ids, the agent that wrote the
  evidence and its retrieval score;
- **evidence** lists the exact Meko hits the transaction agent's briefing contained (datapack,
  source, agent, score, text);
- **meko_calls** lists the two `context_search` calls (datapack, query, hit count, top score, Meko's
  own token-savings estimate);
- **artifact** lists the evidence bundle stored in Meko (`evidence_<decision>_<account>.json`);
- **conversation_id** lists the transaction agent's Meko conversation for this shift, whose turns are
  the decision traces.

---

## 1 · `D-0014` | SIM-swap takeover stopped at the probe transfer (BLOCK, score 15)

**Payment**: $69.38 P2P to "Transfer to J. Dlamini" on **A-1025 (Ethan Rahman)** at 2026-11-03
22:03. *probe 6/7* of campaign `SIMSWAP-1`. Outcome: **blocked before funds left**.

**What the agents did, in order**

| time | agent | Meko write |
|---|---|---|
| 21:32 | `raven-support` | `sim_swap` risk signal: "SIM-swap ticket: phone ending 3440 via support. 'Caller reports lost handset and requests SIM swap.'" |
| 21:35 | `raven-login` | `password_reset_anomaly`: "password reset via support from device dev-c8ba9e (ip 203.0.113.225, Karachi), outside the account's usual device/IP" |
| 21:39 | `raven-device` | `new_device_enrollment`: "device dev-c8ba9e (Pixel 8) enrolled from Karachi ip 203.0.113.225, new device, not the usual dev-0c728b" |
| 21:48 | `raven-login` | `new_device_login`, `unusual_login`: login from dev-c8ba9e in Karachi (home Seattle) |
| 21:52 | `raven-transaction` (channels) | `new_beneficiary`: beneficiary B-9795 (J. Dlamini, Union Trust) added as first-time beneficiary |
| 22:03 | `raven-transaction` (decision) | **BLOCK** |

**The decision's Meko calls**

| datapack | query | hits | top score | Meko est. tokens saved |
|---|---|---|---|---|
| signals | `risk signal account A-1025 device dev-c8ba9e beneficiary B-9795` | 5 | 0.822 | 9,000 |
| intel | `confirmed pattern playbook new beneficiary new device new device password reset sim swap …` | 8 | 0.997 | 24,000 |

**Score breakdown**

- shared signals on A-1025: `sim_swap` +2 (raven-support, 0.70), `password_reset_anomaly` +2
  (raven-login, 0.79), `new_device_enrollment` +2 (raven-device, 0.82), `new_device_login` +1,
  `unusual_login` +1 (0.79), `new_beneficiary` +1 (raven-transaction, 0.76);
- `combo:ato_sequence` **+3** for support change + reset + new device + first-time beneficiary all
  present;
- `intel:pattern_match` **+2** matches **`CONFIRMED PATTERN ATO-SIMSWAP`** (prior incident
  IR-2026-0412, rerank 0.996);
- `intel:playbook_rule` +1 (ATO playbook chunk, 0.96);
- payment itself: new device +1, first-time beneficiary +1 → **score 15**, block at ≥8.

Each channel saw part of the takeover. Support saw a ticket, login saw a reset from a
new device, device saw an enrolment, payments saw a first-time beneficiary. Only the shared memory
turns four harmless-looking signals into a blocked takeover and it is caught on the $69 probe, one
step before the $806.78 drain (`D-0015`, also blocked, score 15). Evidence bundle:
`evidence_D-0014_A-1025.json`.

---

## 2 · `D-0011` | Device farm: one fingerprint, two victims, minutes apart (BLOCK, score 20)

**Payment**: $82.96 P2P to "Transfer to D. Vargas" on **A-1001 (Owen Okafor)** at 2026-11-03 15:15,
*probe 4/5* of campaign `DEVICEFARM-1`. Outcome: **blocked**.

Forty minutes earlier, the same attacker device `dev-ab3250` enrolled on **A-1048** and
drove a takeover sequence there. A-1048's probe payment (`D-0009`, below) was **stepped up** at
14:25; the attacker failed the challenge → the **curator confirmed the case and wrote
`CONFIRMED PATTERN NEW-DEVICE-ATO`** into `raven-intel`, including the entities
`dev-ab3250, B-9229, 203.0.113.192`. Then the attacker enrolled the same device on A-1001 at 14:53:

- `raven-device` searched `risk signal device dev-ab3250 account A-1001 enrolled shared` →
  found A-1048's `new_device_enrollment` signal for the same fingerprint → wrote
  **`shared_device` + `new_device_enrollment`** on A-1001 ("Same device fingerprint already seen on
  A-1048, device-farm indicator (Rule ATO-2)");
- `raven-login` wrote `new_device_login` + `unusual_login`;
- `raven-transaction` (channels) saw beneficiary B-9229 added. Meko already had B-9229 on A-1048 →
  wrote **`shared_beneficiary` + `new_beneficiary`**.

**Score breakdown**

- shared signals: `new_device_enrollment` +2, **`shared_device` +2**, `shared_beneficiary` +2,
  `new_device_login` +1, `unusual_login` +1, `new_beneficiary` +1 (10 signal points, capped at 7);
- `combo:device_farm` **+3**, `combo:shared_beneficiary` **+2**;
- **`intel:known_entity` +3**. The entity `dev-ab3250` / `B-9229` appears in the `CONFIRMED PATTERN
  NEW-DEVICE-ATO` that was learned 50 minutes earlier in this same shift (rerank 0.998);
- `intel:pattern_match` +2 (`ATO-SIMSWAP` prior incident, 0.784), `intel:playbook_rule` +1;
- payment new device +1, first-time beneficiary +1 → **score 20**.

Even after subtracting three points for the entity match, the score stays at 17. The
[seed 101 example](#seed-101) shows a payment where the extra points changed the action.

---

## 3 · `D-0057` | Remembering the attacker days later (BLOCK, score 16)

**Payment**: $50.12 P2P to "Transfer to A. Fischer" on **A-1046 (Omar Hassan)** at **2026-11-09**
14:14. *probe 4/5* of campaign `DEVICEFARM-2` (six days after `DEVICEFARM-1`). Outcome:
**blocked**.

The day-8 attackers **reused the same device fingerprint `dev-ab3250`** from the day-2 campaign.
The device agent linked it across accounts as before (`shared_device`, 0.821), and this time the
intel search returned **`CONFIRMED PATTERN DEVICE-FARM-ATO` at rerank score 1.000** (the pattern the
curator wrote from A-1001's case on day 2):

- `signal:*` (enrollment 2, shared_device 2, login 1, unusual login 1, new beneficiary 1) → 7 capped
- `combo:device_farm` +3
- **`intel:known_entity` +3**. "Entity dev-ab3250 appears in a confirmed pattern"
- `intel:playbook_rule` +1
- payment new device +1, new beneficiary +1 → **score 16**.

The score includes three points from a case confirmed six days earlier. The remaining
factors alone also clear the block threshold. Both
`D-0057` (probe) and `D-0058` (drain) were blocked; nothing left the account.

---

## 4 · `D-0018` | Card testing: tiny transactions today, cash-out this afternoon (BLOCK, score 10)

**Payment**: $918.42 card-not-present purchase at **GiftHub** on **A-1017 (Leo Keller)** at
2026-11-04 14:14. *cash_out 3/3* of campaign `CARDTEST-1`. Outcome: **blocked**.

**Transaction history**: two sub-$5 card-not-present transactions on
device `dev-3f766d` at 11:2x. The channel agent buffered the first, and on the second wrote
`RISK SIGNAL [raven-transaction] on A-1017 · card_testing_micro · device dev-3f766d. 2
card-not-present micro-transactions ($0.95, $4.47) within 30 minutes … Card-testing indicator
(Rule CT-1)`.

**At the cash-out**

- signals search `risk signal account A-1017 device dev-3f766d` returned the burst signal (1 hit,
  score 0.741);
- the intel query built from it (`confirmed pattern playbook card testing micro transactions …`)
  returned **`CONFIRMED PATTERN CARD-TESTING` at 0.994** (prior incident IR-2026-0318) and the
  card-testing playbook at 0.946;
- factors: `card_testing_micro` +2, `combo:card_testing` +3, `intel:pattern_match` +2,
  `intel:playbook_rule` +1, amount anomaly +1, new device +1 → **score 10**, BLOCK.

Transaction history alone caught both card testing drains in each shift. The other seven
attacks involved signals from login, device or support.

---

## 5 · `D-0009` | How a failed challenge becomes a confirmed case

**Payment**: $67.44 P2P to "Transfer to D. Vargas" on **A-1048 (Omar Fischer)** at 2026-11-03
14:25. *probe 4/5* of `DEVICEFARM-1`. **Action: STEP-UP, score 7.**

Factors: `new_device_enrollment` +2 (raven-device, 0.804), `new_device_login` +1 and
`unusual_login` +1 (raven-login, 0.79), `new_beneficiary` +1 (raven-transaction, 0.773), payment
new device +1, first-time beneficiary +1 → 7 (≥4 step up, <8 block). The device-farm combo and
prior-pattern match did **not** fire: at this moment no other account is on the device, and
`ATO-SIMSWAP` is not credited because no distinctive signal matches.

The attacker fails the challenge → outcome **`saved_by_step_up`** → the **curator** runs:

1. classifies the cited signals `{new_device_enrollment, new_device_login, unusual_login,
   new_beneficiary}` → `NEW-DEVICE-ATO`;
2. `context_search(intel, "confirmed pattern NEW-DEVICE-ATO device dev-ab3250 beneficiary B-9229")`
   → no existing `CONFIRMED PATTERN NEW-DEVICE-ATO` (prior incidents are ATO-SIMSWAP and
   CARD-TESTING);
3. `memory_add(raven-intel, "CONFIRMED PATTERN NEW-DEVICE-ATO (case CASE-d46537dbd721-D-0009, …):
   New-device account takeover: an unrecognised device is enrolled and used to log in, a first-time
   beneficiary is added, and a transfer follows within the same session. Entities: dev-ab3250,
   B-9229, 203.0.113.192. Signals: new_beneficiary, new_device_enrollment, new_device_login,
   unusual_login…")`;
4. `memory_promote(raven-intel, [id])` → the pattern becomes a collective knowledge chunk.

The curator's own conversation turn records the reasoning. Two minutes later `D-0011` retrieves it
(walkthrough 2). Three patterns were learned in this shift: `NEW-DEVICE-ATO`, `DEVICE-FARM-ATO`,
`ATO-PROFILE-RESET` (`D-0027`, support vishing on A-1019).

---

## 6 · `D-0019` | A false positive: a real new phone and a big purchase (STEP-UP, friction)

**Payment**: $900.00 at **Volt Electronics** on **A-1005 (Nora Okafor)** at 2026-11-04 16:20,
*benign* (a legitimate phone upgrade and laptop purchase). **Action: STEP-UP, score 5**; the real
customer passed the challenge → `completed_with_friction` (counted as a false positive).

Factors: `new_device_enrollment` +2 (raven-device, 0.802), `new_device_login` +1 (raven-login,
0.823), amount anomaly +1 ($900 vs $273.69 average), payment new device +1. The intel hits
(`NEW-DEVICE-ATO` 0.998, `DEVICE-FARM-ATO` 0.993) did **not** add weight: the pattern matcher
requires a distinctive signal and A-1005 has none, so the score stayed below block and the customer
simply approved the push challenge.

Across the ten benchmark shifts, Raven challenged nine
legitimate payments and blocked another 23. Both outcomes count as false positives.

## Where these live in the product

| what | where |
|---|---|
| Decision detail (factors, evidence, calls, artifact) | Console → **Case Room** → choose **All** → pick `D-0014`, `D-0011`, `D-0057`, `D-0018`, `D-0019` |
| Signals + decision records as stored in Meko | Console → **Flock Memory** → *Signals & decisions* (search e.g. `A-1025`) |
| Learned patterns as collective knowledge | Console → **Flock Memory** → *Confirmed intel* |
| Evidence bundle JSON | Case Room → decision → **Evidence bundle** filename (opens the artifact from Meko) |
| Natural-language explanation | Console → **Ask Raven** → “Why was A-1025's transfer blocked?” |
| Raw Meko traces | `meko ui` at http://127.0.0.1:7777 → raven-signals → Conversations (one per agent per shift) |
