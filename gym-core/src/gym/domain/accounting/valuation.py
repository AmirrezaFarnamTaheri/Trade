"""Exact simulated-account valuation and cash-flow accounting."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext
from fractions import Fraction

from ..periods import instant
from .double_entry_ledger import AccountClass

_MARKED_ASSETS = frozenset({
    AccountClass.ASSET_AVAILABLE, AccountClass.ASSET_IN_TRANSIT, AccountClass.RESERVATION_HOLD,
    AccountClass.CLEARING_UNSETTLED, AccountClass.SUSPENSE_UNRECONCILED,
})
_LIABILITIES = frozenset({AccountClass.LIABILITY_PRINCIPAL, AccountClass.LIABILITY_INTEREST,
                          AccountClass.LIABILITY_DEFICIT})
_ONE = Fraction(1)


@dataclass(frozen=True, slots=True)
class ValuationMark:
    asset: str
    observed_at: datetime
    available_at: datetime
    mid: Decimal
    bid: Decimal
    ask: Decimal
    stress_bid: Decimal
    stress_ask: Decimal
    source_ref: str

    def __post_init__(self):
        object.__setattr__(self, "observed_at", instant(self.observed_at))
        object.__setattr__(self, "available_at", instant(self.available_at))
        if not self.source_ref or self.observed_at > self.available_at:
            raise ValueError("mark needs source provenance and causal clocks")
        prices = self.stress_bid, self.bid, self.mid, self.ask, self.stress_ask
        if any(type(price) is not Decimal or not price.is_finite() or price <= 0 for price in prices):
            raise ValueError("valuation prices must be positive finite decimals")
        if tuple(sorted(prices)) != prices:
            raise ValueError("valuation bid, mid, ask and stressed prices are inconsistent")


@dataclass(frozen=True, slots=True)
class AccountValuation:
    marked: Fraction | None
    executable: Fraction | None
    stress: Fraction | None
    encumbered_marked: Fraction | None
    missing_assets: tuple[str, ...]
    gross_assets: Fraction | None = None
    gross_liabilities: Fraction | None = None
    signed_suspense: Fraction | None = None
    reconciliation_clear: bool = False


def _rates(asset, numeraire, marks, at, max_age):
    if asset == numeraire:
        return (_ONE,) * 5
    mark = marks.get(asset)
    if (mark is None or mark.asset != asset or mark.available_at > at
            or at - mark.observed_at > max_age):
        return None
    return tuple(Fraction(price) for price in (mark.mid, mark.bid, mark.ask, mark.stress_bid, mark.stress_ask))


def value_account(balances, numeraire, marks, at, max_age: timedelta, *, unresolved=False):
    """Value scoped holdings, avoiding spread netting between assets and liabilities."""
    at = instant(at)
    if max_age <= timedelta(0):
        raise ValueError("valuation requires an aware cutoff and a positive mark age")
    marked, executable, stress, encumbered = Fraction(0), Fraction(0), Fraction(0), Fraction(0)
    gross_assets, gross_liabilities, signed_suspense = Fraction(0), Fraction(0), Fraction(0)
    missing = set()
    for account, quanta in balances:
        kind = account.account_class
        if not quanta or kind not in _MARKED_ASSETS | _LIABILITIES:
            continue
        if kind == AccountClass.SUSPENSE_UNRECONCILED:
            unresolved = True
        rates = _rates(account.scale.asset, numeraire, marks, at, max_age)
        if rates is None:
            missing.add(account.scale.asset)
            continue
        mid, bid, ask, stress_bid, stress_ask = rates
        units = Fraction(quanta, 10**account.scale.atomic_exponent)
        mid_value = units * mid
        marked += mid_value
        if kind in _LIABILITIES:
            gross_liabilities -= mid_value
        elif kind == AccountClass.SUSPENSE_UNRECONCILED:
            signed_suspense += mid_value
        else:
            gross_assets += mid_value
        if kind == AccountClass.ASSET_AVAILABLE:
            executable += units * bid
            stress += units * stress_bid
        elif kind in _LIABILITIES:
            executable += units * ask
            stress += units * stress_ask
        elif kind != AccountClass.SUSPENSE_UNRECONCILED:
            encumbered += units * mid
    if missing:
        return AccountValuation(None, None, None, None, tuple(sorted(missing)), reconciliation_clear=not unresolved)
    if unresolved:
        return AccountValuation(marked, None, None, encumbered, (), gross_assets, gross_liabilities, signed_suspense, False)
    return AccountValuation(marked, executable, stress, encumbered, (), gross_assets, gross_liabilities, signed_suspense, True)


VALUATION_COMPONENTS = (
    "mid_price_appreciation", "passive_spread_capture", "execution_slippage",
    "exchange_fees", "settled_maker_rebates", "financing_interest",
    "transfer_fees", "fx_translation", "write_off_and_rounding",
)


def reconcile_waterfall(opening, closing, net_external_flows, contributions):
    """Require each attribution explicitly and reject an unexplained residual."""
    if set(contributions) != set(VALUATION_COMPONENTS):
        raise ValueError("all nine waterfall contributions must be supplied")
    pnl = _exact(closing) - _exact(opening) - _exact(net_external_flows)
    actual = sum((_exact(contributions[key]) for key in VALUATION_COMPONENTS), Fraction(0))
    if pnl != actual:
        raise ValueError("waterfall contributions do not reconcile to net NAV change")
    return pnl


def spot_interval_attribution(before_cash, before_units, after_cash, after_units, old_marks, marks, fills):
    """Attribute a self-financing single-quote step at its recorded decision marks."""
    required = {key for key, qty in before_units.items() if qty}
    required.update(key for key, qty in after_units.items() if qty)
    required.update(fill.symbol for fill in fills)
    missing = (required - marks.keys()) | {key for key, qty in before_units.items() if qty and key not in old_marks}
    if missing:
        return {"missing_assets": tuple(sorted(missing))}
    before_value = sum((_exact(qty) * _exact(old_marks[key]) for key, qty in before_units.items() if qty), Fraction(0))
    after_value = sum((_exact(qty) * _exact(marks[key]) for key, qty in after_units.items() if qty), Fraction(0))
    contributions = dict.fromkeys(VALUATION_COMPONENTS, Fraction(0))
    contributions["mid_price_appreciation"] = sum((
        _exact(qty) * (_exact(marks[key]) - _exact(old_marks[key])) for key, qty in before_units.items() if qty
    ), Fraction(0))
    for fill in fills:
        direction = 1 if fill.side == "BUY" else -1
        mid, price = _exact(marks[fill.symbol]), _exact(fill.price)
        quantity, principal = _exact(fill.gross_qty), _exact(fill.notional_quote)
        contributions["execution_slippage"] += direction * quantity * (mid - price)
        contributions["exchange_fees"] -= _exact(fill.fee_amount) * (mid if fill.fee_asset == "BASE" else _ONE)
        contributions["write_off_and_rounding"] += direction * (quantity * price - principal)
    opening, closing = _exact(before_cash) + before_value, _exact(after_cash) + after_value
    pnl = reconcile_waterfall(opening, closing, 0, contributions)
    return {"opening_nav": opening, "closing_nav": closing, "net_pnl": pnl,
            "committed_capital": after_value, "components": contributions}


def _exact(value):
    if type(value) not in (int, Decimal, Fraction):
        raise ValueError("valuation arithmetic requires an exact numeric input")
    return Fraction(value)


@dataclass(frozen=True, slots=True)
class CashFlowMark:
    at: datetime
    nav_before_flow: Fraction
    external_flow: Fraction
    capital_committed_after: Fraction

    def __post_init__(self):
        object.__setattr__(self, "at", instant(self.at))
        for field in ("nav_before_flow", "external_flow", "capital_committed_after"):
            object.__setattr__(self, field, _exact(getattr(self, field)))


def _money_weighted_return(marks):
    """Solve the period IRR for conventional flows with a unique bounded root."""
    funding = [-(marks[0].nav_before_flow + marks[0].external_flow),
               *(-row.external_flow for row in marks[1:-1]), marks[-1].nav_before_flow]
    if not any(funding[1:-1]):
        return -funding[-1] / funding[0] - 1
    nonzero = [amount for amount in funding if amount]
    if not nonzero or sum((a < 0) != (b < 0) for a, b in zip(nonzero, nonzero[1:])) != 1:
        return None
    elapsed = (marks[-1].at - marks[0].at) // timedelta(microseconds=1)
    with localcontext(Context(prec=50)):
        def decimal_fraction(value):
            return Decimal(value.numerator) / Decimal(value.denominator)

        timed_flows = tuple(
            (Decimal((row.at - marks[0].at) // timedelta(microseconds=1)) / elapsed, decimal_fraction(amount))
            for row, amount in zip(marks, funding, strict=True) if amount
        )

        def discounted(log_growth):
            return sum(amount * (-log_growth * time).exp() for time, amount in timed_flows)

        lower, upper = Decimal(-32), Decimal(32)
        low, high = discounted(lower), discounted(upper)
        if not low or not high:
            return (lower if not low else upper).exp() - 1
        if (low < 0) == (high < 0):
            return None
        for _ in range(112):
            middle = (lower + upper) / 2
            if (discounted(middle) < 0) == (low < 0):
                lower = middle
            else:
                upper = middle
        return ((lower + upper) / 2).exp() - 1


def cash_flow_metrics(marks):
    """Exact pre-flow TWR and elapsed-time-weighted capital occupancy and ROCC."""
    if len(marks) < 2 or any(right.at <= left.at for left, right in zip(marks, marks[1:])):
        raise ValueError("cash-flow marks require at least two strictly increasing timestamps")
    twr, occupied, elapsed_us = _ONE, Fraction(0), 0
    for left, right in zip(marks, marks[1:]):
        opening = left.nav_before_flow + left.external_flow
        elapsed = (right.at - left.at) // timedelta(microseconds=1)
        if opening <= 0 or left.capital_committed_after < 0 or right.nav_before_flow < 0:
            raise ValueError("TWR requires positive opening NAV and nonnegative closing NAV and occupancy")
        twr *= right.nav_before_flow / opening
        occupied += left.capital_committed_after * elapsed
        elapsed_us += elapsed
    pnl = marks[-1].nav_before_flow - marks[0].nav_before_flow - sum(mark.external_flow for mark in marks[:-1])
    mean_committed = occupied / elapsed_us
    return {"twr": twr - 1, "mwr_period": _money_weighted_return(marks), "capital_seconds": occupied / 1_000_000,
            "average_committed_capital": mean_committed, "rocc": pnl / mean_committed if mean_committed else None}
