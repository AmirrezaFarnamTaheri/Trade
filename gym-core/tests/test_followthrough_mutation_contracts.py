"""Independent economic, clock and state oracles from extended mutation triage."""
from __future__ import annotations

import copy
import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.domain.margin import replay_margin, seconds
from gym.domain.model import iso
from gym.domain.performance import (
    market_open_annualization,
    performance,
    return_moments,
    trade_ledger,
)
from gym.domain.portfolio_policy import PortfolioPolicy
from gym.domain.sim import CashBook
from tests.support import quote
from tests.test_margin import preview, rule

AT = datetime(2026, 12, 8, 12, tzinfo=UTC)
D = Decimal


@pytest.mark.parametrize("currency,amount", [("USDT", D("-11")), ("BTC", D("-0.1")),
                                            ("USDT", D("NaN")), ("USDT", D("Infinity")),
                                            ("USDT", D("-Infinity"))])
def test_rejected_cash_posting_is_atomic_and_identifies_the_failed_receipt(currency, amount):
    book = CashBook({"USDT": D("10")})
    before = copy.deepcopy((book.balances, book.postings))
    with pytest.raises(ArithmeticError) as error:
        book.post(AT, currency, amount, "FEE", "refused-order")
    assert (book.balances, book.postings) == before
    reason = "negative" if amount.is_finite() else "nonfinite"
    assert str(error.value) == f"{currency} balance would go {reason} (FEE refused-order)"
    # A refused debit cannot poison the next accepted transaction.
    book.post(AT, "USDT", D("-10"), "SELL_FEE", "accepted-order")
    assert book.balances == {"USDT": D(0)} and len(book.postings) == 1


def test_margin_duration_bounds_are_positive_seconds_through_one_leap_year():
    maximum = 366 * 24 * 60 * 60
    assert seconds(1, "lifetime") == 1
    assert seconds(maximum, "lifetime") == maximum
    for bad in (0, -1, True, 1.0, maximum + 1, maximum + 366):
        with pytest.raises(ValueError):
            seconds(bad, "lifetime")


def fee_free_terms(side="long"):
    value = preview(side)
    for name in ("trade_fee", "open_fee", "extend_fee"):
        value[name] = {"currency": "USDT", "value": "0"}
    return value


def sized_quote(at, bid, ask):
    return replace(quote(at, str(bid), str(ask)), bid_qty=D(10), ask_qty=D(10))


@pytest.mark.parametrize("side,protection,bid,ask,expected", [
    ("long", {"stop_loss": "90"}, 90, 91, "PAPER_STOP"),
    ("long", {"take_profit": "110"}, 110, 111, "PAPER_TARGET"),
    ("short", {"stop_loss": "110"}, 109, 110, "PAPER_STOP"),
    ("short", {"take_profit": "90"}, 89, 90, "PAPER_TARGET"),
])
def test_protection_is_triggered_at_the_exact_executable_side_boundary(side, protection, bid, ask, expected):
    first = sized_quote(AT, 99, 100) if side == "long" else sized_quote(AT, 100, 101)
    last = sized_quote(AT + timedelta(seconds=1), bid, ask)
    terms = {**fee_free_terms(side), **protection}
    closed = replay_margin(terms, rule(), [(first, False), (last, False)],
                           AT + timedelta(seconds=2), "0", None)
    assert closed["state"] == "CLOSED" and closed["events"][-1]["action"] == expected
    assert closed["debt_base"] == closed["debt_quote"] == "0"
    # A closed venue supplies no executable close, and a normal protection
    # trigger is not relabeled as an unknown liquidation.
    pending = replay_margin(terms, rule(), [(first, False), (last, True)],
                            AT + timedelta(seconds=2), "0", None)
    assert pending["state"] == "CLOSE_PENDING"
    assert pending["events"][-1]["action"] == "CLOSE_UNAVAILABLE"


def test_margin_entry_deadline_is_inclusive_and_stale_marks_are_unavailable():
    top = sized_quote(AT, 99, 100)
    opened = replay_margin(fee_free_terms(), rule(), [(top, False)], AT + timedelta(seconds=30),
                           "0", None, entry_until=AT)
    assert opened["state"] == "OPEN" and D(opened["equity_quote"]) == D(98)
    stale = replay_margin(fee_free_terms(), rule(), [(top, False)], AT + timedelta(seconds=31),
                          "0", None, entry_until=AT)
    assert stale["equity_quote"] is None and stale["mark"]["status"] == "STALE"
    expired = replay_margin(fee_free_terms(), rule(), [(top, False)], AT + timedelta(seconds=1),
                            "0", None, entry_until=AT - timedelta(microseconds=1))
    assert expired["entry"] is None and expired["fees_by_currency"] == {}
    assert expired["nonfills"] == {"SIGNAL_ORDER_EXPIRED": 1}


def test_margin_extension_fees_charge_each_elapsed_period_once():
    terms = fee_free_terms()
    terms.update(extend_time=10, extend_fee={"currency": "USDT", "value": "1"})
    points = [(sized_quote(AT, 99, 100), False)]
    points += [(sized_quote(AT + timedelta(seconds=i), 100, 101), False) for i in (10, 20)]
    out = replay_margin(terms, rule(), points, AT + timedelta(seconds=25), "0", None)
    # Two ten-second periods cost two quote units. There is no third charge
    # for the partial period or for revisiting a clock in the same period.
    assert out["extension_periods"] == 2 and D(out["fees_by_currency"]["USDT"]) == 2
    assert D(out["cash_quote"]) == D(out["equity_quote"]) == 98
    assert out["state"] == "OPEN" and out["debt_quote"] == "200"


def test_risk_latches_handle_zero_small_equity_exact_limits_and_invalid_clocks():
    zero = PortfolioPolicy({"max_drawdown": "0.2", "daily_loss_limit": "0.1"}, ("BTCUSDT",))
    assert zero.observe(AT, D(0)) is None
    small = PortfolioPolicy({"max_drawdown": "0.2"}, ("BTCUSDT",))
    assert small.observe(AT, D("0.5")) is None
    assert small.observe(AT + timedelta(seconds=1), D("0.4")) == "DRAWDOWN"
    assert small.observe(AT + timedelta(seconds=2), D("0.6")) == "DRAWDOWN"
    assert small.observe(AT + timedelta(seconds=3), D(0)) == "DRAWDOWN"
    before = copy.deepcopy(small.__dict__)
    for at, equity in ((AT, D(1)), (AT.replace(tzinfo=None), D(1)),
                       (AT + timedelta(seconds=4), D("NaN"))):
        with pytest.raises(ValueError):
            small.observe(at, equity)
        assert small.__dict__ == before


def test_daily_loss_limit_resets_on_tehran_day_and_binds_at_exact_fraction():
    policy = PortfolioPolicy({"daily_loss_limit": "0.1"}, ("BTCUSDT",))
    before_midnight = AT.replace(hour=20, minute=29, second=59)
    assert policy.observe(before_midnight, D("0.5")) is None
    assert policy.observe(before_midnight + timedelta(seconds=1), D("0.4")) is None
    assert policy.observe(before_midnight + timedelta(seconds=2), D("0.36")) == "DAILY_LOSS"
    assert policy.observe(before_midnight + timedelta(seconds=3), D("0.6")) == "DAILY_LOSS"
    assert policy.observe(before_midnight + timedelta(days=1, seconds=1), D("0.6")) is None


def test_expected_shortfall_caps_the_joint_two_observation_tail_without_leverage():
    # Twenty-one completed returns: -40%, -20%, then nineteen zeros.
    # An equal-weight perfectly co-moving pair has ES95 = mean(40%,20%) = 30%.
    # A 3% limit scales each initial 50% weight down by 0.1 to 5%.
    prices = [D(100), D(60)] + [D(48)] * 20
    observations = {symbol: [(AT + timedelta(days=i), price * multiple) for i, price in enumerate(prices)]
                    for symbol, multiple in (("BTCUSDT", 1), ("ETHUSDT", 2))}
    policy = PortfolioPolicy({"lookback": 21, "expected_shortfall_limit": "0.03", "rebalance": True}, tuple(observations))
    result = policy.weights(observations)
    assert result["status"] == "READY"
    assert {s: D(w) for s, w in result["weights"].items()} == {s: D("0.05") for s in observations}
    es = result["expected_shortfall"]
    assert es["worst_observations"] == 2 and D(es["unscaled_per_bar"]) == D("0.3")
    assert D(es["scaled_per_bar"]) == D("0.03") and es["realized_stress_replay"] is False


def test_fifo_partial_lots_and_fee_assets_reconcile_to_independent_cash_and_inventory():
    specs = [
        ("a", "BUY", "2", "100.01", "0.2", "BTC", "-200"),
        ("b", "BUY", "1", "120.01", "1.2", "USDT", "-120"),
        ("c", "SELL", "1.5", "150.01", "0.15", "BTC", "225"),
        ("d", "SELL", "0.65", "160.01", "1.04", "USDT", "104"),
    ]
    orders = [{"status": "FILLED", "ref": ref, "side": side, "qty": qty, "price": price,
               "fee": fee, "fee_ccy": ccy, "fill_time": iso(AT + timedelta(minutes=i))}
              for i, (ref, side, qty, price, fee, ccy, _gross) in enumerate(specs)]
    postings = [{"ref": ref, "kind": side.lower(), "ccy": "USDT", "amount": gross}
                for ref, side, _qty, _price, _fee, _ccy, gross in specs]
    ledger = trade_ledger(orders, "BTC", quote="USDT", postings=postings)
    # Independent asset postings: 2 - .2 + 1 - 1.5 - .15 - .65 = .5 BTC.
    # Cash: 1000 - 200 - 120 - 1.2 + 225 + 104 - 1.04 = 1006.76 USDT.
    # The remaining half of the second lot costs 60.6. Thus realized P&L is
    # 6.76 cash increase + 60.6 remaining cost = 67.36, despite rounded prices.
    assert D(ledger["open"]["quantity"]) == D("0.5")
    assert D(ledger["open"]["cost"]) == D("60.6")
    realized = sum((D(t["pnl"]) for t in ledger["trades"]), D(0))
    average = sum((D(t["average_cost_pnl"]) for t in ledger["trades"]), D(0))
    assert abs(realized - D("67.36")) < D("1e-24")
    # Average-cost realized profit has a different remaining cost basis while
    # the position is open; it still reconciles to the same total wealth.
    expected_average = D("327.96") - D("321.2") * D("2.3") / D("2.8")
    assert abs(average - expected_average) < D("1e-24")
    average_open_cost = D("321.2") * D("0.5") / D("2.8")
    assert abs(average + D(80) - average_open_cost - D("86.76")) < D("1e-24")
    assert D(ledger["trades"][0]["base_debit"]) == D("1.65")


def test_base_fee_flattening_ends_exposure_at_the_sale_clock():
    orders = [{"status": "FILLED", "ref": "buy", "side": "BUY", "qty": "1", "price": "100", "fee": "0.1", "fee_ccy": "BTC",
               "fill_time": iso(AT + timedelta(seconds=1))},
              {"status": "FILLED", "ref": "sell", "side": "SELL", "qty": "0.8", "price": "110", "fee": "0.1", "fee_ccy": "BTC",
               "fill_time": iso(AT + timedelta(seconds=11))}]
    record = {"inputs": {"from": iso(AT), "to": iso(AT + timedelta(seconds=20))},
              "result": {"base": "BTC", "quote": "USDT", "start_cash": "1000", "orders": orders,
                         "end": {"equity": "988"}}}
    result = performance(record, bootstrap=False)
    assert result["trades"]["exposure"] == 0.5
    assert D(result["trades"]["open_position"]["quantity"]) == 0
    assert D(result["trades"]["realized_pnl"]) == -12


def test_annualization_uses_clipped_union_of_real_closures_not_missing_quotes():
    end = AT + timedelta(seconds=1000)
    intervals = [(200, 300, "VENUE_CLOSED"), (-100, 100, "VENUE_CLOSED"),
                 (50, 200, "VENUE_CLOSED"), (300, 900, "NO_QUOTE"),
                 (2000, 3000, "VENUE_CLOSED")]
    skipped = [{"from": iso(AT + timedelta(seconds=a)), "to": iso(AT + timedelta(seconds=b)), "reason": why}
               for a, b, why in intervals]
    result = market_open_annualization(AT, end, 10, skipped)
    assert result["closed_seconds"] == 300 and result["open_seconds"] == 700
    assert result["observed_closure_intervals"] == 1
    assert result["periods_per_year"] == pytest.approx(2_207_520)


def test_non_gaussian_moments_match_analytic_four_observation_distribution():
    # Deviations from 3/40 are (-11,-3,1,13)/40. The exact sample variance
    # is 1/16, third standardized moment 14/(25 sqrt(3)), fourth 3607/1875.
    mean, deviation, skew, kurtosis = return_moments([-0.2, 0.0, 0.1, 0.4])
    assert mean == pytest.approx(3 / 40)
    assert deviation == pytest.approx(1 / 4)
    assert skew == pytest.approx(14 / (25 * math.sqrt(3)))
    assert kurtosis == pytest.approx(3607 / 1875)
