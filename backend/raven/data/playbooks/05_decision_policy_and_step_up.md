# Meridian Bank — Decision Policy and Step-Up Policy

## 05 · How a payment decision is made

Every outgoing payment that needs a decision is scored from independent, verified
evidence. A signal from another agent, a match against a confirmed attacker pattern, and a
property of the payment itself are each a factor. Evidence is cited by id in the decision
trace.

### Risk score bands
| Score | Action | Meaning |
|---|---|---|
| 7 or more | **BLOCK** | Takeover pattern is complete or attacker infrastructure is known. |
| 3 to 6 | **STEP-UP** | Challenge the customer (push approval / OTP / biometric) before releasing funds. |
| below 3 | **ALLOW** | No action; the payment proceeds. |

### What contributes
- A verified risk signal about the account from another channel agent: +1 to +2 each,
  capped at +7 across distinct signal types.
- A complete takeover pattern across signals (for example SIM swap + reset + new device +
  new beneficiary): +3.
- A match to a **confirmed pattern** in the intel datapack, including a known attacker
  entity (device fingerprint, beneficiary, IP): +2 to +3.
- Payment properties the payment agent can see itself: amount unusual for the account
  (+1), new device on the payment (+1), first-time beneficiary (+1), very large amount
  (+2).

### Step-up outcomes
- A legitimate customer passes the challenge; the payment proceeds. This is logged as
  friction (false positive) and is acceptable when the alternative is a large loss.
- An attacker controlling a new device usually fails the challenge; the payment is stopped
  and the case is confirmed.

### Explainability
Every block, step-up or allow must be explainable in under two minutes: the deciding
agent records its reasoning, the exact Meko retrieval (memories, knowledge chunks,
conversation turns) with relevance scores, and the rules that fired. Regulators and
analysts must be able to read the same trace the agent saw.
