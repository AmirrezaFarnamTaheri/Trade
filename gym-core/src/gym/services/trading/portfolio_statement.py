"""Reconciled paper portfolio statement (B5).

Every number carries its provenance: cash from committed ledger receipts, marked value from the
latest observed mark, a liquidation estimate only when an executable bid exists, and the age of each
mark. A missing mark or an unpriced holding is reported as a coverage state instead of a zero, and
the drawdown governor declares what it does with a partial NAV.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ...domain.accounting.double_entry_ledger import AccountClass, LedgerAccount
from ...domain.instruments.quanta import AssetScaleSpec

_OWNED = frozenset({
    AccountClass.ASSET_AVAILABLE,
    AccountClass.RESERVATION_HOLD,
    AccountClass.CLEARING_UNSETTLED,
    AccountClass.ASSET_IN_TRANSIT,
})

MARK_FRESH = "FRESH"
MARK_STALE = "STALE_MARK"
MARK_MISSING = "MISSING_MARK"


@dataclass(frozen=True, slots=True)
class Holding:
    asset: str
    scale: AssetScaleSpec
    settled_quanta: int
    reserved_quanta: int
    in_transit_quanta: int

    @property
    def total_quanta(self) -> int:
        return self.settled_quanta + self.reserved_quanta + self.in_transit_quanta


@dataclass(frozen=True, slots=True)
class MarkObservation:
    asset: str
    observed_at: datetime
    price: Decimal
    quality: str = "LAST_TRADE"
    bid: Decimal | None = None
    bid_depth: Decimal | None = None

    def usable(self) -> bool:
        return isinstance(self.price, Decimal) and self.price.is_finite() and self.price > 0

    def executable_bid(self, needed: Decimal) -> Decimal | None:
        """The bid is a liquidation estimate only when it covers the quantity to be sold."""
        if self.bid is None or not self.bid.is_finite() or self.bid <= 0:
            return None
        if self.bid_depth is not None and self.bid_depth < needed:
            return None
        return self.bid


@dataclass(frozen=True, slots=True)
class StatementLine:
    asset: str
    units: Decimal
    quantity_quanta: int
    mark_price: Decimal | None
    mark_age_seconds: float | None
    mark_quality: str
    marked_value_quote: Decimal | None
    liquidation_value_quote: Decimal | None


@dataclass(frozen=True, slots=True)
class PortfolioStatement:
    as_of: datetime
    quote_asset: str
    cash_quote: Decimal
    lines: tuple[StatementLine, ...]
    nav_marked: Decimal
    nav_liquidation: Decimal
    liquidation_state: str
    nav_state: str
    unpriced_assets: tuple[str, ...]
    stale_assets: tuple[str, ...]
    posted_fees_quote: Decimal
    reconciliation_state: str
    residual_quote: Decimal | None
    drawdown_state: str

    def record(self) -> dict:
        return {
            "schema": "portfolio-statement/1",
            "as_of": self.as_of.isoformat(),
            "quote_asset": self.quote_asset,
            "cash_quote": str(self.cash_quote),
            "nav_marked": str(self.nav_marked),
            "nav_liquidation": str(self.nav_liquidation),
            "liquidation_state": self.liquidation_state,
            "nav_state": self.nav_state,
            "unpriced_assets": list(self.unpriced_assets),
            "stale_assets": list(self.stale_assets),
            "posted_fees_quote": str(self.posted_fees_quote),
            "reconciliation_state": self.reconciliation_state,
            "residual_quote": None if self.residual_quote is None else str(self.residual_quote),
            "drawdown_state": self.drawdown_state,
            "lines": [
                {
                    "asset": line.asset,
                    "units": str(line.units),
                    "mark_price": None if line.mark_price is None else str(line.mark_price),
                    "mark_age_seconds": line.mark_age_seconds,
                    "mark_quality": line.mark_quality,
                    "marked_value_quote": None if line.marked_value_quote is None else str(line.marked_value_quote),
                    "liquidation_value_quote": (
                        None if line.liquidation_value_quote is None else str(line.liquidation_value_quote)
                    ),
                }
                for line in self.lines
            ],
        }


def holdings_from_balances(
    balances: tuple[tuple[LedgerAccount, int], ...],
) -> dict[str, Holding]:
    """Collapse committed ledger rows into one holding per asset, keeping reserved and in-transit apart."""
    settled: dict[str, int] = {}
    reserved: dict[str, int] = {}
    transit: dict[str, int] = {}
    scales: dict[str, AssetScaleSpec] = {}
    for account, quanta in balances:
        if account.account_class not in _OWNED or not quanta:
            continue
        asset = account.scale.asset
        scales.setdefault(asset, account.scale)
        if account.account_class == AccountClass.ASSET_AVAILABLE:
            settled[asset] = settled.get(asset, 0) + quanta
        elif account.account_class == AccountClass.ASSET_IN_TRANSIT:
            transit[asset] = transit.get(asset, 0) + quanta
        else:
            reserved[asset] = reserved.get(asset, 0) + quanta
    return {
        asset: Holding(
            asset=asset,
            scale=scales[asset],
            settled_quanta=settled.get(asset, 0),
            reserved_quanta=reserved.get(asset, 0),
            in_transit_quanta=transit.get(asset, 0),
        )
        for asset in scales
    }


def build_statement(
    *,
    as_of: datetime,
    holdings: dict[str, Holding],
    marks: dict[str, MarkObservation],
    posted_fees_quote: Decimal = Decimal(0),
    max_mark_age_seconds: int = 3_600,
    liquidation_fee_bps: Decimal = Decimal(0),
    liquidation_fee_quote: Decimal = Decimal(0),
    journal_nav_quote: Decimal | None = None,
    reconciliation_tolerance_quote: Decimal = Decimal("0.01"),
    quote_asset: str = "USDT",
) -> PortfolioStatement:
    """Value the book from committed holdings, separating marked and liquidatable amounts."""
    if as_of.tzinfo is None:
        raise ValueError("statement clock must be timezone-aware")
    quote = holdings.get(quote_asset)
    cash = quote.scale.amount(quote.total_quanta) if quote is not None else Decimal(0)
    fee_rate = liquidation_fee_bps / Decimal(10_000)

    lines: list[StatementLine] = []
    unpriced: list[str] = []
    stale: list[str] = []
    marked_total = cash
    liquidation_total = quote.scale.amount(quote.settled_quanta) if quote is not None else Decimal(0)
    liquidation_complete = quote is None or quote.settled_quanta == quote.total_quanta

    for asset in sorted(holdings):
        if asset == quote_asset:
            continue
        holding = holdings[asset]
        quantity = holding.scale.amount(holding.total_quanta)
        mark = marks.get(asset)
        if mark is None or not mark.usable() or mark.observed_at > as_of:
            unpriced.append(asset)
            liquidation_complete = False
            lines.append(StatementLine(asset, quantity, holding.total_quanta, None, None, MARK_MISSING, None, None))
            continue
        age = (as_of - mark.observed_at).total_seconds()
        if age > max_mark_age_seconds:
            stale.append(asset)
        marked_value = quantity * mark.price
        marked_total += marked_value
        settled = holding.scale.amount(holding.settled_quanta)
        if settled != quantity:
            liquidation_complete = False
        bid = mark.executable_bid(settled) if settled and age <= max_mark_age_seconds else None
        liquidation_value: Decimal | None
        if bid is None:
            liquidation_value = None
            liquidation_complete = False
        else:
            gross_proceeds = quantity * bid
            liquidation_value = max(Decimal(0), gross_proceeds * (Decimal(1) - fee_rate) - liquidation_fee_quote)
            liquidation_total += liquidation_value
        lines.append(
            StatementLine(
                asset=asset,
                units=quantity,
                quantity_quanta=holding.total_quanta,
                mark_price=mark.price,
                mark_age_seconds=age,
                mark_quality=MARK_STALE if age > max_mark_age_seconds else mark.quality,
                marked_value_quote=marked_value,
                liquidation_value_quote=liquidation_value,
            )
        )

    if unpriced:
        nav_state = "PARTIAL_UNPRICED"
    elif stale:
        nav_state = "PARTIAL_STALE"
    else:
        nav_state = "COMPLETE"

    residual: Decimal | None = None
    if journal_nav_quote is None:
        reconciliation_state = "NO_JOURNAL_NAV"
    else:
        residual = (marked_total - journal_nav_quote).quantize(Decimal("0.000001"))
        reconciliation_state = "RECONCILED" if abs(residual) <= reconciliation_tolerance_quote else "UNEXPLAINED_RESIDUAL"

    # A partial NAV cannot gate capital: the governor abstains rather than reading a low number as a drawdown.
    drawdown_state = "PARTIAL_NAV_ABSTAIN" if nav_state != "COMPLETE" else "EVALUABLE"

    return PortfolioStatement(
        as_of=as_of,
        quote_asset=quote_asset,
        cash_quote=cash,
        lines=tuple(lines),
        nav_marked=marked_total,
        nav_liquidation=liquidation_total,
        liquidation_state="COMPLETE" if liquidation_complete else "PARTIAL",
        nav_state=nav_state,
        unpriced_assets=tuple(unpriced),
        stale_assets=tuple(stale),
        posted_fees_quote=posted_fees_quote,
        reconciliation_state=reconciliation_state,
        residual_quote=residual,
        drawdown_state=drawdown_state,
    )
