"""Independent exact cashflow, state, and public-input oracles for paper margin."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.domain.margin import (
    margin_request,
    market_rule,
    preview_terms,
    protection_edits,
    replay_margin,
)
from gym.domain.model import BookTop, iso

D = Decimal
AT = datetime(2026, 12, 8, 12, tzinfo=UTC)


def rule():
    return {"symbol": "BTCUSDT", "base": "BTC", "quote": "USDT", "min_risk_coef": "1",
            "max_risk_coef": "10", "risk_coef_step": "0.5", "liquidity_margin": "0.15", "max_age": 1000}


def terms(side="long"):
    return {"market": "BTCUSDT", "side": side, "collateral": {"currency": "USDT", "value": "100"},
            "risk_coef": "2", "open_price": "100",
            "loan": {"currency": "USDT" if side == "long" else "BTC", "value": "200" if side == "long" else "2"},
            "trade_fee": {"currency": "USDT", "value": "0"}, "open_fee": {"currency": "USDT", "value": "0"},
            "extend_fee": {"currency": "USDT", "value": "0"}, "extend_time": 100, "max_age": 1000,
            "call_price": "70" if side == "long" else "130", "liquidity_price": "60" if side == "long" else "140"}


def request(value=None):
    value = terms() if value is None else value
    result = {k: value[k] for k in ("market", "side", "risk_coef", "open_price")}
    result["collateral"] = value["collateral"]["value"]
    result.update({k: value[k] for k in ("stop_loss", "take_profit") if k in value})
    return result


def top(second=0, bid="99", ask="100", bid_qty="10", ask_qty="10", *, depth=None, flags=frozenset()):
    return BookTop("BTCUSDT", AT + timedelta(seconds=second), D(bid), D(ask),
                   None if bid_qty is None else D(bid_qty), None if ask_qty is None else D(ask_qty), flags, depth=depth)


def opening(side="long", second=0, quantity="10"):
    return top(second, "99", "100", quantity, quantity) if side == "long" else top(second, "100", "101", quantity, quantity)


def money_fields(actual, expected):
    for key, value in expected.items():
        assert D(actual[key]) == D(value), (key, actual, expected)


def test_long_depth_valuation_reconciles_three_loan_units_base_fees_two_fee_periods_and_split_sale():
    value = terms()
    value.update(loan={"currency": "USDT", "value": "300"}, risk_coef="3",
                 trade_fee={"currency": "BTC", "value": "0.2"}, open_fee={"currency": "USDT", "value": "2"},
                 extend_fee={"currency": "USDT", "value": "3"}, extend_time=10)
    marked = top(20, "110", "112", "1", "2", depth=(((D(110), D(1)), (D(100), D(2))), ((D(112), D(2)),)))
    observed = []
    out = replay_margin(value, rule(), [(opening(), False), (marked, False)], AT + timedelta(seconds=25),
                        "0.01", None, depth_valuation=True, observe=lambda *row: observed.append(row))
    assert out["state"] == "OPEN" and out["extension_periods"] == 2
    # Three borrowed units lose 0.2 to the base fee. Cash pays 2 + 2*3.
    money_fields(out, {"cash_quote": "92", "base_units": "2.8", "debt_quote": "300", "debt_base": "0", "equity_quote": "79.1"})
    assert {k: D(v) for k, v in out["fees_by_currency"].items()} == {"BTC": D("0.2"), "USDT": D("8")}
    # Sell one at110 and1.8 at100: 290 proceeds, 2.90 exit fee, repay300.
    liquidation = out["mark"]["liquidation"]
    assert liquidation["status"] == "AVAILABLE"
    money_fields(liquidation, {"required_base": "2.8", "walked_notional_quote": "290", "modeled_exit_fee_quote": "2.9",
                               "liquidation_value_quote": "79.1", "mid_value_quote": "99.692", "gap_to_mid_quote": "20.592"})
    assert set(liquidation) == {"status", "required_base", "liquidation_value_quote", "mid_value_quote", "gap_to_mid_quote", "walked_notional_quote", "modeled_exit_fee_quote"}
    assert out["mark"]["valuation_model"] == "depth-walk-liquidation/1"
    assert out["mark"]["at"] == iso(marked.ts_avail) and out["mark"]["status"] == "FRESH"
    # Observer marks are explicitly gross bid-side position marks, before hypothetical liquidation costs.
    assert [(r[1], r[2], r[3], r[4], r[5], r[6]) for r in observed] == [
        ("OPEN", D(98), D("2.8"), D(300), D(0), D("75.2")),
        ("OPEN", D(92), D("2.8"), D(300), D(0), D(100)),
        ("OPEN", D(92), D("2.8"), D(300), D(0), D(100)),
    ]


def test_short_depth_valuation_buys_back_all_base_debt_including_original_currency_fees():
    value = terms("short")
    value.update(trade_fee={"currency": "USDT", "value": "1"}, open_fee={"currency": "BTC", "value": "0.1"},
                 extend_fee={"currency": "BTC", "value": "0.2"}, extend_time=10)
    marked = top(20, "89", "90", "10", "1", depth=(((D(89), D(10)),), ((D(90), D(1)), (D(100), D(2)))))
    observed = []
    out = replay_margin(value, rule(), [(opening("short"), False), (marked, False)], AT + timedelta(seconds=25),
                        "0.01", None, depth_valuation=True, observe=lambda *row: observed.append(row))
    # Collateral100 + sale200 - quote fee1; debt2 + opening0.1 + extensions0.4.
    money_fields(out, {"cash_quote": "299", "base_units": "0", "debt_quote": "0", "debt_base": "2.5", "equity_quote": "56.6"})
    assert out["state"] == "OPEN" and out["extension_periods"] == 2
    assert {k: D(v) for k, v in out["fees_by_currency"].items()} == {"USDT": D(1), "BTC": D("0.5")}
    # Buy one at90 and1.5 at100: 240 + 2.40 exit fee. Midpoint89.5 costs223.75 +2.2375.
    liquidation = out["mark"]["liquidation"]
    assert liquidation["status"] == "AVAILABLE"
    money_fields(liquidation, {"required_base": "2.5", "walked_notional_quote": "240", "modeled_exit_fee_quote": "2.4",
                               "liquidation_value_quote": "56.6", "mid_value_quote": "73.0125", "gap_to_mid_quote": "16.4125"})
    assert [r[6] for r in observed] == [D("86.9"), D(74), D(74)]


@pytest.mark.parametrize("side,closing_bid,closing_ask,expected_debt,exit_fee", [
    ("long", "20", "21", "64", "4"), ("short", "199", "200", "140", "40"),
])
@pytest.mark.parametrize("depth_valuation", [False, True])
def test_insolvent_close_preserves_exact_debt_settled_valuation_and_observer_mark(side, closing_bid, closing_ask, expected_debt, exit_fee, depth_valuation):
    value = terms(side)
    for name in ("trade_fee", "open_fee", "extend_fee"):
        value[name] = {"currency": "BTC", "value": "0"}
    closing = top(1, closing_bid, closing_ask, "2", "2")
    observed = []
    out = replay_margin(value, rule(), [(opening(side), False), (closing, False)], AT + timedelta(seconds=300),
                        "0.1", None, depth_valuation=depth_valuation, observe=lambda *row: observed.append(row))
    assert out["state"] == "CLOSED_WITH_DEBT" and out["extension_periods"] == 0
    money_fields(out, {"cash_quote": "0", "base_units": "0", "debt_quote": expected_debt, "debt_base": "0", "equity_quote": str(-D(expected_debt))})
    assert {k: D(v) for k, v in out["fees_by_currency"].items()} == {"BTC": D(0), "USDT": D(exit_fee)}
    if depth_valuation:
        liquidation = out["mark"]["liquidation"]
        assert set(liquidation) == {"status", "liquidation_value_quote", "mid_value_quote", "gap_to_mid_quote"}
        assert liquidation["status"] == "SETTLED"
        assert D(liquidation["liquidation_value_quote"]) == -D(expected_debt)
        assert liquidation["mid_value_quote"] is None and liquidation["gap_to_mid_quote"] is None
    else:
        assert set(out["mark"]) == {"at", "status"}
    assert out["events"] == [
        {"at": iso(AT), "action": "PAPER_OPEN", "price": "100"},
        {"at": iso(closing.ts_avail), "action": "PAPER_LIQUIDATION", "price": closing_bid if side == "long" else closing_ask},
    ]
    assert observed[-1][1:] == ("CLOSED_WITH_DEBT", D(0), D(0), D(expected_debt), D(0), -D(expected_debt))


@pytest.mark.parametrize("status,depth", [
    ("DEPTH_UNAVAILABLE", None),
    ("INVALID_DEPTH", ()),
    ("INSUFFICIENT_DEPTH", (((D(110), D(1)),), ((D(111), D(5)),))),
])
def test_unavailable_depth_preserves_complete_nullable_report_without_invented_money(status, depth):
    marked = top(1, "110", "111", "1", "5", depth=depth)
    out = replay_margin(terms(), rule(), [(opening(), False), (marked, False)], AT + timedelta(seconds=2), "0.01", None, depth_valuation=True)
    assert out["equity_quote"] is None
    assert out["mark"]["liquidation"] == {"status": status, "required_base": "2", "liquidation_value_quote": None,
                                           "mid_value_quote": None, "gap_to_mid_quote": None,
                                           "walked_notional_quote": None, "modeled_exit_fee_quote": None}


@pytest.mark.parametrize("opened", [False, True])
def test_depth_summary_requires_an_opened_position_and_a_fresh_book(opened):
    points = [(opening(), not opened)]
    out = replay_margin(terms(), rule(), points, AT + timedelta(seconds=31 if opened else 1), "0.01", None, depth_valuation=True)
    assert out["equity_quote"] is None
    assert out["mark"]["liquidation"] == {"status": "UNAVAILABLE_FRESH_BOOK", "liquidation_value_quote": None, "mid_value_quote": None, "gap_to_mid_quote": None}


def test_depth_accepts_fifty_finite_strictly_ordered_levels():
    bids = tuple((D(110 - n), D(1)) for n in range(50))
    marked = top(1, "110", "111", "1", "5", depth=(bids, ((D(111), D(5)),)))
    out = replay_margin(terms(), rule(), [(opening(), False), (marked, False)], AT + timedelta(seconds=2), "0", None, depth_valuation=True)
    assert D(out["mark"]["liquidation"]["walked_notional_quote"]) == D(219)


@pytest.mark.parametrize("side,kind", [(side, kind) for side in ("long", "short") for kind in ("duplicate", "zero_size", "zero_price", "mapping")])
def test_consumed_depth_requires_positive_ordered_decimal_pairs(side, kind):
    first = (D(110), D(1)) if side == "long" else (D(90), D(1))
    next_price, final_price = (D(109), D(108)) if side == "long" else (D(91), D(92))
    second = {"duplicate": (first[0], D(2)), "zero_size": (next_price, D(0)),
              "zero_price": (D(0), D(2)), "mapping": {next_price: "price", D(2): "size"}}[kind]
    levels = (first, second, (final_price, D(2)))
    depth = (levels, ((D(111), D(5)),)) if side == "long" else (((D(89), D(5)),), levels)
    marked = top(1, "110", "111", "1", "5", depth=depth) if side == "long" else top(1, "89", "90", "5", "1", depth=depth)
    out = replay_margin(terms(side), rule(), [(opening(side), False), (marked, False)], AT + timedelta(seconds=2), "0", None, depth_valuation=True)
    assert out["mark"]["liquidation"]["status"] == "INVALID_DEPTH" and out["equity_quote"] is None


@pytest.mark.parametrize("side", ["long", "short"])
def test_entry_nonfills_accumulate_reasons_recover_and_preserve_uncommitted_capital(side):
    first = opening(side)
    scarce = replace(first, ask_qty=None) if side == "long" else replace(first, bid_qty=None)
    small = opening(side, 1, "1")
    limit = top(2, "102", "103", "2", "2") if side == "long" else top(2, "97", "98", "2", "2")
    closed = opening(side, 3)
    bad = replace(opening(side, 4), flags=frozenset({"STALE"}))
    good = opening(side, 5, "2")
    observed = []
    out = replay_margin(terms(side), rule(), [(scarce, False), (small, False), (limit, False), (closed, True), (bad, False), (good, False)],
                        AT + timedelta(seconds=6), "0", None, observe=lambda *row: observed.append(row))
    assert out["nonfills"] == {"INSUFFICIENT_TOP_DEPTH": 2, "LIMIT_NOT_REACHED": 1, "CLOSED_MARKET": 1, "UNQUALIFIED_QUOTE": 1}
    assert out["entry"] == {"at": iso(good.ts_avail), "price": "100", "gross_base_quantity": "2"}
    assert out["events"] == [{"at": iso(good.ts_avail), "action": "PAPER_OPEN", "price": "100"}]
    assert all(r[1:] == ("ENTRY_PENDING", D(100), D(0), D(0), D(0), D(100)) for r in observed[:5])
    money_fields(out, {"base_units": "2" if side == "long" else "0", "debt_quote": "200" if side == "long" else "0",
                       "debt_base": "0" if side == "long" else "2", "cash_quote": "100" if side == "long" else "300", "equity_quote": "98"})


def test_empty_and_expired_entry_keep_identity_free_of_hidden_clock_and_unfunded_balances():
    observed = []
    out = replay_margin(terms(), rule(), [], AT + timedelta(seconds=1), "0", None, observe=lambda *row: observed.append(row))
    assert out == {"state": "ENTRY_PENDING", "entry": None, "cash_quote": "100", "base_units": "0", "debt_quote": "0", "debt_base": "0",
                   "equity_quote": None, "extension_periods": 0, "fees_by_currency": {}, "mark": {"at": None, "status": "UNAVAILABLE"}, "events": [], "nonfills": {}}
    assert observed == [(AT + timedelta(seconds=1), "ENTRY_PENDING", D(100), D(0), D(0), D(0), D(100))]
    expired = replay_margin(terms(), rule(), [(opening(second=1), False), (opening(second=2), False)], AT + timedelta(seconds=3),
                            "0", None, entry_until=AT)
    assert expired["nonfills"] == {"SIGNAL_ORDER_EXPIRED": 1} and expired["entry"] is None


def test_repeated_bad_quotes_count_each_observation_and_do_not_stop_later_recovery():
    bad1 = replace(opening(second=1), flags=frozenset({"STALE"}))
    bad2 = replace(opening(second=2), flags=frozenset({"STALE"}))
    observed = []
    out = replay_margin(terms(), rule(), [(opening(), False), (bad1, False), (bad2, False), (top(3, "105", "106"), False)],
                        AT + timedelta(seconds=4), "0", None, observe=lambda *row: observed.append(row))
    assert out["nonfills"] == {"UNQUALIFIED_QUOTE": 2}
    assert observed[1][-1] is None and observed[2][-1] is None
    assert observed[-1][-1] == D(110) and D(out["equity_quote"]) == D(110)


@pytest.mark.parametrize("exit_kind", ["expiry", "time"])
def test_closed_venue_at_ordinary_deadline_reports_unavailable_close_without_liquidation(exit_kind):
    value = terms()
    if exit_kind == "expiry":
        value["max_age"] = 1
    out = replay_margin(value, rule(), [(opening(), False), (top(1, "100", "101"), True)], AT + timedelta(seconds=2),
                        "0", 1 if exit_kind == "time" else None)
    assert out["state"] == "CLOSE_PENDING"
    assert out["events"][-1] == {"at": iso(AT + timedelta(seconds=1)), "action": "CLOSE_UNAVAILABLE", "price": "100"}


def test_unfilled_stop_remains_pending_through_recovery_and_closed_market_until_real_full_close():
    value = {**terms(), "stop_loss": "90"}
    out = replay_margin(value, rule(), [(opening(), False), (top(1, "89", "90", "1", "10"), False),
                        (top(2, "95", "96", "2", "10"), True), (top(3, "95", "96", "2", "10"), False)],
                        AT + timedelta(seconds=4), "0", None)
    assert out["state"] == "CLOSED" and D(out["cash_quote"]) == 90
    assert out["base_units"] == out["debt_base"] == out["debt_quote"] == "0"
    assert [event["action"] for event in out["events"]] == ["PAPER_OPEN", "CLOSE_DEPTH_UNAVAILABLE", "CLOSE_UNAVAILABLE", "PAPER_STOP"]
    assert out["events"][-1] == {"at": iso(AT + timedelta(seconds=3)), "action": "PAPER_STOP", "price": "95"}


@pytest.mark.parametrize("side,bid,ask,equity", [("long", "89", "90", "78"), ("short", "110", "111", "78")])
def test_insufficient_exit_depth_publishes_pending_state_and_preserves_every_unsettled_balance(side, bid, ask, equity):
    value = {**terms(side), "stop_loss": "90" if side == "long" else "110"}
    observed = []
    blocked = top(1, bid, ask, "1", "1")
    out = replay_margin(value, rule(), [(opening(side), False), (blocked, False)], AT + timedelta(seconds=2),
                        "0.1", None, observe=lambda *row: observed.append(row))
    assert out["state"] == "CLOSE_PENDING"
    money_fields(out, {"cash_quote": "100" if side == "long" else "300", "base_units": "2" if side == "long" else "0",
                       "debt_quote": "200" if side == "long" else "0", "debt_base": "0" if side == "long" else "2",
                       "equity_quote": equity})
    assert out["fees_by_currency"] == {"USDT": "0"}
    assert out["events"][-1] == {"at": iso(blocked.ts_avail), "action": "CLOSE_DEPTH_UNAVAILABLE", "price": bid if side == "long" else ask}
    assert [row[1] for row in observed] == ["OPEN", "CLOSE_PENDING", "CLOSE_PENDING"]
    assert observed[-1][-1] == D(equity)


@pytest.mark.parametrize("side,bid,ask", [("long", "70", "71"), ("short", "129", "130")])
def test_margin_warning_has_exact_public_clock_action_and_executable_side(side, bid, ask):
    out = replay_margin(terms(side), rule(), [(opening(side), False), (top(1, bid, ask), False)], AT + timedelta(seconds=2), "0", None)
    assert out["state"] == "OPEN"
    assert out["events"][-1] == {"at": iso(AT + timedelta(seconds=1)), "action": "MARGIN_CALL_WARNING", "price": bid if side == "long" else ask}


@pytest.mark.parametrize("base_fee,remaining", [("1.5", "0.5"), ("2", "0")])
def test_base_fees_can_exhaust_but_cannot_overdraw_long_inventory(base_fee, remaining):
    value = terms()
    value["trade_fee"] = {"currency": "BTC", "value": base_fee}
    out = replay_margin(value, rule(), [(opening(), False)], AT + timedelta(seconds=1), "0", None)
    assert D(out["base_units"]) == D(remaining)
    value["trade_fee"] = {"currency": "BTC", "value": "2.01"}
    with pytest.raises(ValueError):
        replay_margin(value, rule(), [(opening(), False)], AT + timedelta(seconds=1), "0", None)


@pytest.mark.parametrize("quote_fee,cash", [("99.5", "0.5"), ("100", "0")])
def test_quote_entry_fees_respect_exact_zero_collateral_boundary(quote_fee, cash):
    value = terms()
    value["trade_fee"] = {"currency": "USDT", "value": quote_fee}
    out = replay_margin(value, rule(), [(opening(), False)], AT + timedelta(seconds=1), "0", None)
    assert D(out["cash_quote"]) == D(cash)
    value["trade_fee"] = {"currency": "USDT", "value": "100.01"}
    with pytest.raises(ValueError):
        replay_margin(value, rule(), [(opening(), False)], AT + timedelta(seconds=1), "0", None)


def test_extension_currency_is_not_posted_before_a_completed_fee_period():
    value = terms("short")
    value["extend_fee"] = {"currency": "BTC", "value": "1"}
    out = replay_margin(value, rule(), [(opening("short"), False)], AT + timedelta(seconds=1), "0", None)
    assert out["extension_periods"] == 0 and out["fees_by_currency"] == {"USDT": "0"}


@pytest.mark.parametrize("exit_kind", ["expiry", "time"])
def test_deadline_without_a_new_quote_is_pending_at_the_exact_boundary(exit_kind):
    value = terms()
    if exit_kind == "expiry":
        value["max_age"] = 10
    out = replay_margin(value, rule(), [(opening(), False)], AT + timedelta(seconds=10), "0", 10 if exit_kind == "time" else None)
    assert out["state"] == "CLOSE_PENDING" and len(out["events"]) == 1


def test_half_second_old_quote_is_fresh_and_observer_uses_the_same_availability_rule():
    observed = []
    out = replay_margin(terms(), rule(), [(opening(), False)], AT + timedelta(microseconds=500000), "0", None,
                        observe=lambda *row: observed.append(row))
    assert out["mark"]["status"] == "FRESH" and D(out["equity_quote"]) == D(98)
    assert observed[-1][-1] == D(98)


@pytest.mark.parametrize("side,level,closing_bid,closing_ask", [("long", "95", "95", "96"), ("short", "105", "104", "105")])
def test_scheduled_protection_edit_is_applied_on_its_clock_and_drives_a_later_exact_stop(side, level, closing_bid, closing_ask):
    value = terms(side)
    changes = [{"after_open_seconds": 1, "stop_loss": level}]
    out = replay_margin(value, rule(), [(opening(side), False), (opening(side, 1), False),
                        (top(2, closing_bid, closing_ask), False)], AT + timedelta(seconds=3), "0", None, edits=changes)
    assert out["state"] == "CLOSED"
    assert out["events"][1] == {"at": iso(AT + timedelta(seconds=1)), "action": "PAPER_EDIT", "requested_levels": {"stop_loss": level}, "mark": "99" if side == "long" else "101"}
    assert out["events"][-1]["action"] == "PAPER_STOP"
    assert "stop_loss" not in value  # Caller registration is not rewritten.


def test_refused_crossed_edit_is_recorded_and_closed_venue_defers_a_safe_edit():
    edits = [{"after_open_seconds": 1, "take_profit": "99"}, {"after_open_seconds": 2, "stop_loss": "90", "take_profit": "110"}]
    out = replay_margin(terms(), rule(), [(opening(), False), (opening(second=1), False), (opening(second=2), True),
                        (opening(second=3), False), (top(4, "110", "111"), False)], AT + timedelta(seconds=5), "0", None, edits=edits)
    assert [event["action"] for event in out["events"]] == ["PAPER_OPEN", "PAPER_EDIT_REFUSED", "PAPER_EDIT", "PAPER_TARGET"]
    assert out["events"][1] == {"at": iso(AT + timedelta(seconds=1)), "action": "PAPER_EDIT_REFUSED", "requested_levels": {"take_profit": "99"}, "mark": "99"}
    assert out["events"][2] == {"at": iso(AT + timedelta(seconds=3)), "action": "PAPER_EDIT", "requested_levels": {"stop_loss": "90", "take_profit": "110"}, "mark": "99"}


@pytest.mark.parametrize("count", [1, 32])
def test_scheduled_edit_count_bounds_preserve_each_declared_time_and_price(count):
    edits = [{"after_open_seconds": n + 1, "take_profit": str(110 + n)} for n in range(count)]
    assert list(protection_edits(edits)) == edits


@pytest.mark.parametrize("edits", [[], [{"after_open_seconds": n + 1, "stop_loss": "90"} for n in range(33)],
                                     [{"after_open_seconds": 1, "stop_loss": "90"}] * 2,
                                     [{"after_open_seconds": 1, "stop_loss": "0"}],
                                     [["after_open_seconds", "stop_loss"]],
                                     ({"after_open_seconds": 1, "stop_loss": "90"},)])
def test_invalid_edit_cardinality_shape_order_or_nonpositive_level_is_rejected(edits):
    with pytest.raises(ValueError):
        protection_edits(edits)


@pytest.mark.parametrize("change", [{"min_risk_coef": "2", "max_risk_coef": "2"},
                                    {"min_risk_coef": "1", "max_risk_coef": "10001", "risk_coef_step": "1"},
                                    {"symbol": "BTCTMN", "quote": "TMN"}])
def test_valid_singleton_maximum_grid_and_toman_identity_are_preserved(change):
    value = {**rule(), **change}
    assert market_rule(value) == value


@pytest.mark.parametrize("change", [{"min_risk_coef": "3", "max_risk_coef": "2"},
                                    {"min_risk_coef": "1", "max_risk_coef": "10002", "risk_coef_step": "1"},
                                    {"min_risk_coef": "1", "max_risk_coef": "3", "risk_coef_step": "0.0001"},
                                    {"symbol": "ETHUSDT"}, {"symbol": "BTCUSD", "quote": "USD"},
                                    {"symbol": "btcUSDT", "base": "btc"}])
def test_invalid_margin_grid_and_identity_reject_before_modeling(change):
    with pytest.raises(ValueError):
        market_rule({**rule(), **change})


@pytest.mark.parametrize("operation", ["rule", "request", "preview", "money"])
def test_incomplete_public_objects_raise_a_validation_error(operation):
    value, requested, venue = terms(), request(), rule()
    if operation == "rule":
        del venue["symbol"]
        function = lambda: market_rule(venue)
    elif operation == "request":
        del requested["market"]
        function = lambda: margin_request(requested, venue)
    elif operation == "preview":
        del value["market"]
        function = lambda: preview_terms(value, requested, venue)
    else:
        value["trade_fee"] = {"currency": "USDT"}
        function = lambda: preview_terms(value, requested, venue)
    with pytest.raises(ValueError):
        function()


@pytest.mark.parametrize("risk", ["1.1", "1.4", "2.0"])
def test_request_grid_is_offset_from_its_declared_minimum_including_endpoints(risk):
    venue = {**rule(), "min_risk_coef": "1.1", "max_risk_coef": "2.0", "risk_coef_step": "0.3"}
    value = {**request(), "risk_coef": risk}
    assert margin_request(value, venue) == value


@pytest.mark.parametrize("side,key", [(side, key) for side in ("long", "short") for key in ("stop_loss", "take_profit")])
def test_entry_protection_cannot_equal_the_entry_price(side, key):
    with pytest.raises(ValueError):
        margin_request({**request(terms(side)), key: "100"}, rule())


@pytest.mark.parametrize("field", ["collateral", "open_price"])
def test_request_collateral_and_open_price_are_strictly_positive(field):
    with pytest.raises(ValueError):
        margin_request({**request(), field: "0"}, rule())


@pytest.mark.parametrize("side,field,number", [("long", "liquidity_price", "70"), ("long", "call_price", "100"),
                                             ("long", "liquidity_price", "0"), ("short", "call_price", "100"), ("short", "liquidity_price", "130")])
def test_preview_call_and_liquidation_levels_are_strictly_ordered_and_positive(side, field, number):
    value = {**terms(side), field: number}
    with pytest.raises(ValueError):
        preview_terms(value, request(terms(side)), rule())


@pytest.mark.parametrize("change", [{"collateral": {"currency": "BTC", "value": "100"}},
                                    {"collateral": {"currency": "USDT", "value": "101"}},
                                    {"loan": {"currency": "USDT", "value": "0"}}, {"stop_loss": "90"}])
def test_preview_refuses_unrequested_protection_wrong_collateral_or_zero_loan(change):
    with pytest.raises(ValueError):
        preview_terms({**terms(), **change}, request(), rule())


def test_preview_empty_optional_echo_is_absent_and_requested_levels_must_match():
    value = {**terms(), "stop_loss": ""}
    assert "stop_loss" not in preview_terms(value, request(), rule())
    requested = {**request(), "stop_loss": "90"}
    with pytest.raises(ValueError):
        preview_terms({**terms(), "stop_loss": "89"}, requested, rule())


@pytest.mark.parametrize("count", [10000, 10001])
def test_quote_count_limit_is_inclusive_and_equal_availability_times_are_legal(count):
    points = [(opening(), False)] * count
    if count == 10001:
        with pytest.raises(ValueError):
            replay_margin(terms(), rule(), points, AT + timedelta(seconds=1), "0", None)
    else:
        out = replay_margin(terms(), rule(), points, AT + timedelta(seconds=1), "0", None)
        assert out["state"] == "OPEN" and len(out["events"]) == 1


@pytest.mark.parametrize("case", ["cutoff", "foreign_symbol", "nonboolean_state"])
def test_quote_identity_end_cutoff_and_market_state_are_validation_boundaries(case):
    point = top(1) if case == "cutoff" else replace(opening(), symbol="ETHUSDT") if case == "foreign_symbol" else opening()
    with pytest.raises(ValueError):
        replay_margin(terms(), rule(), [(point, 0 if case == "nonboolean_state" else False)], AT + timedelta(seconds=1), "0", None)


def test_holding_duration_equal_to_preview_lifetime_is_valid():
    value = deepcopy(terms())
    out = replay_margin(value, rule(), [(opening(), False)], AT + timedelta(seconds=1), "0", value["max_age"])
    assert out["state"] == "OPEN"
