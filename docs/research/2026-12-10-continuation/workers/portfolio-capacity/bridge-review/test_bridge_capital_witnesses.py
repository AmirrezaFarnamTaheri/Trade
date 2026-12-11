"""Independent bridge witnesses: actual capital, exact quanta, and atomic continuity.

Run with the reviewed checkout's gym-core/src and gym-core on PYTHONPATH.
Fixture factories provide declared inputs; the oracle below uses only Fraction,
the supplied book, initial balances, and reported individual canonical fills.
"""

import copy
from datetime import timedelta
from fractions import Fraction

import pytest
from gym.domain.autonomous_paper import SCHEMA_V2
from gym.domain.model import iso
from gym.domain.persistent_paper import TREASURY_HOLD
from gym.domain.strategy import digest
from gym.services import autonomous_paper as autonomous
from gym.services import autonomous_paper_bridge as bridge
from gym.services import persistent_paper as accounts
from gym.services import persistent_paper_decisions as decisions
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.support import START
from tests.test_autonomous_paper import request as native_request
from tests.test_autonomous_paper_bridge import bridge_fixture
from tests.test_persistent_paper import opening


def _records(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return [registry.read_record(*row) for row in registry.conn.execute("SELECT id,body FROM events ORDER BY seq")]


def _balances(result):
    return {(row["asset"], row["class"], row["sub_key"]): int(row["quanta"])
            for row in result["report"]["account"]["balances"]}


def _fixture(tmp_path, monkeypatch, *, simulation="FULL_FILL_AT_SUPPLIED_BOOK", shared=False):
    value, native, _, _ = bridge_fixture(tmp_path, monkeypatch)
    source_root = tmp_path / "autonomous"
    native_value = native_request()
    if shared:
        native_value.update(schema=SCHEMA_V2, request_id="shared-source", **{
            "from": iso(START + timedelta(minutes=1)),
            "capacity": {"mode": "SHARED_BEST_LEVEL_V1", "max_participation": "0.5",
                         "allocation": "ACCOUNT_SCOPE_PRIORITY_V1"}})
        native_value["mandate"]["mandate_id"] = "research-mandate"
        native_value["accounts"][0].update(account_id="case-1", opening_holdings={"BTC": {
            "quantity": "0.25", "entry_price": "999.12345678", "acquired_at": iso(START - timedelta(days=1)),
            "known_at": iso(START - timedelta(hours=1)), "evidence_ref": "declared:separate-native-lot"}})
        source_root = tmp_path / "autonomous-v2"
        native = autonomous.autonomous_paper_research(source_root, native_value, market_root=tmp_path / "source")
        target = native["report"]["accounts"][0]["targets"][-1]
        value["source"].update(registration_id=native["registration_id"], result_id=native["record_id"],
                               report_sha256=native["report_sha256"], target_at=target["at"])
    value["simulation"] = simulation
    value["mandate"].update(max_order_quote="20000", max_total_notional="20000", max_gross_weight="1")
    value["markets"][0].update(bid="99.123456", ask="100.123457", fee_rate="0.00371")
    value["markets"][1].update(bid="49.123455", ask="50.123457", fee_rate="0.0061")
    original = opening()
    original.update(opening_cash="300", opening_positions=[
        {"symbol": "BTCUSDT", "quantity": "10.12345678", "cost_basis_quote": "756.123456"},
        {"symbol": "ETHUSDT", "quantity": "0.33333333", "cost_basis_quote": "12.345678"}],
        treasury={key: copy.deepcopy(native_value["accounts"][0][key]) for key in ("minimum_buffer", "liabilities")})
    root = tmp_path / "actual-account"
    initial = accounts.initialize_paper_account(root, original)

    def run():
        return bridge.autonomous_paper_account_bridge(root, value, autonomous_root=source_root,
                                                     evidence_root=tmp_path / "evidence")

    return root, original, value, native, initial, run


def _ceil(value):
    return -((-value.numerator) // value.denominator)


def _verify_fills_and_balances(original, value, result):
    """Reconstruct all available assets using request prices and integer postings."""
    protected = 300_000_000
    expected = {"USDT": int(Fraction(original["opening_cash"]) * 10**6) - protected}
    original_units = {row["symbol"]: Fraction(row["quantity"]) for row in original["opening_positions"]}
    for symbol in ("BTCUSDT", "ETHUSDT"):
        expected[symbol[:-4]] = int(original_units.get(symbol, 0) * 10**8)
    books = {row["symbol"]: row for row in value["markets"]}
    for order in result["report"]["orders"]:
        if order["status"] != "SETTLED_SIMULATION":
            continue
        book = books[order["symbol"]]
        side = order["side"]
        price = Fraction(book["ask"] if side == "BUY" else book["bid"])
        assert Fraction(order["modeled_price"]) == price
        cumulative = 0
        previous_principal = 0
        for item in order["fills"]:
            fill = item["fill"]
            quantity = fill["base_quanta"]
            assert quantity > 0 and fill["fee_asset"] == {"asset": "USDT", "atomic_exponent": 6}
            cumulative += quantity
            exact_quote = Fraction(cumulative, 10**8) * price * 10**6
            principal = _ceil(exact_quote) if side == "BUY" else exact_quote.__floor__()
            assert fill["quote_quanta"] == principal - previous_principal
            exact_fee = Fraction(quantity, 10**8) * price * Fraction(book["fee_rate"]) * 10**6
            assert fill["fee_quanta"] == _ceil(exact_fee)
            previous_principal = principal
            expected[order["symbol"][:-4]] += quantity if side == "BUY" else -quantity
            expected["USDT"] += (-fill["quote_quanta"] if side == "BUY" else fill["quote_quanta"]) - fill["fee_quanta"]
        assert Fraction(cumulative, 10**8) == Fraction(order["executable_quantity"])
    balances = _balances(result)
    assert balances[("USDT", "RESERVATION_HOLD", TREASURY_HOLD)] == protected
    for asset, quantity in expected.items():
        assert balances.get((asset, "ASSET_AVAILABLE", ""), 0) == quantity
        assert quantity >= 0
    assert not [(key, quantity) for key, quantity in balances.items() if quantity
                and key[1] in ("RESERVATION_HOLD", "CLEARING_UNSETTLED", "ASSET_IN_TRANSIT", "SUSPENSE_UNRECONCILED")
                and key != ("USDT", "RESERVATION_HOLD", TREASURY_HOLD)]
    marks = {symbol: (Fraction(row["bid"]) + Fraction(row["ask"])) / 2 for symbol, row in books.items()}
    opening_nav = Fraction(original["opening_cash"]) + sum(original_units.get(symbol, 0) * mark for symbol, mark in marks.items())
    closing_nav = Fraction(expected["USDT"] + protected, 10**6) + sum(
        Fraction(expected[symbol[:-4]], 10**8) * mark for symbol, mark in marks.items())
    assert Fraction(result["report"]["attribution"]["opening_nav"]) == opening_nav
    assert Fraction(result["report"]["attribution"]["closing_nav"]) == closing_nav
    return expected


@pytest.mark.parametrize("simulation", ["FULL_FILL_AT_SUPPLIED_BOOK", "UNKNOWN_DELIVERY_LATE_FILL"])
@pytest.mark.parametrize("shared", [False, True])
def test_bridge_reduces_actual_inventory_with_zero_available_cash_and_exact_quote_fees(tmp_path, monkeypatch, simulation, shared):
    _, original, value, native, initial, run = _fixture(tmp_path, monkeypatch, simulation=simulation, shared=shared)
    assert _balances(initial).get(("USDT", "ASSET_AVAILABLE", ""), 0) == 0
    result = run()
    report = result["report"]
    assert result["previous_state_id"] == initial["state_id"] and result["revision"] == 2
    assert report["status"] == "SIMULATED"
    assert report["proposal_basis"] == "AUTONOMOUS_POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS"
    order, = report["orders"]
    assert (order["symbol"], order["side"]) == ("BTCUSDT", "SELL")
    exact_full_fee = Fraction(order["executable_quantity"]) * Fraction(value["markets"][0]["bid"]) * Fraction("0.00371") * 10**6
    fee_padding = 1 if simulation == "UNKNOWN_DELIVERY_LATE_FILL" else 0
    assert sum(row["fill"]["fee_quanta"] for row in order["fills"]) == _ceil(exact_full_fee) + fee_padding
    marks = {row["symbol"]: (Fraction(row["bid"]) + Fraction(row["ask"])) / 2 for row in value["markets"]}
    positions = {row["symbol"]: Fraction(row["quantity"]) for row in original["opening_positions"]}
    investable_nav = sum(quantity * marks[symbol] for symbol, quantity in positions.items())
    target = Fraction(report["automation_source"]["selected_target"]["weights"]["BTCUSDT"])
    exact_sale = positions["BTCUSDT"] - investable_nav * target / marks["BTCUSDT"]
    assert Fraction(order["planned_quantity"]) == Fraction((exact_sale * 10**8).__floor__(), 10**8)
    expected = _verify_fills_and_balances(original, value, result)
    assert expected["ETH"] == 33_333_333
    assert expected["USDT"] > 0  # Receipt sale proceeds become available for a later decision.
    assert any(row["symbol"] == "ETHUSDT" and row["reason"] == "CASH_OR_RESERVE" for row in report["planner_trace"])
    lots = {row["identity"]["holding_asset"]: row for row in report["account"]["lots"]}
    assert lots["ETH"]["cost_basis_quanta"] == 12_345_678
    removed_cost = 756_123_456 - lots["BTC"]["cost_basis_quanta"]
    net_proceeds = sum(row["fill"]["quote_quanta"] - row["fill"]["fee_quanta"] for row in order["fills"])
    assert lots["BTC"]["realized_pnl_quanta"] == net_proceeds - removed_cost
    assert lots["BTC"]["open_quanta"] == expected["BTC"]
    assert report["automation_source"]["report_sha256"] == native["report_sha256"]
    assert report["automation_source"]["native_balances_imported"] is False
    assert report["automation_source"]["native_fills_imported"] is False
    assert report["treasury_payments_executed"] is False
    assert run() == result


def test_bridge_revision_and_historical_retry_preserve_previous_snapshot(tmp_path, monkeypatch):
    root, original, value, _, _, run = _fixture(tmp_path, monkeypatch)
    first_request = copy.deepcopy(value)
    first = run()
    first_records = _records(root)
    value["request_id"] = "next-actual-capital"
    later = START + timedelta(minutes=32, seconds=10)
    value["as_of"] = iso(later)
    for market in value["markets"]:
        market.update(observed_at=iso(later), available_at=iso(later))
    monkeypatch.setattr(bridge, "now_utc", lambda: later)
    with pytest.raises(ValueError, match="stale expected account revision"):
        run()
    assert _records(root) == first_records
    assert accounts.read_paper_account(root, "case-1") == first
    value["expected_account_revision"] = 2
    second = run()
    assert second["previous_state_id"] == first["state_id"] and second["revision"] == 3
    assert any(row["symbol"] == "ETHUSDT" and row["side"] == "BUY" for row in second["report"]["orders"])
    assert _balances(second)[("USDT", "RESERVATION_HOLD", TREASURY_HOLD)] == 300_000_000
    first_balances = _balances(first)
    next_opening = copy.deepcopy(original)
    next_opening["opening_cash"] = str(Fraction(first_balances[("USDT", "ASSET_AVAILABLE", "")] + 300_000_000, 10**6))
    for row in next_opening["opening_positions"]:
        row["quantity"] = str(Fraction(first_balances[(row["symbol"][:-4], "ASSET_AVAILABLE", "")], 10**8))
    _verify_fills_and_balances(next_opening, value, second)
    value.clear()
    value.update(first_request)
    assert run() == first
    assert accounts.read_paper_account(root, "case-1") == second


def test_bridge_abstention_keeps_nonempty_positions_basis_and_reserved_cash(tmp_path, monkeypatch):
    root, _, value, _, initial, run = _fixture(tmp_path, monkeypatch)
    value["proposal"]["evidence"][1]["references"][0]["source_id"] = "unavailable"
    result = run()
    assert result["revision"] == 2 and result["report"]["status"] == "ABSTAIN"
    assert result["report"]["orders"] == []
    assert result["report"]["account"] == initial["report"]["account"]
    assert result["report"]["financial_journal"] == initial["report"]["financial_journal"]
    assert result["report"]["financial_account_updated"] is False
    assert _balances(result)[("USDT", "RESERVATION_HOLD", TREASURY_HOLD)] == 300_000_000
    assert result["report"]["automation_source"]["bridge_request_sha256"] == digest(value)
    assert accounts.read_paper_account(root, "case-1") == result


def test_bridge_private_sale_failure_never_changes_authoritative_reserve_or_lots(tmp_path, monkeypatch):
    root, original, value, _, initial, run = _fixture(tmp_path, monkeypatch, simulation="UNKNOWN_DELIVERY_LATE_FILL")
    original_fill, fired = WorkflowOMS.fill, False

    def interrupt_after_private_fill(*args, **kwargs):
        nonlocal fired
        receipt = original_fill(*args, **kwargs)
        if not fired:
            fired = True
            raise KeyboardInterrupt("independent interruption after private inventory sale")
        return receipt

    monkeypatch.setattr(WorkflowOMS, "fill", interrupt_after_private_fill)
    with pytest.raises(KeyboardInterrupt, match="private inventory sale"):
        run()
    assert accounts.read_paper_account(root, "case-1") == initial
    rows = _records(root)
    assert [row["record_type"] for row in rows] == ["ACCOUNT_STATE", "DECISION", "FAILED_ATTEMPT"]
    assert rows[-1]["authoritative_account_unchanged"] is True
    assert rows[1]["automation_source"]["bridge_request_sha256"] == digest(value)
    monkeypatch.setattr(decisions, "capture_sources", lambda *args: pytest.fail("retry tried to refresh frozen evidence"))
    recovered = run()
    _verify_fills_and_balances(original, value, recovered)
    assert recovered["revision"] == 2 and run() == recovered
    assert [row["record_type"] for row in _records(root)] == ["ACCOUNT_STATE", "DECISION", "FAILED_ATTEMPT", "ACCOUNT_STATE"]
    assert accounts.read_paper_account(root, "case-1") == recovered
