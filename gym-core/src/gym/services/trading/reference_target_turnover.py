"""Compute Wallex quote turnover from positioned, content-pinned trade windows."""

import json
from dataclasses import asdict
from datetime import UTC, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from re import fullmatch

from ...adapters.positioned_publications import _wire_offset
from ...adapters.store import accepted_websocket_lines
from ...adapters.wallex import parse_channel
from ...domain.model import TradeTick, iso, loads, parse_ts
from ...domain.strategy import digest
from ..l2_replay_inputs import (
    _compacted,
    _manifest,
    _reported_gap,
    _verified_window_frames,
    check_registered_manifest,
    registered_archive_roots,
    validate_dataset_id,
)
from .reference_target_market_export import ReferenceQuoteTurnover

_DAY = timedelta(days=1)


def _windows(db, dataset_ids, symbol):
    result = []
    for identity in dataset_ids:
        validate_dataset_id(identity)
        window = db.l2_window(identity)
        if window is None or window.get("venue", "wallex") != "wallex" or window.get("symbol") != symbol:
            raise ValueError("turnover capture pin must match the Wallex market")
        start, end = parse_ts(window["start"]), parse_ts(window["end_exclusive"])
        if not timedelta(0) < end - start <= _DAY:
            raise ValueError("invalid pinned turnover window duration")
        result.append((start, end, identity))
    result.sort()
    if not result or any(a[1] != b[0] for a, b in zip(result, result[1:])):
        raise ValueError("pinned turnover windows must be contiguous and exclusive")
    return result


def _verified_frames(db, roots, windows, symbol, pins):
    for start, end, identity in windows:
        manifest = tuple(_manifest(db, start, end))
        report = check_registered_manifest(db, identity, {
            "verified": True, "symbol": symbol, "start": iso(start), "end_exclusive": iso(end),
            "manifest": {row[1]: row[4] for row in manifest},
        })
        if not report["verified"]:
            raise ValueError(report["reason"])
        pins.append(report["dataset_window"])
        for _, name, _, _, _ in manifest:
            closed, = db.c.execute("SELECT closed_at FROM segments WHERE seg_id=?", (name,)).fetchone()
            pins.append((name, report["manifest"][name], closed))
        yield from _verified_window_frames(roots, manifest, start, end)


def _positioned_trades(frames, symbol):
    last = None
    for _, received, frame in frames:
        if frame["src"] != "ws":
            continue
        for line in accepted_websocket_lines(frame):
            message = loads(line)
            push = message.get("push") or {}
            channel = parse_channel(push.get("channel", ""))
            if not channel or channel[:2] != ("trade", symbol):
                continue
            publication = push.get("pub")
            if not isinstance(publication, dict) or not isinstance(publication.get("data"), dict):
                raise ValueError("invalid positioned turnover publication")
            epoch = frame.get("ingress", {}).get("connection_epoch")
            offset = _wire_offset(publication.get("offset"))
            if type(epoch) is not int or epoch <= 0 or offset is None:
                raise ValueError("TRADE_POSITION_UNAVAILABLE")
            try:
                trade = TradeTick.wallex(symbol, publication["data"], received)
            except (KeyError, TypeError, ArithmeticError) as error:
                raise ValueError("invalid positioned turnover trade") from error
            current = (epoch, offset, trade.ts_event, trade.price, trade.qty, trade.aggressor)
            if current == last:
                continue
            if last is not None and (epoch != last[0] or offset != last[1] + 1 or trade.ts_event < last[2]):
                raise ValueError("TURNOVER_TRADE_SEQUENCE_GAP")
            if trade.ts_event > received or not trade.price.is_finite() or not trade.qty.is_finite() or min(trade.price, trade.qty) <= 0:
                raise ValueError("invalid positioned turnover trade")
            last = current
            yield current


def _sum_period(trades, start, end):
    base = quote = Fraction(0)
    before = after = False
    for _, _, event, price, quantity, _ in trades:
        before |= event < start
        after |= event >= end
        if start <= event < end:
            base += Fraction(quantity)
            quote += Fraction(price) * Fraction(quantity)
    if not (before and after):
        raise ValueError("TURNOVER_EVENT_WINDOW_UNBRACKETED")
    return base, quote


def _quote_decimal(value):
    # Quote turnover is a sum of products of finite decimals.
    with localcontext() as exact:
        exact.prec = len(str(abs(value.numerator))) + 4 * len(str(value.denominator))
        return Decimal(value.numerator) / Decimal(value.denominator)


def export_pinned_quote_turnover(db, root, symbol, period_end, through, dataset_ids):
    """Return one daily receipt after sequence, timestamp and candle volume checks."""
    if type(symbol) is not str or fullmatch(r"[A-Z0-9]+USDT", symbol) is None:
        raise ValueError("turnover export requires a Wallex USDT market")
    if period_end.utcoffset() is None or through.utcoffset() is None:
        raise ValueError("turnover export requires zoned cutoffs")
    period_end, through = period_end.astimezone(UTC), through.astimezone(UTC)
    start = period_end - _DAY
    if period_end != period_end.replace(hour=0, minute=0, second=0, microsecond=0) or period_end > through:
        raise ValueError("turnover period requires a closed UTC day")
    windows = _windows(db, dataset_ids, symbol)
    scope = f"wallex:{symbol}"
    if windows[0][0] >= start or windows[-1][1] <= period_end or windows[-1][1] > through:
        raise ValueError("pinned turnover captures must bracket the target day by the cutoff")
    if _compacted(db, windows[0][0]) or _reported_gap(db, scope, windows[0][0], windows[-1][1]):
        raise ValueError("TURNOVER_CAPTURE_GAP")
    candle = db.c.execute(
        "SELECT v,fetched_at FROM candle_vintages WHERE instrument_id=? AND resolution='1d' AND t=? "
        "AND fetched_at>=? AND fetched_at<=? ORDER BY fetched_at DESC LIMIT 1",
        (scope, iso(start), iso(period_end), iso(through)),
    ).fetchone()
    if candle is None:
        raise ValueError("TURNOVER_CANDLE_VOLUME_UNAVAILABLE")
    pins = []
    frames = _verified_frames(db, tuple(registered_archive_roots(db, root)), windows, symbol, pins)
    base, quote = _sum_period(_positioned_trades(frames, symbol), start, period_end)
    if base != Fraction(Decimal(candle[0])):
        raise ValueError("TURNOVER_CANDLE_VOLUME_MISMATCH")
    sealed = [parse_ts(row[2]) for row in pins if isinstance(row, tuple)]
    available = max(windows[-1][1], parse_ts(candle[1]), *sealed)
    if available > through:
        raise ValueError("TURNOVER_ARCHIVE_NOT_AVAILABLE_AT_CUTOFF")
    return ReferenceQuoteTurnover(scope, period_end, available, _quote_decimal(quote),
                                  digest({"schema": "POSITIONED_WALLEX_QUOTE_TURNOVER_V1", "pins": pins, "candle": candle}))


def write_pinned_quote_turnover_archive(path, receipts):
    rows = [{**asdict(row), "period_end": iso(row.period_end), "available_at": iso(row.available_at),
             "quote_volume": str(row.quote_volume)} for row in receipts]
    raw = json.dumps({"schema": "REFERENCE_TARGET_TURNOVER_V1", "rows": rows}, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("quote turnover archive exceeds the replay byte limit")
    path = Path(path)
    with path.open("xb") as stream:
        stream.write(raw)
    return {"file": path.name, "sha256": sha256(raw).hexdigest(), "rows": len(rows)}
