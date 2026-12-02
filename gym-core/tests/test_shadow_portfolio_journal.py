import json
import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256

import pytest

from gym.domain.rebalance_planner import LotRule
from gym.services.arm_preflight import DEFAULT_POLICY
from gym.services.trading import shadow_portfolio_journal as shadow
from gym.services.trading.shadow_operations import ShadowOperations

RULES = {"BTCUSDT": LotRule(8,Decimal(0),Decimal(5))}


def test_enrollment_and_cohort_fence(tmp_path, monkeypatch):
    monkeypatch.setattr(shadow, "engine_digest", lambda: "a" * 64)
    now = datetime(2026, 11, 28, 8, tzinfo=UTC)
    assert shadow.record(tmp_path, now)["status"] == "ENROLLMENT"
    assert shadow.record(tmp_path, now)["status"] == "WAITING_FOR_NEXT_SLOT"
    assert shadow.score(tmp_path)["slots"] == 0
    with (tmp_path / shadow.JOURNAL).open("a") as f:
        f.write("{}\n")
    with pytest.raises(ValueError, match="mixed cohort"):
        shadow.score(tmp_path)


def test_owner_policy_shadow_persists_admission_limit_and_rolls_days(tmp_path, monkeypatch):
    from gym.services.trading import shadow_portfolio_journal as engine

    at = datetime(2026, 11, 28, tzinfo=UTC)
    slots = (at, at + timedelta(hours=6), at + timedelta(days=1))
    raw_policy = json.dumps({**DEFAULT_POLICY, "max_orders_per_day": 1, "rollover_tz": "Asia/Tehran"}).encode()
    path = tmp_path / "arm-policy.json"
    path.write_bytes(raw_policy)
    monkeypatch.setattr(engine, "new_decision", lambda *_: ({"BTCUSDT": 0.1}, {"BTCUSDT": Decimal(10)}))
    with sqlite3.connect(tmp_path / "market.db") as db:
        db.execute("CREATE TABLE instrument_specs(instrument_id,valid_from,valid_to,spec)")
        db.execute("INSERT INTO instrument_specs VALUES ('wallex:BTCUSDT',?,NULL,?)",
                   ((at - timedelta(days=2)).isoformat(), '{"stepSize":4,"minQty":"0.0001","minNotional":"5"}'))
        db.execute("CREATE TABLE book_top(instrument_id,ts_avail,ts_event,bid,ask,bid_qty,ask_qty,flags)")
        db.executemany("INSERT INTO book_top VALUES ('wallex:BTCUSDT',?,?,'9.99','10','100','100',0)",
                       [(slot.isoformat(), slot.isoformat()) for slot in slots])

    assert engine.record(tmp_path, at - timedelta(minutes=1))["status"] == "ENROLLMENT"
    for slot in slots:
        assert engine.record(tmp_path, slot)["status"] == "SLOT"
    journal = tmp_path / engine.POLICY_JOURNAL
    rows = [json.loads(line) for line in journal.read_text("utf-8").splitlines()]
    assert rows[1]["operations"]["admitted_orders_today"] == 1 and len(rows[1]["fills"]) == 1
    assert rows[2]["operations"]["admitted_orders_today"] == 1 and rows[2]["fills"] == []
    assert rows[2]["operations"]["day"] == "2026-11-28"
    assert rows[3]["operations"]["day"] == "2026-11-29"
    assert rows[3]["operations"]["admitted_orders_today"] == 1 and len(rows[3]["fills"]) == 1
    assert all(row["owner_policy_sha256"] == sha256(raw_policy).hexdigest() for row in rows)
    assert {row["funded_authority_usdt"] for row in rows} == {0}
    assert not (tmp_path / engine.JOURNAL).exists()
    assert engine.score(tmp_path)["fills"] == 2

    path.write_bytes(raw_policy + b"\n")
    with pytest.raises(ValueError, match="mixed cohort"):
        engine.record(tmp_path, slots[-1] + timedelta(hours=6))
    assert len(journal.read_text("utf-8").splitlines()) == 4


def test_retry_only_uses_fresh_depth_and_net_units():
    policy, ledger = shadow.balances({})
    now = datetime(2026, 11, 28, tzinfo=UTC)

    def quote(at):
        return shadow.validate_quote(
            (at.isoformat(), at.isoformat(), "99", "100", "1", "1", 0), now
        )

    q = {"BTCUSDT": {"wallex": quote(now)}}
    marks = {"BTCUSDT": Decimal(100)}
    goal = {"BTCUSDT": Decimal(3)}
    residual, _ = shadow.settle(ledger, goal, marks, q, now, policy, RULES)
    assert ledger.cash == 900
    assert Decimal(residual["BTCUSDT"]) == Decimal("2.0016")
    q["BTCUSDT"]["wallex"] = quote(now - timedelta(seconds=31))
    assert shadow.settle(ledger, goal, marks, q, now, policy, RULES)[0] == residual


def test_reserve_limits_new_buys():
    policy, ledger = shadow.balances({})
    q = {"BTCUSDT": {"wallex": {"fresh": True, "ask": "100", "ask_qty": "12", "bid":"99","bid_qty":"10","ts_event":datetime.now(UTC).isoformat(),"ts_avail":datetime.now(UTC).isoformat()}}}
    shadow.settle(
        ledger,
        {"BTCUSDT": Decimal(10)},
        {"BTCUSDT": Decimal(100)},
        q,
        datetime.now(UTC),
        policy, RULES,
    )
    assert ledger.cash >= 50


def test_tehran_rollover_can_happen_within_same_utc_calendar_day():
    before = datetime(2026, 11, 28, 20, 29, tzinfo=UTC)
    after = before + timedelta(minutes=1)
    policy = {"rollover_tz": "Asia/Tehran"}
    state = ShadowOperations.restore({}, policy, before)
    previous = {"operations": {**state.receipt(), "admitted_orders_today": 6}}
    assert ShadowOperations.restore(previous, policy, before).admitted_orders_today == 6
    rolled = ShadowOperations.restore(previous, policy, after)
    assert rolled.day == "2026-11-29"
    assert rolled.admitted_orders_today == 0
