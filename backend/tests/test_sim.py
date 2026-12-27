"""Simulator invariants: determinism, size, planted campaigns, ground truth."""
from __future__ import annotations

from raven import sim


def test_same_seed_is_deterministic():
    a = sim.generate(4217)
    b = sim.generate(4217)
    assert [e["id"] for e in a["events"]] == [e["id"] for e in b["events"]]
    assert [e["ts"] for e in a["events"]] == [e["ts"] for e in b["events"]]
    assert a["stats"] == b["stats"]
    assert a["campaigns"] == b["campaigns"]


def test_different_seed_changes_world():
    a = sim.generate(101)
    b = sim.generate(102)
    assert a["stats"]["events"] != b["stats"]["events"] or a["accounts"].keys() != b["accounts"].keys()


def test_stream_size_matches_brief():
    sc = sim.generate(4217)
    stats = sc["stats"]
    assert 700 <= stats["events"] <= 2000, "brief: a synthetic stream of up to about 2,000 events"
    assert 60 <= stats["decisions"] <= 110
    assert 40 <= stats["fraud_events"] <= 80


def test_eight_planted_campaigns_with_nine_victims():
    sc = sim.generate(4217)
    types = {c["type"] for c in sc["campaigns"]}
    assert types == {"ato_simswap", "device_farm", "support_vishing", "card_testing"}
    victims = [v for c in sc["campaigns"] for v in c["victims"]]
    assert len(sc["campaigns"]) == 8
    assert len(victims) == 9 and len(set(victims)) == 9
    # every victim has a full ordered sequence ending in a drain / cash_out
    for v in victims:
        seq = [e for e in sc["events"] if (e.get("gt") or {}).get("victim") == v]
        assert seq, v
        assert seq[-1]["gt"]["stage"] in ("drain", "cash_out"), v
        assert [e["gt"]["step_index"] for e in seq] == list(range(1, len(seq) + 1))


def test_events_are_time_ordered_and_ground_truth_is_separate():
    sc = sim.generate(4217)
    minutes = [e["_day"] * 1440 + e["minute_of_day"] for e in sc["events"]]
    assert minutes == sorted(minutes)
    e = sc["events"][0]
    assert e["ts"].endswith("Z") and e["id"].startswith("E-")
    stripped = sim.strip_gt(e)
    assert "gt" not in stripped
    assert "gt" in e


def test_benign_lookalikes_exist():
    """Legit new devices, resets, beneficiaries and big purchases give the policy pressure."""
    sc = sim.generate(4217)
    benign_enroll = [e for e in sc["events"] if e["type"] == "device_enroll" and not (e.get("gt") or {}).get("is_fraud")]
    benign_benef = [e for e in sc["events"] if e["type"] == "beneficiary_add" and not (e.get("gt") or {}).get("is_fraud")]
    benign_big = [
        e
        for e in sc["events"]
        if e["type"] == "transaction" and not (e.get("gt") or {}).get("is_fraud") and (e.get("amount") or 0) >= 250
    ]
    assert len(benign_enroll) >= 2
    assert len(benign_benef) >= 3
    assert len(benign_big) >= 5


def test_event_summary_human_readable():
    sc = sim.generate(4217)
    for e in sc["events"][:50]:
        s = sim.event_summary(e)
        assert e["account_id"] in s
        assert "gt" not in s
