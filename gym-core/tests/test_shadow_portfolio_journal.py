from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.domain.rebalance_planner import LotRule
from gym.services import shadow_portfolio_journal as shadow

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
