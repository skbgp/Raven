# Questions about Raven

## Where did memory change a decision?

Open the [seed 101 trace](WALKTHROUGHS.md#seed-101). The simulator confirmed a fraudulent
$75.21 transfer after the attacker failed a challenge. Twenty minutes later the same account
tried to send $106. The device, IP address and beneficiary matched the earlier case. That
match added three points and moved the action from step-up at 7 to block at 10.

## Did learning catch any extra fraud?

The [ten saved comparisons](learned-cases.json) show ten challenges that became blocks.
The simulator assumes attackers fail every challenge. Both actions stop those transfers.
All ten examples involve a repeat attempt on the probe account. To test the value of
cross-account memory, I would give a second account a reused device and few local clues.

## How did you isolate the effect of learning?

Raven scores each payment again after removing the retrieved curator cases. It keeps the
other retrieved evidence fixed. That measures the direct effect on the current score.
A separate run with curation disabled could also change which evidence Meko returns.

## Could a simpler system catch the same attacks?

Yes. With 24 hours of raw account logs the policy matched Raven on this synthetic stream.
Each stopped 90/90 final drains, flagged 70 victims early and flagged 32 legitimate payments.
Both averaged 0.9115 fraud F1. Transaction history alone stopped 20/90 drains and flagged
zero legitimate payments. [Compare all ten seeds](BENCHMARK.md).

## How much work did retrieval save?

Including the channel agents and curator, Raven used 751,647 estimated tokens over
767 payments. That works out to 980 per payment, compared with 2,593.6 for raw logs,
a 62.2% reduction. For payment prompts alone the averages were 848 and 2,592.5
respectively. The benchmark estimates one token per four characters. It uses no paid model.
The dashboard's 65.2% prompt reduction uses the transaction history baseline.

## What happened to legitimate customers?

Raven blocked 23 legitimate payments. Another nine customers passed an extra check.
That’s 32 out of 607 legitimate payments (5.27%). An average of the ten shift rates
gives 5.19% because each shift gets the same weight. In a pilot I would review those
23 blocks first and check how often a challenge could safely replace a block.

## Who confirms fraud?

The simulator returns the label after the policy acts. Only flagged payments confirmed as
fraud reach the curator. A bank would need an independent source of case outcomes.
Delayed confirmation could arrive too late for the second payment in the demo.

## What does Meko store?

Channel agents write risk signals to `raven-signals`. The policy considers signals from the
past 24 hours. Playbooks, prior incidents and confirmed patterns live in `raven-intel`.
The curator promotes confirmed cases through `memory_promote`. A separate
[Claude Code session](cross_tool_demo.md) read the shared patterns through MCP.

## What ran on Cloud?

The [archived Cloud shift](../backend/raven/data/demo_run_cloud.json) and
[local signature shift](../backend/raven/data/demo_run.json) each stopped nine drains and
flagged four legitimate payments. The January benchmark used local Meko and isolated
datapacks for every seed. The [architecture notes](ARCHITECTURE.md) cover Cloud retrieval
and quota differences.

## Where does an LLM come in?

The policy challenges at 4 and blocks at 8. In the console, an optional model can review
the evidence and suggest a stricter action. Ask Raven can also use a model to explain
cited evidence. Neither feature participated in the benchmark.

## How was AI used in development?

I used AI assistance for code, testing and documentation. The [saved results](../backend/raven/data/benchmark_latest.json)
include the run IDs, and the [trace excerpts](learned-cases.json) show the scores and earlier cases
behind every action change.
