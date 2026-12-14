"""Offline TMN carry scenarios with bounded exits and explicit residual obligations.

Initial acquisition at the first ask and debt renewal remain supplied modeling
assumptions, not qualified venue execution. Both alternatives are evaluated at
the same stopping time. Displayed exit volume is never extrapolated. A missing
observation at contract expiry stops the scenario with residual holdings and
debt, rather than borrowing a later quote or assuming post-expiry terms.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from .execution_qualification import depth_walk_liquidation
from .model import BookTop, dec

DEFAULT_EXTEND_FEE_RATE = Decimal("0.00015")  # 0.015% every 4 hours
DEFAULT_EXTEND_SECONDS = 4 * 3600
DEFAULT_MAX_AGE_DAYS = 21


@dataclass(frozen=True)
class TmnBorrowTerms:
    symbol: str                               # e.g. "USDTTMN" | "XAUTTMN"
    collateral_tmn: Decimal
    leverage: Decimal                         # e.g. Decimal("1.5") or Decimal("2.0")
    open_fee_rate: Decimal = Decimal("0.0025")
    close_fee_rate: Decimal = Decimal("0.0030")
    extend_fee_rate: Decimal = DEFAULT_EXTEND_FEE_RATE
    extend_interval_s: int = DEFAULT_EXTEND_SECONDS
    max_age_days: int = DEFAULT_MAX_AGE_DAYS
    liquidation_margin_ratio: Decimal = Decimal("0.15")
    warning_margin_ratio: Decimal = Decimal("0.25")
    allow_renewal_at_expiry: bool = True

    def __post_init__(self) -> None:
        values = (self.collateral_tmn, self.leverage, self.open_fee_rate, self.close_fee_rate,
                  self.extend_fee_rate, self.liquidation_margin_ratio, self.warning_margin_ratio)
        if any(type(value) is not Decimal or not value.is_finite() for value in values):
            raise ValueError("carry terms require finite exact Decimals")
        if self.collateral_tmn <= 0 or not (Decimal(1) < self.leverage <= Decimal("3")):
            raise ValueError("collateral_tmn must be > 0 and leverage in (1, 3]")
        if (any(not 0 <= fee < 1 for fee in (self.open_fee_rate, self.close_fee_rate, self.extend_fee_rate))
                or not 0 <= self.liquidation_margin_ratio <= self.warning_margin_ratio < 1
                or type(self.extend_interval_s) is not int or self.extend_interval_s <= 0
                or type(self.max_age_days) is not int or self.max_age_days <= 0):
            raise ValueError("invalid carry fee, margin or renewal interval")


@dataclass(frozen=True)
class TmnCarryResult:
    symbol: str
    status: str                               # Exit trigger, with PARTIAL/UNAVAILABLE/WITH_DEBT when applicable
    initial_collateral_tmn: Decimal
    final_levered_equity_tmn: Decimal | None
    final_unlevered_1x_equity_tmn: Decimal | None
    excess_over_1x_tmn: Decimal | None
    total_extend_fees_tmn: Decimal
    total_roll_fees_tmn: Decimal
    roll_count: int
    warning_events: int
    liquidation_price_tmn: Decimal
    liquidation_fill_price_tmn: Decimal | None
    exit_reason: str
    comparison_at: datetime
    liquidation_status: str
    filled_base_qty: Decimal
    residual_base_qty: Decimal
    exit_proceeds_tmn: Decimal
    exit_fee_tmn: Decimal
    cash_after_debt_tmn: Decimal
    remaining_debt_tmn: Decimal
    unlevered_liquidation_status: str
    unlevered_residual_base_qty: Decimal
    unlevered_cash_tmn: Decimal
    schema_version: int = 2
    entry_assumption: str = "ASSUMED_FULL_INITIAL_ASK_ENTRY_NOT_EXECUTION_QUALIFIED"
    renewal_assumption: str = "ASSUMED_DEBT_RENEWAL_WITH_MODELED_FEES_NOT_EXECUTED_CLOSE_REOPEN"
    funded_authority: bool = False

    def __post_init__(self) -> None:
        if self.funded_authority is not False:
            raise ValueError("offline carry scenarios cannot grant funded authority")


def _positive(value) -> bool:
    return type(value) is Decimal and value.is_finite() and value > 0


def _bid_levels(top: BookTop):
    """Return validated visible levels, or no executable evidence.

    L1 is usable only with an explicit size. Invalid supplied depth cannot fall
    back to a more favorable unbounded quote or to an inconsistent L1 snapshot.
    """
    if not _positive(top.bid) or (_positive(top.ask) and top.bid > top.ask):
        return None
    if top.depth is None:
        return ((top.bid, top.bid_qty),) if _positive(top.bid_qty) else None
    if not isinstance(top.depth, (tuple, list)) or len(top.depth) != 2:
        return None
    raw = top.depth[0]
    if not isinstance(raw, (tuple, list)) or not 1 <= len(raw) <= 50:
        return None
    levels = []
    try:
        for pair in raw:
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                return None
            price, size = dec(pair[0]), dec(pair[1])
            if not _positive(price) or not _positive(size) or (levels and price >= levels[-1][0]):
                return None
            levels.append((price, size))
    except (TypeError, ValueError, ArithmeticError):
        return None
    if levels[0][0] != top.bid or (top.bid_qty is not None and levels[0][1] != top.bid_qty):
        return None
    return tuple(levels)


def _walk_bid_exit(top: BookTop | None, qty: Decimal, *, fee_rate: Decimal = Decimal(0)) -> dict:
    """Use the shared finite-depth result contract, retaining partial/unavailable quantities."""
    return depth_walk_liquidation("SELL", qty, _bid_levels(top) if top is not None else None,
                                  fee_rate=fee_rate, quote_at=top.ts_avail if top is not None else None)


def simulate_tmn_borrow_carry(
    terms: TmnBorrowTerms,
    books: list[BookTop],
    *,
    spot_fee_rate: Decimal = Decimal("0.0025"),
) -> TmnCarryResult:
    """Compare assumed initial holdings with finite-depth exits at a common stopping time."""
    if not books:
        raise ValueError("books must be non-empty")
    ordered = sorted(books, key=lambda b: b.ts_avail)
    if any(b.symbol != terms.symbol or b.ts_avail.utcoffset() is None for b in ordered):
        raise ValueError("carry books require the declared symbol and aware observation times")
    if type(spot_fee_rate) is not Decimal or not spot_fee_rate.is_finite() or not 0 <= spot_fee_rate < 1:
        raise ValueError("spot fee must be a finite Decimal in [0, 1)")
    first = ordered[0]
    if not _positive(first.ask) or not _positive(first.bid) or first.bid > first.ask:
        raise ValueError("initial quote must be two-sided")

    # Levered entry: borrow (leverage - 1) * collateral in TMN
    notional_open = terms.collateral_tmn * terms.leverage
    loan_tmn = terms.collateral_tmn * (terms.leverage - Decimal(1))
    open_fee = notional_open * terms.open_fee_rate
    base_qty = (notional_open - open_fee) / first.ask

    # Unlevered 1x benchmark on identical collateral and start time
    unlev_qty = (terms.collateral_tmn * (Decimal(1) - spot_fee_rate)) / first.ask

    next_extend = first.ts_avail + timedelta(seconds=terms.extend_interval_s)
    next_roll = first.ts_avail + timedelta(days=terms.max_age_days)
    total_ext_fee = Decimal(0)
    total_roll_fee = Decimal(0)
    roll_count = 0
    warning_events = 0

    def finish(reason: str, top: BookTop | None, at: datetime) -> TmnCarryResult:
        leveraged = _walk_bid_exit(top, base_qty, fee_rate=terms.close_fee_rate)
        unlevered = _walk_bid_exit(top, unlev_qty, fee_rate=spot_fee_rate)
        net = Decimal(leveraged["net_quote"] or "0")
        repaid = min(loan_tmn, net)
        debt, cash = loan_tmn - repaid, net - repaid
        residual = Decimal(leveraged["residual_qty"])
        unlev_residual = Decimal(unlevered["residual_qty"])
        unlev_cash = Decimal(unlevered["net_quote"] or "0")
        lev_eq = cash - debt if not residual else None
        unlev_eq = unlev_cash if not unlev_residual else None
        status = reason
        if leveraged["status"] != "FULL":
            status += "_" + leveraged["status"]
        elif debt:
            status += "_WITH_DEBT"
        return TmnCarryResult(
            symbol=terms.symbol, status=status, initial_collateral_tmn=terms.collateral_tmn,
            final_levered_equity_tmn=lev_eq, final_unlevered_1x_equity_tmn=unlev_eq,
            excess_over_1x_tmn=lev_eq - unlev_eq if lev_eq is not None and unlev_eq is not None else None,
            total_extend_fees_tmn=total_ext_fee, total_roll_fees_tmn=total_roll_fee,
            roll_count=roll_count, warning_events=warning_events,
            liquidation_price_tmn=(loan_tmn / base_qty) / (Decimal(1) - terms.liquidation_margin_ratio),
            liquidation_fill_price_tmn=Decimal(leveraged["vwap"]) if leveraged["vwap"] is not None else None,
            exit_reason=reason, comparison_at=at, liquidation_status=leveraged["status"],
            filled_base_qty=Decimal(leveraged["filled_qty"]), residual_base_qty=residual,
            exit_proceeds_tmn=Decimal(leveraged["gross_quote"] or "0"),
            exit_fee_tmn=Decimal(leveraged["modeled_fee_quote"] or "0"),
            cash_after_debt_tmn=cash, remaining_debt_tmn=debt,
            unlevered_liquidation_status=unlevered["status"],
            unlevered_residual_base_qty=unlev_residual, unlevered_cash_tmn=unlev_cash,
        )

    def margin_price(ratio: Decimal) -> Decimal:
        return (loan_tmn / base_qty) / (Decimal(1) - ratio)

    for top in ordered:
        # Charge extensions only through the current contract's expiry.
        # At coincident clocks, extensions accrue before any renewal.
        cutoff = min(top.ts_avail, next_roll)
        while cutoff >= next_extend:
            ext_fee = loan_tmn * terms.extend_fee_rate
            total_ext_fee += ext_fee
            loan_tmn += ext_fee
            next_extend += timedelta(seconds=terms.extend_interval_s)
        if top.ts_avail > next_roll:
            return finish("EXPIRY_OBSERVATION_UNAVAILABLE", None, next_roll)

        valid_bid = _positive(top.bid) and not (_positive(top.ask) and top.bid > top.ask)
        # The opening spread or pre-renewal debt can already breach the
        # margin threshold. Never renew a position that must liquidate first.
        if valid_bid and top.bid <= margin_price(terms.liquidation_margin_ratio):
            warning_events += 1
            return finish("LIQUIDATED", top, top.ts_avail)
        if top.ts_avail == next_roll:
            if not terms.allow_renewal_at_expiry:
                if valid_bid and top.bid <= margin_price(terms.warning_margin_ratio):
                    warning_events += 1
                return finish("RENEWAL_REJECTED_DAY21", top, top.ts_avail)
            if not valid_bid:
                return finish("RENEWAL_VALUATION_UNAVAILABLE", None, top.ts_avail)
            roll_fee = (base_qty * top.bid) * (terms.close_fee_rate + terms.open_fee_rate)
            total_roll_fee += roll_fee
            loan_tmn += roll_fee
            roll_count += 1
            next_roll += timedelta(days=terms.max_age_days)

        if not valid_bid:
            continue
        if top.bid <= margin_price(terms.warning_margin_ratio):
            warning_events += 1
        if top.bid <= margin_price(terms.liquidation_margin_ratio):
            return finish("LIQUIDATED", top, top.ts_avail)

    return finish("CLOSED_AT_HORIZON", ordered[-1], ordered[-1].ts_avail)


def compare_fx_appreciation_scenarios(
    terms: TmnBorrowTerms,
    *,
    start_at: datetime,
    horizon_days: int = 90,
    start_price_tmn: Decimal = Decimal("100000"),
    annual_fx_rates: tuple[Decimal, ...] = (Decimal("0.00"), Decimal("0.25"), Decimal("0.50")),
) -> dict[Decimal, TmnCarryResult]:
    """Compare TMN-borrow carry vs unlevered 1x ownership across 0%, 25%, 50% annual FX appreciation."""
    results: dict[Decimal, TmnCarryResult] = {}
    for ann_rate in annual_fx_rates:
        books: list[BookTop] = []
        for day in range(horizon_days + 1):
            frac = Decimal(day) / Decimal(365)
            mid = start_price_tmn * (Decimal(1) + ann_rate * frac)
            bid = mid * Decimal("0.9995")
            ask = mid * Decimal("1.0005")
            books.append(
                BookTop(
                    symbol=terms.symbol,
                    ts_avail=start_at + timedelta(days=day),
                    bid=bid,
                    ask=ask,
                    bid_qty=Decimal("100000"),
                    ask_qty=Decimal("100000"),
                    flags=frozenset(),
                )
            )
        results[ann_rate] = simulate_tmn_borrow_carry(terms, books)
    return results
