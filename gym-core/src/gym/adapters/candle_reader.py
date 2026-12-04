"""Read-only SQLite candle reader adapter keyed by instrument_id."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from ..domain.model import BookTop, TradeTick, dec, iso, parse_ts
from ..domain.timeframe_panel import (
    BarPoint,
    build_bar_points_from_rows,
    resolution_timedelta,
)
from .snapshot_io import readonly_snapshot as readonly_snapshot


def open_readonly_market_db(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=10.0)


@dataclass(frozen=True, slots=True)
class CandleObservation:
    """One bar revision with the three clocks kept separate (bar close, first receipt, revision receipt)."""

    symbol: str
    instrument_id: str
    resolution: str
    ts_start: datetime
    ts_avail: datetime
    first_received_at: datetime
    revision_received_at: datetime
    revision_count: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None
    bar_source: str = "NATIVE"

    @property
    def volume_known(self) -> bool:
        return self.volume is not None

    def observable_at(self, decision_cut: datetime) -> bool:
        """A bar is usable only when the selected revision had been archived by the decision cut."""
        return max(self.ts_avail, self.revision_received_at) <= decision_cut


def load_candle_observations(
    con: sqlite3.Connection,
    symbol: str,
    resolution: str,
    *,
    decision_cut: datetime,
    since_iso: str | None = None,
    limit: int = 25000,
) -> list[CandleObservation]:
    """Point-in-time bars for one decision cut, selecting the latest revision received by then.

    The scheduled bar close, the first archived receipt of that bar and the receipt of the selected
    revision are reported separately, so a late first download never becomes earlier knowledge and
    a later correction cannot retroactively change an earlier decision.
    """
    inst = candle_instrument(con, symbol)
    if inst is None:
        return []
    clauses = ["instrument_id = ?", "resolution = ?", "fetched_at <= ?"]
    params: list = [inst[0], resolution, iso(decision_cut)]
    if since_iso is not None:
        clauses.append("t >= ?")
        params.append(since_iso)
    sql = (
        "WITH scoped AS ("
        "SELECT t, o, h, l, c, v, fetched_at,"
        " ROW_NUMBER() OVER (PARTITION BY t ORDER BY fetched_at DESC) AS rn,"
        " MIN(fetched_at) OVER (PARTITION BY t) AS first_received,"
        " COUNT(*) OVER (PARTITION BY t) AS revision_count "
        f"FROM candle_vintages WHERE {' AND '.join(clauses)}"
        ") SELECT t, o, h, l, c, v, fetched_at, first_received, revision_count FROM scoped "
        "WHERE rn = 1 ORDER BY t DESC LIMIT ?"
    )
    rows = con.execute(sql, (*params, limit)).fetchall()
    rows.reverse()
    step = resolution_timedelta(resolution)
    observations: list[CandleObservation] = []
    for t, o, h, low, c, v, fetched_at, first_received, revision_count in rows:
        start = parse_ts(t)
        observations.append(
            CandleObservation(
                symbol=symbol,
                instrument_id=str(inst[0]),
                resolution=resolution,
                ts_start=start,
                ts_avail=start + step,
                first_received_at=parse_ts(first_received),
                revision_received_at=parse_ts(fetched_at),
                revision_count=int(revision_count),
                open=dec(o),
                high=dec(h),
                low=dec(low),
                close=dec(c),
                volume=dec(v) if v is not None else None,
            )
        )
    return observations


def observation_coverage(
    observations: list[CandleObservation],
    *,
    decision_cut: datetime,
    expected_slots: int,
) -> dict:
    """Report distinct-slot coverage of a decision bucket instead of counting rows."""
    observable = [obs for obs in observations if obs.observable_at(decision_cut)]
    slots = {obs.ts_start for obs in observable}
    return {
        "rows": len(observable),
        "distinct_slots": len(slots),
        "expected_slots": expected_slots,
        "complete": len(slots) == expected_slots,
        "priced_slots": sum(1 for obs in observable if obs.close > 0),
        "unknown_volume_slots": sum(1 for obs in observable if not obs.volume_known),
        "revised_slots": sum(1 for obs in observable if obs.revision_count > 1),
        "last_ts_start": max(slots) if slots else None,
        "last_revision_received_at": (
            max(obs.revision_received_at for obs in observable) if observable else None
        ),
    }


def candle_instrument(con, symbol):
    """Select the same canonical instrument for bars and hourly participation."""
    return con.execute(
        "SELECT instrument_id FROM instruments WHERE symbol=? "
        "ORDER BY CASE WHEN instrument_id=? THEN 0 ELSE 1 END, instrument_id LIMIT 1",
        (symbol, "wallex:" + symbol),
    ).fetchone()


def _candle_source(knowledge_as_of):
    if knowledge_as_of is None:
        return "venue_candles AS bars", "", ()
    return (
        "candle_vintages AS bars",
        " AND bars.fetched_at=(SELECT max(v.fetched_at) FROM candle_vintages v "
        "WHERE v.instrument_id=bars.instrument_id AND v.resolution=bars.resolution "
        "AND v.t=bars.t AND v.fetched_at<=?)",
        (iso(knowledge_as_of),),
    )


def opening_candle_volumes(con, symbol, *, knowledge_as_of=None):
    """Read exact volume text for midnight UTC opening-hour observations."""
    inst = candle_instrument(con, symbol)
    if inst is None:
        return ()
    table, knowledge_clause, knowledge_params = _candle_source(knowledge_as_of)
    return con.execute(
        f"SELECT t,v FROM {table} WHERE instrument_id=? AND resolution='1h' "
        f"AND substr(t,12,8)='00:00:00'{knowledge_clause}",
        (*inst, *knowledge_params),
    )


def reference_candle_vintages(con, instrument_id, resolution, start, end, through):
    """Return every archived revision in the requested period and knowledge bounds."""
    return con.execute(
        "SELECT t,fetched_at,o,h,l,c,v FROM candle_vintages "
        "WHERE instrument_id=? AND resolution=? AND t>=? AND t<? AND fetched_at<=? ORDER BY fetched_at,t",
        (instrument_id, resolution, iso(start), iso(end), iso(through)),
    )


def load_keyed_candles(
    con: sqlite3.Connection,
    symbol: str,
    resolution: str,
    *,
    limit: int = 25000,
    as_of=None,
    since_iso: str | None = None,
    knowledge_as_of=None,
) -> list[BarPoint]:
    """Seek directly on (instrument_id, resolution, t) and return domain BarPoint records.

    When `as_of` is supplied, pushes the closed-bar availability cutoff into SQL BEFORE LIMIT
    so older historical bars are never truncated by newer candles.
    `knowledge_as_of` independently selects the latest archived version fetched by that cutoff.
    """
    from ..domain.timeframe_panel import resolution_timedelta

    inst = candle_instrument(con, symbol)
    if inst is None:
        return []
    clauses = ["instrument_id = ?", "resolution = ?"]
    params: list = [inst[0], resolution]
    if since_iso is not None:
        clauses.append("t >= ?")
        params.append(since_iso)
    if as_of is not None:
        max_start = (as_of - resolution_timedelta(resolution)).isoformat().replace("+00:00", "Z")
        clauses.append("t <= ?")
        params.append(max_start)
    table, knowledge_clause, knowledge_params = _candle_source(knowledge_as_of)
    sql = (
        f"SELECT t, o, h, l, c, v FROM {table} "
        f"WHERE {' AND '.join(clauses)}{knowledge_clause} ORDER BY t DESC LIMIT ?"
    )
    rows = con.execute(sql, (*params, *knowledge_params, limit)).fetchall()
    rows.reverse()
    bars = build_bar_points_from_rows(symbol, resolution, rows)
    if as_of is not None:
        bars = [b for b in bars if b.ts_avail <= as_of]
    return bars


def _parse_depth_json(depth_raw: str | None, symbol: str, ts_a: str):
    if not depth_raw:
        return None
    try:
        return json.loads(depth_raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"malformed depth JSON for {symbol} at {ts_a}: {exc}") from exc


def load_book_and_trades(
    con: sqlite3.Connection,
    symbol: str,
    since_iso: str,
    *,
    until_iso: str | None = None,
    max_books: int = 8000,
    max_trades: int = 12000,
) -> tuple[list[BookTop], list[TradeTick]]:
    """Load bounded chronological book_top snapshots and trades for one symbol."""
    row = con.execute("SELECT instrument_id FROM instruments WHERE symbol = ?", (symbol,)).fetchone()
    if row is None:
        return [], []
    inst_id = row[0]
    if until_iso is not None:
        b_rows = con.execute(
            "SELECT ts_avail, bid, ask, bid_qty, ask_qty, flags, depth "
            "FROM book_top WHERE instrument_id = ? AND ts_avail >= ? AND ts_avail <= ? "
            "ORDER BY ts_avail DESC LIMIT ?",
            (inst_id, since_iso, until_iso, max_books),
        ).fetchall()
        t_rows = con.execute(
            "SELECT ts_event, ts_avail, price, qty, aggressor "
            "FROM trades WHERE instrument_id = ? AND ts_avail >= ? AND ts_avail <= ? "
            "ORDER BY ts_avail DESC LIMIT ?",
            (inst_id, since_iso, until_iso, max_trades),
        ).fetchall()
    else:
        b_rows = con.execute(
            "SELECT ts_avail, bid, ask, bid_qty, ask_qty, flags, depth "
            "FROM book_top WHERE instrument_id = ? AND ts_avail >= ? ORDER BY ts_avail DESC LIMIT ?",
            (inst_id, since_iso, max_books),
        ).fetchall()
        t_rows = con.execute(
            "SELECT ts_event, ts_avail, price, qty, aggressor "
            "FROM trades WHERE instrument_id = ? AND ts_avail >= ? ORDER BY ts_avail DESC LIMIT ?",
            (inst_id, since_iso, max_trades),
        ).fetchall()
    b_rows.reverse()
    books = [
        BookTop(
            symbol=symbol,
            ts_avail=parse_ts(ts_a),
            bid=dec(bid) if bid is not None else None,
            ask=dec(ask) if ask is not None else None,
            bid_qty=dec(bq) if bq is not None else None,
            ask_qty=dec(aq) if aq is not None else None,
            flags=frozenset(f.strip() for f in str(flags_raw).split(",") if f.strip()) if flags_raw else frozenset(),
            depth=_parse_depth_json(depth_raw, symbol, ts_a),
        )
        for ts_a, bid, ask, bq, aq, flags_raw, depth_raw in b_rows
    ]
    t_rows.reverse()
    trades = [
        TradeTick(
            symbol=symbol,
            ts_event=parse_ts(ts_e),
            ts_avail=parse_ts(ts_a),
            price=dec(px),
            qty=dec(qty),
            aggressor=str(agg),
        )
        for ts_e, ts_a, px, qty, agg in t_rows
        if ts_e is not None and px is not None and qty is not None
    ]
    return books, trades


def lot_rules_by_date(con, symbols, *, venue="wallex"):
    """Freeze versioned venue lot rules in the same snapshot as historical prices."""
    from decimal import Decimal

    from ..domain.rebalance_planner import LotRule

    rules = {}
    if not con.execute("SELECT 1 FROM sqlite_schema WHERE name='instrument_specs'").fetchone():
        return rules
    for symbol in symbols:
        versions = []
        for lo,hi,raw in con.execute("SELECT valid_from,valid_to,spec FROM instrument_specs WHERE instrument_id=? ORDER BY valid_from",(f"{venue}:{symbol}",)):
            data=json.loads(raw)
            rule=None
            if all(k in data for k in ("stepSize","minQty","minNotional")):
                rule=LotRule(int(data["stepSize"]),Decimal(data["minQty"]),Decimal(data["minNotional"]))
            versions.append((parse_ts(lo),parse_ts(hi) if hi else None,rule))
        rules[symbol]=versions
    return rules
