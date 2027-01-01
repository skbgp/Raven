# Raven demo script

[Watch the finished demo on YouTube (3:40)](https://youtu.be/NKFi-5I1ENw)

The times below are cues for a live walkthrough. Keep the [recording sheet](RECORDING_SHEET.md) beside the browser.
Open the [saved decisions](learned-cases.json) and [benchmark table](BENCHMARK.md) in separate tabs.

## Prepare seed 101

From the repo root, activate the environment from the [quickstart](../README.md#quickstart).
Use the local engine and keep the same shell open. The demo uses its own run folder and two
datapacks. Replaying the shift resets both demo datapacks.

```bash
export RAVEN_HOME="$PWD/.raven/seed101"
export RAVEN_SIGNALS_DATAPACK=raven-demo101-signals
export RAVEN_INTEL_DATAPACK=raven-demo101-intel
export MEKO_MCP_URL="http://127.0.0.1:7777/mcp"
./scripts/meko.sh start
# Wait for the local search model to start before running the shift.
sleep 5
export MEKO_TOKEN="$(cat .meko-data/client.token)"
(cd backend && python3 -m raven.cli run --arm meko --mode bench --seed 101 --speed 0 --reset)
./scripts/dev.sh --rebuild
```

At http://127.0.0.1:8080 click **Load latest run**. The console skips benchmark runs on startup.
Open **Case Room** and keep all actions visible. Confirm that `D-0009` is $75.21 and `D-0010` is $106.
**Start signature shift** loads a different scenario (seed 4217). If retrieval differs on
your machine, use the [saved seed 101 comparison](learned-cases.json) for the recorded scores.

![Seed 101 in Case Room](screenshots/seed101.jpg)

## 0:00 to 0:35 | Open the $106 payment

Select `D-0010`. Show the amount, account and block.

> Why did Raven block this $106 transfer? Twenty minutes earlier, somebody tried to send
> $75.21 from the same account. That first payment tells us why the second one went through
> a different check.

## 0:35 to 1:25 | Go back to the probe

Open `D-0009`. Point to the new device, the login and the new beneficiary.
Show the failed challenge, then open the first entry in the saved comparisons.

> The bank saw a new device and a first transfer to this beneficiary. Raven gave it seven
> points. At seven, the customer has to verify the payment. The attacker failed.
>
> In this simulation we get confirmation straight away. The curator saved the confirmed
> case in Meko. You can see the case ID ends in D-0009. Watch where that ID shows up next.

## 1:25 to 2:35 | Show what changed

Return to `D-0010` in Case Room. Find **Did learned cases change the policy decision?**
and the known entity factor. Show the citation for the earlier probe.

> Here’s the same device, the same beneficiary and the same IP address, twenty minutes
> later. The transaction agent found the case we just saw. That match adds three points.
> Eight is the cutoff for a block.
>
> We can check the effect by scoring this payment twice. Keep all the other evidence
> and take out the learned case. The score is seven and Raven asks for verification.
> Put it back and the score reaches ten. Raven blocks the transfer immediately.
>
> The attacker would have failed the challenge anyway. What changed was how the bank
> responded to the second attempt.

## 2:35 to 3:10 | Follow the evidence

Show the retrieved pattern and the Meko calls for the payment. In Flock Memory, search
the intel datapack for `NEW-DEVICE-ATO`. Return to the saved comparisons if the search is slow.

> The channel agents write risk signals as the shift runs. The curator stores confirmed
> cases separately. Here the payment agent could look up a case that was only twenty
> minutes old. I can follow its citation back to the original payment.

## 3:10 to 4:05 | Compare the three variants

Open **Benchmark**, then show the three columns in the [report](BENCHMARK.md).
The main dashboard cards compare Raven with transaction history. Use the raw account
logs column for the following comparison.

> I ran the same ten simulated shifts three ways. With transaction history alone, the
> payment agent stopped 20 of 90 final drains. When I gave it a full day of account logs,
> it stopped all 90. Raven did too. Both flagged 32 legitimate payments, including 23
> that were blocked.
>
> What changed was how much context the agents read. Counting the work of the other
> agents too, Raven used about 980 estimated tokens per payment. Raw logs took about
> 2,594. That’s a 62 percent reduction. I estimated tokens from text length.
>
> Across those ten shifts, learned cases changed ten challenges into blocks. You can
> check every one of them in the repo, right down to the earlier payment it cites.

Stop recording. The [walkthrough](WALKTHROUGHS.md#seed-101) has the score breakdown and timestamps.
