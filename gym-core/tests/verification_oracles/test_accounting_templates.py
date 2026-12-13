"""Verify all 12 canonical double-entry templates, conservation laws, and NAV clearing exclusion."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ObservedFactCommand,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    AccountingTransaction,
    DoubleEntryLedger,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.lot_projection import (
    LotEvent,
    LotIdentity,
    LotMutation,
    ThesisLot,
)
from gym.domain.accounting.templates import (
    TradeFillTerms,
    external_account_postings,
    external_deposit_postings,
    external_withdrawal_initiate_postings,
    external_withdrawal_settle_postings,
    forced_liquidation_postings,
    internal_lot_crossing_events,
    maker_rebate_credit_postings,
    maker_rebate_unlock_postings,
    margin_borrow_draw_postings,
    margin_interest_accrual_postings,
    margin_repay_postings,
    opening_balance_postings,
    order_reservation_postings,
    residual_hold_release_postings,
    spot_fill_postings,
    trade_reversal_bust_postings,
)
from gym.domain.accounting.valuation import ValuationMark, value_account
from gym.domain.instruments.quanta import AssetScaleSpec


def _commit(
    store: FinancialStore,
    scope: LedgerScope,
    seq: int,
    key: str,
    kind: str,
    postings,
    *,
    lot_events=(),
    at=None,
) -> int:
    at = at or datetime(2026, 12, 1, tzinfo=UTC)
    tx = AccountingTransaction(scope, key, kind, postings, origin_frame_id="a" * 64, lot_events=lot_events)
    if kind in {"SPOT_FILL", "FORCED_LIQUIDATION", "TRADE_REVERSAL"}:
        return store.commit_transaction(
            ObservedFactCommand(tx, f"obs:{key}", f"{kind}:{key}".encode(), at),
            committed_at=at,
        ).seq
    return store.commit_transaction(ProposalAdmissionCommand(tx, seq), committed_at=at).seq


def test_all_twelve_templates_conserve_commodities_and_exclude_clearing_from_nav(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite3")
    scope = LedgerScope(FinancialEnvironment.PAPER, "nobitex", "margin-lab-1")
    usdt = AssetScaleSpec("USDT", 6)
    btc = AssetScaleSpec("BTC", 8)
    bnb = AssetScaleSpec("BNB", 8)
    t0 = datetime(2026, 12, 1, tzinfo=UTC)

    # 1. Opening + 2. External deposit + 2b/2c in-transit withdrawal settlement
    seq = _commit(store, scope, 0, "t1-open", "OPENING_BALANCE", opening_balance_postings(usdt, 500_000_000), at=t0)
    seq = _commit(store, scope, seq, "t2-dep", "EXT_DEPOSIT", external_deposit_postings(usdt, 500_000_000), at=t0)
    seq = _commit(store, scope, seq, "t2-bnb", "EXT_DEPOSIT_BNB", external_deposit_postings(bnb, 10_000_000), at=t0)
    seq = _commit(
        store,
        scope,
        seq,
        "t2b-wdr",
        "EXT_WITHDRAW_INIT",
        external_withdrawal_initiate_postings(usdt, 100_000_000, "xfer-1", fee_quanta=1_000_000),
        at=t0,
    )
    seq = _commit(
        store,
        scope,
        seq,
        "t2c-settle",
        "EXT_WITHDRAW_SETTLE",
        external_withdrawal_settle_postings(usdt, 100_000_000, "xfer-1"),
        at=t0,
    )

    # 3. Reservation hold (principal USDT + 3rd-asset BNB fee) + 4/5. Spot fill w/ 3rd-asset fee + 6. Hold release
    res_postings = order_reservation_postings(usdt, 200_000_000, "ord-1") + order_reservation_postings(
        bnb, 2_000_000, "ord-1"
    )
    seq = _commit(store, scope, seq, "t3-res", "ORDER_RESERVE", res_postings, at=t0)
    lot_a = LotIdentity("lot-a", "swing", "majors", "th-1", "BTC", "nobitex:BTCUSDT", "USDT")
    lot_b = LotIdentity("lot-b", "maker", "mm", "th-2", "BTC", "nobitex:BTCTMN", "USDT")
    fill = TradeFillTerms("ord-1", "fill-1", "BUY", btc, usdt, 200_000, 198_000_000, bnb, fee_quanta=1_500_000)
    seq = _commit(
        store,
        scope,
        seq,
        "t4-fill",
        "SPOT_FILL",
        spot_fill_postings(fill),
        lot_events=(LotEvent(lot_a, LotMutation.OPEN, 200_000, 200_000, 198_000_000),),
        at=t0,
    )
    seq = _commit(
        store,
        scope,
        seq,
        "t6-rel",
        "HOLD_RELEASE",
        residual_hold_release_postings(usdt, 2_000_000, "ord-1") + residual_hold_release_postings(bnb, 500_000, "ord-1"),
        at=t0,
    )

    # 5a/5b. Maker rebate credit + spendable unlock
    seq = _commit(store, scope, seq, "t5a-reb", "REBATE_CREDIT", maker_rebate_credit_postings(usdt, 500_000, "fill-2"), at=t0)
    seq = _commit(store, scope, seq, "t5b-unl", "REBATE_UNLOCK", maker_rebate_unlock_postings(usdt, 500_000, "fill-2"), at=t0)

    # 7. Internal cross-thesis lot transfer (zero cash postings, preserves original cost basis)
    xfer_events = internal_lot_crossing_events(
        seller_lot=ThesisLot(lot_a, 200_000, 198_000_000, 0, 1, 1),
        buyer_identity=lot_b,
        quanta=100_000,
    )
    seq = _commit(store, scope, seq, "t7-xfer", "INTERNAL_XFER", (), lot_events=xfer_events, at=t0)

    # 8. Margin borrow draw, interest accrual & partial repay + 10. Forced liquidation leaving unmasked deficit
    seq = _commit(store, scope, seq, "t8a-draw", "MARGIN_BORROW", margin_borrow_draw_postings(usdt, 300_000_000, "pos-1"), at=t0)
    seq = _commit(store, scope, seq, "t8b-int", "MARGIN_INTEREST", margin_interest_accrual_postings(usdt, 5_000_000, "pos-1"), at=t0)
    seq = _commit(
        store,
        scope,
        seq,
        "t8c-rep",
        "MARGIN_REPAY",
        margin_repay_postings(usdt, principal_quanta=50_000_000, interest_quanta=2_000_000, margin_pos_id="pos-1"),
        at=t0,
    )
    seq = _commit(
        store,
        scope,
        seq,
        "t10-liq",
        "FORCED_LIQUIDATION",
        forced_liquidation_postings(
            liquidation_id="liq-1",
            margin_pos_id="pos-1",
            collateral_scale=usdt,
            seized_collateral_quanta=200_000_000,
            debt_scale=usdt,
            repaid_principal_quanta=250_000_000,
            repaid_interest_quanta=3_000_000,
            liquidation_fee_quanta=1_000_000,
            deficit_quanta=54_000_000,
        ),
        at=t0,
    )

    # 9. Trade reversal / bust on spot fill (closes the busted open lots atomically)
    bust_lots = (
        LotEvent(lot_a, LotMutation.CLOSE, -100_000, 0, -99_000_000, 0),
        LotEvent(lot_b, LotMutation.CLOSE, -100_000, 0, -99_000_000, 0),
    )
    _commit(store, scope, seq, "t9-bust", "TRADE_REVERSAL", trade_reversal_bust_postings(fill), lot_events=bust_lots, at=t0)

    # Check CLEARING_EXCHANGE_SWAP sums to 0 after trade reversal and NEVER contributes to NAV
    marks = {
        "BTC": ValuationMark("BTC", t0, t0, Decimal("100000"), Decimal("99900"), Decimal("100100"), Decimal("90000"), Decimal("110000"), "m1"),
        "BNB": ValuationMark("BNB", t0, t0, Decimal("500"), Decimal("499"), Decimal("501"), Decimal("400"), Decimal("600"), "m2"),
    }
    snapshot = FinancialStore.scope_snapshot(store.path, scope)
    balances = snapshot.balances
    clearing_by_asset: dict[str, int] = {}
    for acct, qty in balances:
        if acct.account_class == AccountClass.CLEARING_EXCHANGE_SWAP:
            clearing_by_asset[acct.scale.asset] = clearing_by_asset.get(acct.scale.asset, 0) + qty
    assert all(total == 0 for total in clearing_by_asset.values())
    deficit = [qty for acct, qty in balances if acct.account_class == AccountClass.LIABILITY_DEFICIT]
    assert deficit == [-54_000_000]  # Negative equity liability NEVER clamped to 0!

    val = value_account(balances, "USDT", marks, t0, timedelta(minutes=5))
    without_clearing = tuple(
        (acct, qty) for acct, qty in balances if acct.account_class != AccountClass.CLEARING_EXCHANGE_SWAP
    )
    assert val == value_account(without_clearing, "USDT", marks, t0, timedelta(minutes=5))
    assert val.marked is not None and val.executable is not None and val.stress is not None


def test_same_asset_liquidation_rejects_deficit_shortfall():
    usdt = AssetScaleSpec("USDT", 6)
    with pytest.raises(AccountingInvariantError, match="conserve"):
        forced_liquidation_postings(
            liquidation_id="liq-bad",
            margin_pos_id="pos-bad",
            collateral_scale=usdt,
            seized_collateral_quanta=10,
            debt_scale=usdt,
            repaid_principal_quanta=20,
            repaid_interest_quanta=0,
            liquidation_fee_quanta=0,
            deficit_quanta=0,
        )
    with pytest.raises(AccountingInvariantError, match="commodity"):
        DoubleEntryLedger.apply(
            AccountingTransaction(
                LedgerScope(FinancialEnvironment.BACKTEST, "wallex", "a"),
                "bad-1",
                "TEST",
                (external_account_postings("obs", usdt, 1, 0)[0],),
            ),
            {},
        )


@pytest.mark.parametrize("proceeds", [None, 99, 101, True])
def test_cross_asset_liquidation_requires_exact_declared_conversion_proceeds(proceeds):
    values = {"liquidation_id": "cross-liq", "margin_pos_id": "position",
              "collateral_scale": AssetScaleSpec("BTC", 8), "seized_collateral_quanta": 1000,
              "debt_scale": AssetScaleSpec("USDT", 6), "repaid_principal_quanta": 100,
              "repaid_interest_quanta": 5, "liquidation_fee_quanta": 1, "deficit_quanta": 6}
    if proceeds is not None:
        values["debt_proceeds_quanta"] = proceeds
    with pytest.raises((ValueError, AccountingInvariantError), match="proceeds|conserve"):
        forced_liquidation_postings(**values)


def test_cross_asset_liquidation_conserves_declared_proceeds_and_retains_deficit(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite3")
    scope = LedgerScope(FinancialEnvironment.PAPER, "nobitex", "margin-lab")
    btc, usdt = AssetScaleSpec("BTC", 8), AssetScaleSpec("USDT", 6)
    seq = _commit(store, scope, 0, "open-btc", "OPENING_BALANCE", opening_balance_postings(btc, 1000))
    seq = _commit(store, scope, seq, "draw", "MARGIN_BORROW", margin_borrow_draw_postings(usdt, 100, "pos"))
    seq = _commit(store, scope, seq, "interest", "MARGIN_INTEREST", margin_interest_accrual_postings(usdt, 5, "pos"))
    postings = forced_liquidation_postings(liquidation_id="cross", margin_pos_id="pos", collateral_scale=btc,
        seized_collateral_quanta=1000, debt_scale=usdt, repaid_principal_quanta=100,
        repaid_interest_quanta=5, liquidation_fee_quanta=1, deficit_quanta=6, debt_proceeds_quanta=100)
    head = _commit(store, scope, seq, "liquidation", "FORCED_LIQUIDATION", postings)
    snapshot = FinancialStore.scope_snapshot(store.path, scope)
    rows = {(account.scale.asset, account.account_class, account.sub_key): qty for account, qty in snapshot.balances}
    assert snapshot.head.seq == head
    assert rows.get(("BTC", AccountClass.ASSET_AVAILABLE, ""), 0) == 0
    assert rows[("USDT", AccountClass.ASSET_AVAILABLE, "")] == 100  # no fabricated spendable cash
    assert rows.get(("USDT", AccountClass.LIABILITY_PRINCIPAL, "pos"), 0) == 0
    assert rows.get(("USDT", AccountClass.LIABILITY_INTEREST, "pos"), 0) == 0
    assert rows[("USDT", AccountClass.LIABILITY_DEFICIT, "deficit:pos")] == -6
    assert rows[("USDT", AccountClass.CLEARING_EXCHANGE_SWAP, "liq:cross")] == -100
    assert rows[("BTC", AccountClass.CLEARING_EXCHANGE_SWAP, "liq:cross")] == 1000
