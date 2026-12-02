"""Reconstruct Bybit's bounded public depth snapshots and deltas."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from ..domain.market_models import decimal

DEPTH = 50
Level = tuple[Decimal, Decimal]


@dataclass(frozen=True, slots=True)
class DepthState:
    event: datetime
    published: datetime
    received: datetime
    update_id: int
    sequence: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]


def _counter(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError("invalid Bybit sequence or update ID")
    return value


def _clock(value):
    if type(value) is not int or not 0 < value < 253_402_300_800_000:
        raise ValueError("invalid Bybit timestamp")
    return datetime.fromtimestamp(value // 1000, UTC).replace(microsecond=value % 1000 * 1000)


def _levels(previous, changes, *, descending, snapshot):
    bound = DEPTH if snapshot else DEPTH * 2
    if type(changes) is not list or len(changes) > bound:
        raise ValueError("Bybit depth update exceeds its level bound")
    prices = {} if snapshot else dict(previous)
    seen = set()
    for change in changes:
        if type(change) is not list or len(change) != 2:
            raise ValueError("invalid Bybit price level")
        price = decimal(change[0], "Bybit price", positive=True)
        size = decimal(change[1], "Bybit size")
        if price in seen or (snapshot and size == 0):
            raise ValueError("invalid duplicate or empty Bybit snapshot level")
        seen.add(price)
        if size == 0:
            prices.pop(price, None)
        else:
            prices[price] = size
    return tuple(sorted(prices.items(), reverse=descending)[:DEPTH])


def apply_depth_update(previous, message, symbol, received):
    """Apply a complete snapshot or advance a current book using an ordered delta."""
    kind = message["type"]
    data = message["data"]
    if kind not in ("snapshot", "delta") or data["s"] != symbol:
        raise ValueError("Bybit depth message does not match its subscription")
    snapshot = kind == "snapshot"
    update_id, sequence = _counter(data["u"]), _counter(data["seq"])
    event, published = _clock(message["cts"]), _clock(message["ts"])
    if not event <= published <= received:
        raise ValueError("Bybit event, publication and receipt clocks are out of order")
    if not snapshot:
        if previous is None:
            raise ValueError("Bybit depth delta arrived before a snapshot")
        if (update_id <= previous.update_id or sequence < previous.sequence
                or published < previous.published or received < previous.received):
            raise ValueError("Bybit depth delta regressed")
    bids = _levels(() if previous is None else previous.bids, data["b"], descending=True, snapshot=snapshot)
    asks = _levels(() if previous is None else previous.asks, data["a"], descending=False, snapshot=snapshot)
    if not bids or not asks or bids[0][0] >= asks[0][0]:
        raise ValueError("Bybit depth has an empty side or crossed market")
    return DepthState(event, published, received, update_id, sequence, bids, asks)
