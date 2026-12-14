"""Deterministic spot rebalance plans. Valuation marks never authorize execution."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType

from .execution.feasibility import estimate_quote_limited_lots
from .instruments.lot_math import quote_spend_multiplier
from .research_arithmetic import research_decimal_context

ZERO = Decimal(0)
ONE = Decimal(1)


def _amount(value, name):
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{name} must be finite and nonnegative")
    return amount


def _amounts(values):
    return MappingProxyType({s: _amount(v, s) for s, v in values.items()})


@dataclass(frozen=True)
class AccountHoldings:
    cash: Decimal
    units: Mapping[str, Decimal]

    def __post_init__(self):
        object.__setattr__(self, "cash", _amount(self.cash, "cash"))
        object.__setattr__(self, "units", _amounts(self.units))


@dataclass(frozen=True)
class MarketQuoteSnapshot:
    mark: Decimal
    bid: Decimal | None = None
    ask: Decimal | None = None
    bid_qty: Decimal | None = None
    ask_qty: Decimal | None = None
    age_ms: int | None = None
    venue: str = "wallex"
    executable: bool = True

    def __post_init__(self):
        for key in ("mark", "bid", "ask", "bid_qty", "ask_qty"):
            value = getattr(self, key)
            if value is not None:
                object.__setattr__(self, key, _amount(value, key))
        if self.mark is None or self.mark <= 0:
            raise ValueError("positive valuation mark required")

    def reason(self, limit):
        if not self.executable or not self.bid or not self.ask or not self.venue:
            return SkippedIntentReason.NO_EXECUTABLE_QUOTE
        if self.bid > self.ask or (self.bid == self.ask and self.venue != "paper"):
            return SkippedIntentReason.NO_EXECUTABLE_QUOTE
        if type(self.age_ms) is not int or not 0 <= self.age_ms <= limit:
            return SkippedIntentReason.STALE_QUOTE
        return None


@dataclass(frozen=True)
class LotRule:
    qty_decimals: int
    min_qty: Decimal
    min_notional: Decimal

    def __post_init__(self):
        if type(self.qty_decimals) is not int or not 0 <= self.qty_decimals <= 18:
            raise ValueError("invalid quantity precision")
        object.__setattr__(self, "min_qty", _amount(self.min_qty, "minimum quantity"))
        object.__setattr__(
            self, "min_notional", _amount(self.min_notional, "minimum notional")
        )


@dataclass(frozen=True)
class ExecutionConstraints:
    allowlist: frozenset[str]
    quote_asset: str
    fee_rate: Decimal
    fee_mode: str = "received"
    rules: Mapping[str, LotRule] = field(default_factory=dict)
    max_order_quote: Decimal | None = None
    daily_notional_remaining: Decimal | None = None
    max_age_ms: int = 2000
    max_gross_weight: Decimal = ONE
    min_trade_notional: Decimal = Decimal(5)
    orders_remaining: int | None = None
    reuse_sale_proceeds: bool = True

    def __post_init__(self):
        object.__setattr__(self, "allowlist", frozenset(self.allowlist))
        object.__setattr__(self, "rules", MappingProxyType(dict(self.rules)))
        for key in (
            "fee_rate",
            "max_order_quote",
            "daily_notional_remaining",
            "max_gross_weight",
            "min_trade_notional",
        ):
            if getattr(self, key) is not None:
                object.__setattr__(self, key, _amount(getattr(self, key), key))
        if self.orders_remaining is not None and (
            type(self.orders_remaining) is not int or self.orders_remaining < 0
        ):
            raise ValueError("invalid remaining order count")
        if self.fee_mode not in {"quote", "received"} or not 0 <= self.fee_rate < ONE:
            raise ValueError("invalid fee convention")
        if (
            not 0 <= self.max_gross_weight <= ONE
            or type(self.max_age_ms) is not int
            or self.max_age_ms < 0
        ):
            raise ValueError("invalid exposure or age limit")
        if (
            not self.quote_asset
            or not self.quote_asset.isascii()
            or not self.quote_asset.isalnum()
        ):
            raise ValueError("invalid quote asset")


@dataclass(frozen=True)
class DecisionSnapshot:
    at: datetime
    holdings: AccountHoldings
    quotes: Mapping[str, MarketQuoteSnapshot]
    target_weights: Mapping[str, Decimal]
    constraints: ExecutionConstraints

    leverage: Decimal = ONE
    short_allowed: bool = False

    def __post_init__(self):
        if self.leverage != ONE or self.short_allowed:
            raise ValueError("ADR 0009 requires unleveraged spot holdings")
        if self.at.tzinfo is None or self.at.utcoffset() is None:
            raise ValueError("decision timestamp requires a timezone")
        object.__setattr__(self, "quotes", MappingProxyType(dict(self.quotes)))
        object.__setattr__(self, "target_weights", _amounts(self.target_weights))


class SkippedIntentReason(StrEnum):
    SYMBOL_NOT_ALLOWED = "POLICY_SYMBOL_EXCLUDED"
    BAND_SUPPRESSED = "BAND_SUPPRESSED"
    TICKET_CAP_CLIPPED = "TICKET_CAP_CLIPPED"
    LOT_ROUNDING_DEADLOCK = "LOT_ROUNDING_DEADLOCK"
    NO_HOURLY_ARCHIVE = "NO_HOURLY_ARCHIVE"
    ZERO_REPORTED_VOLUME = "ZERO_REPORTED_VOLUME"
    QUOTE_ASSET_MISMATCH = "QUOTE_ASSET_MISMATCH"
    MISSING_MARK = "MISSING_MARK"
    NO_EXECUTABLE_QUOTE = "NO_EXECUTABLE_QUOTE"
    STALE_QUOTE = "STALE_QUOTE_NO_FILL"
    MISSING_LOT_RULE = "MISSING_LOT_RULE"
    NO_DISPLAYED_SIZE = "EMPTY_VOLUME_SLOT"
    DAILY_LIMIT = "DAILY_LIMIT"
    DAILY_ORDER_LIMIT = "DAILY_ORDER_LIMIT"
    CASH_OR_RESERVE = "CASH_OR_RESERVE"
    BELOW_MINIMUM = "LEGAL_DUST"


@dataclass(frozen=True)
class SkippedIntent:
    symbol: str
    reason: SkippedIntentReason


@dataclass(frozen=True)
class OrderIntent:
    symbol: str
    venue: str
    side: str
    quantity: Decimal
    price: Decimal
    notional_quote: Decimal
    fee_amount: Decimal
    fee_asset: str
    net_units_delta: Decimal
    cash_delta: Decimal


@dataclass(frozen=True)
class DecisionTrace:
    symbol: str
    target_weight: Decimal
    reason: str
    intended_quantity: Decimal


@dataclass(frozen=True)
class RebalancePlan:
    snapshot: DecisionSnapshot
    intents: tuple[OrderIntent, ...]
    skipped: tuple[SkippedIntent, ...]

    @property
    def trace(self):
        reasons = {event.symbol:event.reason.value for event in self.skipped}
        intents = {item.symbol:item for item in self.intents}
        rows = []
        for symbol in sorted(set(self.snapshot.quotes) | set(self.snapshot.target_weights) | set(self.snapshot.holdings.units)):
            order = intents.get(symbol)
            reason = reasons.get(symbol, "AT_TARGET")
            if order:
                reason = order.side
                limit = self.snapshot.constraints.max_order_quote
                if limit is not None:
                    step = ONE.scaleb(-self.snapshot.constraints.rules[symbol].qty_decimals)
                    if order.notional_quote <= limit < order.notional_quote + step*order.price:
                        reason = SkippedIntentReason.TICKET_CAP_CLIPPED.value
            rows.append(DecisionTrace(symbol,self.snapshot.target_weights.get(symbol,ZERO),reason,order.quantity if order else ZERO))
        return tuple(rows)


def _reject(symbol, snap):
    constraints = snap.constraints
    if symbol not in constraints.allowlist:
        return SkippedIntentReason.SYMBOL_NOT_ALLOWED
    if (
        not symbol.endswith(constraints.quote_asset)
        or symbol == constraints.quote_asset
    ):
        return SkippedIntentReason.QUOTE_ASSET_MISMATCH
    if symbol not in snap.quotes:
        return SkippedIntentReason.MISSING_MARK
    if symbol not in constraints.rules:
        return SkippedIntentReason.MISSING_LOT_RULE
    return snap.quotes[symbol].reason(constraints.max_age_ms)


def _intent(symbol, delta, snap, cash_available, budget, *, quantity_cap=None):
    buy = delta > 0
    c = snap.constraints
    book = snap.quotes[symbol]
    rule = c.rules[symbol]
    px, depth = (book.ask, book.ask_qty) if buy else (book.bid, book.bid_qty)
    if not depth:
        return SkippedIntent(symbol, SkippedIntentReason.NO_DISPLAYED_SIZE)
    base_fee = buy and c.fee_mode == "received"
    quote_multiplier = quote_spend_multiplier(c.fee_rate, buy=buy, fee_mode=c.fee_mode)
    if budget is not None and not budget:
        return SkippedIntent(symbol, SkippedIntentReason.DAILY_LIMIT)
    if buy and cash_available <= 0:
        return SkippedIntent(symbol, SkippedIntentReason.CASH_OR_RESERVE)
    # Targets denote net held units. Route ceiling & lot flooring through canonical feasibility.
    desired = abs(delta) / (ONE - c.fee_rate if base_fee else ONE)
    if quantity_cap is not None:
        desired = min(Fraction(desired), quantity_cap)
    qty, unrounded_frac = estimate_quote_limited_lots(
        desired, px, depth, rule.qty_decimals, buy=buy, fee_rate=c.fee_rate, fee_mode=c.fee_mode,
        order_cap=c.max_order_quote, cash=cash_available if buy and cash_available.is_finite() else None, turnover=budget,
    )
    gross = qty * px
    unrounded_notional = Decimal(unrounded_frac.numerator) * px / Decimal(unrounded_frac.denominator)
    if (
        not qty
        or qty < rule.min_qty
        or gross < max(c.min_trade_notional, rule.min_notional)
    ):
        reason = (
            SkippedIntentReason.LOT_ROUNDING_DEADLOCK
            if unrounded_notional >= max(c.min_trade_notional, rule.min_notional)
            else SkippedIntentReason.BELOW_MINIMUM
        )
        return SkippedIntent(symbol, reason)
    fee = (qty if base_fee else gross) * c.fee_rate
    return OrderIntent(
        symbol,
        book.venue,
        "BUY" if buy else "SELL",
        qty,
        px,
        gross,
        fee,
        symbol.removesuffix(c.quote_asset) if base_fee else c.quote_asset,
        qty - fee if base_fee else qty if buy else -qty,
        -gross * quote_multiplier if buy else gross - fee,
    )


class RebalancePlanner:
    @staticmethod
    def plan(snapshot: DecisionSnapshot) -> RebalancePlan:
        with research_decimal_context(160):
            return _plan(snapshot)


def _plan(snap):
    holdings = snap.holdings
    missing = [s for s, q in holdings.units.items() if q and s not in snap.quotes]
    if missing:
        return RebalancePlan(
            snap,
            (),
            tuple(
                SkippedIntent(s, SkippedIntentReason.MISSING_MARK)
                for s in sorted(missing)
            ),
        )
    nav = holdings.cash + sum(
        q * snap.quotes[s].mark for s, q in holdings.units.items() if q
    )
    weights = snap.target_weights
    gross = sum(weights.values(), ZERO)
    scale = min(ONE, snap.constraints.max_gross_weight / gross) if gross else ONE
    skipped = []
    candidates = []
    for symbol in sorted(set(weights) | set(holdings.units)):
        reason = _reject(symbol, snap)
        if reason:
            skipped.append(SkippedIntent(symbol, reason))
            continue
        target = nav * weights.get(symbol, ZERO) * scale / snap.quotes[symbol].mark
        delta = target - holdings.units.get(symbol, ZERO)
        if delta:
            candidates.append((delta > 0, symbol, delta))
    reserve = nav * (ONE - snap.constraints.max_gross_weight)
    return _fund(snap, candidates, skipped, reserve)


def _side_intents(snap, candidates, skipped):
    intents = []
    for _, symbol, delta in candidates:
        result = _intent(symbol, delta, snap, Decimal("Infinity"), None)
        if isinstance(result, SkippedIntent):
            skipped.append(result)
        else:
            intents.append((result, delta))
    return intents


def _fund_side(snap, candidates, skipped, cash, budget, count, *, gross_room=None):
    feasible = _side_intents(snap, candidates, skipped)
    if count is not None and count < len(feasible):
        feasible.sort(key=lambda pair: (-pair[0].notional_quote, pair[0].symbol))
        skipped.extend(SkippedIntent(intent.symbol, SkippedIntentReason.DAILY_ORDER_LIMIT)
                       for intent, _ in feasible[count:])
        feasible = feasible[:count]
    gross = sum(Fraction(intent.notional_quote) for intent, _ in feasible)
    required_cash = sum(-Fraction(intent.cash_delta) for intent, _ in feasible if intent.side == "BUY")
    if budget == ZERO:
        skipped.extend(SkippedIntent(intent.symbol, SkippedIntentReason.DAILY_LIMIT)
                       for intent, _ in feasible)
        return []
    if required_cash and cash <= ZERO:
        skipped.extend(SkippedIntent(intent.symbol, SkippedIntentReason.CASH_OR_RESERVE)
                       for intent, _ in feasible)
        return []
    scale = min(Fraction(1), Fraction(budget) / gross) if gross and budget is not None else Fraction(1)
    if required_cash:
        scale = min(scale, Fraction(cash) / required_cash)
        if gross_room is not None:
            if gross_room <= 0:
                skipped.extend(SkippedIntent(intent.symbol, SkippedIntentReason.CASH_OR_RESERVE)
                               for intent, _ in feasible)
                return []
            risk_cost = sum(_gross_cost(snap, intent) for intent, _ in feasible)
            scale = min(scale, gross_room / risk_cost)
    return _round_allocations(snap, feasible, skipped, scale)


def _round_allocations(snap, feasible, skipped, scale):
    intents = []
    for intent, delta in feasible:
        result = intent if scale == ONE else _intent(
            intent.symbol, delta, snap, Decimal("Infinity"), None,
            quantity_cap=scale * Fraction(intent.quantity),
        )
        if isinstance(result, SkippedIntent):
            skipped.append(result)
        else:
            intents.append(result)
    return intents


def _gross_cost(snap, intent):
    cap = Fraction(snap.constraints.max_gross_weight)
    marked_delta = Fraction(intent.net_units_delta) * Fraction(snap.quotes[intent.symbol].mark)
    # G <= cap * (G + C) is equivalent to (1-cap)*G - cap*C <= 0.
    return (1 - cap) * marked_delta - cap * Fraction(intent.cash_delta)


def _gross_room_after_sales(snap, sells):
    cap = Fraction(snap.constraints.max_gross_weight)
    marked = sum(Fraction(q) * Fraction(snap.quotes[symbol].mark)
                 for symbol, q in snap.holdings.units.items() if q)
    return cap * Fraction(snap.holdings.cash) - (1 - cap) * marked - sum(
        _gross_cost(snap, intent) for intent in sells)


def _fund(snap, candidates, skipped, reserve):
    budget = snap.constraints.daily_notional_remaining
    count = snap.constraints.orders_remaining
    sells = _fund_side(snap, [item for item in candidates if not item[0]], skipped, ZERO, budget, count)
    if budget is not None:
        budget -= sum(intent.notional_quote for intent in sells)
    if count is not None:
        count -= len(sells)
    proceeds = sum(intent.cash_delta for intent in sells) if snap.constraints.reuse_sale_proceeds else ZERO
    cash = snap.holdings.cash + proceeds - reserve
    buys = _fund_side(snap, [item for item in candidates if item[0]], skipped, cash, budget, count,
                      gross_room=_gross_room_after_sales(snap, sells))
    return RebalancePlan(snap, tuple(sells + buys), tuple(skipped))
