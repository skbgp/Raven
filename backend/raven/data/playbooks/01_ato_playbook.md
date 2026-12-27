# Meridian Bank — Fraud Operations Playbook

## 01 · Account Takeover (ATO)

Account takeover rarely happens in one step. Attackers probe across channels — a support
ticket, a password reset, a new device enrolment, a new beneficiary — and each signal alone
looks harmless. The takeover completes when a payment drains the account.

### Rule ATO-1 — New device after a credential reset
A login from a device enrolled in the last 24 hours **and** a password reset in the last
2 hours is elevated risk. Do not allow a payment above $500 on that session without a
step-up challenge.

### Rule ATO-2 — Device shared across accounts (device farm)
A device fingerprint enrolled on **3 or more accounts within 24 hours** is a device-farm
indicator. Treat every account on that device as linked; one confirmed fraud on the device
contaminates all of them.

### Rule ATO-3 — First-time beneficiary after a reset
A new beneficiary added within 1 hour of a password reset is a mule indicator. Hold or
step-up transfers to a beneficiary younger than 24 hours when combined with any other ATO
signal.

### Rule ATO-4 — SIM swap or profile change before the reset
A SIM-swap request or a phone/email profile change through the support channel, followed by
a password reset and a new-device login, is the classic social-engineering takeover path.
Verify the SIM-swap ticket time against the reset time.

### Signals that matter
- `sim_swap` — SIM-swap ticket raised on the account (support or carrier).
- `profile_change` — phone/email/address changed via support chat or phone call.
- `password_reset` — reset from an unrecognised device or IP.
- `new_device` — device enrolment not matching the account's usual device.
- `shared_device` — the same device fingerprint seen on multiple accounts.
- `new_beneficiary` — beneficiary added recently and used for a transfer.

### Recommended action
Score every independent signal: allow below the step-up threshold, challenge the customer
when 2–3 independent signals agree, and block when the takeover pattern is complete or the
account's device/beneficiary appears in a confirmed attacker pattern. Always record which
signals and which prior incidents drove the decision.
