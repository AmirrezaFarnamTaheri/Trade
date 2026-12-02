"""Build joint maker scenarios from pinned, receipt-clock queue replays."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction

from ...domain.execution.depth_replay import DepthOrder, VenueBookDepletionTracker
from ...domain.execution.feasibility import OrderSide
from ...domain.execution.maker_quote_planner import MakerEpisode, MakerQueueSensitivity
from ...domain.execution.queue_replay import ASSUMPTIONS, simulate_queue_orders
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.market_models import instant
from ...domain.strategy import digest
from ..l2_replay_inputs import (
    FidelityUnavailable,
    check_registered_manifest,
    read_l2_dataset,
    registered_archive_roots,
    validate_dataset_id,
)


@dataclass(frozen=True, slots=True)
class MakerReplayWindow:
    dataset_id: str
    decision_at: datetime
    markout_at: datetime


@dataclass(frozen=True, slots=True)
class MakerScenarioArchive:
    sensitivities: tuple[MakerQueueSensitivity, ...]
    sources: tuple[tuple[str, str], ...]
    known_at: datetime
    decision_sha256: str

    def matches(self, proposal, rules, book):
        return self.decision_sha256 == _decision_digest(
            proposal, rules, _top(dict(book.bids), dict(book.asks))
        )


def load_maker_queue_episodes(
    db, root, proposal, rules, book, windows, latencies, *, known_at, max_book_age
):
    """Sample a fixed quote lifetime and later midpoint in each historical window.

    Replay the proposal's offsets from the same-side best quote. Preserve the resulting
    markout in absolute quote units when transferring it back onto the proposed ladder.
    """
    windows = tuple(windows)
    if not windows:
        raise ValueError("at least one maker replay window is required")
    if len(set(windows)) != len(windows):
        raise ValueError("maker replay windows must be distinct")
    venue, symbol = proposal.instrument_id.split(":", 1)
    if (proposal.venue_id, rules.venue_id, rules.instrument_id) != (
        venue,
        venue,
        proposal.instrument_id,
    ):
        raise ValueError("maker replay rules must match the proposal market")
    current = _top(dict(book.bids), dict(book.asks))
    roots = tuple(registered_archive_roots(db, root))
    episodes = {assumption: [] for assumption in ASSUMPTIONS}
    sources, loaded = [], {}
    for window in windows:
        if window.dataset_id not in loaded:
            loaded[window.dataset_id] = _pinned_inputs(
                db, roots, window.dataset_id, venue, symbol, known_at
            )
        start, end, inputs, observations = loaded[window.dataset_id]
        rows = _episode(
            window,
            proposal,
            rules,
            current,
            latencies,
            max_book_age,
            start,
            end,
            observations,
        )
        for assumption, episode in rows.items():
            episodes[assumption].append(episode)
        sources.append(
            (
                window.dataset_id,
                digest(
                    {
                        "schema": "maker-queue-episode/1",
                        "inputs": inputs,
                        "window": asdict(window),
                        "levels": tuple(asdict(level) for level in proposal.levels),
                        "base_exponent": rules.base_exponent,
                        "price_tick": rules.price_tick,
                        "current_bid": current[OrderSide.BUY],
                        "current_ask": current[OrderSide.SELL],
                        "latencies": asdict(latencies),
                        "max_book_age": max_book_age,
                        "min_quote_lifetime_ms": proposal.min_quote_lifetime_ms,
                    }
                ),
            )
        )
    return MakerScenarioArchive(
        tuple(
            MakerQueueSensitivity(name, tuple(rows)) for name, rows in episodes.items()
        ),
        tuple(sources),
        known_at,
        _decision_digest(proposal, rules, current),
    )


def _decision_digest(proposal, rules, current):
    return digest((asdict(proposal), asdict(rules), current))


def _pinned_inputs(db, roots, identity, venue, symbol, known_at):
    validate_dataset_id(identity)
    pin = db.l2_window(identity)
    if pin is None or pin["symbol"] != symbol or pin.get("venue", "wallex") != venue:
        raise FidelityUnavailable("MAKER_PIN_MARKET_MISMATCH")
    start, end = instant(pin["start"]), instant(pin["end_exclusive"])
    if end > known_at:
        raise FidelityUnavailable("MAKER_PIN_AFTER_KNOWLEDGE_CUTOFF")
    inputs, observations = read_l2_dataset(
        db, roots, symbol, start, end, "QUEUE_REACTIVE_L2", venue=venue
    )
    inputs = check_registered_manifest(db, identity, inputs)
    if not inputs["verified"]:
        raise FidelityUnavailable(inputs["reason"])
    (sealed_at,) = db.c.execute(
        "SELECT MAX(s.closed_at) FROM segment_dataset_pins p JOIN segments s USING(seg_id) WHERE p.dataset_id=?",
        (identity,),
    ).fetchone()
    if sealed_at is None or instant(sealed_at) > known_at:
        raise FidelityUnavailable("MAKER_ARCHIVE_NOT_YET_SEALED")
    return start, end, inputs, observations


def _top(bids, asks):
    if not bids or not asks or max(bids) >= min(asks):
        raise FidelityUnavailable("MAKER_TWO_SIDED_BOOK_UNAVAILABLE")
    return {OrderSide.BUY: max(bids), OrderSide.SELL: min(asks)}


def _reference_books(observations, opening, closing, max_age):
    book = VenueBookDepletionTracker()
    tops = []
    cursor = iter(observations)
    pending = next(cursor, None)
    for at in (opening, closing):
        while pending is not None and pending[0] < at:
            received, _, reference, depth, _ = pending
            for side, levels in depth:
                book.update(side, levels, received, reference)
            pending = next(cursor, None)
        if book.receipt(at, max_age) is None:
            raise FidelityUnavailable("MAKER_REFERENCE_BOOK_STALE")
        tops.append(_top(book.observed["bid"], book.observed["ask"]))
    return tops


def _episode(
    window, proposal, rules, current, latency, max_age, start, end, observations
):
    decision, markout = window.decision_at, window.markout_at
    match_delay = timedelta(
        microseconds=latency.compute_us + latency.submit_us + latency.match_us
    )
    lifetime = timedelta(milliseconds=proposal.min_quote_lifetime_ms)
    cancel = decision + match_delay + lifetime
    if (
        lifetime < timedelta(milliseconds=250)
        or not start <= decision <= cancel < markout <= end
    ):
        raise ValueError(
            "maker replay window must cover the minimum lifetime and a later markout"
        )
    if cancel + timedelta(microseconds=latency.cancel_us) >= markout:
        raise ValueError("maker markout must follow effective cancellation")
    observations = tuple(row for row in observations if row[0] < markout)
    opening, closing = _reference_books(
        observations,
        decision - timedelta(microseconds=latency.feed_us),
        markout,
        max_age,
    )
    scale = AssetScaleSpec(rules.base_asset, rules.base_exponent)
    with localcontext() as ctx:
        ctx.prec = 160
        orders = _historical_orders(
            proposal, rules, current, opening, scale, decision, cancel
        )
        midpoint = (closing[OrderSide.BUY] + closing[OrderSide.SELL]) / 2
        terminal = tuple(
            level.limit_price + midpoint - order.limit_price
            for level, order in zip(proposal.levels, orders, strict=True)
        )
        return {
            assumption: _recorded_episode(
                simulate_queue_orders(
                    observations, orders, latency, start, markout, max_age, assumption
                ),
                orders,
                scale,
                terminal,
            )
            for assumption in ASSUMPTIONS
        }


def _historical_orders(proposal, rules, current, opening, scale, decision, cancel):
    orders = []
    for index, level in enumerate(proposal.levels):
        price = opening[level.side] + level.limit_price - current[level.side]
        if (
            price <= 0
            or (Fraction(price) / Fraction(rules.price_tick)).denominator != 1
        ):
            raise FidelityUnavailable("MAKER_HISTORICAL_TICK_MISMATCH")
        orders.append(
            DepthOrder(
                str(index),
                level.side.value,
                decision,
                price,
                scale.amount(level.qty_quanta),
                cancel,
            )
        )
    bids = [order.limit_price for order in orders if order.side == "BUY"]
    asks = [order.limit_price for order in orders if order.side == "SELL"]
    if bids and asks and max(bids) >= min(asks):
        raise FidelityUnavailable("MAKER_HISTORICAL_LADDER_CROSSES")
    if len({(order.side, order.limit_price) for order in orders}) != len(orders):
        raise ValueError("maker replay requires unique levels")
    return tuple(orders)


def _recorded_episode(states, orders, scale, terminal):
    fills = []
    for order in orders:
        row = states[order.order_id]
        if row["status"] not in ("FILLED", "CANCELLED", "POST_ONLY_REJECTED"):
            raise FidelityUnavailable(f"MAKER_QUEUE_{row['status']}")
        fills.append(
            scale.quanta(
                sum((quantity for _, _, _, quantity in row["fills"]), Decimal(0))
            )
        )
    return MakerEpisode(1, tuple(fills), terminal, same_price_only=True)
