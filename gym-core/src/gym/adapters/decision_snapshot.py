"""SQLite reads that resolve one decision-time snapshot.

B1 of the consolidation plan. The *rules* and the *records* live in
`domain/forecasts/market_snapshot.py`; this module is the only place that turns them into SQL, because
the `domain` layer may not import `sqlite3` (`tests/test_architecture.py`).

Both adapters delegate here, so the replay reader and the forward portal cannot disagree:
`adapters/candle_reader.load_candle_observations` and `services/data_portal.DataPortal.venue_candles`
call `resolve_bars`, and a whole slot is resolved by `resolve_decision_snapshot`.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from ..domain.forecasts.market_snapshot import (
    FEATURE_CLOSE,
    FEATURE_VOLUME,
    FEATURE_WARMUP,
    GAP_INSTRUMENT_UNKNOWN,
    CandleObservation,
    DecisionSnapshot,
    InputPolicy,
    QuoteSnapshot,
    describe_gaps,
    feature_availability,
)
from ..domain.model import dec, iso, parse_ts
from ..domain.timeframe_panel import resolution_timedelta

_BAR_SQL = (
    "WITH scoped AS ("
    "SELECT t, o, h, l, c, v, fetched_at,"
    " ROW_NUMBER() OVER (PARTITION BY t ORDER BY fetched_at DESC) AS rn,"
    " MIN(fetched_at) OVER (PARTITION BY t) AS first_received,"
    " COUNT(*) OVER (PARTITION BY t) AS revision_count"
    " FROM candle_vintages WHERE instrument_id = ? AND resolution = ? AND fetched_at <= ?"
    "{range_clauses})"
    " SELECT t, o, h, l, c, v, fetched_at, first_received, revision_count"
    " FROM scoped WHERE rn = 1 ORDER BY t DESC LIMIT ?"
)


def resolve_bars(
    con: sqlite3.Connection,
    instrument_id: str,
    symbol: str,
    resolution: str,
    *,
    cutoff: datetime,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 25000,
) -> list[CandleObservation]:
    """Every bar slot whose selected revision had been archived by the cutoff.

    `since` is inclusive and `until` exclusive, matching the `[t0, t1)` convention the forward adapter
    already used. The cutoff is inclusive: a revision received exactly at the cutoff was known then.
    """
    clauses, params = [], []
    if since is not None:
        clauses.append(" AND t >= ?")
        params.append(iso(since))
    if until is not None:
        clauses.append(" AND t < ?")
        params.append(iso(until))
    sql = _BAR_SQL.format(range_clauses="".join(clauses))
    rows = con.execute(sql, (instrument_id, resolution, iso(cutoff), *params, limit)).fetchall()
    rows.reverse()
    step = resolution_timedelta(resolution)
    observations: list[CandleObservation] = []
    for t, o, h, low, c, v, fetched_at, first_received, revision_count in rows:
        start = parse_ts(t)
        observations.append(
            CandleObservation(
                symbol=symbol,
                instrument_id=instrument_id,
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
                volume=None if v is None else dec(v),
            )
        )
    return observations


def resolve_quote(
    con: sqlite3.Connection,
    instrument_id: str,
    symbol: str,
    *,
    cutoff: datetime,
) -> QuoteSnapshot | None:
    """The latest stored top at or before the cutoff, or None when none was archived in time."""
    row = con.execute(
        "SELECT ts_avail, bid, ask, bid_qty, ask_qty, flags FROM book_top"
        " WHERE instrument_id = ? AND ts_avail <= ? ORDER BY ts_avail DESC, rowid DESC LIMIT 1",
        (instrument_id, iso(cutoff)),
    ).fetchone()
    if row is None:
        return None
    stamp, bid, ask, bid_qty, ask_qty, flags = row
    return QuoteSnapshot(
        symbol=symbol,
        instrument_id=instrument_id,
        received_at=parse_ts(stamp),
        bid=None if bid is None else dec(bid),
        ask=None if ask is None else dec(ask),
        bid_qty=None if bid_qty is None else dec(bid_qty),
        ask_qty=None if ask_qty is None else dec(ask_qty),
        flags=frozenset(filter(None, (flags or "").split(","))),
    )


def resolve_decision_snapshot(
    con: sqlite3.Connection,
    *,
    slot_key: str,
    venue: str,
    symbol: str,
    resolution: str,
    cutoff: datetime,
    policy: InputPolicy | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 25000,
) -> DecisionSnapshot:
    """Resolve one decision slot end to end, naming every gap instead of hiding it."""
    policy = policy or InputPolicy()
    instrument_row = con.execute(
        "SELECT instrument_id FROM instruments WHERE instrument_id = ?", (f"{venue}:{symbol}",)
    ).fetchone()
    if instrument_row is None:
        return DecisionSnapshot(
            slot_key=slot_key, venue=venue, symbol=symbol, resolution=resolution, cutoff=cutoff,
            policy=policy, bars=(), quote=None,
            feature_availability={FEATURE_CLOSE: False, FEATURE_VOLUME: False, FEATURE_WARMUP: False},
            gap_reasons=(GAP_INSTRUMENT_UNKNOWN,),
        )
    instrument_id = str(instrument_row[0])
    selected = resolve_bars(con, instrument_id, symbol, resolution, cutoff=cutoff, since=since, until=until,
                            limit=limit)
    bars = tuple(bar for bar in selected if bar.observable_at(cutoff))
    quote = resolve_quote(con, instrument_id, symbol, cutoff=cutoff)
    availability = feature_availability(bars, policy)
    gaps = describe_gaps(bars, quote, availability, cutoff, policy, dropped=len(selected) - len(bars))
    return DecisionSnapshot(
        slot_key=slot_key,
        venue=venue,
        symbol=symbol,
        resolution=resolution,
        cutoff=cutoff,
        policy=policy,
        bars=bars,
        quote=quote,
        feature_availability=availability,
        gap_reasons=gaps,
    )
