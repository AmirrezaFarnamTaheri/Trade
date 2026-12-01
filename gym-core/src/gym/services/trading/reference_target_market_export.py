"""Produce target market receipts from immutable candle and quote turnover vintages."""

import json
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from hashlib import sha256
from itertools import groupby
from pathlib import Path

from ...adapters.candle_reader import (
    open_readonly_market_db,
    readonly_snapshot,
    reference_candle_vintages,
)
from ...domain.forecasts.decision_frame import _check_sha256
from ...domain.model import iso, parse_ts
from ...domain.strategy import digest
from ...domain.timeframe_panel import resolution_timedelta
from .reference_target_archive import _object, _read_pinned
from .reference_target_inputs import ReferenceMarketReturn


@dataclass(frozen=True, slots=True)
class ReferenceQuoteTurnover:
    instrument_id: str
    period_end: datetime
    available_at: datetime
    quote_volume: Decimal
    source_sha256: str

    def __post_init__(self):
        _check_sha256(self.source_sha256)
        if (self.period_end.utcoffset() is None or self.available_at.utcoffset() is None
                or self.available_at < self.period_end):
            raise ValueError("quote turnover requires an availability clock after period close")
        if not isinstance(self.quote_volume, Decimal) or not self.quote_volume.is_finite() or self.quote_volume < 0:
            raise ValueError("quote turnover must be a nonnegative exact quote amount")
        object.__setattr__(self, "period_end", self.period_end.astimezone(UTC))
        object.__setattr__(self, "available_at", self.available_at.astimezone(UTC))


def load_reference_quote_turnover(path, pin):
    archive = _object(_read_pinned(Path(path), pin, 32 * 1024 * 1024), {"schema", "rows"})
    if archive["schema"] != "REFERENCE_TARGET_TURNOVER_V1" or type(archive["rows"]) is not list:
        raise ValueError("invalid reference turnover archive schema")
    rows = []
    for row in archive["rows"]:
        _object(row, ReferenceQuoteTurnover.__dataclass_fields__.keys())
        if any(type(value) is not str for value in row.values()):
            raise ValueError("quote turnover JSON requires text fields including the exact decimal amount")
        rows.append(ReferenceQuoteTurnover(row["instrument_id"], parse_ts(row["period_end"]),
                                           parse_ts(row["available_at"]), Decimal(row["quote_volume"]), row["source_sha256"]))
    return tuple(rows)


def _candle_updates(conn, instruments, resolution, start, end, through, period):
    for instrument in instruments:
        for row in reference_candle_vintages(conn, instrument, resolution, start - 2 * period, end, through):
            close_at, known = parse_ts(row[0]) + period, parse_ts(row[1])
            if known < close_at:
                continue
            close = Decimal(row[5])
            if not close.is_finite() or close <= 0:
                raise ValueError("archived candle requires a positive closing value")
            source = digest([instrument, resolution, *row])
            yield known, "close", instrument, close_at, close, source


def _build_row(instruments, gathered, end, known, period):
    keys = [(instrument, end) for instrument in instruments]
    closes, turnover = gathered["close"], gathered["turnover"]
    earlier = [(instrument, end - period) for instrument in instruments]
    if not all(key in closes and key in turnover and prior in closes for key, prior in zip(keys, earlier, strict=True)):
        return None
    with localcontext() as exact:
        exact.prec = 48
        returns = tuple(float(closes[key][0] / closes[prior][0] - 1) for key, prior in zip(keys, earlier, strict=True))
    volumes = tuple(float(turnover[key][0]) for key in keys)
    source = digest([(closes[prior][1], closes[key][1], turnover[key][1]) for key, prior in zip(keys, earlier, strict=True)])
    return ReferenceMarketReturn(instruments, end, known, returns, volumes, source)


def collect_reference_market_returns(db_path, instruments, turnover, start, end, through, *, resolution="1d"):
    """Export all synchronized receipt vintages with both market and knowledge clocks."""
    instruments = tuple(instruments)
    if (not instruments or len(set(instruments)) != len(instruments)
            or any(not item.startswith("wallex:") or not item.endswith("USDT") or item == "wallex:USDT" for item in instruments)):
        raise ValueError("reference market export requires unique Wallex USDT spot instruments")
    if any(at.utcoffset() is None for at in (start, end, through)) or not start <= end <= through:
        raise ValueError("reference market export requires ordered timezone-aware cutoffs")
    period = resolution_timedelta(resolution)
    turnover = tuple(turnover)
    keys = {(row.instrument_id, row.period_end, row.available_at) for row in turnover}
    if len(keys) != len(turnover) or any(row.instrument_id not in instruments for row in turnover):
        raise ValueError("quote turnover receipts must have unique instrument and clock keys")
    with closing(open_readonly_market_db(Path(db_path))) as conn, readonly_snapshot(conn):
        updates = list(_candle_updates(conn, instruments, resolution, start, end, through, period))
    updates.extend((row.available_at, "turnover", row.instrument_id, row.period_end, row.quote_volume, digest(asdict(row)))
                   for row in turnover if start <= row.period_end <= end and row.available_at <= through)
    return _assemble_rows(instruments, updates, start, end, period)


def _assemble_rows(instruments, updates, start, end, period):
    gathered = {"close": {}, "turnover": {}}
    rows = []
    for known, changes in groupby(sorted(updates), key=lambda row: row[0]):
        affected = set()
        for _, kind, instrument, at, value, pin in changes:
            gathered[kind][instrument, at] = value, pin
            affected.add(at)
            if kind == "close":
                affected.add(at + period)
        for at in sorted(at for at in affected if start <= at <= end):
            row = _build_row(instruments, gathered, at, known, period)
            if row is not None:
                rows.append(row)
    return tuple(rows)


def write_reference_market_archive(path, rows):
    """Create a new replay archive and return its exact byte pin."""
    rows = tuple(rows)
    if not rows or any(not isinstance(row, ReferenceMarketReturn) for row in rows):
        raise ValueError("reference market archive requires typed market receipts")
    body = {"schema": "REFERENCE_TARGET_MARKET_V1", "rows": [
        {**asdict(row), "period_end": iso(row.period_end), "available_at": iso(row.available_at)} for row in rows
    ]}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("reference market archive exceeds replay byte limit")
    path = Path(path)
    with path.open("xb") as stream:
        stream.write(raw)
    return {"file": path.name, "sha256": sha256(raw).hexdigest()}
