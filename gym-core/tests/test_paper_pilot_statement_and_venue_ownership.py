"""B4/B5/B6: required admission risk, the reconciled statement and venue-scoped ownership.

The statement numbers follow the plan's worked paper replay: 1,000 USDT, a two-unit buy at 100 with a
1 USDT fee, then a one-unit sale at 110 with a 1 USDT fee — ending NAV 1,018 marked, 1,016 liquid at a
108 bid, or 1,015 after the assumed liquidation fee.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.templates import opening_balance_postings
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.trading.paper_pilot import (
    SPOT_RISK_REQUIRED,
    PaperPilot,
    is_exposure_increasing,
    require_new_exposure_risk,
)
from gym.services.trading.portfolio_statement import (
    Holding,
    MarkObservation,
    build_statement,
    holdings_from_balances,
)
from gym.services.trading.venue_ownership import (
    INSUFFICIENT_SETTLED_UNITS,
    INSUFFICIENT_SOURCE_FOR_TRANSFER,
    NO_SETTLED_INVENTORY,
    UNKNOWN_TRANSFER,
    TransferState,
    VenueOwnershipLedger,
)

AT = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
USDT = AssetScaleSpec("USDT", 6)
BTC = AssetScaleSpec("BTC", 6)


def _holdings(cash_quanta: int, btc_quanta: int) -> dict[str, Holding]:
    return {
        "USDT": Holding("USDT", USDT, cash_quanta, 0, 0),
        "BTC": Holding("BTC", BTC, btc_quanta, 0, 0),
    }


def _mark(price: str, *, bid: str | None = None, age_seconds: int = 0, depth: str | None = None) -> MarkObservation:
    return MarkObservation(
        asset="BTC",
        observed_at=AT - timedelta(seconds=age_seconds),
        price=Decimal(price),
        bid=None if bid is None else Decimal(bid),
        bid_depth=None if depth is None else Decimal(depth),
    )


def test_statement_reproduces_the_worked_paper_replay():
    after_buy = build_statement(as_of=AT, holdings=_holdings(799_000_000, 2_000_000), marks={"BTC": _mark("100")})
    assert after_buy.cash_quote == Decimal("799")
    assert after_buy.nav_marked == Decimal("999"), "the buy fee is a cost, not a mark adjustment"
    assert after_buy.nav_state == "COMPLETE" and after_buy.liquidation_state == "PARTIAL"

    # Settlement of the sale: 908 cash + one unit marked at 110.
    after_sale = build_statement(as_of=AT, holdings=_holdings(908_000_000, 1_000_000), marks={"BTC": _mark("110", bid="108")})
    assert after_sale.cash_quote == Decimal("908")
    assert after_sale.nav_marked == Decimal("1018")
    assert after_sale.nav_liquidation == Decimal("1016")
    line = next(line for line in after_sale.lines if line.asset == "BTC")
    assert line.mark_price == Decimal("110") and line.mark_age_seconds == 0.0

    with_fee = build_statement(
        as_of=AT,
        holdings=_holdings(908_000_000, 1_000_000),
        marks={"BTC": _mark("110", bid="108")},
        liquidation_fee_quote=Decimal("1"),
    )
    assert with_fee.nav_liquidation == Decimal("1015")


def test_missing_stale_and_thin_marks_are_reported_coverage_states():
    missing = build_statement(as_of=AT, holdings=_holdings(908_000_000, 1_000_000), marks={})
    assert missing.nav_state == "PARTIAL_UNPRICED"
    assert missing.unpriced_assets == ("BTC",)
    assert missing.nav_marked == Decimal("908"), "an unpriced holding contributes nothing and says so"
    assert missing.drawdown_state == "PARTIAL_NAV_ABSTAIN"
    line = next(line for line in missing.lines if line.asset == "BTC")
    assert line.mark_quality == "MISSING_MARK" and line.marked_value_quote is None

    stale = build_statement(
        as_of=AT, holdings=_holdings(908_000_000, 1_000_000), marks={"BTC": _mark("110", age_seconds=7_200)}
    )
    assert stale.nav_state == "PARTIAL_STALE" and stale.stale_assets == ("BTC",)
    assert stale.drawdown_state == "PARTIAL_NAV_ABSTAIN"

    thin = build_statement(
        as_of=AT,
        holdings=_holdings(908_000_000, 1_000_000),
        marks={"BTC": _mark("110", bid="108", depth="0.5")},
    )
    assert thin.liquidation_state == "PARTIAL"
    assert thin.nav_liquidation == Decimal("908"), "an insufficient bid is not a liquidation estimate"


def test_statement_reconciles_or_reports_an_unexplained_residual():
    reconciled = build_statement(
        as_of=AT, holdings=_holdings(908_000_000, 1_000_000), marks={"BTC": _mark("110")}, journal_nav_quote=Decimal("1018")
    )
    assert reconciled.reconciliation_state == "RECONCILED" and reconciled.residual_quote == Decimal(0)

    broken = build_statement(
        as_of=AT, holdings=_holdings(908_000_000, 1_000_000), marks={"BTC": _mark("110")}, journal_nav_quote=Decimal("1030")
    )
    assert broken.reconciliation_state == "UNEXPLAINED_RESIDUAL"
    assert broken.residual_quote == Decimal("-12.000000")

    unreported = build_statement(as_of=AT, holdings=_holdings(908_000_000, 1_000_000), marks={"BTC": _mark("110")})
    assert unreported.reconciliation_state == "NO_JOURNAL_NAV" and unreported.residual_quote is None


def test_holdings_collapse_committed_rows_and_keep_reserved_units_apart(tmp_path):
    store = FinancialStore(tmp_path / "rows.sqlite3")
    scope = LedgerScope(FinancialEnvironment.PAPER, "wallex", "acct-1")
    store.commit_transaction(
        ProposalAdmissionCommand(
            AccountingTransaction(scope, "open", "OPEN",
                                  opening_balance_postings(USDT, 908_000_000) + opening_balance_postings(BTC, 1_000_000),
                                  origin_frame_id="a" * 64),
            0,
        ),
        committed_at=AT,
    )
    holdings = holdings_from_balances(FinancialStore.scope_snapshot(store.path, scope).balances)
    assert holdings["USDT"].settled_quanta == 908_000_000
    assert holdings["BTC"].settled_quanta == 1_000_000
    assert holdings["BTC"].total_quanta == 1_000_000

    pilot = PaperPilot(store, scope)
    statement = pilot.statement(as_of=AT, marks={"BTC": _mark("110", bid="108")})
    assert statement.nav_marked == Decimal("1018") and statement.nav_liquidation == Decimal("1016")


def test_a_new_exposure_cannot_be_admitted_without_a_risk_policy(tmp_path):
    assert is_exposure_increasing("BUY") is True and is_exposure_increasing("SELL") is False
    with pytest.raises(ValueError, match=SPOT_RISK_REQUIRED):
        require_new_exposure_risk("BUY", None)
    require_new_exposure_risk("SELL", None)  # a protective exit needs the envelope, not the gross-risk policy

    store = FinancialStore(tmp_path / "pilot.sqlite3")
    scope = LedgerScope(FinancialEnvironment.PAPER, "wallex", "acct-1")

    class _Envelope:
        side = "BUY"

    pilot = PaperPilot(store, scope)
    with pytest.raises(ValueError, match=SPOT_RISK_REQUIRED):
        pilot.admit_spot(
            order_id="o-1", frame_id="f" * 64, expected_seq=0, terms=None, envelope=_Envelope(),
            scales={}, at=AT,
        )
    assert pilot.order_status("o-1") is None, "a refused admission leaves no financial effect"


def _ledger() -> VenueOwnershipLedger:
    ledger = VenueOwnershipLedger({"USDT": USDT, "BTC": BTC})
    ledger.deposit("wallex", "USDT", 1_000_000_000)
    return ledger


def test_a_sale_cannot_consume_inventory_held_at_another_venue():
    ledger = _ledger()
    ledger.deposit("wallex", "BTC", 2_000_000)

    assert ledger.can_sell("nobitex", "BTC", 1_000_000) == NO_SETTLED_INVENTORY
    assert ledger.sell("nobitex", "BTC", 1_000_000) == NO_SETTLED_INVENTORY
    assert ledger.position("wallex", "BTC").settled_quanta == 2_000_000, "the blocked sale changes nothing"

    transfer = ledger.begin_transfer("t-1", asset="BTC", from_venue="wallex", to_venue="nobitex", amount_quanta=1_000_000)
    assert transfer.state is TransferState.IN_TRANSIT
    assert ledger.can_sell("nobitex", "BTC", 1_000_000) == NO_SETTLED_INVENTORY, "in transit is spendable nowhere"
    assert ledger.total_quanta("BTC") == 2_000_000

    assert ledger.settle_transfer("t-1").state is TransferState.SETTLED
    assert ledger.can_sell("nobitex", "BTC", 1_000_000) is None
    assert ledger.sell("nobitex", "BTC", 1_000_000) is None
    assert ledger.position("nobitex", "BTC").settled_quanta == 0
    assert ledger.position("wallex", "BTC").settled_quanta == 1_000_000


def test_a_transfer_fee_is_charged_once_and_the_total_stays_balanced():
    ledger = _ledger()
    ledger.deposit("wallex", "BTC", 1_000_000_000)
    ledger.begin_transfer("t-2", asset="BTC", from_venue="wallex", to_venue="nobitex", amount_quanta=200_000_000, fee_quanta=1_000_000)

    assert ledger.position("wallex", "BTC").settled_quanta == 799_000_000
    assert ledger.position("nobitex", "BTC").in_transit_quanta == 200_000_000
    assert ledger.total_quanta("BTC") == 999_000_000
    assert ledger.fees_charged("BTC") == 1_000_000

    ledger.settle_transfer("t-2")
    assert ledger.position("nobitex", "BTC").settled_quanta == 200_000_000
    assert ledger.total_quanta("BTC") == 999_000_000, "the same total during transit and after settlement"


def test_two_orders_cannot_reserve_the_last_unit_and_a_rejected_transfer_returns_home():
    ledger = _ledger()
    ledger.deposit("wallex", "BTC", 1_000_000)
    assert ledger.reserve("wallex", "BTC", 800_000) is None
    assert ledger.reserve("wallex", "BTC", 800_000) == INSUFFICIENT_SETTLED_UNITS
    assert ledger.position("wallex", "BTC").spendable_quanta == 200_000

    rejected = ledger.begin_transfer(
        "t-3", asset="BTC", from_venue="wallex", to_venue="nobitex", amount_quanta=500_000
    )
    assert rejected.state is TransferState.REJECTED and rejected.rejection == INSUFFICIENT_SOURCE_FOR_TRANSFER

    ledger.release("wallex", "BTC", 800_000)
    in_flight = ledger.begin_transfer("t-4", asset="BTC", from_venue="wallex", to_venue="nobitex", amount_quanta=600_000)
    assert in_flight.state is TransferState.IN_TRANSIT
    returned = ledger.reject_transfer("t-4", "VENUE_HALTED")
    assert returned.state is TransferState.REJECTED
    assert ledger.position("wallex", "BTC").settled_quanta == 1_000_000
    assert ledger.position("nobitex", "BTC").in_transit_quanta == 0

    with pytest.raises(ValueError, match=UNKNOWN_TRANSFER):
        ledger.settle_transfer("missing")
    with pytest.raises(ValueError):
        ledger.deposit("wallex", "DOGE", 1)


def test_a_venue_scope_is_reported_per_asset_and_venue():
    ledger = _ledger()
    ledger.deposit("wallex", "BTC", 2_000_000)
    ledger.begin_transfer("t-5", asset="BTC", from_venue="wallex", to_venue="nobitex", amount_quanta=1_000_000)

    snapshot = ledger.snapshot()
    assert set(snapshot) == {"USDT", "BTC"}
    btc = {position.venue: position for position in snapshot["BTC"]}
    assert btc["wallex"].settled_quanta == 1_000_000
    assert btc["nobitex"].in_transit_quanta == 1_000_000
