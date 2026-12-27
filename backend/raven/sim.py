"""Synthetic event-stream generator for Raven.

Produces a deterministic bank world (accounts, devices, merchants) and an event stream
of logins, device enrolments, support requests, beneficiaries and transactions. Planted
takeover campaigns unfold across channels over ~10 simulated days, surrounded by benign
activity and look-alikes (legit phone upgrades, password resets, rent transfers, travel,
big purchases) so that "flag everything" loses.

Ground truth lives under each event's `gt` key and is never shown to an agent. The
engine uses it only for scoring the run and for resolving what happens after a step-up
challenge (an attacker fails it, a real customer passes).
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone

START = datetime(2026, 11, 2, 0, 0, 0, tzinfo=timezone.utc)  # Monday, Day 1
DAYS = 10

CITIES = [
    ("Austin", "198.51.100."),
    ("Seattle", "198.51.101."),
    ("Chicago", "198.51.102."),
    ("Atlanta", "198.51.103."),
    ("Denver", "198.51.104."),
]

MERCHANTS = [
    ("M-1001", "Harvest Market", "grocery"),
    ("M-1002", "Blue Bottle Cafe", "dining"),
    ("M-1003", "Volt Electronics", "electronics"),
    ("M-1004", "Skyway Travel", "travel"),
    ("M-1005", "Gas & Go", "fuel"),
    ("M-1006", "Pixel Games", "digital"),
    ("M-1007", "GiftHub", "gift_cards"),
    ("M-1008", "Northwind Utilities", "utilities"),
    ("M-1009", "City Transit", "transit"),
    ("M-1010", "Lumen Streaming", "digital"),
    ("M-1011", "Greenleaf Pharmacy", "pharmacy"),
    ("M-1012", "Summit Fitness", "fitness"),
    ("M-1013", "Aurora Home", "retail"),
]
MERCHANT_BY_ID = {m[0]: m for m in MERCHANTS}
CASH_OUT_MERCHANTS = ["M-1003", "M-1007"]  # electronics, gift cards

FIRST_NAMES = [
    "Maya", "Daniel", "Priya", "Ethan", "Sofia", "Marcus", "Lena", "Omar", "Grace", "Noah",
    "Ivy", "Ravi", "Elena", "Samuel", "Nora", "Kai", "Amara", "Leo", "Tara", "Owen",
    "Zara", "Felix", "Hana", "Diego", "Aisha", "Miles", "Ruth", "Jonah", "Cora", "Eli",
]
LAST_NAMES = [
    "Whitfield", "Okafor", "Sharma", "Lindqvist", "Marquez", "Chen", "Brennan", "Hassan",
    "Kowalski", "Rivera", "Tanaka", "Iyer", "Novak", "Boone", "Adeyemi", "Keller", "Mercer",
    "Osei", "Vargas", "Fischer", "Dlamini", "Petrov", "Quinn", "Silva", "Rahman", "Vega",
]

DEVICE_MODELS = ["iPhone 15", "Pixel 8", "Galaxy S24", "iPhone 14", "Moto G84"]
ATTACKER_DEVICE_MODELS = ["Unknown Android", "iPhone 15", "Pixel 8", "Redmi Note 12"]

SUPPORT_TOPICS = ["sim_swap", "profile_change", "lost_device", "general"]


def _hexid(rng: random.Random, n: int = 6) -> str:
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


def _round2(x: float) -> float:
    return round(float(x), 2)


def _ts(day: int, minute_of_day: int) -> str:
    dt = START + timedelta(days=day, minutes=int(minute_of_day))
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class _Builder:
    def __init__(self, seed: int, profile: str = "bench"):
        self.rng = random.Random(seed)
        self.seed = seed
        self.profile = profile
        self.seq = 0
        self.events: list[dict] = []
        self.accounts: dict[str, dict] = {}
        self.campaigns: list[dict] = []
        self.case_seq = 0

    # ------------------------------------------------------------------ builders
    def _event(self, *, day: int, minute: int, etype: str, channel: str, account: str,
               gt: dict | None = None, **fields) -> dict:
        self.seq += 1
        tod = minute % 1440  # callers pass either time-of-day or total minutes
        ev = {
            "_seq": self.seq,
            "day": day + 1,
            "_day": day,
            "_minute": day * 1440 + tod,
            "minute_of_day": tod,
            "type": etype,
            "channel": channel,
            "account_id": account,
            "gt": gt,
        }
        ev.update(fields)
        self.events.append(ev)
        return ev

    def _gt(self, campaign: str, victim: str, stage: str, step: int, total: int,
            case_id: str | None = None) -> dict:
        return {
            "is_fraud": True,
            "campaign": campaign,
            "victim": victim,
            "stage": stage,
            "step_index": step,
            "steps_total": total,
            "case_id": case_id,
        }

    # ------------------------------------------------------------------ world
    def build_world(self, n_accounts: int = 24, n_high: int = 5) -> None:
        rng = self.rng
        ids_pool = [f"A-{1001 + i}" for i in range(48)]
        chosen = sorted(rng.sample(ids_pool, n_accounts))
        high_idx = set(rng.sample(range(n_accounts), n_high))
        names: list[tuple[str, str]] = []
        while len(names) < n_accounts:
            pair = (rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES))
            if pair not in names:
                names.append(pair)
        for i, acct in enumerate(chosen):
            city, ip_prefix = CITIES[i % len(CITIES)]
            high = i in high_idx
            avg = rng.uniform(160, 520) if high else rng.uniform(28, 115)
            usual_merchants = [m[0] for m in rng.sample(MERCHANTS[:12], 4)]
            dev_model = rng.choice(DEVICE_MODELS)
            self.accounts[acct] = {
                "account_id": acct,
                "holder": f"{names[i][0]} {names[i][1]}",
                "city": city,
                "home_ip": f"{ip_prefix}{rng.randint(10, 240)}",
                "phone_last4": f"{rng.randint(1000, 9999)}",
                "usual_device": {
                    "device_id": f"dev-{_hexid(rng)}",
                    "model": dev_model,
                    "os": "iOS 18.2" if dev_model.startswith("iPhone") else "Android 15",
                },
                "avg_txn": _round2(avg),
                "usual_merchants": usual_merchants,
                "opened_days_ago": rng.randint(180, 2400),
                "balance_band": "high" if high else "standard",
                "risk_tier": "standard",
            }

    # ------------------------------------------------------------------ background
    def _normal_login(self, acct: str, day: int, minute: int) -> None:
        rng = self.rng
        a = self.accounts[acct]
        self._event(
            day=day, minute=minute, etype="login", channel="login", account=acct,
            device_id=a["usual_device"]["device_id"], ip=a["home_ip"], city=a["city"],
            method=rng.choice(["password", "password", "passkey"]),
            mfa=rng.choice(["totp", "sms", "totp"]), app=rng.choice(["mobile", "web"]),
            success=True,
        )

    def _normal_txn(self, acct: str, day: int, minute: int) -> None:
        rng = self.rng
        a = self.accounts[acct]
        merchant_id = rng.choice(a["usual_merchants"])
        m = MERCHANT_BY_ID[merchant_id]
        amount = a["avg_txn"] * math.exp(rng.gauss(0, 0.5))
        amount = max(2.5, min(amount, a["avg_txn"] * 3.2))
        if m[2] in ("utilities", "fitness", "digital"):
            amount = min(amount, 140.0)
        amount = _round2(amount)
        channel = rng.choices(["card", "ach"], weights=[0.93, 0.07])[0]
        requires = amount >= 250
        self._event(
            day=day, minute=minute, etype="transaction", channel="payment", account=acct,
            amount=amount, merchant_id=merchant_id, merchant_name=m[1], category=m[2],
            channel_type=channel, direction="out",
            device_id=a["usual_device"]["device_id"], ip=a["home_ip"], city=a["city"],
            beneficiary_id=None, beneficiary_new=False, requires_decision=requires,
        )

    def build_background(self) -> None:
        rng = self.rng
        day_minutes = 1440
        for acct in self.accounts:
            for day in range(DAYS):
                # 1-3 routine logins, weighted morning / evening
                n_logins = rng.choices([1, 2, 3], weights=[0.25, 0.5, 0.25])[0]
                used: set[int] = set()
                for _ in range(n_logins):
                    window = rng.choice([(360, 660), (1020, 1350), (600, 1000)])
                    minute = rng.randint(*window)
                    if minute in used:
                        minute = min(1439, minute + rng.randint(5, 40))
                    used.add(minute)
                    self._normal_login(acct, day, minute)
                # 1-3 routine transactions
                n_txn = rng.choices([1, 2, 3], weights=[0.3, 0.45, 0.25])[0]
                for _ in range(n_txn):
                    self._normal_txn(acct, day, rng.randint(330, 1380))
        # a few general support tickets for stream realism
        accts = list(self.accounts)
        for _ in range(10):
            acct = rng.choice(accts)
            self._event(
                day=rng.randint(0, DAYS - 1), minute=rng.randint(480, 1200),
                etype="support_ticket", channel="support", account=acct, topic="general",
                via=rng.choice(["chat", "phone", "email"]),
                text=rng.choice([
                    "Question about this month's statement fee.",
                    "Card was declined abroad, asking for a travel note.",
                    "How do I download my monthly statements?",
                    "Requesting a replacement debit card (not lost).",
                    "Question about direct deposit timing.",
                ]),
            )

    # ------------------------------------------------------------------ look-alikes
    def build_lookalikes(self, taken: set[str]) -> None:
        rng = self.rng
        pool = [a for a in self.accounts if a not in taken]

        def pick() -> str:
            a = rng.choice(pool)
            pool.remove(a)
            taken.add(a)
            return a

        # legit phone upgrade: enrolment + login (+ one large purchase for one of them)
        for i in range(2):
            if not pool:
                break
            acct = pick()
            a = self.accounts[acct]
            day = rng.randint(1, 7)
            dev = f"dev-{_hexid(rng)}"
            model = rng.choice(DEVICE_MODELS)
            self._event(day=day, minute=600, etype="device_enroll", channel="device", account=acct,
                        device_id=dev, model=model, os="iOS 18.2", ip=a["home_ip"], city=a["city"])
            self._event(day=day, minute=605, etype="login", channel="login", account=acct,
                        device_id=dev, ip=a["home_ip"], city=a["city"], method="password",
                        mfa="totp", app="mobile", success=True)
            if i == 0:
                m = MERCHANT_BY_ID["M-1003"]
                amount = _round2(min(900.0, a["avg_txn"] * 4.2))
                self._event(day=day, minute=980, etype="transaction", channel="payment",
                            account=acct, amount=amount, merchant_id=m[0], merchant_name=m[1],
                            category=m[2], channel_type="card", direction="out",
                            device_id=dev, ip=a["home_ip"], city=a["city"],
                            beneficiary_id=None, beneficiary_new=False,
                            requires_decision=amount >= 250)

        # legit password resets from the usual device
        for _ in range(3):
            if not pool:
                break
            acct = pick()
            a = self.accounts[acct]
            day = rng.randint(0, DAYS - 1)
            self._event(day=day, minute=rng.randint(500, 1100), etype="password_reset",
                        channel="login", account=acct, via=rng.choice(["web", "app"]),
                        device_id=a["usual_device"]["device_id"], ip=a["home_ip"],
                        city=a["city"])

        # legit new beneficiary + rent/family P2P (from the usual device)
        for _ in range(3):
            if not pool:
                break
            acct = pick()
            a = self.accounts[acct]
            day = rng.randint(0, 7)
            ben = f"B-{rng.randint(3000, 8999)}"
            bname = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            self._event(day=day, minute=720, etype="beneficiary_add", channel="payment",
                        account=acct, beneficiary_id=ben, beneficiary_name=bname,
                        bank=rng.choice(["First Mutual", "Civic Credit Union", "Harbor Bank"]))
            amount = _round2(min(a["avg_txn"] * rng.uniform(4.5, 8.0), 1200.0))
            self._event(day=day, minute=760, etype="transaction", channel="payment",
                        account=acct, amount=amount, merchant_id=None,
                        merchant_name=f"Transfer to {bname}", category="p2p",
                        channel_type="p2p", direction="out",
                        device_id=a["usual_device"]["device_id"], ip=a["home_ip"],
                        city=a["city"], beneficiary_id=ben, beneficiary_new=True,
                        requires_decision=True)

        # legit SIM swap (phone upgrade) without a large payment
        if pool:
            acct = pick()
            a = self.accounts[acct]
            day = rng.randint(1, 7)
            dev = f"dev-{_hexid(rng)}"
            self._event(day=day, minute=540, etype="sim_swap", channel="support", account=acct,
                        phone_last4=a["phone_last4"], carrier="Northline Mobile",
                        via="support", ticket_text="Customer upgrading handset; requested SIM swap.")
            self._event(day=day, minute=610, etype="device_enroll", channel="device", account=acct,
                        device_id=dev, model=rng.choice(DEVICE_MODELS), os="Android 15",
                        ip=a["home_ip"], city=a["city"])
            self._event(day=day, minute=615, etype="login", channel="login", account=acct,
                        device_id=dev, ip=a["home_ip"], city=a["city"], method="password",
                        mfa="sms", app="mobile", success=True)

        # legitimate travel: new-city login from the usual device
        for _ in range(2):
            if not pool:
                break
            acct = pick()
            a = self.accounts[acct]
            day = rng.randint(1, 8)
            city, prefix = rng.choice([c for c in CITIES if c[0] != a["city"]])
            ip = f"{prefix}{rng.randint(10, 240)}"
            self._event(day=day, minute=700, etype="login", channel="login", account=acct,
                        device_id=a["usual_device"]["device_id"], ip=ip, city=city,
                        method="passkey", mfa="totp", app="mobile", success=True)
            m = MERCHANT_BY_ID["M-1004"]
            amount = _round2(min(a["avg_txn"] * 2.2, 480.0))
            self._event(day=day, minute=830, etype="transaction", channel="payment", account=acct,
                        amount=amount, merchant_id=m[0], merchant_name=m[1], category="travel",
                        channel_type="card", direction="out",
                        device_id=a["usual_device"]["device_id"], ip=ip, city=city,
                        beneficiary_id=None, beneficiary_new=False,
                        requires_decision=amount >= 250)

        # benign big purchases on the usual device (anomaly pressure for the baseline)
        for _ in range(7):
            if not pool:
                break
            acct = pick()
            a = self.accounts[acct]
            day = rng.randint(0, DAYS - 1)
            m = MERCHANT_BY_ID[rng.choice(["M-1003", "M-1004", "M-1013"])]
            amount = _round2(min(a["avg_txn"] * rng.uniform(3.0, 5.5), 3400.0))
            self._event(day=day, minute=rng.randint(700, 1300), etype="transaction",
                        channel="payment", account=acct, amount=amount, merchant_id=m[0],
                        merchant_name=m[1], category=m[2], channel_type="card",
                        direction="out", device_id=a["usual_device"]["device_id"],
                        ip=a["home_ip"], city=a["city"], beneficiary_id=None,
                        beneficiary_new=False, requires_decision=amount >= 250)

    # ------------------------------------------------------------------ campaigns
    def _attacker_infra(self, rng: random.Random) -> dict:
        return {
            "device_id": f"dev-{_hexid(rng)}",
            "device_model": rng.choice(ATTACKER_DEVICE_MODELS),
            "ip": f"203.0.113.{rng.randint(10, 240)}",
            "city": rng.choice(["Lagos", "Kyiv", "Manila", "Bucharest", "Karachi"]),
            "beneficiary_id": f"B-{rng.randint(9000, 9899)}",
            "beneficiary_name": f"{rng.choice(['M.', 'A.', 'J.', 'D.'])} {rng.choice(LAST_NAMES)}",
            "bank": rng.choice(["Meridian Bank", "Union Trust", "Commonwealth Savings"]),
        }

    def _pick_victims(self, pool: list[str], n: int) -> list[str]:
        chosen = self.rng.sample(pool, n)
        for c in chosen:
            pool.remove(c)
        return chosen

    def _cam_ato_simswap(self, campaign: str, day: int, victims: list[str], infra: dict,
                         *, reuse_beneficiary: bool = False, hour: int = 21) -> None:
        rng = self.rng
        for acct in victims:
            a = self.accounts[acct]
            steps = [
                ("sim_swap", "support", "SIM swap requested on the support line"),
                ("password_reset", "login", "Password reset from a new device"),
                ("device_enroll", "device", "New device enrolment"),
                ("login", "login", "Login from the new device"),
                ("beneficiary_add", "payment", "New beneficiary added"),
                ("transaction", "payment", "Small P2P probe transfer"),
                ("transaction", "payment", "P2P drain transfer"),
            ]
            total = len(steps)
            t = day * 1440 + hour * 60 + rng.randint(0, 50)
            case_id = f"C-{self.seed % 1000:03d}-{len(self.campaigns) + 1:02d}"
            dev = infra["device_id"]
            ben = infra["beneficiary_id"]
            for i, (etype, channel, _label) in enumerate(steps):
                gt = self._gt(campaign, acct, self._stage(etype, i, total), i + 1, total, case_id)
                t += rng.randint(2, 9) if i < 5 else rng.randint(4, 20)
                if etype == "sim_swap":
                    self._event(day=day, minute=t, etype="sim_swap", channel="support",
                                account=acct, gt=gt, phone_last4=a["phone_last4"],
                                carrier="Northline Mobile", via="support",
                                ticket_text="Caller reports lost handset and requests SIM swap.")
                elif etype == "password_reset":
                    self._event(day=day, minute=t, etype="password_reset", channel="login",
                                account=acct, gt=gt, via="support", device_id=dev,
                                ip=infra["ip"], city=infra["city"])
                elif etype == "device_enroll":
                    self._event(day=day, minute=t, etype="device_enroll", channel="device",
                                account=acct, gt=gt, device_id=dev, model=infra["device_model"],
                                os="Android 15", ip=infra["ip"], city=infra["city"])
                elif etype == "login":
                    self._event(day=day, minute=t, etype="login", channel="login", account=acct,
                                gt=gt, device_id=dev, ip=infra["ip"], city=infra["city"],
                                method="password", mfa="sms", app="mobile", success=True)
                elif etype == "beneficiary_add":
                    self._event(day=day, minute=t, etype="beneficiary_add", channel="payment",
                                account=acct, gt=gt, beneficiary_id=ben,
                                beneficiary_name=infra["beneficiary_name"], bank=infra["bank"])
                elif etype == "transaction" and i == total - 2:
                    amount = _round2(rng.uniform(45, 95))
                    self._event(day=day, minute=t, etype="transaction", channel="payment",
                                account=acct, gt=gt, amount=amount, merchant_id=None,
                                merchant_name=f"Transfer to {infra['beneficiary_name']}",
                                category="p2p", channel_type="p2p", direction="out",
                                device_id=dev, ip=infra["ip"], city=infra["city"],
                                beneficiary_id=ben, beneficiary_new=True,
                                requires_decision=True)
                else:
                    # stay inside the customer's normal spend range: low-and-slow drain
                    amount = _round2(max(420.0, a["avg_txn"] * rng.uniform(1.35, 2.4)))
                    amount = min(amount, a["avg_txn"] * 2.7)
                    self._event(day=day, minute=t, etype="transaction", channel="payment",
                                account=acct, gt=gt, amount=amount, merchant_id=None,
                                merchant_name=f"Transfer to {infra['beneficiary_name']}",
                                category="p2p", channel_type="p2p", direction="out",
                                device_id=dev, ip=infra["ip"], city=infra["city"],
                                beneficiary_id=ben, beneficiary_new=True,
                                requires_decision=True)
        self.campaigns.append({
            "campaign_id": campaign, "type": "ato_simswap", "day": day + 1,
            "victims": victims, "infra": infra, "prior_pattern": "ATO-SIMSWAP",
        })

    @staticmethod
    def _stage(etype: str, i: int, total: int) -> str:
        if etype == "transaction":
            return "probe" if i == total - 2 else "drain"
        return etype

    def _cam_device_farm(self, campaign: str, day: int, victims: list[str], infra: dict,
                         hour: int = 14) -> None:
        rng = self.rng
        dev = infra["device_id"]
        base_t = day * 1440 + hour * 60
        for v_idx, acct in enumerate(victims):
            a = self.accounts[acct]
            steps = ["device_enroll", "login", "beneficiary_add", "transaction", "transaction"]
            total = len(steps)
            t = base_t + v_idx * rng.randint(25, 50)
            case_id = f"C-{self.seed % 1000:03d}-{len(self.campaigns) + 1:02d}"
            for i, etype in enumerate(steps):
                gt = self._gt(campaign, acct, self._stage(etype, i, total), i + 1, total, case_id)
                t += rng.randint(3, 10) if i < 4 else rng.randint(5, 25)
                if etype == "device_enroll":
                    self._event(day=day, minute=t, etype="device_enroll", channel="device",
                                account=acct, gt=gt, device_id=dev, model=infra["device_model"],
                                os="Android 15", ip=infra["ip"], city=infra["city"])
                elif etype == "login":
                    self._event(day=day, minute=t, etype="login", channel="login", account=acct,
                                gt=gt, device_id=dev, ip=infra["ip"], city=infra["city"],
                                method="password", mfa="sms", app="mobile", success=True)
                elif etype == "beneficiary_add":
                    self._event(day=day, minute=t, etype="beneficiary_add", channel="payment",
                                account=acct, gt=gt, beneficiary_id=infra["beneficiary_id"],
                                beneficiary_name=infra["beneficiary_name"], bank=infra["bank"])
                elif etype == "transaction" and i == total - 2:
                    amount = _round2(rng.uniform(50, 90))
                    self._event(day=day, minute=t, etype="transaction", channel="payment",
                                account=acct, gt=gt, amount=amount, merchant_id=None,
                                merchant_name=f"Transfer to {infra['beneficiary_name']}",
                                category="p2p", channel_type="p2p", direction="out",
                                device_id=dev, ip=infra["ip"], city=infra["city"],
                                beneficiary_id=infra["beneficiary_id"], beneficiary_new=True,
                                requires_decision=True)
                else:
                    amount = _round2(min(max(380.0, a["avg_txn"] * rng.uniform(1.3, 2.2)),
                                         a["avg_txn"] * 2.6))
                    self._event(day=day, minute=t, etype="transaction", channel="payment",
                                account=acct, gt=gt, amount=amount, merchant_id=None,
                                merchant_name=f"Transfer to {infra['beneficiary_name']}",
                                category="p2p", channel_type="p2p", direction="out",
                                device_id=dev, ip=infra["ip"], city=infra["city"],
                                beneficiary_id=infra["beneficiary_id"], beneficiary_new=True,
                                requires_decision=True)
        self.campaigns.append({
            "campaign_id": campaign, "type": "device_farm", "day": day + 1,
            "victims": victims, "infra": infra, "prior_pattern": None,
        })

    def _cam_support_vishing(self, campaign: str, day: int, victims: list[str], infra: dict,
                             hour: int = 16) -> None:
        rng = self.rng
        for acct in victims:
            a = self.accounts[acct]
            steps = ["profile_change", "password_reset", "device_enroll", "login",
                     "beneficiary_add", "transaction", "transaction"]
            total = len(steps)
            t = day * 1440 + hour * 60 + rng.randint(0, 40)
            case_id = f"C-{self.seed % 1000:03d}-{len(self.campaigns) + 1:02d}"
            for i, etype in enumerate(steps):
                gt = self._gt(campaign, acct, self._stage(etype, i, total), i + 1, total, case_id)
                t += rng.randint(2, 8) if i < 5 else rng.randint(5, 18)
                if etype == "profile_change":
                    self._event(day=day, minute=t, etype="profile_change", channel="support",
                                account=acct, gt=gt, field="phone",
                                new_phone_last4=f"{rng.randint(1000, 9999)}", via="phone",
                                ticket_text="Caller changed the phone number on file, says old phone is lost.")
                elif etype == "password_reset":
                    self._event(day=day, minute=t, etype="password_reset", channel="login",
                                account=acct, gt=gt, via="support", device_id=infra["device_id"],
                                ip=infra["ip"], city=infra["city"])
                elif etype == "device_enroll":
                    self._event(day=day, minute=t, etype="device_enroll", channel="device",
                                account=acct, gt=gt, device_id=infra["device_id"],
                                model=infra["device_model"], os="Android 15",
                                ip=infra["ip"], city=infra["city"])
                elif etype == "login":
                    self._event(day=day, minute=t, etype="login", channel="login", account=acct,
                                gt=gt, device_id=infra["device_id"], ip=infra["ip"],
                                city=infra["city"], method="password", mfa="sms",
                                app="mobile", success=True)
                elif etype == "beneficiary_add":
                    self._event(day=day, minute=t, etype="beneficiary_add", channel="payment",
                                account=acct, gt=gt, beneficiary_id=infra["beneficiary_id"],
                                beneficiary_name=infra["beneficiary_name"], bank=infra["bank"])
                elif etype == "transaction" and i == total - 2:
                    amount = _round2(rng.uniform(55, 95))
                    self._event(day=day, minute=t, etype="transaction", channel="payment",
                                account=acct, gt=gt, amount=amount, merchant_id=None,
                                merchant_name=f"Transfer to {infra['beneficiary_name']}",
                                category="p2p", channel_type="p2p", direction="out",
                                device_id=infra["device_id"], ip=infra["ip"], city=infra["city"],
                                beneficiary_id=infra["beneficiary_id"], beneficiary_new=True,
                                requires_decision=True)
                else:
                    amount = _round2(min(max(450.0, a["avg_txn"] * rng.uniform(1.3, 2.1)),
                                         a["avg_txn"] * 2.6))
                    self._event(day=day, minute=t, etype="transaction", channel="payment",
                                account=acct, gt=gt, amount=amount, merchant_id=None,
                                merchant_name=f"Transfer to {infra['beneficiary_name']}",
                                category="p2p", channel_type="p2p", direction="out",
                                device_id=infra["device_id"], ip=infra["ip"], city=infra["city"],
                                beneficiary_id=infra["beneficiary_id"], beneficiary_new=True,
                                requires_decision=True)
        self.campaigns.append({
            "campaign_id": campaign, "type": "support_vishing", "day": day + 1,
            "victims": victims, "infra": infra, "prior_pattern": None,
        })

    def _cam_card_testing(self, campaign: str, day: int, victims: list[str], infra: dict,
                          hour: int = 11) -> None:
        rng = self.rng
        for acct in victims:
            a = self.accounts[acct]
            m = MERCHANT_BY_ID[rng.choice(CASH_OUT_MERCHANTS)]
            n_micro = rng.randint(2, 3)
            total = n_micro + 1
            t = day * 1440 + hour * 60 + rng.randint(0, 30)
            case_id = f"C-{self.seed % 1000:03d}-{len(self.campaigns) + 1:02d}"
            for i in range(n_micro):
                gt = self._gt(campaign, acct, "card_test", i + 1, total, case_id)
                t += rng.randint(1, 4)
                amount = _round2(rng.uniform(0.79, 4.75))
                self._event(day=day, minute=t, etype="transaction", channel="payment",
                            account=acct, gt=gt, amount=amount,
                            merchant_id="M-1006", merchant_name="Pixel Games",
                            category="digital", channel_type="card", direction="out",
                            device_id=infra["device_id"], ip=infra["ip"], city=infra["city"],
                            beneficiary_id=None, beneficiary_new=False,
                            requires_decision=False)
            # cash-out, a few hours later
            t += rng.randint(120, 360)
            gt = self._gt(campaign, acct, "cash_out", total, total, case_id)
            amount = _round2(rng.uniform(620, 980))
            self._event(day=day, minute=t, etype="transaction", channel="payment", account=acct,
                        gt=gt, amount=amount, merchant_id=m[0], merchant_name=m[1],
                        category=m[2], channel_type="card", direction="out",
                        device_id=infra["device_id"], ip=infra["ip"], city=infra["city"],
                        beneficiary_id=None, beneficiary_new=False,
                        requires_decision=True)
        self.campaigns.append({
            "campaign_id": campaign, "type": "card_testing", "day": day + 1,
            "victims": victims, "infra": infra, "prior_pattern": "CARD-TESTING",
        })

    def build_campaigns(self) -> None:
        rng = self.rng
        pool = [a for a in self.accounts if self.accounts[a]["balance_band"] == "standard"]
        high_pool = [a for a in self.accounts if self.accounts[a]["balance_band"] == "high"]
        # prefer high-balance accounts for the drains, standard accounts as needed
        def take(n: int, prefer_high: bool = False) -> list[str]:
            src = high_pool if prefer_high and len(high_pool) >= n else pool
            chosen = self.rng.sample(src, n)
            for c in chosen:
                if c in pool:
                    pool.remove(c)
                if c in high_pool:
                    high_pool.remove(c)
            return chosen

        # Day 2: SIM-swap takeover (matches prior incident IR-2026-0412 in intel)
        infra_swap = self._attacker_infra(rng)
        self._cam_ato_simswap("SIMSWAP-1", 1, take(1, prefer_high=True), infra_swap)

        # Day 2: Device-farm cluster (two victims on one device, minutes apart) — novel pattern
        infra_farm = self._attacker_infra(rng)
        self._cam_device_farm("DEVICEFARM-1", 1, take(2), infra_farm)

        # Day 3: Card testing (matches prior incident IR-2026-0318)
        infra_card = self._attacker_infra(rng)
        self._cam_card_testing("CARDTEST-1", 2, take(1), infra_card)

        # Day 4: Support vishing (novel: profile change instead of SIM swap)
        infra_vish = self._attacker_infra(rng)
        self._cam_support_vishing("VISHING-1", 3, take(1), infra_vish)

        # Day 6: SIM-swap repeat, new account + new device, same pattern
        infra_swap2 = self._attacker_infra(rng)
        infra_swap2["beneficiary_id"] = infra_swap["beneficiary_id"]  # reuse of the mule beneficiary
        infra_swap2["beneficiary_name"] = infra_swap["beneficiary_name"]
        self._cam_ato_simswap("SIMSWAP-2", 5, take(1, prefer_high=True), infra_swap2)

        # Day 7: Card testing repeat
        infra_card2 = self._attacker_infra(rng)
        self._cam_card_testing("CARDTEST-2", 6, take(1), infra_card2)

        # Day 8: Device-farm repeat, reusing the same device fingerprint days later
        infra_farm_again = self._attacker_infra(rng)
        infra_farm_again["device_id"] = infra_farm["device_id"]
        self._cam_device_farm("DEVICEFARM-2", 7, take(1), infra_farm_again)

        # Day 9: Support-vishing repeat
        infra_vish2 = self._attacker_infra(rng)
        self._cam_support_vishing("VISHING-2", 8, take(1), infra_vish2)

    # ------------------------------------------------------------------ finalize
    def finalize(self) -> dict:
        self.events.sort(key=lambda e: (e["_minute"], e["_seq"]))
        out_events = []
        for idx, ev in enumerate(self.events, start=1):
            ev = dict(ev)
            ev["id"] = f"E-{idx:05d}"
            ev["ts"] = _ts(ev["_day"], ev["minute_of_day"])
            ev.pop("_seq", None)
            out_events.append(ev)
        accounts = {k: {kk: vv for kk, vv in v.items()} for k, v in self.accounts.items()}
        scenario = {
            "seed": self.seed,
            "profile": self.profile,
            "days": DAYS,
            "start": START.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "accounts": accounts,
            "events": out_events,
            "campaigns": self.campaigns,
            "stats": self._stats(out_events),
        }
        return scenario

    @staticmethod
    def _stats(events: list[dict]) -> dict:
        by_type: dict[str, int] = {}
        n_fraud = 0
        n_decisions = 0
        for e in events:
            by_type[e["type"]] = by_type.get(e["type"], 0) + 1
            if (e.get("gt") or {}).get("is_fraud"):
                n_fraud += 1
            if e["type"] == "transaction" and e.get("requires_decision"):
                n_decisions += 1
        return {
            "events": len(events),
            "by_type": by_type,
            "fraud_events": n_fraud,
            "decisions": n_decisions,
        }


def generate(seed: int, profile: str = "bench") -> dict:
    """Build one complete scenario (world + benign stream + look-alikes + campaigns)."""
    b = _Builder(seed, profile)
    b.build_world()
    b.build_background()
    # campaigns pick victims first so look-alikes skip them
    b.build_campaigns()
    taken = {v for c in b.campaigns for v in c["victims"]}
    b.build_lookalikes(taken)
    return b.finalize()


def strip_gt(event: dict) -> dict:
    """The event as an agent sees it (no simulator ground truth)."""
    return {k: v for k, v in event.items() if k != "gt"}


def is_fraud(event: dict) -> bool:
    return bool((event.get("gt") or {}).get("is_fraud"))


def event_summary(event: dict) -> str:
    """One-line human-readable description of an event (no ground truth)."""
    e = strip_gt(event)
    a = e.get("account_id", "?")
    t = e["type"]
    if t == "login":
        return (f"login on {a} from device {e.get('device_id')} ({e.get('city')}, ip {e.get('ip')}, "
                f"{e.get('method')}/{e.get('mfa')})")
    if t == "password_reset":
        return (f"password reset on {a} via {e.get('via')} from device {e.get('device_id')} "
                f"(ip {e.get('ip')}, {e.get('city')})")
    if t == "device_enroll":
        return (f"device enrollment on {a}: {e.get('device_id')} ({e.get('model')}) "
                f"from {e.get('city')} ip {e.get('ip')}")
    if t == "sim_swap":
        return (f"SIM-swap ticket on {a}: phone ending {e.get('phone_last4')} via "
                f"{e.get('via')} — \"{e.get('ticket_text')}\"")
    if t == "profile_change":
        return (f"profile change on {a}: {e.get('field')} changed via {e.get('via')} — "
                f"\"{e.get('ticket_text')}\"")
    if t == "support_ticket":
        return f"support ticket on {a} ({e.get('via')}): {e.get('text')}"
    if t == "beneficiary_add":
        return (f"beneficiary added on {a}: {e.get('beneficiary_id')} "
                f"{e.get('beneficiary_name')} at {e.get('bank')}")
    if t == "transaction":
        target = e.get("merchant_name") or e.get("category") or "merchant"
        kind = e.get("channel_type", "card")
        return (f"{kind} payment ${e.get('amount'):.2f} on {a} to {target} "
                f"(device {e.get('device_id')}, ip {e.get('ip')})")
    return f"{t} on {a}"


if __name__ == "__main__":  # quick inspection
    import json
    import sys

    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 4217
    sc = generate(seed)
    print(json.dumps(sc["stats"], indent=2))
    print("campaigns:", [(c["campaign_id"], c["type"], c["victims"]) for c in sc["campaigns"]])
