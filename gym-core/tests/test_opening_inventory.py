"""Opening lots are existing assets, not fabricated executions or free capital."""

from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.model import iso
from gym.domain.opening_inventory import validate_opening_inventory
from gym.domain.performance import trade_ledger
from gym.domain.sim import CostModel
from gym.services.portfolio import portfolio
from tests.support import START
from tests.support import quote as book_quote
from tests.test_autonomous_paper import native_fixture


def holdings():
    return {"BTC": {"quantity": "2", "entry_price": "80", "acquired_at": iso(START - timedelta(days=1)),
                    "known_at": iso(START - timedelta(seconds=1)), "evidence_ref": "declared:opening-btc"}}


def test_opening_inventory_requires_causal_exact_declared_basis():
    value = holdings()
    validate_opening_inventory(value, START)
    for key, invalid in (("quantity", "-1"), ("quantity", 2), ("entry_price", "NaN"),
                         ("known_at", iso(START + timedelta(seconds=1))),
                         ("acquired_at", iso(START + timedelta(seconds=1)))):
        changed = {"BTC": {**value["BTC"], key: invalid}}
        with pytest.raises(ValueError):
            validate_opening_inventory(changed, START)


def test_declared_opening_lot_funds_fifo_sell_without_inventing_a_buy():
    orders = [{"status": "FILLED", "ref": "BTCUSDT#1", "side": "SELL", "qty": "1.5", "price": "100",
               "fee": "0.15", "fee_ccy": "USDT", "fill_time": iso(START)}]
    postings = [{"ref": "BTCUSDT#1", "ccy": "USDT", "kind": "sell", "amount": "150"}]
    lot = {"quantity": "2", "cost": "160", "opened_at": iso(START - timedelta(days=1))}
    ledger = trade_ledger(orders, "BTC", quote="USDT", postings=postings, opening_lot=lot)
    assert len(orders) == len(ledger["trades"]) == 1
    assert Decimal(ledger["trades"][0]["pnl"]) == Decimal("29.85")
    assert Decimal(ledger["open"]["quantity"]) == Decimal("0.5")
    assert Decimal(ledger["open"]["cost"]) == 40


def test_partial_fifo_disposals_preserve_rational_cost_and_quantity_exactly():
    lot = {"quantity": "3", "cost": "1", "opened_at": iso(START - timedelta(days=1))}
    order = {"status": "FILLED", "ref": "BTCUSDT#1", "side": "SELL", "qty": "1", "price": "1",
             "fee": "0", "fee_ccy": "USDT", "fill_time": iso(START)}
    ledger = trade_ledger([order], "BTC", quote="USDT", opening_lot=lot)
    assert Fraction(ledger["trades"][0]["exact_cost"]) == Fraction(1, 3)
    assert Fraction(ledger["open"]["exact_cost"]) == Fraction(2, 3)
    assert Fraction(ledger["trades"][0]["exact_cost"]) + Fraction(ledger["open"]["exact_cost"]) == 1
    assert Fraction(ledger["open"]["quantity"]) == 2


def run_portfolio(database, opening, cash=Decimal(700), params=None):
    return portfolio(database, ["BTCUSDT", "ETHUSDT"], START, START + timedelta(minutes=30),
        resolution="1min", cash=cash, strategy_id="ema-trend", params=params or {"fast": 2, "slow": 3},
        cost=CostModel(max_participation=Decimal("0.1")), opening_holdings=opening,
        policy={"method": "equal", "max_weight": "0.4", "cash_buffer": "0.2", "rebalance": True})


def test_native_portfolio_preserves_initial_inventory_and_marks_window_profit(tmp_path):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START - timedelta(seconds=1), "99", "101"), None)
    out = run_portfolio(database, holdings())
    result = out["result"]
    assert result["start_cash"] == "700" and Decimal(result["start_equity"]) == 898
    assert Decimal(result["end"]["net"]) == Decimal(result["end"]["equity"]) - 898
    assert out["inputs"]["portfolio_version"] == 28
    assert result["opening_inventory"]["BTC"]["mark_at"] == iso(START - timedelta(seconds=1))
    assert all(not row["ref"].startswith("opening:") for row in result["postings"])
    attribution = out["performance"]["economic_attribution"]
    assert attribution["reconciled"]
    assert Decimal(attribution["opening_unrealized_component"]) == 38
    assert attribution["directional_attribution"]["status"] == "RECONCILED"
    assert out["performance"]["activity"]["turnover"] != "0.0000"
    database.c.close()


@pytest.mark.parametrize("offset", [0, -121, 1])
def test_opening_inventory_never_values_at_same_future_or_stale_quote(tmp_path, offset):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START + timedelta(seconds=offset), "99", "101"), None)
    with pytest.raises(ValueError, match="fresh strictly prior"):
        run_portfolio(database, holdings())
    database.c.close()


def test_inventory_only_portfolio_can_sell_without_opening_cash(tmp_path):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START - timedelta(seconds=1), "99", "101"), None)
    out = run_portfolio(database, holdings(), cash=Decimal(0))
    orders = out["result"]["markets"]["BTCUSDT"]["orders"]
    assert any(order["status"] == "FILLED" and order["side"] == "SELL" for order in orders)
    assert out["performance"]["economic_attribution"]["reconciled"]
    assert Decimal(out["result"]["balances"]["USDT"]) >= 0
    database.c.close()


def test_warming_strategy_preserves_dust_and_charges_no_opening_fee(tmp_path):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START - timedelta(seconds=1), "99", "101"), None)
    opening = holdings()
    opening["BTC"]["quantity"] = "0.000000001"
    out = run_portfolio(database, opening, params={"fast": 100, "slow": 200})
    assert out["result"]["postings"] == []
    assert Decimal(out["result"]["balances"]["BTC"]) == Decimal("0.000000001")
    assert Decimal(out["result"]["balances"]["USDT"]) == 700
    assert out["performance"]["economic_attribution"]["reconciled"]
    assert all(market["fills"] == 0 for market in out["result"]["markets"].values())
    database.c.close()


def test_latest_bad_opening_receipt_cannot_fall_back_to_older_good_mark(tmp_path):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START - timedelta(seconds=2), "99", "101"), None)
    database.add_book_top(book_quote(START - timedelta(seconds=1), "102", "101"), None)
    with pytest.raises(ValueError, match="fresh strictly prior"):
        run_portfolio(database, holdings())
    database.c.close()


def test_unknown_asset_and_existing_venue_stop_cannot_be_inferred(tmp_path):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START - timedelta(seconds=1), "99", "101"), None)
    with pytest.raises(ValueError, match="map uniquely"):
        run_portfolio(database, {"DOGE": holdings()["BTC"]})
    with pytest.raises(ValueError, match="existing venue stop"):
        run_portfolio(database, holdings(), params={"fast": 2, "slow": 3, "exit_venue_stop": 1, "exit_stop_bps": 100})
    database.c.close()


def test_accepted_eighteen_place_basis_remains_exact_without_trades(tmp_path):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START - timedelta(seconds=1), "99", "101"), None)
    opening = holdings()
    opening["BTC"].update(quantity="1.123456789012345678", entry_price="123456789.123456789012345678")
    out = run_portfolio(database, opening, params={"fast": 100, "slow": 200})
    attribution = out["performance"]["economic_attribution"]
    expected = Fraction(opening["BTC"]["quantity"]) * Fraction(opening["BTC"]["entry_price"])
    assert Fraction(attribution["opening_inventory_cost"]) == expected
    assert Fraction(attribution["open_inventory_cost"]) == expected
    assert attribution["reconciled"]
    database.c.close()


@pytest.mark.parametrize("invalid", [False, [], 0, ""])
def test_explicit_malformed_empty_opening_is_not_an_omitted_input(tmp_path, invalid):
    database = native_fixture(tmp_path)
    with pytest.raises(ValueError):
        run_portfolio(database, invalid)
    database.c.close()


def test_generic_opening_inventory_refuses_unknown_lot_and_minimum_terms(tmp_path):
    database = native_fixture(tmp_path)
    database.add_book_top(book_quote(START - timedelta(seconds=1), "99", "101"), None)
    database.c.execute("DELETE FROM instrument_specs")
    with pytest.raises(ValueError, match="point-in-time lot and minimum"):
        run_portfolio(database, holdings())
    database.c.close()
