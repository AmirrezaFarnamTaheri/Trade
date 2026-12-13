"""Canonical 12-template per-commodity double-entry posting builders (v5.1 §4.1)."""

from dataclasses import dataclass

from ..instruments.quanta import AssetScaleSpec
from .double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    JournalPosting,
    transfer,
)
from .lot_projection import LotEvent, LotMutation, ThesisLotProjection
from .reconciliation import (
    external_account_postings,
    reconciliation_resolution_postings,
)

__all__ = [
    "TradeFillTerms",
    "external_account_postings",
    "external_deposit_postings",
    "external_withdrawal_initiate_postings",
    "external_withdrawal_settle_postings",
    "forced_liquidation_postings",
    "internal_lot_crossing_events",
    "maker_rebate_credit_postings",
    "maker_rebate_unlock_postings",
    "margin_borrow_draw_postings",
    "margin_interest_accrual_postings",
    "margin_repay_postings",
    "opening_balance_postings",
    "order_reservation_postings",
    "reconciliation_resolution_postings",
    "residual_hold_release_postings",
    "spot_fill_postings",
    "trade_reversal_bust_postings",
]


@dataclass(frozen=True, slots=True)
class TradeFillTerms:
    """Immutable economic summary of one venue execution leg."""

    order_id: str
    fill_id: str
    side: str
    base: AssetScaleSpec
    quote: AssetScaleSpec
    base_quanta: int
    quote_quanta: int
    fee_asset: AssetScaleSpec
    fee_quanta: int = 0
    unsettled: bool = False
    proceeds_key: str | None = None

    def __post_init__(self) -> None:
        if self.side not in {"BUY", "SELL"}:
            raise ValueError("trade fill requires BUY or SELL side")
        if any(not isinstance(value, str) or not value.strip() or len(value) > 128
               for value in (self.order_id, self.fill_id)):
            raise ValueError("bounded order_id and fill_id required")
        if any(type(scale) is not AssetScaleSpec for scale in (self.base, self.quote, self.fee_asset)):
            raise ValueError("typed base, quote and fee asset scales required")
        if self.base.asset == self.quote.asset:
            raise ValueError("base and quote assets must differ")
        if any(type(q) is not int or q <= 0 for q in (self.base_quanta, self.quote_quanta)):
            raise ValueError("positive base and quote fill quanta required")
        if type(self.fee_quanta) is not int:
            raise ValueError("exact signed integer fee_quanta required")
        if type(self.unsettled) is not bool:
            raise ValueError("unsettled must be a boolean")
        if self.proceeds_key is not None and (
            self.side != "SELL" or not isinstance(self.proceeds_key, str)
            or not self.proceeds_key.strip() or len(self.proceeds_key) > 256
        ):
            raise ValueError("a bounded proceeds key requires a sale")


def opening_balance_postings(scale: AssetScaleSpec, quanta: int) -> tuple[JournalPosting, JournalPosting]:
    """Template 1: Credit physical opening inventory against opening equity."""
    return transfer(scale, quanta, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE)


def external_deposit_postings(scale: AssetScaleSpec, quanta: int) -> tuple[JournalPosting, JournalPosting]:
    """Template 2a: Record confirmed external deposit into available venue inventory."""
    return transfer(scale, quanta, AccountClass.EQUITY_EXTERNAL_FLOW, AccountClass.ASSET_AVAILABLE)


def external_withdrawal_initiate_postings(
    scale: AssetScaleSpec,
    amount_quanta: int,
    transfer_id: str,
    *,
    fee_quanta: int = 0,
) -> tuple[JournalPosting, ...]:
    """Template 2b: Move withdrawn principal into ASSET_IN_TRANSIT and expense network fee."""
    if not transfer_id or type(fee_quanta) is not int or fee_quanta < 0:
        raise ValueError("valid transfer_id and nonnegative fee_quanta required")
    rows = transfer(
        scale,
        amount_quanta,
        AccountClass.ASSET_AVAILABLE,
        AccountClass.ASSET_IN_TRANSIT,
        destination_key=transfer_id,
    )
    if fee_quanta:
        rows += transfer(scale, fee_quanta, AccountClass.ASSET_AVAILABLE, AccountClass.EXPENSE_TRANSFER)
    return rows


def external_withdrawal_settle_postings(
    scale: AssetScaleSpec,
    amount_quanta: int,
    transfer_id: str,
    *,
    credit_destination: AccountClass = AccountClass.ASSET_AVAILABLE,
) -> tuple[JournalPosting, JournalPosting]:
    """Template 2c: Settle an in-transit transfer into venue balance or external outflow equity."""
    if not transfer_id or credit_destination not in (AccountClass.ASSET_AVAILABLE, AccountClass.EQUITY_EXTERNAL_FLOW):
        raise ValueError("valid transfer_id and settlement destination required")
    return transfer(scale, amount_quanta, AccountClass.ASSET_IN_TRANSIT, credit_destination, source_key=transfer_id)


def order_reservation_postings(
    scale: AssetScaleSpec,
    amount_quanta: int,
    intent_id: str,
) -> tuple[JournalPosting, JournalPosting]:
    """Template 3: Reclassify spendable balance into an order reservation hold."""
    return transfer(scale, amount_quanta, AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD, destination_key=intent_id)


def maker_rebate_credit_postings(
    fee_scale: AssetScaleSpec,
    rebate_quanta: int,
    fill_id: str,
) -> tuple[JournalPosting, JournalPosting]:
    """Template 5a: Credit earned maker rebate to non-spendable CLEARING_UNSETTLED until unlocked."""
    if not fill_id:
        raise ValueError("fill_id required for rebate credit")
    return transfer(
        fee_scale,
        rebate_quanta,
        AccountClass.INCOME_REBATE,
        AccountClass.CLEARING_UNSETTLED,
        destination_key=f"rebate:{fill_id}",
    )


def maker_rebate_unlock_postings(
    fee_scale: AssetScaleSpec,
    rebate_quanta: int,
    fill_id: str,
) -> tuple[JournalPosting, JournalPosting]:
    """Template 5b: Unlock settled maker rebate from CLEARING_UNSETTLED into spendable cash."""
    if not fill_id:
        raise ValueError("fill_id required for rebate unlock")
    return transfer(
        fee_scale,
        rebate_quanta,
        AccountClass.CLEARING_UNSETTLED,
        AccountClass.ASSET_AVAILABLE,
        source_key=f"rebate:{fill_id}",
    )


def spot_fill_postings(fill: TradeFillTerms) -> tuple[JournalPosting, ...]:
    """Template 4 (+ Template 5a): Settle commodity swap through CLEARING_EXCHANGE_SWAP and fee/rebate legs."""
    buy = fill.side == "BUY"
    sent, received = (fill.quote, fill.base) if buy else (fill.base, fill.quote)
    spent, acquired = (fill.quote_quanta, fill.base_quanta) if buy else (fill.base_quanta, fill.quote_quanta)
    if fill.proceeds_key:
        target, target_key = AccountClass.CLEARING_UNSETTLED, fill.proceeds_key
    elif fill.unsettled:
        target, target_key = AccountClass.CLEARING_UNSETTLED, fill.fill_id
    else:
        target, target_key = AccountClass.ASSET_AVAILABLE, ""
    rows = (
        transfer(sent, spent, AccountClass.RESERVATION_HOLD, AccountClass.CLEARING_EXCHANGE_SWAP, source_key=fill.order_id, destination_key=fill.fill_id)
        + transfer(received, acquired, AccountClass.CLEARING_EXCHANGE_SWAP, target, source_key=fill.fill_id, destination_key=target_key)
    )
    if fill.fee_asset.asset in {sent.asset, received.asset} and fill.fee_asset not in (sent, received):
        raise ValueError("fill fee asset scale differs from traded contract")
    if fill.fee_quanta > 0:
        if fill.fee_asset == received:
            if fill.fee_quanta > acquired:
                raise ValueError("received-asset fee exceeds acquired fill quanta")
            fee_src, fee_key = target, target_key
        else:
            fee_src, fee_key = AccountClass.RESERVATION_HOLD, fill.order_id
        rows += transfer(fill.fee_asset, fill.fee_quanta, fee_src, AccountClass.EXPENSE_FEE, source_key=fee_key)
    elif fill.fee_quanta < 0:
        rows += maker_rebate_credit_postings(fill.fee_asset, -fill.fee_quanta, fill.fill_id)
    return rows


def residual_hold_release_postings(
    scale: AssetScaleSpec,
    residual_quanta: int,
    intent_id: str,
) -> tuple[JournalPosting, JournalPosting]:
    """Template 6: Return unconsumed order reservation hold back to ASSET_AVAILABLE."""
    return transfer(scale, residual_quanta, AccountClass.RESERVATION_HOLD, AccountClass.ASSET_AVAILABLE, source_key=intent_id)


def internal_lot_crossing_events(
    *,
    seller_lot,
    buyer_identity,
    quanta: int,
    attribution_mid_px: str | None = None,
) -> tuple[LotEvent, LotEvent]:
    """Template 7: Zero-cash-posting internal lot transfer preserving exact historical cost basis."""
    if type(quanta) is not int or quanta <= 0 or quanta > seller_lot.open_quanta:
        raise ValueError("internal crossing quanta must lie in (0, seller_lot.open_quanta]")
    if (seller_lot.identity.holding_asset, seller_lot.identity.cost_basis_asset, seller_lot.identity.position_side) != (
        buyer_identity.holding_asset,
        buyer_identity.cost_basis_asset,
        buyer_identity.position_side,
    ):
        raise AccountingInvariantError("internal lot crossing requires compatible asset and basis denomination")
    transferred_basis = seller_lot.cost_basis_quanta * quanta // seller_lot.open_quanta
    out_event = LotEvent(
        seller_lot.identity,
        LotMutation.INTERNAL_XFER_OUT,
        -quanta,
        seller_lot.open_quanta - quanta,
        -transferred_basis,
        0,
    )
    in_event = LotEvent(
        buyer_identity,
        LotMutation.INTERNAL_XFER_IN,
        quanta,
        quanta,
        transferred_basis,
        0,
    )
    ThesisLotProjection.validate_internal_transfer((out_event, in_event))
    return out_event, in_event


def margin_borrow_draw_postings(
    scale: AssetScaleSpec,
    principal_quanta: int,
    margin_pos_id: str,
) -> tuple[JournalPosting, JournalPosting]:
    """Template 8a: Record isolated margin borrow draw into available asset vs LIABILITY_PRINCIPAL."""
    return transfer(
        scale,
        principal_quanta,
        AccountClass.LIABILITY_PRINCIPAL,
        AccountClass.ASSET_AVAILABLE,
        source_key=margin_pos_id,
    )


def margin_interest_accrual_postings(
    scale: AssetScaleSpec,
    interest_quanta: int,
    margin_pos_id: str,
) -> tuple[JournalPosting, JournalPosting]:
    """Template 8b: Accrue periodic borrow interest into EXPENSE_BORROW vs LIABILITY_INTEREST."""
    return transfer(
        scale,
        interest_quanta,
        AccountClass.LIABILITY_INTEREST,
        AccountClass.EXPENSE_BORROW,
        source_key=margin_pos_id,
    )


def margin_repay_postings(
    scale: AssetScaleSpec,
    *,
    principal_quanta: int,
    interest_quanta: int,
    margin_pos_id: str,
) -> tuple[JournalPosting, ...]:
    """Template 8c: Repay accrued borrow interest and principal from ASSET_AVAILABLE."""
    if any(type(q) is not int or q < 0 for q in (principal_quanta, interest_quanta)) or not (principal_quanta + interest_quanta):
        raise ValueError("nonnegative principal/interest with positive total required")
    rows: tuple[JournalPosting, ...] = ()
    if interest_quanta:
        rows += transfer(
            scale,
            interest_quanta,
            AccountClass.ASSET_AVAILABLE,
            AccountClass.LIABILITY_INTEREST,
            destination_key=margin_pos_id,
        )
    if principal_quanta:
        rows += transfer(
            scale,
            principal_quanta,
            AccountClass.ASSET_AVAILABLE,
            AccountClass.LIABILITY_PRINCIPAL,
            destination_key=margin_pos_id,
        )
    return rows


def trade_reversal_bust_postings(fill: TradeFillTerms) -> tuple[JournalPosting, ...]:
    """Template 9: Reverse a previously settled spot fill via exact inverse clearing postings."""
    buy = fill.side == "BUY"
    sent, received = (fill.quote, fill.base) if buy else (fill.base, fill.quote)
    spent, acquired = (fill.quote_quanta, fill.base_quanta) if buy else (fill.base_quanta, fill.quote_quanta)
    if fill.proceeds_key:
        src_recv, src_recv_key = AccountClass.CLEARING_UNSETTLED, fill.proceeds_key
    elif fill.unsettled:
        src_recv, src_recv_key = AccountClass.CLEARING_UNSETTLED, fill.fill_id
    else:
        src_recv, src_recv_key = AccountClass.ASSET_AVAILABLE, ""
    clear_key = f"bust:{fill.fill_id}"
    rows = (
        transfer(received, acquired, src_recv, AccountClass.CLEARING_EXCHANGE_SWAP, source_key=src_recv_key, destination_key=clear_key)
        + transfer(sent, spent, AccountClass.CLEARING_EXCHANGE_SWAP, AccountClass.ASSET_AVAILABLE, source_key=clear_key)
    )
    if fill.fee_quanta > 0:
        rows += transfer(fill.fee_asset, fill.fee_quanta, AccountClass.EXPENSE_FEE, AccountClass.ASSET_AVAILABLE)
    elif fill.fee_quanta < 0:
        rows += transfer(
            fill.fee_asset,
            -fill.fee_quanta,
            AccountClass.CLEARING_UNSETTLED,
            AccountClass.INCOME_REBATE,
            source_key=f"rebate:{fill.fill_id}",
        )
    return rows


def forced_liquidation_postings(
    *,
    liquidation_id: str,
    margin_pos_id: str,
    collateral_scale: AssetScaleSpec,
    seized_collateral_quanta: int,
    debt_scale: AssetScaleSpec,
    repaid_principal_quanta: int,
    repaid_interest_quanta: int,
    liquidation_fee_quanta: int,
    deficit_quanta: int = 0,
    debt_proceeds_quanta: int | None = None,
) -> tuple[JournalPosting, ...]:
    """Template 10: Account for declared liquidation proceeds, fees and any remaining deficit.

    Different collateral and debt assets require the converted proceeds in debt
    quanta. This verifies arithmetic, not conversion execution or venue terms.
    """
    if not liquidation_id or not margin_pos_id:
        raise ValueError("liquidation_id and margin_pos_id required")
    if any(
        type(q) is not int or q < 0
        for q in (seized_collateral_quanta, repaid_principal_quanta, repaid_interest_quanta, liquidation_fee_quanta, deficit_quanta)
    ):
        raise ValueError("liquidation quantities must be nonnegative integer quanta")
    if seized_collateral_quanta <= 0 and deficit_quanta <= 0:
        raise ValueError("liquidation must liquidate collateral or record deficit")
    rows: tuple[JournalPosting, ...] = ()
    debt_total = repaid_principal_quanta + repaid_interest_quanta + liquidation_fee_quanta
    if debt_total <= 0:
        raise ValueError("forced liquidation requires debt or fee settlement")
    same_asset = collateral_scale == debt_scale
    if collateral_scale.asset == debt_scale.asset and not same_asset:
        raise AccountingInvariantError("liquidation scales disagree for the same asset")
    proceeds = seized_collateral_quanta if same_asset and debt_proceeds_quanta is None else debt_proceeds_quanta
    if type(proceeds) is not int or proceeds < 0:
        raise ValueError("liquidation requires exact nonnegative debt proceeds")
    if (same_asset and proceeds != seized_collateral_quanta) or (not seized_collateral_quanta and proceeds):
        raise AccountingInvariantError("declared proceeds disagree with seized collateral")
    if proceeds + deficit_quanta != debt_total:
        raise AccountingInvariantError("liquidation does not conserve debt settlement vs proceeds+deficit")
    if seized_collateral_quanta:
        rows += transfer(
            collateral_scale,
            seized_collateral_quanta,
            AccountClass.ASSET_AVAILABLE,
            AccountClass.CLEARING_EXCHANGE_SWAP,
            destination_key=f"liq:{liquidation_id}",
        )
    if deficit_quanta:
        rows += transfer(
            debt_scale,
            deficit_quanta,
            AccountClass.LIABILITY_DEFICIT,
            AccountClass.CLEARING_EXCHANGE_SWAP,
            source_key=f"deficit:{margin_pos_id}",
            destination_key=f"liq:{liquidation_id}",
        )
    if repaid_interest_quanta:
        rows += transfer(
            debt_scale,
            repaid_interest_quanta,
            AccountClass.CLEARING_EXCHANGE_SWAP,
            AccountClass.LIABILITY_INTEREST,
            source_key=f"liq:{liquidation_id}",
            destination_key=margin_pos_id,
        )
    if repaid_principal_quanta:
        rows += transfer(
            debt_scale,
            repaid_principal_quanta,
            AccountClass.CLEARING_EXCHANGE_SWAP,
            AccountClass.LIABILITY_PRINCIPAL,
            source_key=f"liq:{liquidation_id}",
            destination_key=margin_pos_id,
        )
    if liquidation_fee_quanta:
        rows += transfer(
            debt_scale,
            liquidation_fee_quanta,
            AccountClass.CLEARING_EXCHANGE_SWAP,
            AccountClass.EXPENSE_FEE,
            source_key=f"liq:{liquidation_id}",
        )
    return rows
