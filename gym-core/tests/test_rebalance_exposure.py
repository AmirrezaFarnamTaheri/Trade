"""Independent marked-exposure bounds for the spot rebalance planner."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import ROUND_UP, Decimal, Inexact, Rounded, localcontext
from fractions import Fraction
from random import Random

import pytest

from gym.domain.rebalance_planner import (
    AccountHoldings,
    DecisionSnapshot,
    ExecutionConstraints,
    LotRule,
    MarketQuoteSnapshot,
    RebalancePlanner,
    SkippedIntentReason,
)

AT = datetime(2026, 12, 14, tzinfo=UTC)
A, B, C = "BTCUSDT", "ETHUSDT", "XAUTUSDT"


def quote(mark, bid, ask, *, bid_qty="100", ask_qty="100"):
    return MarketQuoteSnapshot(mark, bid, ask, bid_qty, ask_qty, 0)


def snapshot(*, cash="40", held="6", cap="0.6", fee="0", mode="quote", targets=None, quotes=None, **kwargs):
    quotes = quotes if quotes is not None else {A: quote("10", "10", "11", bid_qty="1"), B: quote("20", "9", "10")}
    rules = {symbol: LotRule(2, Decimal("0.01"), Decimal("0")) for symbol in quotes}
    constraints = ExecutionConstraints(frozenset(quotes), "USDT", Decimal(fee), fee_mode=mode, rules=rules,
                                      max_gross_weight=Decimal(cap), min_trade_notional=Decimal(0), **kwargs)
    return DecisionSnapshot(AT, AccountHoldings(cash, {A: held}), quotes,
                            targets if targets is not None else {B: cap}, constraints)


def projected(plan):
    snap = plan.snapshot
    cash = Fraction(snap.holdings.cash)
    holdings = {symbol: Fraction(units) for symbol, units in snap.holdings.units.items()}
    for intent in plan.intents:
        cash += Fraction(intent.cash_delta)
        holdings[intent.symbol] = holdings.get(intent.symbol, 0) + Fraction(intent.net_units_delta)
    marked = sum(units * Fraction(snap.quotes[symbol].mark) for symbol, units in holdings.items() if units)
    return cash, marked


@pytest.mark.parametrize("mode, fee, expected", [("quote", "0", "0.71"), ("quote", "0.01", "0.70"),
                                                ("received", "0.01", "0.71")])
def test_partial_sale_and_cheap_ask_cannot_overrun_marked_gross_cap(mode, fee, expected):
    snap = snapshot(fee=fee, mode=mode)
    plan = RebalancePlanner.plan(snap)
    sell, buy = plan.intents
    assert (sell.symbol, sell.side, sell.quantity) == (A, "SELL", Decimal(1))
    assert (buy.symbol, buy.side, buy.quantity) == (B, "BUY", Decimal(expected))
    cash, gross = projected(plan)
    cap = Fraction(snap.constraints.max_gross_weight)
    assert gross <= cap * (gross + cash)
    # The next legal lot would violate the same marked cap.
    next_units = Fraction(1, 100) * (1 - Fraction(fee) if mode == "received" else 1)
    next_spend = Fraction(1, 10) * (1 + Fraction(fee) if mode == "quote" else 1)
    assert gross + 20 * next_units > cap * (gross + cash + 20 * next_units - next_spend)


def test_unresolved_overweight_blocks_new_buys_but_preserves_risk_reducing_sales():
    snap = snapshot(cash="10", held="9", cap="0.5",
                    quotes={A: quote("10", "90", "91", bid_qty="0.5"), B: quote("20", "9", "10")})
    plan = RebalancePlanner.plan(snap)
    assert [(i.symbol, i.side, i.quantity) for i in plan.intents] == [(A, "SELL", Decimal("0.5"))]
    assert any(item.symbol == B and item.reason == SkippedIntentReason.CASH_OR_RESERVE for item in plan.skipped)
    cash, gross = projected(plan)
    assert Fraction(1, 2) < gross / (gross + cash) < Fraction(9, 10)


def test_multiple_buys_share_one_marked_risk_budget_proportionally():
    snap = snapshot(targets={B: "0.3", C: "0.3"},
                    quotes={A: quote("10", "10", "11", bid_qty="1"), B: quote("20", "9", "10"),
                            C: quote("40", "18", "20")})
    plan = RebalancePlanner.plan(snap)
    assert [(i.symbol, i.quantity) for i in plan.intents] == [(A, Decimal(1)), (B, Decimal("0.35")), (C, Decimal("0.17"))]
    cash, gross = projected(plan)
    assert gross <= Fraction(3, 5) * (gross + cash)


def test_existing_cash_reserve_and_no_sale_reuse_remain_binding():
    snap = snapshot(reuse_sale_proceeds=False)
    plan = RebalancePlanner.plan(snap)
    assert [(i.symbol, i.side, i.quantity) for i in plan.intents] == [(A, "SELL", Decimal(1))]
    assert any(item.symbol == B and item.reason == SkippedIntentReason.CASH_OR_RESERVE for item in plan.skipped)


def test_already_feasible_plan_keeps_exact_intents():
    snap = snapshot(cash="100", held="0", cap="0.6", targets={B: "0.3"},
                    quotes={A: quote("10", "9", "11"), B: quote("20", "19", "21")})
    plan = RebalancePlanner.plan(snap)
    assert [(i.symbol, i.side, i.quantity) for i in plan.intents] == [(B, "BUY", Decimal("1.5"))]


def test_turnover_and_order_count_remain_binding():
    snap = snapshot(daily_notional_remaining=Decimal("15"))
    plan = RebalancePlanner.plan(snap)
    assert sum(i.notional_quote for i in plan.intents) <= 15
    assert [(i.symbol, i.quantity) for i in plan.intents] == [(A, Decimal(1)), (B, Decimal("0.5"))]
    one_order = replace(snap, constraints=replace(snap.constraints, orders_remaining=1))
    assert [i.symbol for i in RebalancePlanner.plan(one_order).intents] == [A]


@pytest.mark.parametrize("kind", ["rounding", "traps", "exponents"])
def test_rebalance_plan_does_not_inherit_ambient_decimal_policy(kind):
    snap = snapshot(fee="0.01", mode="received")
    expected = RebalancePlanner.plan(snap)
    with localcontext() as context:
        context.prec = 4
        if kind == "rounding":
            context.rounding = ROUND_UP
        elif kind == "traps":
            context.traps[Inexact] = context.traps[Rounded] = True
        else:
            context.Emax, context.Emin = 1, -1
        before = (context.prec, context.rounding, context.Emax, context.Emin, dict(context.traps))
        assert RebalancePlanner.plan(snap) == expected
        assert before == (context.prec, context.rounding, context.Emax, context.Emin, dict(context.traps))


def test_seeded_rebalance_plans_never_add_exposure_beyond_marked_cap():
    rng = Random(137)
    for _ in range(160):
        cap = Decimal(rng.randrange(1, 10)) / 10
        snap = snapshot(cash=str(rng.randrange(10, 100)), held=str(rng.randrange(0, 10)),
                        cap=str(cap), fee="0.013", mode=rng.choice(("quote", "received")),
                        targets={B: str(cap / 2), C: str(cap / 2)},
                        quotes={A: quote("10", str(rng.randrange(1, 19)), "20", bid_qty=str(rng.randrange(1, 5))),
                                B: quote("20", "1", str(rng.randrange(2, 40))),
                                C: quote("40", "1", str(rng.randrange(2, 80)))},
                        reuse_sale_proceeds=rng.choice((True, False)))
        plan = RebalancePlanner.plan(snap)
        cash, gross = projected(plan)
        assert cash >= 0
        if any(intent.side == "BUY" for intent in plan.intents):
            assert gross <= Fraction(cap) * (cash + gross)
        assert sum(-intent.net_units_delta for intent in plan.intents if intent.side == "SELL") <= snap.holdings.units[A]
