# Raven | ContextCon submission

**Theme 03** · Agentic Fraud Detection · Remember the Attacker

**Team** · Solo, online

## One-line pitch

Raven lets a payment agent use an earlier fraud investigation to decide whether to challenge or block a transfer.

## Project description

A $75.21 transfer fails verification. Twenty minutes later, the same device tries to send
$106 to the same beneficiary. Can the payment agent use what the bank just learned?

Raven simulates a bank shift. Login, device, support and transaction agents write risk signals
to Meko. When the simulator confirms fraud, a curator records the case in a second datapack.
The next payment can retrieve it. In this example the earlier case adds three risk points,
which takes the score from 7 to 10. The bank blocks the second transfer immediately.

The Case Room shows which evidence changed the action. An analyst can inspect the score,
open the evidence bundle or ask Raven to explain a payment with citations.

## Results for the submission form

Each of three variants scored the same 767 simulated payments across ten shifts.
Transaction history alone stopped 20 of 90 final drains. With 24 hours of raw account logs,
the payment agent stopped all 90. Raven matched that result with 62.2% fewer estimated
tokens across all agents per payment. Both variants flagged 32 of 607 legitimate payments,
including 23 blocks and nine verification challenges. Both had a mean fraud F1 of 0.9115.

Raven promoted 30 cases. Learned evidence changed ten decisions from verification to
block. The simulator assumes attackers fail verification, so both actions prevented the loss.
The test used a fixed policy on local Meko. Token counts come from briefing lengths.

## Submission links

- [Watch the Raven demo on YouTube (3:40)](https://youtu.be/NKFi-5I1ENw)
- [Interactive decision replay](https://skbgp.github.io/Raven/) for the **Demo Link** field. It uses saved Meko traces and opens without an account.
- [Source code](https://github.com/skbgp/Raven)
- [Seed 101 walkthrough](WALKTHROUGHS.md#seed-101) and [all ten changes](learned-cases.json)
- [Benchmark](BENCHMARK.md) and [architecture](ARCHITECTURE.md)
- [Cloud signature shift](../backend/raven/data/demo_run_cloud.json) and [cross-tool transcript](cross_tool_demo.md)

## Before submitting

- Copy the YouTube link above into the video field.
- Upload the presentation. Use the raw account logs column for the 62.2% calculation.
- Paste the interactive replay URL into **Demo Link**. Seed 101 should show a score of 7 without the saved case and 10 with it.

## Where to find the evidence

| Criterion | What to show |
|---|---|
| Use of Meko (30%) | Follow the citation from `D-0010` back to `D-0009` on seed 101. Show the risk signals and the promoted case in separate datapacks. |
| Impact (25%) | Compare all three variants, including the 23 legitimate blocks. All dollar amounts come from the simulator. |
| Technical execution (20%) | Show the recorded scores, the test suite and the per-seed benchmark rows. |
| Innovation (15%) | Rescore the same payment with the learned cases removed. Point to the three points contributed by the entity match. |
| Presentation (10%) | [Watch the $106 transfer get scored twice at 1:38](https://youtu.be/NKFi-5I1ENw?t=98) or [skip to the benchmark at 2:42](https://youtu.be/NKFi-5I1ENw?t=162). |
