"""Point-in-time market-data access and valuation rates over the local market database."""
import hashlib
import json
import re
from bisect import bisect_right
from contextlib import nullcontext
from datetime import UTC, datetime
from decimal import Decimal
from functools import lru_cache

from ..adapters.decision_snapshot import resolve_bars
from ..adapters.store import MarketDB
from ..domain.bars import qualified
from ..domain.model import (
    BookTop,
    InstrumentId,
    QualityLimits,
    TradeTick,
    dec,
    iso,
    parse_ts,
)
from ..domain.rules import is_closed
from ..domain.sim import Spec

#: No decision cutoff — used when a caller asks for the latest archived revision instead.
_NO_CUTOFF = datetime(9999, 12, 31, tzinfo=UTC)


def parse_depth(text):
    if text is None:
        return None
    return tuple(tuple((dec(p), dec(q)) for p, q in side) for side in json.loads(text))


@lru_cache(maxsize=4096)
def _book_receipt_time(stamp):
    # Collector snapshots share receipt timestamps across instruments.
    return parse_ts(stamp)


@lru_cache(maxsize=64)
def _book_flags(text):
    return frozenset(filter(None, (text or "").split(",")))


_CLOCK_COLUMNS = "ts_pub,ts_recv,provider_seq,connection_epoch,clock_status,clock_skew_bound_ms"
_TRADE_COLUMNS = "ts_event,ts_avail,price,qty,aggressor"


def _row_clocks(extra):
    if not extra:
        return {}
    published, received, sequence, epoch, status, skew = extra
    return dict(ts_pub=parse_ts(published) if published else None, ts_recv=parse_ts(received) if received else None,
                provider_seq=sequence, connection_epoch=epoch, clock_status=status, clock_skew_bound_ms=skew)


def _trade_row(symbol, r):
    meta = _row_clocks(r[5:11])
    if len(r) > 11:
        meta["trade_id"] = r[11]
    return TradeTick(symbol, parse_ts(r[0]) if r[0] else None, parse_ts(r[1]), dec(r[2]), dec(r[3]), r[4], **meta)


def _top_row(symbol, row):
    available, bid, ask, bid_qty, ask_qty, flags, depth, *extra = row
    clocks = _row_clocks(extra[1:])
    if clocks and extra[0] and (extra[0] != available or any(extra[1:5]) or extra[5] == "EVENT_CLOCK_PROVEN"):
        clocks["ts_event"] = _book_receipt_time(extra[0])
    prices = (None if value is None else dec(value) for value in (bid, ask, bid_qty, ask_qty))
    return BookTop(symbol, _book_receipt_time(available), *prices, _book_flags(flags), parse_depth(depth), **clocks)


def validate_venue(venue):
    if not isinstance(venue, str) or re.fullmatch("[a-z][a-z0-9_-]{0,31}", venue) is None:
        raise ValueError("invalid market venue")
    return venue


class DataPortal:
    """Point-in-time reads: quotes in availability order; specs and rules as they were known at a time."""

    def __init__(self, db: MarketDB, *, excluded=(), venue="wallex"):
        self.db = db
        self.excluded = tuple(excluded)
        self.venue = validate_venue(venue)
        self._has_clocks = getattr(db, "schema_version", 6) >= 8

    def instrument_key(self, symbol):
        return f"{self.venue}:{symbol}"

    def tops(self, symbol: str, t0: datetime, t1: datetime) -> list[BookTop]:
        return list(self.iter_tops(symbol, t0, t1))

    def _book_rows(self, symbol, t0, t1, *, include_depth):
        if not t0 < t1:
            raise ValueError(f"inverted or empty range {iso(t0)} .. {iso(t1)}")
        columns = "ts_avail, bid, ask, bid_qty, ask_qty, flags" + (", depth" if include_depth else "")
        if include_depth and self._has_clocks:
            columns += f", ts_event, {_CLOCK_COLUMNS}"
        return self.db.c.execute(
            f"SELECT {columns} FROM book_top WHERE instrument_id=? AND ts_avail>=? AND ts_avail<? ORDER BY ts_avail,rowid",
            (self.instrument_key(symbol), iso(t0), iso(t1)))

    def iter_tops(self, symbol: str, t0: datetime, t1: datetime):
        """Yield book events from the current read snapshot in stable receipt order."""
        rows = self._book_rows(symbol, t0, t1, include_depth=True)

        excluded = self.excluded
        for r in rows:
            t = _book_receipt_time(r[0])
            if excluded and any(start <= t < end for start, end in excluded):
                continue
            yield _top_row(symbol, r)

    def latest_published_top(self, symbol, *, through, not_before):
        """Return the latest top no later than a watermark already read in this snapshot."""
        columns = "ts_avail,bid,ask,bid_qty,ask_qty,flags,depth"
        if self._has_clocks:
            columns += f",ts_event,{_CLOCK_COLUMNS}"
        row = self.db.c.execute(
            f"SELECT {columns} FROM book_top WHERE instrument_id=? AND ts_avail BETWEEN ? AND ? "
            "ORDER BY ts_avail DESC,rowid DESC LIMIT 1",
            (self.instrument_key(symbol), iso(not_before), iso(through)),
        ).fetchone()
        return _top_row(symbol, row) if row is not None else None

    def iter_best_level_evidence(self, symbol, t0, t1):
        """Project legacy digest fields after replay validates all rows in the same snapshot."""
        @lru_cache(maxsize=4096)
        def decimal_text(value):
            return None if value is None else str(dec(value))

        for stamp, bid, ask, bid_qty, ask_qty, flags in self._book_rows(symbol, t0, t1, include_depth=False):
            if self.excluded:
                at = _book_receipt_time(stamp)
                if any(start <= at < end for start, end in self.excluded):
                    continue
            # Stored UTC receipts already have the same fixed-width representation as iso().
            if len(stamp) != 27 or stamp[10] != "T" or not stamp.endswith("Z"):
                stamp = iso(_book_receipt_time(stamp))
            yield (stamp, decimal_text(bid), decimal_text(ask), decimal_text(bid_qty), decimal_text(ask_qty),
                   sorted(_book_flags(flags)))

    def publication(self):
        row = self.db.c.execute("SELECT through FROM collector_publication WHERE singleton=1").fetchone()
        return parse_ts(row[0]) if row else None

    def _trade_columns(self):
        return f"{_TRADE_COLUMNS},{_CLOCK_COLUMNS},trade_id" if self._has_clocks else _TRADE_COLUMNS

    def trades_by_event(self, symbol: str, t0: datetime, t1: datetime, *, as_of: datetime | None = None) -> list[TradeTick]:
        available = " AND ts_avail<=?" if as_of is not None else ""
        params = (self.instrument_key(symbol), iso(t0), iso(t1)) + ((iso(as_of),) if as_of is not None else ())
        rows = self.db.c.execute(f"select {self._trade_columns()} from trades where instrument_id=? "
                                 f"and ts_event>=? and ts_event<?{available} order by ts_event, rowid", params)
        ticks = [_trade_row(symbol, r) for r in rows]
        if as_of is not None and self.excluded:
            return [t for t in ticks if not any(start <= t.ts_avail < end for start, end in self.excluded)]
        return ticks

    def last_trade_before(self, symbol, at):
        row = self.db.c.execute(f"SELECT {self._trade_columns()} FROM trades WHERE instrument_id=? "
            "AND ts_avail<? AND ts_event<=ts_avail ORDER BY ts_avail DESC,ts_event DESC,rowid DESC LIMIT 1",
            (self.instrument_key(symbol), iso(at))).fetchone()
        if row is None:
            return None
        return _trade_row(symbol, row)

    def trades_by_availability(self, symbol, after, through):
        rows = self.db.c.execute(f"SELECT {self._trade_columns()} FROM trades WHERE instrument_id=? "
            "AND ts_avail>? AND ts_avail<=? ORDER BY ts_avail,ts_event,rowid LIMIT 100001",
            (self.instrument_key(symbol), iso(after), iso(through))).fetchall()
        if len(rows) > 100000:
            raise ValueError("venue stop trade window exceeds budget")
        ticks = [_trade_row(symbol, r) for r in rows]
        if any(t.ts_event is None or t.ts_event > t.ts_avail or not t.price.is_finite() or t.price <= 0
               or not t.qty.is_finite() or t.qty <= 0 for t in ticks):
            raise ValueError("invalid venue stop trade evidence")
        return ticks

    def venue_candles(self, symbol: str, resolution: str, t0: datetime, t1: datetime, *, as_of=None) -> list[dict]:
        """Bars in `[t0, t1)` resolved by the shared decision-time rule (plan task B1).

        The cutoff is inclusive: a revision archived exactly at the decision cutoff is knowledge the
        decision had. Volume is `Decimal | None`, where None means activity was never observed rather
        than an observed zero.
        """
        cutoff = _NO_CUTOFF if as_of is None else as_of
        return [{"t": bar.ts_start, "o": bar.open, "h": bar.high, "l": bar.low, "c": bar.close,
                 "v": bar.volume, "fetched_at": bar.revision_received_at}
                for bar in resolve_bars(self.db.c, self.instrument_key(symbol), symbol, resolution,
                                        cutoff=cutoff, since=t0, until=t1)]

    def observed(self, symbol: str, t0: datetime, t1: datetime) -> bool:
        """Whether the collector was writing this pair's book (change-only rows plus heartbeats) in [t0, t1)."""
        return self.db.c.execute("select 1 from book_top where instrument_id=? and ts_avail>=? and ts_avail<? limit 1",
                                 (self.instrument_key(symbol), iso(t0), iso(t1))).fetchone() is not None

    def instrument(self, symbol: str) -> InstrumentId:
        r = self.db.c.execute("select base, quote, kind from instruments where instrument_id=?",
                              (self.instrument_key(symbol),)).fetchone()
        if self.venue == "wallex":
            return InstrumentId.wallex(symbol, *r[:2]) if r else InstrumentId.wallex(symbol)
        if r is None or not all(r):
            raise ValueError(f"missing {self.venue} instrument terms for {symbol}")
        return InstrumentId(self.venue, symbol, *r)

    def metadata_at(self, symbol: str, t: datetime) -> dict | None:
        r = self.db.c.execute("select rowid, valid_from, valid_to, spec, source from instrument_specs where "
                              "instrument_id=? and valid_from<=? and (valid_to is null or valid_to>?) "
                              "order by valid_from desc limit 1",
                              (self.instrument_key(symbol), iso(t), iso(t))).fetchone()
        if not r:
            return None
        return {"valid_from": parse_ts(r[1]), "valid_to": parse_ts(r[2]) if r[2] else None,
                "source": r[4], "version": r[0],
                "raw_digest": hashlib.sha256(r[3].encode()).hexdigest(), "raw": json.loads(r[3])}

    def spec_at(self, symbol: str, t: datetime) -> Spec:
        r = self.db.c.execute("select spec from instrument_specs where instrument_id=? and valid_from<=? and "
                              "(valid_to is null or valid_to>?) order by valid_from desc limit 1",
                              (self.instrument_key(symbol), iso(t), iso(t))).fetchone()
        if not r:
            return Spec()  # unknown at that time: not enforced, and the report says so
        s = json.loads(r[0])
        def optional_constraint(name):
            return None if s.get(name) in (None, "") else dec(s[name])

        return Spec(None if s.get("stepSize") is None else int(s["stepSize"]),
                    optional_constraint("minQty"), optional_constraint("minNotional"))


POOR_DATA_SHARE = 0.2  # more flagged rows than this and paper entries on the market are not trusted


def quality_report(db: MarketDB, since: datetime, *, read_gate=None) -> dict[str, dict]:
    """Per market since `since`: stored quote rows, share carrying a disqualifying flag, and the longest silence."""
    out = {}
    read_gate = read_gate or nullcontext()
    boundary = iso(since)
    high, = db.c.execute("SELECT max(rowid) FROM book_top").fetchone()
    if high is None:
        return out
    instrument = ""
    while True:
        # Seek to the next instrument using the existing (instrument_id, ts_avail) index.
        instrument, = db.c.execute("SELECT min(instrument_id) FROM book_top WHERE instrument_id>?",
                                   (instrument,)).fetchone()
        if instrument is None:
            break
        # Close each page before the next seek, even on a market with many updates.
        rows, flagged, longest = 0, 0, 0.0
        stamp, rowid, previous_day = boundary, 0, None
        while True:
            with read_gate:
                page = db.c.execute(
                    "SELECT ts_avail,rowid,flags,julianday(ts_avail) FROM book_top WHERE instrument_id=? "
                    "AND ts_avail>=? AND (ts_avail,rowid)>(?,?) AND rowid<=? ORDER BY ts_avail,rowid LIMIT 8192",
                    (instrument, stamp, stamp, rowid, high),
                ).fetchall()
            if not page:
                break
            rows += len(page)
            for _, _, flags, day in page:
                flagged += bool(flags)
                if day is not None and previous_day is not None:
                    longest = max(longest, (day - previous_day) * 86400)
                previous_day = day
            stamp, rowid = page[-1][:2]
        if not rows:
            continue
        share = flagged / rows
        out[instrument.split(":", 1)[1]] = {"rows": rows, "flagged_share": round(share, 4), "longest_gap_s": round(longest, 1),
                                            "grade": "POOR" if share > POOR_DATA_SHARE or longest > 3600 else "OK"}
    return out


def quote_gaps(db: MarketDB, symbol: str, t0: datetime, t1: datetime, min_seconds: float = 120) -> list[tuple[datetime, datetime]]:
    """Stretches with no stored quote longer than `min_seconds`, inside [t0, t1).

    The window edges count: silence from t0 to the first quote, from the last quote to t1,
    and the whole window when it holds no quote at all.
    """
    rows = db.c.execute("""SELECT prev, ts_avail FROM (
        SELECT ts_avail, lag(ts_avail) OVER (ORDER BY ts_avail) AS prev FROM book_top
        WHERE instrument_id=? AND ts_avail>=? AND ts_avail<?)
        WHERE prev IS NOT NULL AND (julianday(ts_avail) - julianday(prev)) * 86400 > ?""",
                        (f"wallex:{symbol}", iso(t0), iso(t1), min_seconds)).fetchall()
    gaps = [(parse_ts(a), parse_ts(b)) for a, b in rows]
    edge = db.c.execute("SELECT min(ts_avail), max(ts_avail) FROM book_top "
                        "WHERE instrument_id=? AND ts_avail>=? AND ts_avail<?",
                        (f"wallex:{symbol}", iso(t0), iso(t1))).fetchone()
    if edge[0] is None:
        return [(t0, t1)] if (t1 - t0).total_seconds() > min_seconds else []
    first, last = parse_ts(edge[0]), parse_ts(edge[1])
    if (first - t0).total_seconds() > min_seconds:
        gaps.insert(0, (t0, first))
    if (t1 - last).total_seconds() > min_seconds:
        gaps.append((last, t1))
    return gaps


def rate_at(tops: list[BookTop], t: datetime) -> tuple[Decimal, datetime] | None:
    """Derived valuation rate: MID of the last qualified quote at or before t. Not an executable price."""
    index = bisect_right(tops, t, key=lambda top: top.ts_avail) - 1
    while index >= 0:
        top = tops[index]
        if qualified(top):
            return ((top.bid + top.ask) / 2, top.ts_avail)
        index -= 1
    return None


def valuation_at(tops, at, rules_for):
    rate = rate_at(tops, at)
    if rate is None:
        return {"rate": None, "at": None, "age_seconds": None, "status": "UNAVAILABLE"}
    age = (at - rate[1]).total_seconds()
    closed = is_closed(rules_for(at), InstrumentId.wallex("USDTTMN"), at)
    return {"rate": str(rate[0]), "at": iso(rate[1]), "age_seconds": age,
            "status": "STALE_CLOSED" if closed else "STALE" if age > QualityLimits().stale_s else "LIVE"}


def curve_valuation(quote, curve, start, end, tops, rules_for):
    """Value recorded equity at its own clock without filling missing FX intervals."""
    def factor(at):
        return ({"rate": "1", "at": iso(at), "age_seconds": 0, "status": "IDENTITY"}
                if quote == "USDT" else valuation_at(tops, at, rules_for))

    valued = []
    for at, value in curve:
        fx = factor(parse_ts(at))
        valued.append({"at": at, "equity_usdt_eq": (value if quote == "USDT" else
            str(Decimal(value) / Decimal(fx["rate"])) if fx["rate"] else None), "fx": fx})
    basis = {"TMN": "MID of last qualified quote; derived valuation rate, not executable", "USDT": "USDT identity"}
    return {"pair": "USDTTMN" if quote == "TMN" else None,
            "basis": basis.get(quote, "USDT conversion unavailable"),
            "start": factor(start), "end": factor(end), "curve": valued}


