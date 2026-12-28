"""Raven's risk policy: one rule table, evaluated over whatever context an agent has.

The same scoring code runs for both benchmark arms:

- shared-memory arm  → the payment agent's "briefing" contains what Meko retrieved
  (risk signals written by the other channel agents, confirmed patterns and playbooks).
- siloed arm         → no shared memory: the same agent sees only the payment, the
  account profile and its own transaction history (stuffed into the prompt).

Every factor records its weight, a human-readable detail and the ids of the Meko
evidence it came from, so any decision can be explained and audited.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from .meko_client import Hit

POLICY_VERSION = "raven-policy-v1"
STEP_UP_AT = 4
BLOCK_AT = 8
SIGNAL_CAP = 7
# Tactical risk signals stay "hot" for 24 hours (the playbook's correlation window);
# confirmed patterns in intel are durable and have no TTL.
SIGNAL_TTL_HOURS = 24

# Weight of one verified risk signal, by signal type. Signals come from other agents
# (or from the transaction channel's own micro-burst detector) and live in shared memory.
SIGNAL_WEIGHTS: dict[str, int] = {
    "sim_swap": 2,
    "profile_change": 2,
    "password_reset_anomaly": 2,
    "password_reset": 1,
    "new_device_enrollment": 2,
    "new_device_login": 1,
    "unusual_login": 1,
    "shared_device": 2,
    "shared_beneficiary": 2,
    "new_beneficiary": 1,
    "card_testing_micro": 2,
}

SIGNAL_LABELS: dict[str, str] = {
    "sim_swap": "SIM-swap ticket on the account",
    "profile_change": "Profile / phone change via support",
    "password_reset_anomaly": "Password reset from a new device or IP",
    "password_reset": "Password reset from a recognised device",
    "new_device_enrollment": "New device enrolled on the account",
    "new_device_login": "Login from a new device",
    "unusual_login": "Login from an unusual location",
    "shared_device": "Device fingerprint seen on multiple accounts",
    "shared_beneficiary": "Beneficiary already used on another account",
    "new_beneficiary": "First-time beneficiary added",
    "card_testing_micro": "Burst of micro card-not-present transactions",
}

# Every candidate signal is gated on its `account` metadata matching the payment
# exactly, so the score threshold only filters noise. (Meko Cloud does not support
# metadata filters, so there the search score is the only gate and the caller widens
# the candidate window instead.)
MEMORY_SIGNAL_MIN = 0.05

# Signal types distinctive enough that matching a confirmed pattern / playbook on them is
# meaningful on its own (generic flags like "new beneficiary" are not).
DISTINCTIVE_SIGNALS = {"sim_swap", "profile_change", "shared_device", "shared_beneficiary", "card_testing_micro"}
# Minimum rerank/score for an intel hit (confirmed pattern or playbook) to count.
INTEL_PATTERN_MIN = 0.55
INTEL_ENTITY_MIN = 0.40

# Signal vocabulary used to check whether a confirmed pattern / playbook text is
# compatible with the signals we actually hold for this account.
_SIGNAL_TERMS: dict[str, tuple[str, ...]] = {
    "sim_swap": ("sim_swap", "sim-swap", "sim swap"),
    "profile_change": ("profile_change", "profile change", "phone number"),
    "password_reset_anomaly": ("password_reset", "password reset", "credential reset"),
    "password_reset": ("password_reset", "password reset"),
    "new_device_enrollment": ("new_device", "new device", "device enrolment", "device enrollment"),
    "new_device_login": ("new_device", "new device"),
    "shared_device": ("shared_device", "shared device", "device farm", "device-farm", "shared infrastructure"),
    "shared_beneficiary": ("shared_beneficiary", "beneficiary", "mule"),
    "new_beneficiary": ("new_beneficiary", "new beneficiary", "first-time beneficiary", "beneficiary"),
    "card_testing_micro": ("card_testing", "card testing", "micro-transaction", "micro transaction", "card_testing_micro"),
    "unusual_login": ("unusual_login", "unusual location", "unusual login"),
}


@dataclass
class Factor:
    name: str
    label: str
    weight: int
    detail: str
    source: str  # "signal" | "combo" | "intel" | "payment" | "history"
    evidence_ids: list[str] = field(default_factory=list)
    evidence_agents: list[str] = field(default_factory=list)
    evidence_scores: list[float] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Decision:
    action: str  # allow | step_up | block
    score: int
    signal_score: int
    factors: list[Factor]
    policy_version: str = POLICY_VERSION
    step_up_at: int = STEP_UP_AT
    block_at: int = BLOCK_AT
    risk_band: str = "low"
    summary: str = ""
    reasoning: str = ""

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "score": self.score,
            "signal_score": self.signal_score,
            "risk_band": self.risk_band,
            "policy_version": self.policy_version,
            "step_up_at": self.step_up_at,
            "block_at": self.block_at,
            "summary": self.summary,
            "reasoning": self.reasoning,
            "factors": [f.to_dict() for f in self.factors],
        }


def estimate_tokens(text: str) -> int:
    """Deterministic context-token estimate used identically for both arms (~4 chars/token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def signal_types_of(hit: Hit) -> list[str]:
    meta = hit.metadata or {}
    types = meta.get("signal_types")
    if isinstance(types, list) and types:
        return [str(t) for t in types]
    st = meta.get("signal_type")
    if isinstance(st, str) and st:
        return [st]
    return []


def _pattern_terms_match(text_lower: str, signals: set[str]) -> bool:
    """True when a confirmed-pattern / playbook text is compatible with the signals held.

    Requires at least one *distinctive* signal (SIM swap, profile change, shared device,
    shared beneficiary or card-testing burst) whose term appears in the text; otherwise a
    routine first-time-beneficiary payment would appear to "match" every ATO pattern.
    """
    if not (signals & DISTINCTIVE_SIGNALS):
        return False
    for st in signals & DISTINCTIVE_SIGNALS:
        for term in _SIGNAL_TERMS.get(st, ()):
            if term in text_lower:
                return True
    return False


def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def _ordered_signals(signals: set[str]) -> list[str]:
    order = list(SIGNAL_WEIGHTS)
    return sorted(signals, key=lambda s: (-SIGNAL_WEIGHTS.get(s, 0), order.index(s) if s in order else 99))


def event_minute(event: dict) -> int:
    """Simulator _minute already includes the day offset."""
    if "_minute" in event:
        return int(event["_minute"])
    return int(event.get("_day", 0)) * 1440 + int(event.get("minute_of_day", 0))


def _raw_event_signals(event: dict, account: dict, raw_events: list[dict]) -> list[Hit]:
    """Derive the same risk-signal vocabulary from stuffed raw channel events (last 24 h).

    Used by the `baseline_raw` ablation: the payment agent is handed the account's raw
    login/device/support/payment events (context stuffing) instead of shared memory. It can
    see this account's own signals, but not other accounts' signals, shared devices or
    beneficiaries, prior incidents or anything learned by a curator.
    """
    acct = account["account_id"]
    usual_dev = (account.get("usual_device") or {}).get("device_id") or ""
    home_city = account.get("city")
    ev_min = event_minute(event)
    derived: list[Hit] = []
    seen: set[str] = set()

    def add(st: str, src: dict, note: str) -> None:
        if st in seen:
            return
        seen.add(st)
        derived.append(
            Hit(
                source="memory",
                id=f"raw-{st}-{src.get('id') or src.get('ts')}",
                text=f"RAW {st} — {note}",
                score=0.9,
                metadata={
                    "type": "risk_signal",
                    "account": acct,
                    "signal_types": [st],
                    "ts": src.get("ts"),
                    "agent": "raw_log",
                },
                agent="raw_log",
                datapack="signals",
            )
        )

    for e in raw_events or []:
        t_min = event_minute(e)
        if "_minute" not in e and "minute_of_day" not in e:
            continue
        age = ev_min - t_min
        if not (0 <= age <= 24 * 60):
            continue
        et = e.get("type")
        if et == "sim_swap":
            add("sim_swap", e, f"SIM-swap ticket on {acct} ({e.get('ts')})")
        elif et == "profile_change":
            add("profile_change", e, f"profile change via {e.get('via')} on {acct} ({e.get('ts')})")
        elif et == "password_reset":
            anomaly = e.get("device_id") != usual_dev or e.get("ip") != account.get("home_ip")
            add(
                "password_reset_anomaly" if anomaly else "password_reset",
                e,
                f"password reset from device {e.get('device_id')} on {acct} ({e.get('ts')})",
            )
        elif et == "device_enroll":
            if e.get("device_id") != usual_dev:
                add("new_device_enrollment", e, f"device {e.get('device_id')} enrolled on {acct} ({e.get('ts')})")
        elif et == "login":
            if e.get("device_id") != usual_dev:
                add("new_device_login", e, f"login from new device {e.get('device_id')} on {acct} ({e.get('ts')})")
            if e.get("city") and e.get("city") != home_city:
                add("unusual_login", e, f"login from {e.get('city')} on {acct} ({e.get('ts')})")
        elif et == "beneficiary_add":
            add("new_beneficiary", e, f"first-time beneficiary {e.get('beneficiary_id')} added on {acct} ({e.get('ts')})")
    return derived


def is_curated_pattern(hit: Hit) -> bool:
    """Recognize a curator case without removing seeded incidents or playbooks."""
    return hit.datapack == "intel" and bool(
        re.match(r"CONFIRMED PATTERN [A-Z0-9-]+ \(case CASE-", hit.text.strip(), re.I)
    )


def evaluate_payment(
    event: dict,
    account: dict,
    evidence: list[Hit] | None = None,
    history_txns: list[dict] | None = None,
    allow_history_features: bool = False,
    raw_events: list[dict] | None = None,
) -> Decision:
    """Score one payment decision from the context the agent holds.

    `evidence` are Meko hits (shared-memory arm); `history_txns` is the agent's own
    stuffed transaction history (both arms; only the siloed arm relies on it for
    micro-burst detection).
    """
    evidence = evidence or []
    history_txns = history_txns or []
    factors: list[Factor] = []
    acct = event["account_id"]
    amount = float(event.get("amount") or 0.0)
    avg = float(account.get("avg_txn") or 50.0)
    usual_dev = ((account.get("usual_device") or {}).get("device_id")) or ""

    # ------------------------------------------------------------ shared signals
    event_ts = _parse_ts(event.get("ts"))
    by_type: dict[str, list[Hit]] = {}
    stale_types: set[str] = set()
    for h in evidence:
        if h.source != "memory" or h.datapack != "signals":
            continue
        meta = h.metadata or {}
        if meta.get("type") != "risk_signal":
            continue
        if meta.get("account") != acct:
            continue
        if h.score < MEMORY_SIGNAL_MIN:
            continue
        types_h = [st for st in signal_types_of(h) if st in SIGNAL_WEIGHTS]
        if not types_h:
            continue
        sig_ts = _parse_ts(meta.get("ts") or meta.get("created_at"))
        if not event_ts or not sig_ts or sig_ts > event_ts:
            continue
        if (event_ts - sig_ts).total_seconds() > SIGNAL_TTL_HOURS * 3600:
            stale_types.update(types_h)
            continue
        for st in types_h:
            by_type.setdefault(st, []).append(h)

    if raw_events:
        # Strong-baseline ablation: signals derived from this account's stuffed raw events.
        for h in _raw_event_signals(event, account, raw_events):
            for st in signal_types_of(h):
                if st in SIGNAL_WEIGHTS:
                    by_type.setdefault(st, []).append(h)

    signal_sum = 0
    for st in _ordered_signals(set(by_type)):
        hits_ = by_type[st]
        w = SIGNAL_WEIGHTS[st]
        signal_sum += w
        factors.append(
            Factor(
                name=f"signal:{st}",
                label=SIGNAL_LABELS.get(st, st),
                weight=w,
                source="signal",
                detail=(
                    f"{len(hits_)} shared signal(s) about {acct} from "
                    f"{', '.join(sorted({(h.agent or 'agent') for h in hits_}))}: "
                    f"\"{hits_[0].text[:180]}\""
                ),
                evidence_ids=[h.id for h in hits_],
                evidence_agents=[h.agent or "" for h in hits_],
                evidence_scores=[round(h.score, 3) for h in hits_],
            )
        )
    stale_signals = stale_types - set(by_type)
    if stale_signals:
        factors.append(
            Factor(
                name="signal:expired",
                label="Expired signals ignored (older than 24h)",
                weight=0,
                source="signal",
                detail=f"signals older than {SIGNAL_TTL_HOURS}h not scored: {', '.join(sorted(stale_signals))}",
            )
        )
    signal_score = min(SIGNAL_CAP, signal_sum)
    if signal_sum > SIGNAL_CAP:
        factors.append(
            Factor(
                name="signal:cap",
                label="Shared-signal weight cap",
                weight=-(signal_sum - SIGNAL_CAP),
                source="signal",
                detail=f"Signal weight {signal_sum} capped at {SIGNAL_CAP}",
            )
        )

    held_signals = set(by_type)

    # ------------------------------------------------------------ pattern combos
    ids_by_type = lambda *types: [h.id for t in types for h in by_type.get(t, [])]

    if (
        (held_signals & {"sim_swap", "profile_change"})
        and (held_signals & {"password_reset_anomaly", "password_reset"})
        and (held_signals & {"new_device_enrollment", "new_device_login"})
        and ("new_beneficiary" in held_signals or bool(event.get("beneficiary_new")))
    ):
        factors.append(
            Factor(
                name="combo:ato_sequence",
                label="Complete account-takeover sequence",
                weight=3,
                source="combo",
                detail="Support change / reset → new device → first-time beneficiary all present on this account",
                evidence_ids=ids_by_type(
                    "sim_swap", "profile_change", "password_reset_anomaly", "password_reset",
                    "new_device_enrollment", "new_device_login", "new_beneficiary",
                )[:8],
            )
        )
    if "shared_device" in held_signals:
        factors.append(
            Factor(
                name="combo:device_farm",
                label="Device-farm pattern",
                weight=3,
                source="combo",
                detail="One device fingerprint in use across multiple accounts",
                evidence_ids=ids_by_type("shared_device"),
            )
        )
    if "card_testing_micro" in held_signals:
        factors.append(
            Factor(
                name="combo:card_testing",
                label="Card-testing pattern",
                weight=3,
                source="combo",
                detail="Micro-transaction burst on a card followed by a card-not-present purchase",
                evidence_ids=ids_by_type("card_testing_micro"),
            )
        )
    if "shared_beneficiary" in held_signals and ("new_beneficiary" in held_signals or event.get("beneficiary_new")):
        factors.append(
            Factor(
                name="combo:shared_beneficiary",
                label="Shared mule beneficiary",
                weight=2,
                source="combo",
                detail="Beneficiary on this payment was already used on another account",
                evidence_ids=ids_by_type("shared_beneficiary", "new_beneficiary"),
            )
        )

    # ------------------------------------------------------------ intel (confirmed patterns / playbooks)
    # A victim's account ID in the case narrative is not attacker infrastructure.
    entities = [e for e in (event.get("device_id"), event.get("beneficiary_id"), event.get("ip")) if e]
    patterns_seen: set[str] = set()
    known_entity_added = False
    intel_texts: list[str] = []
    for h in evidence:
        if h.datapack != "intel" or h.source not in ("memory", "knowledge"):
            continue
        if h.score < INTEL_PATTERN_MIN:
            continue
        text = (h.text or "").strip()
        if not text:
            continue
        low = text.lower()
        intel_texts.append(text)
        # Only memories/chunks that *are* a confirmed pattern count as one. A playbook chunk
        # that merely mentions the phrase "confirmed pattern" is handled as a playbook rule.
        m_pat0 = re.match(r"confirmed pattern ([a-z0-9\-]+)", low)
        is_confirmed = bool(m_pat0)
        # Match complete indicators in the curator's Entities field only.
        indicators = low.partition("entities:")[2].split(". ", 1)[0].rstrip(".")
        known = {item.strip() for item in indicators.split(",")}
        matched_entities = [str(e) for e in entities if str(e).lower() in known]
        # only credit a confirmed pattern when the distinctive signals it describes are held
        if is_confirmed and not _pattern_terms_match(low, held_signals) and not matched_entities:
            continue
        if is_confirmed and matched_entities and h.score >= INTEL_ENTITY_MIN and not known_entity_added:
            known_entity_added = True
            factors.append(
                Factor(
                    name="intel:known_entity",
                    label="Known attacker entity in confirmed pattern",
                    weight=3,
                    source="intel",
                    detail=f"Entity {', '.join(matched_entities[:3])} appears in a confirmed pattern (\"{text[:120]}\")",
                    evidence_ids=[h.id],
                    evidence_agents=["raven-intel"],
                    evidence_scores=[round(h.score, 3)],
                )
            )
        elif is_confirmed and _pattern_terms_match(low, held_signals):
            pat = m_pat0.group(1).upper()
            if pat not in patterns_seen and len(patterns_seen) < 2:
                patterns_seen.add(pat)
                factors.append(
                    Factor(
                        name="intel:pattern_match",
                        label="Confirmed pattern match",
                        weight=2,
                        source="intel",
                        detail=f"Signals on {acct} match CONFIRMED PATTERN {pat}",
                        evidence_ids=[h.id],
                        evidence_agents=["raven-intel"],
                        evidence_scores=[round(h.score, 3)],
                    )
                )
        elif (not is_confirmed) and _pattern_terms_match(low, held_signals):
            # a playbook rule relevant to the signals we hold: +1 once
            if "intel:playbook_rule" not in {f.name for f in factors}:
                factors.append(
                    Factor(
                        name="intel:playbook_rule",
                        label="Fraud playbook rule matched",
                        weight=1,
                        source="intel",
                        detail=f"Playbook guidance: \"{text[:120]}\"",
                        evidence_ids=[h.id],
                        evidence_agents=["raven-intel"],
                        evidence_scores=[round(h.score, 3)],
                    )
                )

    # ------------------------------------------------------------ payment properties (visible in both arms)
    if amount > avg * 2.8:
        factors.append(
            Factor(
                name="payment:amount_anomaly",
                label="Amount unusual for this account",
                weight=1,
                source="payment",
                detail=f"${amount:,.2f} vs average ${avg:,.2f}",
            )
        )
    if usual_dev and event.get("device_id") != usual_dev:
        factors.append(
            Factor(
                name="payment:new_device",
                label="Payment made from a device that is not the account's usual device",
                weight=1,
                source="payment",
                detail=f"device {event.get('device_id')} vs usual {usual_dev}",
            )
        )
    if event.get("beneficiary_new"):
        factors.append(
            Factor(
                name="payment:new_beneficiary",
                label="First-time beneficiary",
                weight=1,
                source="payment",
                detail=f"beneficiary {event.get('beneficiary_id')} added recently",
            )
        )
    if amount >= max(2500.0, avg * 4.0):
        factors.append(
            Factor(
                name="payment:very_large",
                label="Very large payment for this account",
                weight=2,
                source="payment",
                detail=f"${amount:,.2f} is at least 4× the account average",
            )
        )

    # ------------------------------------------------------------ siloed history features (no shared memory)
    if allow_history_features and history_txns:
        dev = event.get("device_id")
        ev_min = event_minute(event)
        micro = 0
        for t in history_txns:
            if t.get("device_id") != dev:
                continue
            if float(t.get("amount") or 0) > 5.0:
                continue
            t_min = event_minute(t)
            if 0 <= ev_min - t_min <= 24 * 60:
                micro += 1
        if micro >= 2:
            factors.append(
                Factor(
                    name="history:micro_burst",
                    label="Micro-transaction burst on this device",
                    weight=2,
                    source="history",
                    detail=f"{micro} sub-$5 card-not-present transactions on {dev} in the last 24h (from the agent's own transaction history)",
                )
            )

    score = signal_score + sum(f.weight for f in factors if f.source not in ("signal",))
    score = max(0, score)
    if score >= BLOCK_AT:
        action, band = "block", "critical"
    elif score >= STEP_UP_AT:
        action, band = "step_up", "elevated"
    else:
        action, band = "allow", "low"

    summary = _summary(action, score, factors)
    reasoning = _reasoning(acct, event, action, score, factors)
    return Decision(
        action=action,
        score=score,
        signal_score=signal_score,
        factors=factors,
        risk_band=band,
        summary=summary,
        reasoning=reasoning,
    )


def _summary(action: str, score: int, factors: list[Factor]) -> str:
    if action == "allow":
        if score == 0:
            return f"ALLOW (score 0/{STEP_UP_AT}) — no risk factors"
        return f"ALLOW (score {score}/{STEP_UP_AT}) — below step-up threshold"
    top = [f.label for f in sorted(factors, key=lambda f: -f.weight) if f.weight > 0][:4]
    verb = "BLOCK" if action == "block" else "STEP-UP"
    return f"{verb} (score {score}, thresholds {STEP_UP_AT}/{BLOCK_AT}) — " + "; ".join(top)


def _reasoning(acct: str, event: dict, action: str, score: int, factors: list[Factor]) -> str:
    lines = [
        f"Payment on {acct}: ${float(event.get('amount') or 0):,.2f} to "
        f"{event.get('merchant_name') or event.get('category') or 'merchant'} "
        f"(beneficiary {event.get('beneficiary_id') or 'n/a'}, device {event.get('device_id')}).",
        f"Risk score {score} → {action.upper()} (step-up at {STEP_UP_AT}, block at {BLOCK_AT}).",
    ]
    if factors:
        lines.append("Factors:")
        for f in factors:
            if f.weight == 0:
                continue
            sign = "+" if f.weight > 0 else ""
            lines.append(f"  • [{f.source}] {f.label} ({sign}{f.weight}) — {f.detail}")
    else:
        lines.append("No supporting risk factors in the agent's context.")
    if action == "step_up":
        lines.append("Next: challenge the customer (push approval / OTP) before releasing funds.")
    elif action == "block":
        lines.append("Next: block the payment, open a case, notify the customer and attach the evidence bundle.")
    return "\n".join(lines)


def decision_public(d: Decision) -> dict[str, Any]:
    return d.to_dict()
