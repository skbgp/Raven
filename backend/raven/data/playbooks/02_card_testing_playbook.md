# Meridian Bank — Fraud Operations Playbook

## 02 · Card Testing

Card testing is how stolen card details are validated before a larger purchase. Attackers
run a handful of tiny online transactions ($0.50–$5.00) from a single device and IP across
one or more cards. Once a card authorises, they hit an electronics or gift-card merchant
for a high-value purchase from the same device and IP.

### Rule CT-1 — Micro-transaction burst
Two or more card-not-present transactions under $5.00 from the same device fingerprint or
IP address within 30 minutes is a card-testing signal, even when each transaction is tiny.

### Rule CT-2 — Validation followed by cash-out
A high-value card-not-present purchase (electronics, gift cards, digital goods) within
24 hours of a micro-transaction burst on the same device is likely the cash-out. Challenge
or block it before authorisation.

### Signals that matter
- `card_testing_micro` — burst of small card-not-present transactions from one device/IP.
- `shared_device` — the testing device later seen on another account's purchase.
- `new_device` — the purchase device is not the account's usual device.

### Recommended action
When the transaction channel sees a micro-transaction burst, write a risk signal
immediately so the payment agent can act on the later purchase. Cite the card-testing
pattern (and any confirmed prior incident) in the decision trace.
