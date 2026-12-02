"""Deterministic counterfactual IOC replay over recorded full-side L2 snapshots."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from ..market_models import decimal

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class ReplayLatencies:
    feed_us: int
    compute_us: int
    submit_us: int
    match_us: int
    cancel_us: int
    report_us: int

    def __post_init__(self):
        delays = (self.feed_us, self.compute_us, self.submit_us, self.match_us, self.cancel_us, self.report_us)
        if any(type(delay) is not int or not 0 <= delay <= 60_000_000 for delay in delays):
            raise ValueError("latencies must be integer microseconds between zero and one minute")


@dataclass(frozen=True, slots=True)
class DepthOrder:
    order_id: str
    side: str
    decision_at: datetime
    limit_price: Decimal
    quantity: Decimal
    cancel_at: datetime | None
    replaces: str | None = None
    reductions: tuple[tuple[datetime, Decimal], ...] = ()


def checked_depth_levels(levels):
    """Validate and canonicalize one complete price-side snapshot."""
    quantities = {}
    for price, amount in levels:
        price, amount = decimal(price, "depth price", positive=True), decimal(amount, "depth quantity")
        if price in quantities:
            raise ValueError("raw depth repeats a price within a full-side snapshot")
        quantities[price] = amount
    return quantities


class VenueBookDepletionTracker:
    """Preserve our consumed depth across refreshed snapshots of the same price levels."""

    def __init__(self):
        self.observed = {"bid": {}, "ask": {}}
        self.depleted = {"bid": {}, "ask": {}}
        self.snapshot = {}

    def update(self, side, levels, observed_at, ref):
        quantities = checked_depth_levels(levels)
        self.observed[side] = {price: qty for price, qty in quantities.items() if qty}
        self.depleted[side] = {
            price: consumed for price, consumed in self.depleted[side].items() if price in self.observed[side]
        }
        self.snapshot[side] = observed_at, ref

    def receipt(self, at, max_book_age):
        if len(self.snapshot) != 2 or any(at - item[0] > max_book_age for item in self.snapshot.values()):
            return None
        bid, ask = self.observed["bid"], self.observed["ask"]
        if bid and ask and max(bid) >= min(ask):
            return None
        return {side: ref for side, (_, ref) in self.snapshot.items()}

    def take(self, order):
        buying = order.side == "BUY"
        side = "ask" if buying else "bid"
        levels, depleted = self.observed[side], self.depleted[side]
        remaining = order.quantity
        fills = []
        for price in sorted(levels, reverse=not buying):
            if (buying and price > order.limit_price) or (not buying and price < order.limit_price):
                break
            spent = depleted.get(price, _ZERO)
            amount = min(remaining, max(_ZERO, levels[price] - spent))
            if amount:
                depleted[price] = spent + amount
                remaining -= amount
                fills.append((price, amount))
            if not remaining:
                break
        return fills


def _advance(book, updates, cursor, at):
    while cursor < len(updates) and updates[cursor][0] < at:
        received, _, ref, sides, _ = updates[cursor]
        for side, levels in sides:
            book.update(side, levels, received, ref)
        cursor += 1
    return cursor


def _schedule(updates, orders, latencies, max_book_age):
    book = VenueBookDepletionTracker()
    cursor = 0
    scheduled = []
    feed_delay = timedelta(microseconds=latencies.feed_us)
    for order in sorted(orders, key=lambda row: (row.decision_at, row.order_id)):
        seen_at = order.decision_at - feed_delay
        cursor = _advance(book, updates, cursor, seen_at)
        decision_refs = book.receipt(seen_at, max_book_age)
        sent = order.decision_at + timedelta(microseconds=latencies.compute_us)
        arrival = sent + timedelta(microseconds=latencies.submit_us)
        match = arrival + timedelta(microseconds=latencies.match_us)
        if order.cancel_at is not None and order.cancel_at < sent:
            raise ValueError("cancel request precedes order submission")
        cancel = None if order.cancel_at is None else order.cancel_at + timedelta(microseconds=latencies.cancel_us)
        scheduled.append((match, order.order_id, order, decision_refs, arrival, cancel))
    return sorted(scheduled)


def simulate_depth_orders(updates, orders, latencies, start, end, max_book_age):
    """Use receipt time as the venue-clock proxy and consume each simulated fill once."""
    with localcontext() as ctx:
        ctx.prec = 160  # Bounds are 64 decimal characters per input.
        yield from _simulate_depth_orders(updates, orders, latencies, start, end, max_book_age)


def _simulate_depth_orders(updates, orders, latencies, start, end, max_book_age):
    book = VenueBookDepletionTracker()
    cursor = 0
    for match, _, order, decision_refs, arrival, cancel in _schedule(updates, orders, latencies, max_book_age):
        fills, match_refs = [], None
        report_at = None
        if not start <= order.decision_at <= match < end:
            state = "OUTSIDE_VERIFIED_WINDOW"
        elif decision_refs is None:
            state = "STALE_OR_MISSING_DECISION_BOOK"
        elif cancel is not None and cancel <= arrival:
            state = "CANCEL_RACES_SUBMISSION"
        elif cancel is not None and cancel < match:
            state = "CANCELLED_BEFORE_MATCH"
            report_at = cancel + timedelta(microseconds=latencies.report_us)
        else:
            cursor = _advance(book, updates, cursor, match)
            match_refs = book.receipt(match, max_book_age)
            if match_refs is None:
                state = "STALE_OR_MISSING_MATCH_BOOK"
            else:
                fills = book.take(order)
                state = "IOC_SIMULATED"
                report_at = match + timedelta(microseconds=latencies.report_us)
        yield order, state, match, report_at, decision_refs, match_refs, fills
