"""Build and commit a collector tick from actor state captured before the write."""

import json
from dataclasses import dataclass
from datetime import datetime

from ..adapters.market_vintages import record_bybit_reference
from ..domain.bars import qualified
from ..domain.model import (
    BookSide,
    BookTop,
    InstrumentId,
    QualityLimits,
    book_top,
    iso,
    now_utc,
    parse_ts,
)
from ..domain.units import UnitWatch, unit_freeze_rule
from .bybit_capture import write_bybit_depth
from .nobitex_capture import write_nobitex_observation
from .rules import RuleService

HEARTBEAT_S = 60


@dataclass(frozen=True, slots=True)
class PublicationBook:
    instrument: InstrumentId
    bid: BookSide | None
    ask: BookSide | None
    depth_ref: str | None
    side_refs: tuple[str | None, str | None]
    previous: BookTop | None
    last_written: tuple | None


@dataclass(frozen=True, slots=True)
class PublicationImage:
    at: datetime
    books: tuple[PublicationBook, ...]
    pending: tuple[tuple, ...]
    units: UnitWatch
    limits: QualityLimits
    depth_levels: int
    delayed_since: str | None
    clock_paused: bool


@dataclass(frozen=True, slots=True)
class PublishedTick:
    tops: dict[str, BookTop]
    written: dict[str, tuple]
    units: UnitWatch
    flushed: int
    quality: tuple[tuple, ...]
    clock_paused: bool


def write_queued_observation(db, op):
    if op[0] == "trade":
        db.add_trade(op[1], op[2])
    elif op[0] == "quality":
        db.add_quality(op[1], op[2], op[3], op[4], window_start=op[5], window_end=op[6])
    elif op[0] == "bybit_reference":
        _, observations, ref, received = op
        record_bybit_reference(db.c, observations, ref, available_at=max(received, now_utc()))
    elif op[0] in ("nobitex_update", "nobitex_gap"):
        write_nobitex_observation(db, op)
    elif op[0] == "bybit_depth":
        write_bybit_depth(db, op)
    else:
        raise ValueError("unsupported collector observation")


def write_publication_tick(db, image):
    nested = db.c.in_transaction
    db.c.execute("SAVEPOINT collector_tick" if nested else "BEGIN IMMEDIATE")
    try:
        result = _write_tick(db, image)
        db.c.execute("RELEASE collector_tick" if nested else "COMMIT")
    except BaseException:
        if nested:
            db.c.execute("ROLLBACK TO collector_tick")
            db.c.execute("RELEASE collector_tick")
        else:
            db.c.rollback()
        raise
    return result


def _write_tick(db, image):
    at, events = image.at, []

    def quality(symbol, flag, detail):
        bounded = detail[:500]
        db.add_quality(at, symbol, flag, bounded)
        events.append((symbol, flag, bounded))

    previous = db.c.execute("SELECT through FROM collector_publication WHERE singleton=1").fetchone()
    if previous and parse_ts(previous[0]) > at:
        if not image.clock_paused:
            quality(None, "CLOCK_REGRESSION", f"publication paused until {previous[0]}")
        return PublishedTick({}, {}, image.units, 0, tuple(events), True)
    for op in image.pending:
        write_queued_observation(db, op)
    if image.delayed_since:
        quality(None, "GAP", f"SQLite writer delayed publication since {image.delayed_since}")
    tops, written, mids = {}, {}, {}
    for book in image.books:
        instrument = book.instrument
        symbol = instrument.symbol
        top = book_top(symbol, book.bid, book.ask, at, image.limits)
        for flag in sorted(top.flags - (book.previous.flags if book.previous else frozenset())):
            quality(symbol, flag, f"bid={top.bid} ask={top.ask} spread_bps={top.spread_bps}")
        tops[symbol] = top
        if qualified(top):
            mids[(instrument.base, instrument.quote)] = (top.bid + top.ask) / 2
        last = book.last_written
        key = top.key()
        if not last or last[0] != key or (at - last[1]).total_seconds() >= HEARTBEAT_S:
            db.add_book_top(top, book.depth_ref, _depth_text(book, image.depth_levels), side_refs=book.side_refs)
            last = (key, at)
        written[symbol] = last
    if unit_event := image.units.observe(mids):
        quality(None, "UNIT_DISCONTINUITY", json.dumps(unit_event))
        RuleService(db).put(unit_freeze_rule(unit_event, at), at, "add", actor="collector")
    db.c.execute("INSERT OR REPLACE INTO collector_publication VALUES(1,?)", (iso(at),))
    return PublishedTick(tops, written, image.units, len(image.pending), tuple(events), False)


def _depth_text(book, count):
    if not count or book.bid is None or book.ask is None:
        return None
    bids = sorted(book.bid.levels, key=lambda level: -level[0])[:count]
    asks = sorted(book.ask.levels, key=lambda level: level[0])[:count]
    return json.dumps([[[str(p), str(q)] for p, q in bids], [[str(p), str(q)] for p, q in asks]], separators=(",", ":"))
