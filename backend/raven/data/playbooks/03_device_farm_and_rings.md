# Meridian Bank — Fraud Operations Playbook

## 03 · Device Farms and Fraud Rings

A fraud ring reuses infrastructure across victims and campaigns: one device fingerprint
enrolled on many accounts, one IP range, one mule beneficiary, one drop bank. Each account
looks clean in isolation, so no single-channel agent sees the ring.

### Rule RING-1 — Shared infrastructure
Treat a device, IP or beneficiary seen across two or more accounts as a ring indicator.
Record it as a risk signal with the shared entity and every account it touches.

### Rule RING-2 — One confirmed case contaminates the ring
When a takeover is confirmed on an account, the device fingerprint and beneficiary used in
that case are known attacker infrastructure. Every other account touched by the same
entities is high risk on its next payment, even if its own signals look ordinary.

### Signals that matter
- `shared_device` — device fingerprint enrolled or used on multiple accounts.
- `shared_beneficiary` — one beneficiary receiving transfers from several accounts.
- `device_farm` — a cluster of accounts created or enrolled on the same day and device.

### Recommended action
Write ring signals to shared memory as soon as they are seen — other agents read them
before approving payments. When a ring case is confirmed, promote the pattern (with its
entities) to the confirmed-pattern intel datapack so every future shift reuses it.
