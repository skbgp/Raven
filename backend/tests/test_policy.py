"""Policy unit tests: the same rule table over shared evidence vs a siloed briefing."""
from __future__ import annotations

from raven import policy
from raven.meko_client import Hit

ACCOUNT = {
    "account_id": "A-1001",
    "holder": "Test Holder",
    "city": "Austin",
    "home_ip": "198.51.100.10",
    "avg_txn": 100.0,
    "usual_device": {"device_id": "dev-usable", "model": "iPhone 15", "os": "iOS 18"},
}


def payment(**kw):
    base = {
        "id": "E-1",
        "ts": "2026-11-03T22:00:00Z",
        "account_id": "A-1001",
        "amount": 450.0,
        "device_id": "dev-usable",
        "beneficiary_id": "B-1",
        "beneficiary_new": False,
        "merchant_name": "Transfer",
        "channel_type": "p2p",
        "ip": "198.51.100.10",
        "_day": 1,
        "_minute": 1320,
    }
    base.update(kw)
    return base


def signal(text, types, *, account="A-1001", score=0.8, ts="2026-11-03T21:30:00Z", agent="raven-login", device=None, ben=None):
    return Hit(
        source="memory",
        id=f"m-{abs(hash(text)) % 10**6}",
        text=text,
        score=score,
        metadata={
            "type": "risk_signal",
            "account": account,
            "signal_types": types,
            "ts": ts,
            "agent": agent,
            "device_hash": device or "dev-attacker",
            "beneficiary_id": ben,
        },
        agent=agent,
        datapack="signals",
    )


def intel(text, *, score=0.99):
    return Hit(source="knowledge", id="k-1", text=text, score=score, metadata={}, datapack="intel")


def test_clean_payment_is_allowed():
    d = policy.evaluate_payment(payment(amount=120.0), ACCOUNT, evidence=[])
    assert d.action == "allow" and d.score == 0


def test_complete_ato_sequence_blocks_with_evidence():
    ev = [
        signal("RISK SIGNAL sim_swap on A-1001", ["sim_swap"], agent="raven-support", score=0.7),
        signal("RISK SIGNAL password_reset_anomaly A-1001", ["password_reset_anomaly"], agent="raven-login", score=0.79),
        signal("RISK SIGNAL new_device_enrollment", ["new_device_enrollment"], agent="raven-device", score=0.82),
        intel("CONFIRMED PATTERN ATO-SIMSWAP (prior incident IR-2026-0412): SIM swap then reset then new device then beneficiary"),
    ]
    p = payment(device_id="dev-attacker", beneficiary_new=True, amount=800.0)
    d = policy.evaluate_payment(p, ACCOUNT, evidence=ev)
    names = {f.name for f in d.factors if f.weight > 0}
    assert d.action == "block"
    assert {"signal:sim_swap", "signal:password_reset_anomaly", "signal:new_device_enrollment"} <= names
    assert "combo:ato_sequence" in names
    assert "intel:pattern_match" in names
    # evidence ids on factors make the decision auditable
    sig_factor = [f for f in d.factors if f.name == "signal:sim_swap"][0]
    assert sig_factor.evidence_ids and sig_factor.evidence_scores


def test_signals_for_other_accounts_are_ignored():
    ev = [
        signal("RISK SIGNAL sim_swap on A-9999", ["sim_swap"], account="A-9999"),
        signal("RISK SIGNAL new_device_enrollment on A-9999", ["new_device_enrollment"], account="A-9999"),
        signal("RISK SIGNAL new_beneficiary on A-9999", ["new_beneficiary"], account="A-9999"),
    ]
    d = policy.evaluate_payment(payment(), ACCOUNT, evidence=ev)
    assert d.action == "allow" and d.signal_score == 0


def test_signals_expire_after_24_hours():
    stale = [
        signal("RISK SIGNAL sim_swap A-1001", ["sim_swap"], ts="2026-11-01T10:00:00Z"),
        signal("RISK SIGNAL password_reset_anomaly A-1001", ["password_reset_anomaly"], ts="2026-11-01T10:05:00Z"),
    ]
    d = policy.evaluate_payment(payment(), ACCOUNT, evidence=stale)
    names = {f.name for f in d.factors}
    assert "signal:expired" in names
    assert d.signal_score == 0


def test_known_entity_in_confirmed_pattern_scores_three():
    ev = [
        signal("RISK SIGNAL sim_swap A-1001", ["sim_swap"]),
        intel(
            "CONFIRMED PATTERN DEVICE-FARM-ATO (case CASE-1): device dev-attacker seen before. Entities: dev-attacker"
        ),
    ]
    p = payment(device_id="dev-attacker")
    d = policy.evaluate_payment(p, ACCOUNT, evidence=ev)
    known = [f for f in d.factors if f.name == "intel:known_entity"]
    assert known and known[0].weight == 3


def test_playbook_mentioning_confirmed_pattern_is_not_a_pattern():
    ev = [
        signal("RISK SIGNAL sim_swap A-1001", ["sim_swap"]),
        intel(
            "Document: 05_decision_policy — a match to a confirmed pattern in the intel datapack raises the score "
            "when a sim swap or password reset signal is present",
            score=0.95,
        ),
    ]
    d = policy.evaluate_payment(payment(), ACCOUNT, evidence=ev)
    names = {f.name for f in d.factors}
    assert "intel:pattern_match" not in names
    assert "intel:playbook_rule" in names


def test_pattern_match_requires_distinctive_signal():
    ev = [
        signal("RISK SIGNAL new_beneficiary A-1001", ["new_beneficiary"], agent="raven-transaction"),
        intel("CONFIRMED PATTERN ATO-SIMSWAP: sim swap then password reset then new beneficiary"),
    ]
    d = policy.evaluate_payment(payment(beneficiary_new=True, amount=300.0), ACCOUNT, evidence=ev)
    names = {f.name for f in d.factors}
    assert "intel:pattern_match" not in names
    assert d.action == "allow"


def test_siloed_baseline_catches_micro_burst_but_not_cross_channel_ato():
    # own transaction history: two sub-$5 card-not-present transactions on the same device 2h ago
    history = [
        {"device_id": "dev-x", "amount": 1.99, "_day": 1, "_minute": 1200},
        {"device_id": "dev-x", "amount": 3.49, "_day": 1, "_minute": 1210},
    ]
    p = payment(device_id="dev-x", amount=700.0, beneficiary_new=False)
    d = policy.evaluate_payment(p, ACCOUNT, evidence=[], history_txns=history, allow_history_features=True)
    names = {f.name for f in d.factors if f.weight > 0}
    assert "history:micro_burst" in names
    assert d.action == "step_up"  # 2 (burst) + 1 (new device) + 1 (amount anomaly)


def test_siloed_baseline_misses_ato_within_normal_spend():
    # a $200 P2P transfer with a new beneficiary on a new device is only 2 points without shared memory
    p = payment(amount=200.0, device_id="dev-new", beneficiary_new=True)
    d = policy.evaluate_payment(p, ACCOUNT, evidence=[], history_txns=[], allow_history_features=True)
    assert d.action == "allow"
    assert d.score == 2


def test_deterministic_scoring():
    ev = [
        signal("RISK SIGNAL sim_swap A-1001", ["sim_swap"]),
        signal("RISK SIGNAL password_reset_anomaly A-1001", ["password_reset_anomaly"]),
    ]
    d1 = policy.evaluate_payment(payment(), ACCOUNT, evidence=ev)
    d2 = policy.evaluate_payment(payment(), ACCOUNT, evidence=ev)
    assert d1.to_dict() == d2.to_dict()


def test_token_estimator_is_stable():
    assert policy.estimate_tokens("") == 0
    assert policy.estimate_tokens("a" * 400) == 100


def test_future_and_undated_signals_do_not_score():
    for ts in ("2026-11-03T22:01:00Z", None, "bad"):
        hit = signal("SIM swap", ["sim_swap"], ts=ts)
        assert policy.evaluate_payment(payment(), ACCOUNT, evidence=[hit]).signal_score == 0


def test_victim_id_and_partial_indicators_do_not_identify_an_attacker():
    hit = intel("CONFIRMED PATTERN DEVICE-FARM-ATO (case CASE-1): A-1001. Entities: dev-usable2, B-100. Signals: shared_device.")
    assert policy.is_curated_pattern(hit)
    assert not policy.is_curated_pattern(intel("CONFIRMED PATTERN CARD-TESTING (prior incident IR-001)"))
    assert policy.evaluate_payment(payment(amount=5), ACCOUNT, evidence=[hit]).score == 0


def test_raw_history_crosses_midnight_once():
    txn = payment(_day=1, _minute=1445)
    reset = {"type": "sim_swap", "_day": 0, "_minute": 1435}
    assert policy.evaluate_payment(txn, ACCOUNT, raw_events=[reset]).signal_score == 2
    assert policy.evaluate_payment(payment(_minute=2876), ACCOUNT, raw_events=[reset]).signal_score == 0
