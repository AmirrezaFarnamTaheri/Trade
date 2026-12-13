"""Versioned spot terms preserve exact native accounting for distinct asset scales."""

import copy
from datetime import timedelta

import pytest

from gym.services import persistent_paper as account
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_persistent_paper import decision, opening


def instruments():
    return [{"symbol": "SOLUSDT", "account_tier": "declared-paper-tier", "market_status": "ACTIVE",
             "denomination_epoch": "SOL-6", "effective_from": START.isoformat(),
             "effective_to": (START + timedelta(days=1)).isoformat(), "known_from": START.isoformat(),
             "source_ref": "synthetic-pinned-spot-rules", "basis": "DECLARED_PAPER_INSTRUMENT",
             "rules": {"venue_id": "paper", "instrument_id": "paper:SOLUSDT", "base_asset": "SOL",
                       "quote_asset": "USDT", "base_exponent": 6, "quote_exponent": 6,
                       "qty_step_quanta": 1000, "price_tick": "0.01", "min_qty_quanta": 1000,
                       "max_qty_quanta": None, "min_notional_quote": "5", "max_notional_quote": None,
                       "price_band_low": None, "price_band_high": None, "fee_mode": "quote",
                       "third_fee_asset": None, "third_fee_exponent": None, "maker_fee_rate": "0.001",
                       "taker_fee_rate": "0.001", "supports_post_only": False,
                       "max_expected_partial_fills": 4}}]


def versioned_opening():
    return {**opening(), "schema": "tradinggym-persistent-paper-account/2", "instruments": instruments()}


def versioned_decision():
    value = decision()
    value.update(schema="tradinggym-persistent-paper-decision/2", instruments=instruments())
    value["markets"][0]["symbol"] = "SOLUSDT"
    item = proposal()
    item["instrument_id"] = "paper:SOLUSDT"
    item["evidence"][0]["subject"] = "paper:SOLUSDT"
    value["proposals"] = [item]
    return value


def test_pinned_six_decimal_spot_buy_sell_keeps_exact_lots_and_historical_retry(tmp_path, monkeypatch):
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: account.now_utc())
    initialized = account.initialize_paper_account(tmp_path / "account", versioned_opening())
    request = versioned_decision()
    bought = account.persistent_paper_decision(tmp_path / "account", request, evidence_root=tmp_path / "evidence")
    order, = bought["report"]["orders"]
    assert order["status"] == "SETTLED_SIMULATION"
    assert order["fill"]["base_quanta"] == 4020000
    assert order["fill"]["quote_quanta"] == 402000000
    assert order["fill"]["fee_quanta"] == 402000
    assert bought["report"]["account"]["lots"][0]["cost_basis_quanta"] == 402402000
    assert bought["instruments"] == instruments()
    later = START + timedelta(seconds=10)
    monkeypatch.setattr(account, "now_utc", lambda: later)
    sell = copy.deepcopy(request)
    sell.update(request_id="sell-SOL", expected_account_revision=2, as_of=later.isoformat())
    sell["markets"][0].update(observed_at=later.isoformat(), available_at=later.isoformat())
    sell["proposals"][0]["target_weight"] = "0"
    sold = account.persistent_paper_decision(tmp_path / "account", sell, evidence_root=tmp_path / "evidence")
    lot, = sold["report"]["account"]["lots"]
    assert lot["open_quanta"] == lot["cost_basis_quanta"] == 0
    assert lot["realized_pnl_quanta"] == -4819980
    assert account.persistent_paper_decision(tmp_path / "account", request, evidence_root=tmp_path / "evidence") == bought
    assert account.initialize_paper_account(tmp_path / "account", versioned_opening()) == initialized
    assert account.read_paper_account(tmp_path / "account", "case-1") == sold


@pytest.mark.parametrize("mutation", ["scale", "fee", "missing", "legacy"])
def test_continuation_cannot_rebind_immutable_instrument_terms(tmp_path, monkeypatch, mutation):
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: START)
    initial = account.initialize_paper_account(tmp_path / "account", versioned_opening())
    value = versioned_decision()
    if mutation == "scale":
        value["instruments"][0]["rules"]["base_exponent"] = 8
    elif mutation == "fee":
        value["instruments"][0]["rules"]["taker_fee_rate"] = "0.002"
        value["markets"][0]["fee_rate"] = "0.002"
    elif mutation == "missing":
        value.pop("instruments")
    else:
        value = decision()
    with pytest.raises(ValueError):
        account.persistent_paper_decision(tmp_path / "account", value, evidence_root=tmp_path / "evidence")
    assert account.read_paper_account(tmp_path / "account", "case-1") == initial


@pytest.mark.parametrize("case", ["halted", "expired", "future", "ambiguous", "quote", "fee_mode", "tick", "lot"])
def test_invalid_opening_instrument_terms_create_no_journal(tmp_path, case):
    value = versioned_opening()
    row = value["instruments"][0]
    if case == "halted":
        row["market_status"] = "HALTED"
    elif case == "expired":
        row["effective_from"] = (START - timedelta(days=1)).isoformat()
        row["effective_to"] = START.isoformat()
    elif case == "future":
        row["known_from"] = (START + timedelta(seconds=1)).isoformat()
    elif case == "ambiguous":
        value["instruments"].append(copy.deepcopy(row))
    elif case == "quote":
        row["rules"]["quote_exponent"] = 8
    elif case == "fee_mode":
        row["rules"]["fee_mode"] = "received"
    elif case == "tick":
        row["rules"]["price_tick"] = "0"
    else:
        row["rules"]["qty_step_quanta"] = True
    with pytest.raises(ValueError):
        account.initialize_paper_account(tmp_path / "invalid", value)
    assert not (tmp_path / "invalid" / "experiments.sqlite3").exists()


def test_expired_terms_and_unrepresentable_quantity_fail_before_registration(tmp_path, monkeypatch):
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: account.now_utc())
    initial = account.initialize_paper_account(tmp_path / "account", versioned_opening())
    value = versioned_decision()
    value["markets"][0]["ask_size"] = "1.0000001"
    with pytest.raises(ValueError):
        account.persistent_paper_decision(tmp_path / "account", value, evidence_root=tmp_path / "evidence")
    assert account.read_paper_account(tmp_path / "account", "case-1") == initial
    value = versioned_decision()
    later = START + timedelta(days=1)
    value.update(as_of=later.isoformat(), expires_at=(later + timedelta(minutes=5)).isoformat())
    value["markets"][0].update(observed_at=later.isoformat(), available_at=later.isoformat())
    monkeypatch.setattr(account, "now_utc", lambda: later)
    with pytest.raises(ValueError, match="expired"):
        account.persistent_paper_decision(tmp_path / "account", value, evidence_root=tmp_path / "evidence")
    assert account.read_paper_account(tmp_path / "account", "case-1") == initial


def test_new_terms_retain_partial_fill_fifo_and_treasury_protection(tmp_path, monkeypatch):
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: account.now_utc())
    value = versioned_opening()
    value["treasury"] = {"minimum_buffer": "300", "liabilities": []}
    account.initialize_paper_account(tmp_path / "account", value)
    request = versioned_decision()
    request["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    bought = account.persistent_paper_decision(tmp_path / "account", request, evidence_root=tmp_path / "evidence")
    order, = bought["report"]["orders"]
    assert len(order["fills"]) == 2
    assert sum(row["fill"]["base_quanta"] for row in order["fills"]) == 2814000
    reserve, = [row for row in bought["report"]["account"]["balances"] if row["class"] == "RESERVATION_HOLD"]
    assert int(reserve["quanta"]) == 300000000
    later = START + timedelta(seconds=10)
    monkeypatch.setattr(account, "now_utc", lambda: later)
    request.update(request_id="partial-sale", expected_account_revision=2, as_of=later.isoformat())
    request["markets"][0].update(observed_at=later.isoformat(), available_at=later.isoformat())
    request["proposals"][0]["target_weight"] = "0"
    sold = account.persistent_paper_decision(tmp_path / "account", request, evidence_root=tmp_path / "evidence")
    lot, = sold["report"]["account"]["lots"]
    assert lot["open_quanta"] == lot["cost_basis_quanta"] == 0
    assert lot["realized_pnl_quanta"] == -3373986


def test_versioned_native_order_partial_cancel_and_settlement_use_pinned_scale(tmp_path, monkeypatch):
    from gym.services import paper_order_actions
    from tests.test_paper_order_actions import action, observe, settle, setup, submit

    root, clock, _ = setup(tmp_path, monkeypatch, versioned_opening())
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    value = action({})
    native = versioned_decision()
    native.update(request_id=value["request_id"], as_of=value["as_of"], expires_at=value["expires_at"])
    value["operation"] = {"type": "ADMIT", "decision": native, "replaces_order_id": None,
                          "lease_seconds": 60, "max_fill_events": 4}
    opened = paper_order_actions.apply_paper_order_action(root, value, evidence_root=tmp_path / "evidence")
    order_id, = opened["pending_order_ids"]
    working = observe(tmp_path, clock, opened, "WORKING")
    filled, _ = submit(tmp_path, clock, working, {"type": "FILL", "order_id": order_id, "quantity_quanta": 1000000})
    assert filled["report"]["orders"][0]["fills"][0]["fill"]["quote_quanta"] == 100000000
    cancelling = observe(tmp_path, clock, filled, "BEGIN_CANCEL")
    cancelled = observe(tmp_path, clock, cancelling, "CANCEL_ACK")
    terminal = observe(tmp_path, clock, cancelled, "TERMINAL", 1000000)
    closed = settle(tmp_path, clock, terminal)
    assert not closed["pending_order_ids"]
    assert closed["report"]["account"]["lots"][0]["cost_basis_quanta"] == 100100000
    assert paper_order_actions.apply_paper_order_action(root, value, evidence_root=tmp_path / "evidence") == opened
    assert account.read_paper_account(root, "case-1") == closed


def test_versioned_opening_inventory_uses_its_declared_scale(tmp_path, monkeypatch):
    monkeypatch.setattr(account, "now_utc", lambda: START)
    value = versioned_opening()
    value.update(opening_cash="0", opening_positions=[{"symbol": "SOLUSDT", "quantity": "1.234567",
                                                      "cost_basis_quote": "42.123456"}])
    result = account.initialize_paper_account(tmp_path, value)
    balance, = [row for row in result["report"]["account"]["balances"] if row["class"] == "ASSET_AVAILABLE"]
    assert balance["asset"] == "SOL" and balance["atomic_exponent"] == 6 and int(balance["quanta"]) == 1234567
    assert result["report"]["account"]["lots"][0]["cost_basis_quanta"] == 42123456


def denominated_account(asset, exponent):
    value = versioned_opening()
    value["quote_asset"] = asset
    row = value["instruments"][0]
    row["symbol"] = "SOL" + asset
    row["rules"].update(instrument_id="paper:" + row["symbol"], quote_asset=asset,
                        quote_exponent=exponent, price_tick="1")
    return value


def denominated_decision(asset, exponent):
    value = versioned_decision()
    value["instruments"] = denominated_account(asset, exponent)["instruments"]
    value["mandate"]["quote_asset"] = asset
    symbol = "SOL" + asset
    value["markets"][0]["symbol"] = symbol
    value["proposals"][0]["instrument_id"] = "paper:" + symbol
    value["proposals"][0]["evidence"][0]["subject"] = "paper:" + symbol
    return value


@pytest.mark.parametrize(("asset", "exponent"), [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_non_usdt_persistent_buy_sell_preserves_quote_quanta(tmp_path, monkeypatch, asset, exponent):
    from decimal import Decimal

    from gym.domain.instruments.quanta import AssetScaleSpec
    from tests.test_paper_order_actions import balance

    scale = AssetScaleSpec(asset, exponent)
    source_fixture(tmp_path / "evidence", symbol="SOL" + asset)
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: account.now_utc())
    root = tmp_path / "account"
    initial = account.initialize_paper_account(root, denominated_account(asset, exponent))
    assert balance(initial, asset) == scale.quanta(Decimal("1000"))
    request = denominated_decision(asset, exponent)
    request["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    bought = account.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    assert bought["report"]["status"] == "SIMULATED"
    fills = bought["report"]["orders"][0]["fills"]
    assert len(fills) == 2
    cost = sum(row["fill"]["quote_quanta"] + row["fill"]["fee_quanta"] for row in fills)
    assert bought["report"]["account"]["lots"][0]["cost_basis_quanta"] == cost
    assert balance(bought, asset) == scale.quanta(Decimal("1000")) - cost
    assert balance(bought, "USDT") == 0
    later = START + timedelta(seconds=10)
    monkeypatch.setattr(account, "now_utc", lambda: later)
    sell = copy.deepcopy(request)
    sell.update(request_id="sell-denominated", expected_account_revision=2, as_of=later.isoformat())
    sell["markets"][0].update(observed_at=later.isoformat(), available_at=later.isoformat())
    sell["proposals"][0]["target_weight"] = "0"
    sold = account.persistent_paper_decision(root, sell, evidence_root=tmp_path / "evidence")
    proceeds = sum(row["fill"]["quote_quanta"] - row["fill"]["fee_quanta"]
                   for row in sold["report"]["orders"][0]["fills"])
    lot, = sold["report"]["account"]["lots"]
    assert lot["open_quanta"] == lot["cost_basis_quanta"] == 0
    assert lot["realized_pnl_quanta"] == proceeds - cost
    assert balance(sold, asset) == scale.quanta(Decimal("1000")) - cost + proceeds
    assert account.read_paper_account(root, "case-1") == sold
    assert account.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence") == bought


def test_non_usdt_native_admission_and_explicit_settlement(tmp_path, monkeypatch):
    from gym.services import paper_order_actions
    from tests.test_paper_order_actions import (
        action,
        balance,
        native_order,
        observe,
        settle,
        setup,
        submit,
    )

    root, clock, initial = setup(tmp_path, monkeypatch, denominated_account("USD", 2))
    source_fixture(tmp_path / "evidence", symbol="SOLUSD")
    value = action({})
    native = denominated_decision("USD", 2)
    native.update(request_id=value["request_id"], as_of=value["as_of"], expires_at=value["expires_at"])
    value["operation"] = {"type": "ADMIT", "decision": native, "replaces_order_id": None,
                          "lease_seconds": 60, "max_fill_events": 4}
    opened = paper_order_actions.apply_paper_order_action(root, value, evidence_root=tmp_path / "evidence")
    order_id, = opened["pending_order_ids"]
    assert native_order(opened)["quote"] == {"asset": "USD", "atomic_exponent": 2}
    assert balance(opened, "USD", "RESERVATION_HOLD") > 0
    assert balance(opened, "USDT", "RESERVATION_HOLD") == 0
    worked = observe(tmp_path, clock, opened, "WORKING")
    filled, _ = submit(tmp_path, clock, worked, {"type": "FILL", "order_id": order_id, "quantity_quanta": 1000000})
    fill = filled["report"]["orders"][0]["fills"][0]["fill"]
    assert fill["quote_quanta"] == 10000 and fill["fee_quanta"] == 10
    terminal = observe(tmp_path, clock, filled, "TERMINAL", 1000000)
    closed = settle(tmp_path, clock, terminal)
    assert closed["pending_order_ids"] == []
    assert balance(closed, "USD") == balance(initial, "USD") - 10010
    assert balance(closed, "USD", "RESERVATION_HOLD") == 0
    assert account.read_paper_account(root, "case-1") == closed


def test_non_usdt_quote_cannot_rebind_or_round_treasury(tmp_path, monkeypatch):
    from gym.domain.persistent_paper import validate_opening

    value = denominated_account("USD", 2)
    value["treasury"] = {"minimum_buffer": "1.001", "liabilities": []}
    with pytest.raises(ValueError):
        validate_opening(value)
    source_fixture(tmp_path / "evidence", symbol="SOLUSD")
    monkeypatch.setattr(account, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: START)
    initial = account.initialize_paper_account(tmp_path / "account", denominated_account("USD", 2))
    request = denominated_decision("USD", 2)
    request["mandate"]["quote_asset"] = "USDT"
    with pytest.raises(ValueError):
        account.persistent_paper_decision(tmp_path / "account", request, evidence_root=tmp_path / "evidence")
    assert account.read_paper_account(tmp_path / "account", "case-1") == initial


def test_declared_quote_rejects_malformed_mandate():
    from gym.domain.paper_instruments import declared_quote

    for value in (None, {}, {"mandate": None}, {"mandate": {}}, {"quote_asset": "EUR"}):
        with pytest.raises(ValueError, match="denomination"):
            declared_quote(value)
