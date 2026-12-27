# Meridian Bank — Fraud Operations Playbook

## 04 · Support-Channel Social Engineering (vishing)

Attackers call or chat with support to move the account to infrastructure they control.
The support channel is the first place the takeover becomes visible — often before the
login or payment channels see anything.

### Rule SE-1 — High-risk support requests
A SIM-swap request, phone/email profile change, or "I lost my phone" request is a
high-risk support event when it is followed by a password reset or a new device login.
Support agents must write a risk signal for every high-risk request.

### Rule SE-2 — Correlation window
If a support request and a password reset or device enrolment happen within 60 minutes of
each other on the same account, treat them as one takeover sequence and say so in the
signal text.

### Rule SE-3 — Verification
Support must never read back one-time codes; a password reset immediately after a
profile change is a red flag. Note the wording of the request in the risk signal.

### Signals that matter
- `sim_swap` — SIM-swap ticket raised on the account.
- `profile_change` — phone/email/address changed via support.
- `support_ticket` — free-text support contact mentioning lost device or phone change.

### Recommended action
Write the support signal with account, channel, and timing. Other agents will combine it
with the login and payment signals; every decision that cites it must show the support
event in its trace.
