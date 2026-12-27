"""LLM decision brain (guardrail + cache + parsing) and the raw-log strong-baseline arm."""
from __future__ import annotations

import json

from raven import config, engine, llm, llm_review, policy

ACCOUNT = {
    "account_id": "A-1001",
    "holder": "Test Holder",
    "city": "Austin",
    "home_ip": "198.51.100.10",
    "avg_txn": 100.0,
    "usual_device": {"device_id": "dev-usable", "model": "iPhone 15", "os": "iOS 18"},
}

EVIDENCE = [
    {
        "id": "m1",
        "source": "memory",
        "datapack": "signals",
        "agent": "raven-support",
        "score": 0.7,
        "text": "RISK SIGNAL [raven-support] on A-1001 · sim_swap — SIM-swap ticket",
    },
    {
        "id": "k1",
        "source": "knowledge",
        "datapack": "intel",
        "agent": None,
        "score": 0.99,
        "text": "CONFIRMED PATTERN ATO-SIMSWAP: sim swap then reset then new device",
    },
]

PAYMENT = {
    "account": "A-1001",
    "amount": 800.0,
    "merchant": "Transfer to M. Carter",
    "channel_type": "p2p",
    "device_id": "dev-attacker",
    "beneficiary_id": "B-9001",
    "ts": "2026-11-03T22:00:00Z",
}


class FakeProvider(llm.Provider):
    name = "fake"
    model = "fake-1"

    def __init__(self, reply: str):
        self.reply = reply
        self.calls = 0

    def complete(self, system: str, prompt: str, timeout: float = 90.0) -> llm.LLMResult:
        self.calls += 1
        return llm.LLMResult(text=self.reply, provider=self.name, model=self.model, input_tokens=11, output_tokens=7)


def _settings(tmp_path):
    s = config.Settings()
    s.run_dir = tmp_path
    return s


def test_parse_llm_json_plain_and_fenced():
    p = llm_review.parse_llm_json('{"action":"block","confidence":0.9,"reasoning":"because","cited":["m1"]}')
    assert p["action"] == "block" and p["confidence"] == 0.9 and p["cited"] == ["m1"]
    fenced = '```json\n{"action":"STEP-UP","confidence":0.7,"reasoning":"r","cited":"k1"}\n```'
    p2 = llm_review.parse_llm_json(fenced)
    assert p2["action"] == "step_up" and p2["cited"] == ["k1"]


def test_parse_llm_json_rejects_garbage_or_bad_action():
    for bad in ["not json at all", '{"action":"banana","confidence":1}', ""]:
        try:
            llm_review.parse_llm_json(bad)
        except ValueError:
            continue
        raise AssertionError(f"should have rejected {bad!r}")


def test_guardrail_combinations():
    assert llm_review.combine_with_guardrail("block", "block") == ("block", "agree")
    assert llm_review.combine_with_guardrail("allow", "block") == ("block", "policy_escalated")
    assert llm_review.combine_with_guardrail("step_up", "block") == ("block", "policy_escalated")
    assert llm_review.combine_with_guardrail("block", "allow") == ("block", "llm_escalated")
    assert llm_review.combine_with_guardrail("step_up", "allow") == ("step_up", "llm_escalated")
    assert llm_review.combine_with_guardrail("allow", "step_up") == ("step_up", "policy_escalated")
    # stricter is commutative and idempotent
    for a in llm_review.VALID_ACTIONS:
        for b in llm_review.VALID_ACTIONS:
            assert llm_review.stricter(a, b) == llm_review.stricter(b, a)


def test_review_decision_agree_and_cache(tmp_path):
    provider = FakeProvider('{"action":"block","confidence":0.93,"reasoning":"ATO sequence","cited":["m1","k1"]}')
    settings = _settings(tmp_path)
    out = llm_review.review_decision(PAYMENT, EVIDENCE, "block", 15, None, settings=settings, provider=provider)
    assert out["error"] is None
    assert out["llm_action"] == "block" and out["final_action"] == "block"
    assert out["guardrail"] == "agree" and out["agrees_with_policy"] is True
    assert out["cached"] is False and provider.calls == 1
    # second call is served from the on-disk cache without hitting the provider again
    out2 = llm_review.review_decision(PAYMENT, EVIDENCE, "block", 15, None, settings=settings, provider=provider)
    assert out2["cached"] is True and provider.calls == 1
    # force bypasses the cache
    out3 = llm_review.review_decision(PAYMENT, EVIDENCE, "block", 15, None, settings=settings, provider=provider, force=True)
    assert out3["cached"] is False and provider.calls == 2


def test_review_policy_guardrail_keeps_block(tmp_path):
    provider = FakeProvider('{"action":"allow","confidence":0.55,"reasoning":"looks fine","cited":[]}')
    out = llm_review.review_decision(PAYMENT, EVIDENCE, "block", 15, None, settings=_settings(tmp_path), provider=provider)
    assert out["llm_action"] == "allow"
    assert out["final_action"] == "block"
    assert out["guardrail"] == "policy_escalated"
    assert out["agrees_with_policy"] is False


def test_review_llm_can_escalate(tmp_path):
    provider = FakeProvider('{"action":"block","confidence":0.88,"reasoning":"pattern complete","cited":["k1"]}')
    out = llm_review.review_decision(PAYMENT, EVIDENCE, "allow", 3, None, settings=_settings(tmp_path), provider=provider)
    assert out["final_action"] == "block"
    assert out["guardrail"] == "llm_escalated"


def test_review_unparseable_reply_falls_back_to_policy(tmp_path):
    provider = FakeProvider("I think this is probably fine?")
    out = llm_review.review_decision(PAYMENT, EVIDENCE, "step_up", 5, None, settings=_settings(tmp_path), provider=provider)
    assert out["error"] and "parse" in out["error"]
    assert out["final_action"] == "step_up" and out["guardrail"] == "unavailable"


def test_review_template_provider_reports_unavailable(tmp_path):
    out = llm_review.review_decision(PAYMENT, EVIDENCE, "block", 15, None, settings=_settings(tmp_path), provider=llm.TemplateProvider())
    assert out["guardrail"] == "unavailable" and out["final_action"] == "block" and out["error"]


def _raw_event(etype, minute, **kw):
    base = {"id": f"E-{etype}-{minute}", "type": etype, "_day": 0, "_minute": minute, "ts": f"2026-11-03T{minute // 60:02d}:{minute % 60:02d}:00Z", "account_id": "A-1001"}
    base.update(kw)
    return base


def test_policy_raw_events_recover_ato_from_stuffed_logs():
    raw = [
        _raw_event("sim_swap", 1290, phone_last4="1234", via="support"),
        _raw_event("password_reset", 1295, device_id="dev-attacker", ip="203.0.113.9", via="support"),
        _raw_event("device_enroll", 1300, device_id="dev-attacker"),
        _raw_event("login", 1305, device_id="dev-attacker", city="Lagos"),
        _raw_event("beneficiary_add", 1310, beneficiary_id="B-9001"),
        # an old event outside the 24h window must not count
        _raw_event("sim_swap", 10, phone_last4="1234", via="support"),
    ]
    event = {
        "id": "E-pay",
        "ts": "2026-11-03T22:00:00Z",
        "account_id": "A-1001",
        "amount": 200.0,
        "device_id": "dev-attacker",
        "beneficiary_id": "B-9001",
        "beneficiary_new": True,
        "merchant_name": "Transfer to M. Carter",
        "channel_type": "p2p",
        "ip": "203.0.113.9",
        "_day": 0,
        "_minute": 1320,
    }
    dec = policy.evaluate_payment(event, ACCOUNT, evidence=[], history_txns=[], allow_history_features=True, raw_events=raw)
    names = {f.name for f in dec.factors if f.weight > 0}
    assert dec.action == "block"
    assert {"signal:sim_swap", "signal:password_reset_anomaly", "signal:new_device_enrollment", "combo:ato_sequence"} <= names
    # without the stuffed raw log the same payment is only a weak 3 (allow)
    dec_siloed = policy.evaluate_payment(event, ACCOUNT, evidence=[], history_txns=[], allow_history_features=True)
    assert dec_siloed.action == "allow"


def test_strong_baseline_arm_runs_without_meko(tmp_path):
    settings = _settings(tmp_path)
    run = engine.run_shift({"mode": "bench", "arm": "baseline_raw", "seed": 4217, "speed_ms": 0, "reset": False}, settings)
    assert run["status"] == "complete", run.get("error")
    m = run["metrics"]
    assert m["attacks_caught"] == 9
    assert m["tokens_per_decision"] > 2400  # raw logs + playbook are stuffed into every prompt
    assert m["patterns_learned"] == 0  # no curator without Meko
