"""Append-only Zstd raw segment writer, integrity verification, compaction, and recovery."""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import shutil
import sys
from contextlib import nullcontext
from datetime import datetime, timedelta
from itertools import groupby
from pathlib import Path
from uuid import uuid4

import zstandard as zstd

from ..domain.model import (
    UTC,
    iso,
    parse_ts,
)


def _store():
    return sys.modules[__package__ + ".store"]


class DiskLow(RuntimeError):
    """The archive volume is nearly full. Collection stops; it is never retried."""


def _vintage_digest(rows):
    digest = hashlib.sha256()
    count = 0
    for row in rows:
        digest.update(json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n")
        count += 1
    return {"rows": count, "sha256": digest.hexdigest()}


def _create_owned_segment(path):
    from .raw_segment_owner import mark_owned, owner_path, try_lock

    if path.exists():
        raise FileExistsError(str(path))
    owner = owner_path(path).open("x+b")
    stream = None
    try:
        if not try_lock(owner):
            raise FileExistsError(str(path))
        stream = path.open("xb")
        mark_owned(owner)
        return owner, stream
    except BaseException:
        if stream is not None:
            stream.close()
        owner.close()
        raise


class _HashedArchiveSink:
    def __init__(self, stream):
        self.stream, self.digest = stream, hashlib.sha256()

    def write(self, data):
        written = self.stream.write(data)
        self.digest.update(memoryview(data)[:written])
        return written

    def flush(self):
        self.stream.flush()


class SegmentWriter:
    """Raw frames, append-only, one Zstd file per UTC hour.

    The manifest row is written when a file opens (sha256 NULL) and completed on rotate/close, so a hard kill
    leaves a visible unclosed row instead of an unlisted file.
    """

    def __init__(self, root: Path, db: _store().MarketDB, flush_s: float = 2.0):
        self.root, self.db = root, db
        self.seq, self.f, self.w, self.hour = 0, None, None, None
        self._owner = None
        self._manifest_open = False

    def _open(self, hour: str):
        self.close()
        self._open_file(hour)
        self._register_open()

    def _open_file(self, hour):
        d = self.root / hour[:8]
        d.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(d).free
        if free < _store().MIN_FREE_BYTES:
            raise DiskLow(f"only {free // 2**20} MiB free for {self.root}; move old day folders with "
                          "`gymctl raw-move` (or free space) before collecting again")
        n = 0
        while True:
            p = d / f"{hour[8:]}-{n}.jsonl.zst"
            try:
                self._owner, self.f = _create_owned_segment(p)
                break
            except FileExistsError:
                n += 1
        self.path, self.hour, self.seq_from = p, hour, self.seq + 1
        self._manifest_open = False
        self._sink = _HashedArchiveSink(self.f)
        self._closed_metadata = None
        self.w = zstd.ZstdCompressor(level=3).stream_writer(self._sink, closefd=False)

    def _register_open(self):
        if self._manifest_open:
            return
        self.db.c.execute("INSERT INTO segments(seg_id,path,seq_from,state) VALUES(?,?,?,'OPEN')",
                          (self.path.relative_to(self.root).as_posix(), str(self.path), self.seq_from))
        self._manifest_open = True

    def write(self, src: str, raw: str, now: datetime) -> str:
        (ref,) = self.write_batch(((src, raw, now),))
        return ref

    def write_batch(self, frames) -> list[str]:
        """Return references in input order after every touched segment reaches disk."""
        refs = []
        for frame in frames:
            refs.append(self._append(*frame))
        if refs:
            self._sync_block()
        return refs

    async def write_batch_async(self, frames) -> list[str]:
        """Perform raw filesystem work off-loop. The caller serializes writers."""
        operation = asyncio.create_task(self._write_batch_async(frames))
        cancelled = False
        while True:
            try:
                refs = await asyncio.shield(operation)
                break
            except asyncio.CancelledError:
                if operation.cancelled():
                    raise
                cancelled = True
        if cancelled:
            raise asyncio.CancelledError
        return refs

    async def _write_batch_async(self, frames) -> list[str]:
        refs = []
        for hour, group in groupby(frames, lambda item: self._hour(item[2])):
            items = tuple(group)
            if hour != self.hour or self.w is None:
                if self.hour is not None:
                    digest = await asyncio.to_thread(self._close_file)
                    self._register_closed(*digest)
                await asyncio.to_thread(self._open_file, hour)
            self._register_open()
            refs.extend(await asyncio.to_thread(self.write_batch, items))
        return refs

    @staticmethod
    def _hour(at):
        return at.astimezone(UTC).strftime("%Y%m%d%H")

    def _append(self, src, raw, now, ingress=None):
        hour = self._hour(now)
        if hour != self.hour or self.w is None:
            # Rotation closes and syncs the previous segment before changing its manifest.
            self._open(hour)
        self._register_open()
        self.seq += 1
        line = {"seq": self.seq, "src": src, "t": iso(now), "sha256": hashlib.sha256(raw.encode()).hexdigest(), "raw": raw}
        if ingress is not None:
            line["ingress"] = ingress
        self.w.write((json.dumps(line, ensure_ascii=False) + "\n").encode())
        return f"{self.path.relative_to(self.root).as_posix()}#{self.seq}"

    def _sync_block(self):
        self.w.flush(zstd.FLUSH_BLOCK)
        self.f.flush()
        os.fsync(self.f.fileno())

    def close(self):
        if self.hour is None:
            return
        self._register_closed(*self._close_file())

    def _close_file(self):
        if self.w is not None:
            self.w.flush(zstd.FLUSH_FRAME)
            self.w.close()
            self.f.flush()
            os.fsync(self.f.fileno())
            self._closed_metadata = self._sink.digest.hexdigest(), self.f.tell()
            self.f.close()
            self.w = self.f = None
        return self._closed_metadata

    def _register_closed(self, sha, size):
        self.db.add_segment(self.path.relative_to(self.root).as_posix(), self.path, self.seq_from, self.seq,
                            sha, size, datetime.now(UTC))
        self._owner.close()
        self._owner = None
        self.w = self.f = self.hour = None


def move_raw_days(raw: Path, target: Path, before: str, *, db: _store().MarketDB | None = None) -> list[str]:
    """Move whole raw/YYYYMMDD day folders strictly before `before` (never today's) to `target`.

    Refuses everything if any destination day exists, so a move never merges or overwrites.
    """
    if not re.fullmatch(r"[0-9]{8}", before):
        raise ValueError("before must be YYYYMMDD")
    cutoff = min(before, datetime.now(UTC).strftime("%Y%m%d"))  # the current UTC day may still be written
    days = sorted(d for d in raw.iterdir() if d.is_dir() and re.fullmatch(r"[0-9]{8}", d.name) and d.name < cutoff) if raw.is_dir() else []
    clashes = [d.name for d in days if (target / d.name).exists()]
    if clashes:
        raise ValueError(f"destination already has {', '.join(clashes)}; nothing moved")
    if db is not None and db.schema_version >= 8 and days:
        unsealed = db.c.execute(
            "SELECT seg_id FROM segments WHERE sha256 IS NULL AND seg_id<? ORDER BY seg_id", (cutoff,),
        )
        if any(_segment_file(raw, seg_id) is not None for (seg_id,) in unsealed):
            raise ValueError("unsealed segments must be recovered or closed before moving raw days")
        pinned = db.c.execute(
            "SELECT 1 FROM segments WHERE pinned_count>0 AND substr(seg_id,1,8)<? LIMIT 1", (cutoff,),
        ).fetchone()
        registered = db.c.execute("SELECT 1 FROM archive_roots WHERE root=?", (str(target.resolve()),)).fetchone()
        if pinned and not registered:
            raise ValueError("pinned segments require a registered archive root")
    target.mkdir(parents=True, exist_ok=True)
    for day in days:
        shutil.move(day, target / day.name)
    return [d.name for d in days]


COMPACT_BUCKETS = {"1s": 19, "1min": 16}  # ISO prefix length that identifies the bucket


def compact_quotes(db: _store().MarketDB, before: datetime, bucket: str, now: datetime) -> int:
    """Keep only the last quote row per market and bucket before `before`; returns rows removed.

    Replays over compacted time see one quote per bucket. The raw archive still holds every frame,
    and a COMPACTED quality event records the change so later runs can warn.
    """
    if bucket not in COMPACT_BUCKETS or before > now:
        raise ValueError("bucket must be 1s or 1min, and the cut must not be in the future")
    width, cut = COMPACT_BUCKETS[bucket], iso(before)
    db.c.execute("BEGIN IMMEDIATE")
    try:
        changes_before = db.c.total_changes
        db.c.execute(f"""DELETE FROM book_top WHERE ts_avail < ? AND rowid NOT IN (
            SELECT max(rowid) FROM book_top WHERE ts_avail < ? GROUP BY instrument_id, substr(ts_avail, 1, {width}))""",
                     (cut, cut))
        removed = db.c.total_changes - changes_before
        db.add_quality(now, None, "COMPACTED", f"before={cut};bucket={bucket};rows={removed}")
        db.c.execute("COMMIT")
    except BaseException:
        db.c.execute("ROLLBACK")
        raise
    return removed


def _unregistered_segments(root: Path, known: set[str], since: str = "") -> list[str]:
    if not root.is_dir():
        return []
    return sorted(f"{day.name}/{item.name}" for day in root.iterdir()
                  if day.is_dir() and re.fullmatch(r"[0-9]{8}", day.name) and day.name >= since[:8]
                  for item in day.glob("*.jsonl.zst") if f"{day.name}/{item.name}" not in known)


def verify_segments(db: _store().MarketDB, roots: list[Path], since: str = "") -> dict:
    """Re-hash closed raw segments against the manifest; `roots` are the raw folder and any archive folders.

    `unclosed` lists rows opened but never completed (the live file, or a crash tail with no hash yet);
    `unregistered` lists segment files on disk that have no manifest row at all.
    """
    report = {"checked": 0, "missing": [], "mismatched": [], "unclosed": [], "unregistered": []}
    rows = list(db.segment_manifest(since))
    known = {name for seg_id, _, _, _, alternate in rows for name in (seg_id, alternate) if name}
    for root in roots:
        report["unregistered"] += _unregistered_segments(root, known, since)
    for seg_id, sha, size, _, alternate in rows:
        if sha is None:
            report["unclosed"].append(seg_id)
            continue
        name = alternate or seg_id
        path = next((candidate for root in roots if (candidate := _segment_file(root, name)) is not None), None)
        if path is None:
            report["missing"].append(seg_id)
            continue
        with open(path, "rb") as f:
            digest = _store().hashlib.file_digest(f, "sha256").hexdigest()
        report["checked"] += 1
        if digest != sha or path.stat().st_size != size:
            report["mismatched"].append(seg_id)
    return report


def _segment_file(root, name):
    if not re.fullmatch(r"[0-9]{8}/[0-9]{2}-[0-9]+(?:\.recovered)?\.jsonl\.zst", name):
        return None
    candidate = root / name
    if not candidate.resolve().is_relative_to(root.resolve()) or not candidate.is_file():
        return None
    return candidate


def storage_forecast(db: _store().MarketDB, raw: Path, now: datetime) -> dict:
    """Free space on the archive volume and how long until collection stops at the floor, from the last day's growth."""
    since = iso(now - timedelta(hours=24))
    written = db.c.execute("SELECT coalesce(sum(bytes), 0), min(closed_at) FROM segments WHERE closed_at >= ?", (since,)).fetchone()
    hours = max(1.0, (now - datetime.fromisoformat(written[1])).total_seconds() / 3600) if written[1] else None
    per_hour = written[0] / hours if hours else None
    probe = raw if raw.exists() else raw.parent
    free = shutil.disk_usage(probe).free
    return {"free_bytes": free, "floor_bytes": _store().MIN_FREE_BYTES, "growth_bytes_per_hour": round(per_hour) if per_hour else None,
            "hours_to_floor": round(max(0, free - _store().MIN_FREE_BYTES) / per_hour, 1) if per_hour else None}


def iter_segment(path: Path):
    with open(path, "rb") as f:
        yield from iter_segment_frames(f)


def iter_segment_frames(source):
    with io.TextIOWrapper(zstd.ZstdDecompressor().stream_reader(source, read_across_frames=True, closefd=False),
                          "utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def read_segment(path: Path) -> list[dict]:
    return list(iter_segment(path))


def accepted_websocket_lines(frame):
    """Read the accepted part of a recorded websocket message, including legacy segments."""
    cutoff = frame.get("ingress", {}).get("accepted_after_line", -1)
    if type(cutoff) is not int or not -1 <= cutoff <= frame["raw"].count("\n"):
        raise ValueError("invalid archived websocket line cutoff")
    for index, line in enumerate(frame["raw"].split("\n")):
        if index > cutoff and line.strip() and line.strip() != "{}":
            yield line


def readable_prefix(path: Path) -> tuple[int, int | None, int | None, bool]:
    """(records, first seq, last seq, complete) for the records a crash left readable, stopping at the first bad one.

    The collector writes one zstd frame per file and ends it only on close, so a crash tail is a frame that
    never reaches its end; `complete` is the decompressor's end-of-frame flag plus a terminated last record.
    """
    return _scan_prefix(path)[:4]


def _scan_prefix(path, emit=None):
    count, first, last = 0, None, None
    first_clock = last_clock = None
    inflate = zstd.ZstdDecompressor().decompressobj()
    buffer, broken = b"", False
    with open(path, "rb") as f:
        while (chunk := f.read(1 << 12)) and not broken:
            try:
                buffer += inflate.decompress(chunk)
            except zstd.ZstdError:
                broken = True
            *lines, buffer = buffer.split(b"\n")
            for line in lines:
                try:
                    frame = json.loads(line)
                    seq, stamp, raw = frame["seq"], parse_ts(frame["t"]), frame["raw"]
                    if (type(seq) is not int or seq <= 0 or (last is not None and seq != last + 1)
                            or hashlib.sha256(raw.encode()).hexdigest() != frame["sha256"]):
                        raise ValueError("invalid raw sequence or digest")
                except (ValueError, KeyError, TypeError, AttributeError):
                    broken = True
                    break
                first = seq if first is None else first
                first_clock = stamp if first_clock is None else first_clock
                last_clock = stamp
                last, count = seq, count + 1
                if emit is not None:
                    emit(line + b"\n")
    return count, first, last, inflate.eof and not broken and not buffer, first_clock, last_clock


def _seal_prefix(source, destination, expected):
    stage = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
    try:
        with stage.open("xb") as output:
            with zstd.ZstdCompressor(level=3).stream_writer(output, closefd=False) as writer:
                if _scan_prefix(source, writer.write) != expected:
                    raise ValueError("raw crash tail changed during recovery")
            output.flush()
            os.fsync(output.fileno())
        if destination.exists():
            with destination.open("rb") as old, stage.open("rb") as new:
                if _store().hashlib.file_digest(old, "sha256").digest() != _store().hashlib.file_digest(new, "sha256").digest():
                    raise ValueError("conflicting sealed crash-tail recovery")
        else:
            os.replace(stage, destination)
    finally:
        stage.unlink(missing_ok=True)


QUARANTINE_TABLES = (
    ("trades", ("seg_ref",)), ("book_top", ("depth_ref", "bid_ref", "ask_ref")),
    ("global_reference_observations", ("seg_ref",)),
)
# Bounds the bound parameters per statement; a recovery run needs a single pass per table.
QUARANTINE_PREFIXES_PER_QUERY = 256
QUARANTINE_READ_ROWS = 65_536


class _SegmentRefScan:
    """Every row that references any candidate segment, fetched once per table for a whole recovery run.

    Rows are claimed as they are quarantined, so a row that references two recovered segments is
    attributed to the first one only, exactly as repeated per-segment queries would see it.
    """

    def __init__(self, db, seg_ids, *, incremental=False, read_gate=None):
        self.db, self.seg_ids = db, tuple(dict.fromkeys(seg_ids))
        self._rows, self._claimed = {}, set()
        self.incremental = incremental
        self.read_gate = read_gate or nullcontext()
        self._through = dict.fromkeys((table for table, _ in QUARANTINE_TABLES), 0)

    def rows(self, table, references):
        if table not in self._rows:
            if self.incremental:
                self._extend(table, references, self.read_gate)
            else:
                self._rows[table] = _scan_segment_refs(self.db, table, references, self.seg_ids)
        return self._rows[table]

    def _extend(self, table, references, read_gate):
        cursor = self.db.c.execute(f"SELECT max(rowid) FROM {table}")
        upper = cursor.fetchone()[0] or 0
        cursor.close()
        rows = self._rows.setdefault(table, [])
        for lower in range(self._through[table], upper, QUARANTINE_READ_ROWS):
            bounds = (lower, min(lower + QUARANTINE_READ_ROWS, upper))
            with read_gate:
                rows.extend(_scan_segment_refs(self.db, table, references, self.seg_ids, bounds))
        self._through[table] = max(upper, self._through[table])

    def prepare(self):
        if self.incremental:
            for table, references in QUARANTINE_TABLES:
                self.rows(table, references)

    def refresh_tail(self):
        if self.incremental:
            for table, references in QUARANTINE_TABLES:
                self._extend(table, references, nullcontext())

    def pending(self, table, references):
        return [record for record in self.rows(table, references)
                if (table, record["source_rowid"]) not in self._claimed]

    def claim(self, table, rowid):
        self._claimed.add((table, rowid))


def _scan_segment_refs(db, table, references, seg_ids, bounds=None):
    """One query per table (per chunk of candidates) whose predicate covers every candidate prefix."""
    rows = []
    size = QUARANTINE_PREFIXES_PER_QUERY
    for start in range(0, len(seg_ids), size):
        chunk = seg_ids[start:start + size]
        groups = {}
        for seg_id in chunk:
            groups.setdefault(len(seg_id) + 1, []).append(seg_id + "#")
        scoped = " OR ".join(f"substr({key},1,?) IN ({','.join('?' for _ in prefixes)})"
                             for key in references for prefixes in groups.values())
        params = tuple(value for _ in references for length, prefixes in groups.items() for value in (length, *prefixes))
        if bounds is not None:
            scoped = f"rowid>? AND rowid<=? AND ({scoped})"
            params = (*bounds, *params)
        cursor = db.c.execute(f"SELECT rowid AS source_rowid,* FROM {table} WHERE {scoped}", params)
        names = tuple(column[0] for column in cursor.description)
        rows += [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
        cursor.close()
    return sorted(rows, key=lambda record: record["source_rowid"])


def _quarantine_matched(db, scan, seg_id, first, last, now):
    """Quarantine and delete the `seg_id` references `scan` matched, in the order a scan per segment saw them."""
    prefix = seg_id + "#"
    for table, references in QUARANTINE_TABLES:
        for record in scan.pending(table, references):
            refs = [record[key][len(prefix):] for key in references if (record[key] or "").startswith(prefix)]
            # No matching reference means the shared scan matched this row for another segment: leave it there.
            if not any(first is None or not re.fullmatch(r"[1-9][0-9]{0,17}", ref) or not first <= int(ref) <= last
                       for ref in refs):
                continue
            if scan.incremental:
                current = db.c.execute(f"SELECT * FROM {table} WHERE rowid=?", (record["source_rowid"],))
                fields = tuple(field[0] for field in current.description)
                latest = current.fetchone()
                current.close()
                if latest is None or any(latest[fields.index(key)] != record[key] for key in references):
                    continue
                record = {**dict(zip(fields, latest, strict=True)), "source_rowid": record["source_rowid"]}
            scan.claim(table, record["source_rowid"])
            db.c.execute("INSERT INTO segment_quarantine(table_name,old_rowid,segment_id,recorded_at,payload_json)"
                         " VALUES(?,?,?,?,?)",
                         (table, record["source_rowid"], seg_id, iso(now), json.dumps(record, sort_keys=True)))
            db.c.execute(f"DELETE FROM {table} WHERE rowid=?", (record["source_rowid"],))


def _quarantine_segment_refs(db, seg_id, first, last, now, scan=None):
    """Quarantine one recovered segment's references; pass `scan` to share one pass per table across a run."""
    if scan is None or seg_id not in scan.seg_ids:
        scan = _SegmentRefScan(db, (seg_id,))
    _quarantine_matched(db, scan, seg_id, first, last, now)


def _quarantine_segments(db, candidates, now):
    """Quarantine several recovered segments in one call: one pass per table for all of their prefixes."""
    candidates = tuple(candidates)
    scan = _SegmentRefScan(db, (seg_id for seg_id, _, _ in candidates))
    for seg_id, first, last in candidates:
        _quarantine_matched(db, scan, seg_id, first, last, now)


def _register_recovery(db, seg_id, path, row, prefix, now, scan=None):
    _, first, last, complete, earliest, latest = prefix
    alias = None
    if not complete:
        alias = seg_id.removesuffix(".jsonl.zst") + ".recovered.jsonl.zst"
        dest = path.with_name(Path(alias).name)
        _seal_prefix(path, dest, prefix)
        path = dest
        row["sealed_relpath"] = alias
    with path.open("rb") as stream:
        digest = _store().hashlib.file_digest(stream, "sha256").hexdigest()
    if scan is not None:
        scan.prepare()
    db.c.execute("BEGIN IMMEDIATE")
    try:
        if scan is not None:
            scan.refresh_tail()
        db.add_segment(seg_id, path, first or 0, last or 0, digest, path.stat().st_size, now, sealed_relpath=alias)
        _quarantine_segment_refs(db, seg_id, first, last, now, scan)
        if alias:
            beginning, end = sorted((earliest, latest)) if earliest and latest else (None, None)
            db.add_quality(now, None, "CRASH_TAIL_RECOVERED", seg_id, window_start=beginning, window_end=end)
        db.add_quality(now, None, "SEGMENT_RECOVERED",
                       f"{seg_id}: {row['records']} verified records, seq {first}..{last}")
        db.c.commit()
    except BaseException:
        db.c.rollback()
        raise


def _inspect_tail(db, root, seg_id, now, apply, owned_only, scan=None):
    from .raw_segment_owner import is_marked, owner_path, try_lock

    path = _segment_file(root, seg_id)
    if path is None:
        return None
    owner = owner_path(path)
    if owner.is_symlink():
        return None
    if owner.is_file():
        with owner.open("r+b") as marker:
            if not try_lock(marker):
                return None
            if is_marked(marker):
                return _recover_tail(db, path, seg_id, now, apply, scan)
    if owned_only or now.timestamp() - path.stat().st_mtime < 600:
        return None
    return _recover_tail(db, path, seg_id, now, apply, scan)


def _recover_tail(db, path, seg_id, now, apply, scan=None):
    current = db.c.execute("SELECT sha256 FROM segments WHERE seg_id=?", (seg_id,)).fetchone()
    if current and current[0] is not None:
        return None
    prefix = _scan_prefix(path)
    count, first, last, complete = prefix[:4]
    with path.open("rb") as stream:
        sha = _store().hashlib.file_digest(stream, "sha256").hexdigest()
    row = {"seg_id": seg_id, "records": count, "seq_from": first, "seq_to": last, "complete": complete,
           "bytes": path.stat().st_size, "sha256": sha}
    if apply:
        _register_recovery(db, seg_id, path, row, prefix, now, scan)
    return row


def recover_segments(db: _store().MarketDB, root: Path, now: datetime, *, apply: bool = False, owned_only=False,
                     read_gate=None) -> list[dict]:
    """Seal the verified crash prefix and retain the original raw evidence."""
    manifest = {seg_id: digest for seg_id, digest, _, _, _ in db.segment_manifest()}
    unregistered = [name for name in _unregistered_segments(root, set(manifest)) if not name.endswith(".recovered.jsonl.zst")]
    candidates = unregistered + [seg_id for seg_id, digest in manifest.items() if digest is None]
    if owned_only:
        from .raw_segment_owner import owner_path

        candidates = [seg_id for seg_id in candidates if (path := _segment_file(root, seg_id)) is not None
                      and (marker := owner_path(path)).is_file() and not marker.is_symlink()]
    out = []
    # One pass per table for every candidate, shared by the per-segment transactions below.
    scan = _SegmentRefScan(db, candidates, incremental=owned_only, read_gate=read_gate) if apply else None
    for seg_id in candidates:
        if (row := _inspect_tail(db, root, seg_id, now, apply, owned_only, scan)) is not None:
            out.append(row)
    return out
