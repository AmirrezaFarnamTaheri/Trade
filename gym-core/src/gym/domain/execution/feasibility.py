"""Immutable inputs and results for venue-instrument order feasibility."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType

from ..instruments.lot_math import ceil_fraction, floor_fraction, quote_spend_multiplier
from ..instruments.quanta import AssetScaleSpec

_ZERO = Decimal(0)


class OrderSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class PriceIntentMode(StrEnum):
    PASSIVE_POST_ONLY = "PASSIVE_POST_ONLY"
    RESTING_LIMIT_PROTECTED = "RESTING_LIMIT_PROTECTED"
    MARKETABLE_LIMIT_BOUNDED = "MARKETABLE_LIMIT_BOUNDED"


@dataclass(frozen=True, slots=True)
class AssetReservation:
    venue_id: str
    account_id: str
    asset: str
    principal_quanta: int
    worst_fee_quanta: int

    def __post_init__(self) -> None:
        if not all(isinstance(i, str) and i for i in (self.venue_id, self.account_id, self.asset)):
            raise ValueError("reservation requires a venue, account and asset")
        if any(type(q) is not int or q < 0 for q in (self.principal_quanta, self.worst_fee_quanta)):
            raise ValueError("reservation quanta must be nonnegative integers")

    @property
    def total_quanta(self) -> int:
        return self.principal_quanta + self.worst_fee_quanta


@dataclass(frozen=True, slots=True)
class VenueInstrumentRules:
    venue_id: str
    instrument_id: str
    base_asset: str
    quote_asset: str
    base_exponent: int
    quote_exponent: int
    qty_step_quanta: int
    price_tick: Decimal
    min_qty_quanta: int
    max_qty_quanta: int | None
    min_notional_quote: Decimal
    max_notional_quote: Decimal | None
    price_band_low: Decimal | None
    price_band_high: Decimal | None
    fee_mode: str
    third_fee_asset: str | None
    third_fee_exponent: int | None
    maker_fee_rate: Decimal
    taker_fee_rate: Decimal
    supports_post_only: bool
    max_expected_partial_fills: int = 8


@dataclass(frozen=True, slots=True)
class OrderFeasibilityEnvelope:
    feasible: bool
    side: OrderSide
    qty_quanta: int
    executable_qty: Decimal
    tick_valid_price: Decimal
    liquidity_assumption: str
    reservations: tuple[AssetReservation, ...]
    min_net_received_quanta: int
    gross_trade_notional_quote: Decimal
    total_quote_spend_bound: Decimal
    policy_turnover_charge_quote: Decimal
    rejection_code: str | None


@dataclass(frozen=True, slots=True)
class QuoteFloor:
    asset: str
    amount: Decimal


@dataclass(frozen=True, slots=True)
class FeasibilityBook:
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]
    age_ms: int


@dataclass(frozen=True, slots=True)
class OrderFeasibilityRequest:
    rules: VenueInstrumentRules
    account_id: str
    side: OrderSide
    price_intent: PriceIntentMode
    limit_price: Decimal
    desired_qty: Decimal
    book: FeasibilityBook
    max_book_age_ms: int
    available_balances: Mapping[tuple[str, str, str], int]
    owner_floor: QuoteFloor | None = None
    strategy_floor: QuoteFloor | None = None
    max_order_quote: Decimal | None = None
    turnover_remaining_quote: Decimal | None = None
    third_fee_quote_per_unit: Decimal | None = None
    third_fee_haircut: Decimal = _ZERO

    def __post_init__(self):
        object.__setattr__(self, "available_balances", MappingProxyType(dict(self.available_balances)))


def quantize_price_for_intent(raw_price: Decimal, tick: Decimal, side: OrderSide, mode: PriceIntentMode) -> Decimal:
    """Keep buys at or below their bound and sells at or above theirs."""
    if not isinstance(side, OrderSide) or not isinstance(mode, PriceIntentMode):
        raise ValueError("typed side and price intent required")
    _check_amounts((raw_price, tick), positive=True)
    price_ticks = Fraction(raw_price) / Fraction(tick)
    count = floor_fraction(price_ticks) if side == OrderSide.BUY else ceil_fraction(price_ticks)
    with localcontext() as exact:
        exact.prec = len(tick.as_tuple().digits) + Decimal(count).adjusted() + 2
        return tick * count


def depth_at_or_better(book: FeasibilityBook, side: OrderSide, tick_price: Decimal) -> Fraction:
    if side == OrderSide.BUY:
        return sum((Fraction(qty) for price, qty in book.asks if price <= tick_price), Fraction())
    return sum((Fraction(qty) for price, qty in book.bids if price >= tick_price), Fraction())


def apply_policy_and_venue_caps(
    max_qty: Fraction, price: Decimal, *, notional_caps: tuple[Decimal | None, ...],
    cash_cap: Decimal | None = None, quote_multiplier: Decimal = Decimal(1),
) -> Fraction:
    """Apply gross-notional bounds and a separately fee-adjusted cash bound."""
    exact_price = Fraction(price)
    caps = [max_qty, *(Fraction(cap) / exact_price for cap in notional_caps if cap is not None)]
    if cash_cap is not None:
        caps.append(Fraction(cash_cap) / (exact_price * Fraction(quote_multiplier)))
    return min(caps)


def compute_worst_case_fee_envelope(
    units: Fraction, rate: Decimal, exponent: int, max_fills: int,
) -> int:
    """Each positive-rate partial fill can cause one independent ceiling."""
    if rate <= 0 or not units:
        return 0
    return ceil_fraction(units * Fraction(rate) * 10**exponent) + max_fills - 1


def _check_amounts(values, *, positive=False):
    for value in values:
        if not isinstance(value, Decimal) or not value.is_finite() or value < 0 or (positive and not value):
            raise ValueError("invalid Decimal amount or bound")


def _validate_request(request: OrderFeasibilityRequest):
    rules = request.rules
    base = AssetScaleSpec(rules.base_asset, rules.base_exponent)
    quote = AssetScaleSpec(rules.quote_asset, rules.quote_exponent)
    if base.asset == quote.asset or not request.account_id or not rules.venue_id or not rules.instrument_id:
        raise ValueError("distinct assets and complete venue account scope required")
    if rules.fee_mode not in {"quote", "received", "third_asset"}:
        raise ValueError("unsupported fee mode")
    if rules.fee_mode == "third_asset":
        third = AssetScaleSpec(rules.third_fee_asset, rules.third_fee_exponent)
        if third.asset in (base.asset, quote.asset) or request.third_fee_quote_per_unit is None:
            raise ValueError("distinct fee asset and conservative quote conversion required")
        _check_amounts((request.third_fee_quote_per_unit,), positive=True)
    _check_amounts((request.desired_qty,), positive=True)
    _check_amounts((rules.taker_fee_rate, rules.min_notional_quote, request.third_fee_haircut))
    _check_amounts(value for value in (rules.max_notional_quote, rules.price_band_low, rules.price_band_high,
                                       request.max_order_quote, request.turnover_remaining_quote) if value is not None)
    if (not isinstance(rules.maker_fee_rate, Decimal) or not rules.maker_fee_rate.is_finite()
            or not -1 < rules.maker_fee_rate < 1 or rules.taker_fee_rate >= 1
            or request.third_fee_haircut >= 1):
        raise ValueError("invalid fee rate or conversion haircut")
    for value, minimum in (
        (rules.qty_step_quanta, 1), (rules.min_qty_quanta, 0), (rules.max_expected_partial_fills, 1),
        (request.book.age_ms, 0), (request.max_book_age_ms, 0),
    ):
        if type(value) is not int or value < minimum:
            raise ValueError("invalid lot rule or book age")
    if rules.max_qty_quanta is not None and (
        type(rules.max_qty_quanta) is not int or rules.max_qty_quanta < rules.min_qty_quanta
    ):
        raise ValueError("invalid maximum lot quantity")
    if any(type(q) is not int or q < 0 for q in request.available_balances.values()):
        raise ValueError("available balances must be nonnegative integer quanta")
    floors = [rules.min_notional_quote]
    for floor in (request.owner_floor, request.strategy_floor):
        if floor is not None:
            if floor.asset != quote.asset:
                raise ValueError("notional floor quote asset mismatch")
            _check_amounts((floor.amount,))
            floors.append(floor.amount)
    return base, quote, max(floors)


def _fee_units(request, side, quantity, gross, fee_rate, base, quote):
    rules = request.rules
    if rules.fee_mode == "third_asset":
        fee_scale = AssetScaleSpec(rules.third_fee_asset, rules.third_fee_exponent)
        mark = Fraction(request.third_fee_quote_per_unit) * (1 - Fraction(request.third_fee_haircut))
        basis = gross / mark
    elif rules.fee_mode == "received" and side == OrderSide.BUY:
        fee_scale, basis = base, quantity
    else:
        fee_scale, basis = quote, gross
    amount = compute_worst_case_fee_envelope(basis, fee_rate, fee_scale.atomic_exponent,
                                             rules.max_expected_partial_fills)
    return fee_scale.asset, amount


def _cash_and_fee(request, price, units, fee_rate, base, quote):
    quantity = Fraction(units, 10**base.atomic_exponent)
    gross = quantity * Fraction(price)
    fee_asset, fee = _fee_units(request, request.side, quantity, gross, fee_rate, base, quote)
    if request.side == OrderSide.BUY:
        principal = ceil_fraction(gross * 10**quote.atomic_exponent)
        return gross, principal, fee_asset, fee, principal + (fee if fee_asset == quote.asset else 0)
    return gross, units, fee_asset, fee, 0


def _available(request, asset):
    return request.available_balances.get((request.rules.venue_id, request.account_id, asset), 0)


def _lot_ceiling(request, price, depth, base, quote, fee_rate):
    rules = request.rules
    is_buy = request.side == OrderSide.BUY
    max_qty = min(Fraction(request.desired_qty), depth) if depth is not None else Fraction(request.desired_qty)
    if not is_buy:
        max_qty = min(max_qty, Fraction(base.amount(_available(request, base.asset))))
    if rules.max_qty_quanta is not None:
        max_qty = min(max_qty, Fraction(base.amount(rules.max_qty_quanta)))
    maximum = apply_policy_and_venue_caps(
        max_qty, price,
        notional_caps=(rules.max_notional_quote, request.turnover_remaining_quote,
                       None if is_buy else request.max_order_quote),
    )
    step = rules.qty_step_quanta
    lots = floor_fraction(maximum * 10**base.atomic_exponent / step)
    if not is_buy:
        return lots * step
    cap = _available(request, quote.asset)
    if request.max_order_quote is not None:
        cap = min(cap, floor_fraction(Fraction(request.max_order_quote) * 10**quote.atomic_exponent))
    low, high = 0, lots
    while low < high:
        mid = (low + high + 1) // 2
        *_, spend = _cash_and_fee(request, price, mid * step, fee_rate, base, quote)
        if spend <= cap:
            low = mid
        else:
            high = mid - 1
    return low * step


def evaluate_order_feasibility(request: OrderFeasibilityRequest) -> OrderFeasibilityEnvelope:
    """Compute lot-aligned quantity and scoped worst-case reserves before admission."""
    base, quote, floor = _validate_request(request)
    rules, book, side = request.rules, request.book, request.side
    price = quantize_price_for_intent(request.limit_price, rules.price_tick, side, request.price_intent)
    liquidity = "WORST_CASE_TAKER_RESERVED"

    def reject(code):
        return OrderFeasibilityEnvelope(False, side, 0, _ZERO, price, liquidity, (), 0, _ZERO, _ZERO, _ZERO, code)

    if book.age_ms > request.max_book_age_ms:
        return reject("STALE_BOOK")
    if not book.bids or not book.asks:
        return reject("INVALID_BOOK")
    _check_amounts((amount for level in (*book.bids, *book.asks) for amount in level), positive=True)
    bid, ask = max(p for p, _ in book.bids), min(p for p, _ in book.asks)
    if bid >= ask:
        return reject("INVALID_BOOK")
    if (price <= 0 or (rules.price_band_low is not None and price < rules.price_band_low)
            or (rules.price_band_high is not None and price > rules.price_band_high)):
        return reject("PRICE_OUTSIDE_VENUE_BAND")
    is_buy = side == OrderSide.BUY
    crosses = price >= ask if is_buy else price <= bid
    fee_rate = rules.taker_fee_rate
    if request.price_intent == PriceIntentMode.PASSIVE_POST_ONLY:
        if crosses or not rules.supports_post_only:
            return reject("POST_ONLY_NOT_GUARANTEED")
        liquidity = "GUARANTEED_MAKER_POST_ONLY"
        fee_rate = rules.maker_fee_rate
    if request.price_intent == PriceIntentMode.MARKETABLE_LIMIT_BOUNDED and not crosses:
        return reject("UNCROSSABLE_WITHIN_LIMIT_BOUND")
    depth = depth_at_or_better(book, side, price) if crosses else None
    units = _lot_ceiling(request, price, depth, base, quote, fee_rate)
    gross, principal, fee_asset, fee, spend = _cash_and_fee(request, price, units, fee_rate, base, quote)
    if not units or units < rules.min_qty_quanta or gross < Fraction(floor):
        return reject("BELOW_MIN_LOT_OR_NOTIONAL")
    sent, received = (quote, base) if is_buy else (base, quote)
    reservations = [AssetReservation(rules.venue_id, request.account_id, sent.asset, principal,
                                     fee if fee_asset == sent.asset else 0)]
    if fee and fee_asset not in (sent.asset, received.asset):
        if fee > _available(request, fee_asset):
            return reject("INSUFFICIENT_THIRD_FEE_ASSET")
        reservations.append(AssetReservation(rules.venue_id, request.account_id, fee_asset, 0, fee))
    minimum = units if is_buy else floor_fraction(gross * 10**quote.atomic_exponent)
    if fee_asset == received.asset:
        minimum -= fee
    if minimum <= 0:
        return reject("NONPOSITIVE_NET_RECEIPT")
    with localcontext() as exact:
        exact.prec = len(base.amount(units).as_tuple().digits) + len(price.as_tuple().digits)
        gross_quote = base.amount(units) * price
    return OrderFeasibilityEnvelope(
        True, side, units, base.amount(units), price, liquidity, tuple(reservations),
        minimum, gross_quote, quote.amount(spend), gross_quote, None,
    )


def estimate_quote_limited_lots(
    desired_qty: Decimal | Fraction, price: Decimal, depth: Decimal | None, decimals: int, *, buy: bool,
    fee_rate: Decimal, fee_mode: str, order_cap: Decimal | None = None, cash: Decimal | None = None,
    turnover: Decimal | None = None,
) -> tuple[Decimal, Fraction]:
    """Shared sizing for legacy adapters whose inputs have no certified price tick or fee quantum."""
    multiplier = quote_spend_multiplier(fee_rate, buy=buy, fee_mode=fee_mode)
    cash_limits = [cap for cap in (order_cap, cash) if cap is not None]
    quantity = apply_policy_and_venue_caps(
        min(Fraction(desired_qty), Fraction(depth)) if depth is not None else Fraction(desired_qty),
        price, notional_caps=(turnover,),
        cash_cap=min(cash_limits) if cash_limits else None,
        quote_multiplier=multiplier,
    )
    scale = AssetScaleSpec("legacy-lot", decimals)
    return scale.amount(max(0, floor_fraction(quantity * 10**decimals))), quantity
