"""Load verified archive inputs for offline depth and queue simulation."""

import hashlib
import re
from datetime import UTC, timedelta
from pathlib import Path

from ..adapters.store import accepted_websocket_lines, iter_segment_frames
from ..domain.execution.depth_replay import checked_depth_levels
from ..domain.model import iso, parse_ts
from .bybit_replay_inputs import BYBIT_VENUES, BybitReplayReceipts
from .market_quality import _find_segment_file, _raw_trade_keys
from .nobitex_replay_inputs import NobitexReplayReceipts, ReceiptMismatch
from .replay_input_audit import _depth_updates

FIDELITIES = frozenset(("L2_DEPTH", "QUEUE_REACTIVE_L2"))
_HOUR = timedelta(hours=1)
_MAX_OBSERVATIONS = 50_000
_MAX_LEVELS = 300_000
_DATASET_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")


class FidelityUnavailable(ValueError):
    """The requested fidelity has no verified input window."""


def _compacted(db, start):
    for (detail,) in db.c.execute("SELECT detail FROM quality_events WHERE flag='COMPACTED'"):
        match = re.search(r"(?:^|;)before=([^;]+)", detail or "")
        if match is None or parse_ts(match[1]) > start:
            return True
    return False


def _manifest(db, start, end):
    hour = start.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    alias = "sealed_relpath" if db.schema_version >= 8 else "NULL"
    while hour <= end:
        prefix = hour.strftime("%Y%m%d/%H-")
        rows = db.c.execute(
            f"SELECT seg_id,seq_from,seq_to,sha256,closed_at,{alias} FROM segments "
            "WHERE seg_id>=? AND seg_id<? ORDER BY seq_from,seg_id", (prefix, prefix + "\uffff"),
        ).fetchall()
        if not rows:
            raise FidelityUnavailable(f"MISSING_SEGMENT_HOUR:{prefix[:-1]}")
        for seg_id, first, last, digest, closed, recovered in rows:
            if not closed or not digest or recovered or not first or not last or last < first:
                raise FidelityUnavailable(f"INCOMPLETE_SEGMENT:{seg_id}")
            yield hour, seg_id, first, last, digest
        hour += _HOUR


def _verified_window_frames(roots, manifest, start, end):
    previous_sequence = None
    before_start = after_end = False
    for hour, seg_id, first, last, digest in manifest:
        if previous_sequence is not None and first != previous_sequence + 1:
            raise FidelityUnavailable(f"SEGMENT_SEQUENCE_GAP:{seg_id}")
        path = _find_segment_file(seg_id, roots)
        if path is None:
            raise FidelityUnavailable(f"MISSING_SEGMENT:{seg_id}")
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                raise FidelityUnavailable(f"SEGMENT_DIGEST_MISMATCH:{seg_id}")
            source.seek(0)
            sequence = first
            for frame in iter_segment_frames(source):
                received = parse_ts(frame["t"])
                if (type(frame["seq"]) is not int or frame["seq"] != sequence or sequence > last
                        or not hour <= received < hour + _HOUR
                        or hashlib.sha256(frame["raw"].encode()).hexdigest() != frame["sha256"]):
                    raise FidelityUnavailable(f"INVALID_FRAME:{seg_id}#{sequence}")
                if start <= received < end:
                    yield f"{seg_id}#{sequence}", received, frame
                before_start |= received <= start
                after_end |= received >= end
                sequence += 1
            if sequence != last + 1:
                raise FidelityUnavailable(f"INCOMPLETE_SEGMENT:{seg_id}")
        previous_sequence = last
    if not before_start or not after_end:
        raise FidelityUnavailable("UNBRACKETED_RECEIPT_WINDOW")


def _reported_gap(db, instrument_id, start, end):
    begin, finish = ("window_start", "window_end") if db.schema_version >= 8 else ("ts", "ts")
    return db.c.execute(
        "SELECT 1 FROM quality_events WHERE flag IN ('GAP','CRASH_TAIL_RECOVERED','CLOCK_REGRESSION') "
        f"AND (instrument_id IS NULL OR instrument_id=?) AND COALESCE({begin},ts)<? "
        f"AND COALESCE({finish},ts)>=? LIMIT 1", (instrument_id, iso(end), iso(start)),
    ).fetchone() is not None


def _market_observations(frame, symbol, instrument_id, fidelity):
    queue = fidelity == "QUEUE_REACTIVE_L2"
    parts = (frame,)
    if queue and frame["src"] == "ws":
        parts = (dict(frame, raw=line, ingress={}) for line in accepted_websocket_lines(frame))
    for index, part in enumerate(parts):
        depth = tuple(_depth_updates(part, symbol))
        streamed_trades = _raw_trade_keys(part) if not queue or part["src"] == "ws" else ()
        trades = tuple(key for key in streamed_trades if key[0] == instrument_id)
        if depth or trades:
            yield (frame["seq"], index), depth, trades


def _observations(db, roots, manifest, symbol, start, end, fidelity, venue, bybit):
    if bybit is not None:
        for ref, received, frame in _verified_window_frames(roots, manifest, bybit.scan_start, end):
            row = bybit.observe(ref, received, frame)
            if row is not None:
                yield row
        bybit.finish()
        if bybit.opening is not None:
            if _reported_gap(db, f"{venue}:{symbol}", bybit.opening[0], start):
                raise ReceiptMismatch("REPORTED_OPENING_DATA_GAP")
            yield bybit.opening
        return
    if venue == "nobitex":
        receipts = NobitexReplayReceipts(db, symbol, start, end)
        for ref, received, frame in _verified_window_frames(roots, manifest, start, end):
            yield from receipts.observations(ref, received, frame)
        receipts.finish()
        return
    for ref, received, frame in _verified_window_frames(roots, manifest, start, end):
        for sequence, depth, trades in _market_observations(frame, symbol, f"{venue}:{symbol}", fidelity):
            yield received, sequence, ref, depth, trades


def load_l2_inputs(db, roots, symbol, start, end, fidelity, *, venue="wallex"):
    """Return receipt-ordered raw observations and manifest digests for a bounded window."""
    import zstandard

    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z0-9]{2,24}", symbol):
        raise ValueError("invalid market symbol")
    if not isinstance(fidelity, str) or fidelity not in FIDELITIES:
        raise ValueError("fidelity must be L2_DEPTH or QUEUE_REACTIVE_L2")
    if venue not in ("wallex", "nobitex", *BYBIT_VENUES):
        raise ValueError("unsupported depth replay venue")
    if venue in BYBIT_VENUES and db.schema_version < 8:
        raise FidelityUnavailable("BYBIT_CAPTURE_SCHEMA_REQUIRED")
    if venue == "nobitex" and db.schema_version < 8:
        raise FidelityUnavailable("NOBITEX_CAPTURE_SCHEMA_REQUIRED")
    if not timedelta(0) < end - start <= timedelta(days=1):
        raise ValueError("receipt window must be nonempty and at most one day")
    try:
        if _compacted(db, start):
            raise FidelityUnavailable("COMPACTED")
        instrument_id = f"{venue}:{symbol}"
        if _reported_gap(db, instrument_id, start, end):
            raise FidelityUnavailable("REPORTED_DATA_GAP")
        bybit = (BybitReplayReceipts(db, venue, symbol, start, end, queue=fidelity == "QUEUE_REACTIVE_L2")
                 if venue in BYBIT_VENUES else None)
        scan_start = bybit.scan_start if bybit is not None else start
        if scan_start < start and _compacted(db, scan_start):
            raise FidelityUnavailable("COMPACTED")
        manifest = list(_manifest(db, scan_start, end))
        observations = []
        depth_sides = set()
        level_count = 0
        for row in _observations(db, roots, manifest, symbol, start, end, fidelity, venue, bybit):
            depth, trades = row[3:]
            level_count += sum(len(values) for _, values in depth) + len(trades)
            if len(observations) >= _MAX_OBSERVATIONS or level_count > _MAX_LEVELS:
                raise FidelityUnavailable("MARKET_OBSERVATION_BOUND_EXCEEDED")
            observations.append(row)
        for _, _, _, depth, _ in observations:
            for side, values in depth:
                quantities = checked_depth_levels(values)
                if any(quantities.values()):
                    depth_sides.add(side)
        if depth_sides != {"bid", "ask"}:
            raise FidelityUnavailable("TWO_SIDED_RAW_DEPTH_MISSING")
    except FidelityUnavailable:
        raise
    except ReceiptMismatch as error:
        raise FidelityUnavailable(str(error)) from error
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, zstandard.ZstdError) as error:
        raise FidelityUnavailable("INVALID_ARCHIVE_CONTENT") from error
    observations.sort(key=lambda row: row[:2])
    return observations, {row[1]: row[4] for row in manifest}


def read_l2_dataset(db, roots, symbol, start, end, fidelity, *, venue="wallex"):
    result = dict(schema="l2-replay-inputs/1", symbol=symbol, start=iso(start), end_exclusive=iso(end),
                  fidelity=fidelity, status="FIDELITY_NOT_AVAILABLE", verified=False)
    if venue != "wallex":
        result["venue"] = venue
    try:
        observations, manifest = load_l2_inputs(db, roots, symbol, start, end, fidelity, venue=venue)
    except FidelityUnavailable as unavailable:
        return {**result, "reason": str(unavailable)}, ()
    return (dict(result, status="RAW_INPUTS_VERIFIED", verified=True, manifest=manifest,
                 clock="RECEIPT" if venue == "wallex" else "AVAILABILITY",
                 depth_frames=sum(bool(row[3]) for row in observations),
                 trade_prints=sum(len(row[4]) for row in observations)), observations)


def audit_l2_inputs(db, roots, symbol, start, end, fidelity, *, venue="wallex"):
    report, _ = read_l2_dataset(db, roots, symbol, start, end, fidelity, venue=venue)
    return report


def registered_archive_roots(db, root):
    yield root / "raw"
    if db.schema_version >= 8:
        yield from (Path(path) for (path,) in db.c.execute("SELECT root FROM archive_roots ORDER BY root"))


def validate_dataset_id(dataset_id):
    if not isinstance(dataset_id, str) or not _DATASET_ID.fullmatch(dataset_id):
        raise ValueError("invalid dataset identity")


def check_registered_manifest(db, dataset_id, report):
    validate_dataset_id(dataset_id)
    if not report["verified"]:
        return report
    pins = (dict(db.c.execute(
        "SELECT seg_id,sha256 FROM segment_dataset_pins WHERE dataset_id=?", (dataset_id,),
    )) if db.schema_version >= 8 else {})
    if pins != report["manifest"]:
        return dict(report, verified=False, status="FIDELITY_NOT_AVAILABLE",
                    reason="DATASET_MANIFEST_MISMATCH", dataset_id=dataset_id)
    window = db.l2_window(dataset_id)
    key = report["symbol"], report["start"], report["end_exclusive"], report.get("venue", "wallex")
    if window is None or window != db.l2_descriptor(*key):
        return dict(report, verified=False, status="FIDELITY_NOT_AVAILABLE",
                    reason="DATASET_WINDOW_OR_VINTAGES_MISMATCH", dataset_id=dataset_id)
    return dict(report, dataset_id=dataset_id, dataset_window=window)
