from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import pytest
from gym.domain.paper_ledger import SelfFinancingLedger
from gym.domain.rebalance_planner import (
    ExecutionConstraints,
    LotRule,
    MarketQuoteSnapshot,
)
from gym.services.trading.portfolio_engine import settle_paper_plan

from .preflight import desired_weight, paper_plan, simulate_weekly

SYMBOL = "BTCUSDT"


def test_frozen_targets_use_the_decision_exposure_and_the_same_expert_votes():
    experts = [0.0, 1.0, 0.5, 0.5]
    assert desired_weight("weekly_consensus", 0.48, experts) is None
    assert desired_weight("weekly_consensus", 0.25, experts) == 0.5
    assert desired_weight("equal_blend", 0.25, experts) == 0.5
    assert desired_weight("cash", 0.0, experts) is None
    assert desired_weight("buy_hold", 0.01, experts) is None


def test_unavailable_arrival_cannot_allocate_or_consume_the_buy_hold_entry():
    tape = {
        "time": np.array([0, 604800]),
        "mark": np.array([100.0, 100.0]),
        "arrival": np.array([np.nan, 100.0]),
        "capacity": np.array([0.0, 100.0]),
        "experts": np.zeros((2, 4)),
        "ready": np.array([True, True]),
        "tail_close": 100.0,
    }
    summary, nav = simulate_weekly(tape, SYMBOL, "buy_hold", (0.001, 0.0005))
    assert summary["skipped"] == {"UNAVAILABLE_ARRIVAL": 1}
    assert summary["fills"] == 1
    assert nav[0] == 100
    assert nav[1] < 100
    assert Decimal(summary["ending_cash"]) >= 0


def test_shared_settlement_posts_the_received_asset_fee_once():
    ledger = SelfFinancingLedger(Decimal("100"))
    quote = MarketQuoteSnapshot(
        mark=100,
        bid=99,
        ask=101,
        bid_qty=1,
        ask_qty=1,
        age_ms=0,
        venue="paper",
    )
    rules = ExecutionConstraints(
        frozenset({SYMBOL}),
        "USDT",
        Decimal("0.001"),
        rules={SYMBOL: LotRule(8, Decimal(0), Decimal(1))},
    )
    plan = paper_plan(
        SYMBOL, ledger, 0.5, datetime(2023, 1, 2, tzinfo=UTC), quote, rules
    )
    (fill,) = settle_paper_plan(ledger, plan)
    assert fill.side == "BUY"
    assert fill.fee_asset == "BASE"
    assert ledger.units[SYMBOL] == fill.gross_qty - fill.fee_amount
    assert ledger.cash == Decimal(100) - fill.notional_quote
    assert ledger.total_fees_quote_equiv == fill.fee_amount * fill.price
    with pytest.raises(ValueError, match="holdings changed"):
        settle_paper_plan(ledger, plan)
