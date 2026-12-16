"""Lossless storage curation: repack raw/.jsonl.zst without per-line sha256 and retire closed days to Parquet."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import zstandard as zstd

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gym.adapters.market_history import CATALOG, COLD_TABLES
from gym.adapters.segments import verify_segments
from gym.adapters.store import MarketDB
from gym.domain.model import iso, parse_ts
from scripts.cutover_market_parquet import cutover
from scripts.verify_market_parquet import export_exact

_DAY_DIR_RE = re.compile(r"[0-9]{8}")
_CHUNK_BYTES = 1 << 20


def _sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _verify_repacked_file(dst_path: Path, expected: tuple[int, str]) -> tuple[str, int]:
    count = 0
    digest = hashlib.sha256()
    dctx = zstd.ZstdDecompressor()
    with dst_path.open("rb") as fin, dctx.stream_reader(fin, read_across_frames=True, closefd=False) as reader:
        while chunk := reader.read(_CHUNK_BYTES):
            digest.update(chunk)
            count += chunk.count(b"\n")
    if (count, digest.hexdigest()) != expected:
        raise ValueError(f"Repacked verification mismatch for {dst_path}")
    return _sha256_file(dst_path), dst_path.stat().st_size


def _emit_verified_line(frame: dict, content_sha: hashlib._Hash, writer) -> int:
    stripped = {k: v for k, v in frame.items() if k != "sha256"}
    out_bytes = (json.dumps(stripped, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    content_sha.update(out_bytes)
    writer.write(out_bytes)
    return stripped["seq"]


def repack_segment_file(
    src_path: Path, dst_path: Path, level: int = 9, crash_dir: Path | None = None, day: str = "",
) -> dict:
    """Stream-verify per-line sha256, strip it, and recompress with compact JSON + zstd."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_name(f".{dst_path.name}.tmp")
    count, seq_from, seq_to, truncated = 0, None, None, False
    content_sha = hashlib.sha256()
    dctx = zstd.ZstdDecompressor()
    cctx = zstd.ZstdCompressor(level=level)
    try:
        with src_path.open("rb") as fin, tmp_path.open("wb") as fout:
            reader = io.BufferedReader(dctx.stream_reader(fin, read_across_frames=True, closefd=False), buffer_size=_CHUNK_BYTES)
            with cctx.stream_writer(fout, closefd=False) as writer:
                for raw_line in reader:
                    if not raw_line.strip():
                        continue
                    if not raw_line.endswith(b"\n") and not reader.peek(1):
                        truncated = True
                        break
                    frame = json.loads(raw_line)
                    if "sha256" in frame and hashlib.sha256(frame["raw"].encode()).hexdigest() != frame["sha256"]:
                        raise ValueError(f"Per-line sha256 mismatch in {src_path} seq={frame.get('seq')}")
                    seq = _emit_verified_line(frame, content_sha, writer)
                    seq_from = seq if seq_from is None else seq_from
                    seq_to = seq
                    count += 1
            fout.flush()
            os.fsync(fout.fileno())
        os.replace(tmp_path, dst_path)
    finally:
        tmp_path.unlink(missing_ok=True)
    if truncated and crash_dir is not None:
        _archive_crash_original(src_path, crash_dir, day)
    new_sha, new_bytes = _verify_repacked_file(dst_path, (count, content_sha.hexdigest()))
    return {
        "src": str(src_path), "dst": str(dst_path), "lines": count,
        "seq_from": seq_from, "seq_to": seq_to, "content_sha256": content_sha.hexdigest(),
        "new_sha256": new_sha, "new_bytes": new_bytes, "unsealed": False, "complete": not truncated,
        "sealed_relpath": None, "earliest": None, "latest": None,
    }


def _archive_crash_original(src: Path, crash_dir: Path, day: str) -> None:
    dst = crash_dir / day / src.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        tmp = dst.with_name(f".{dst.name}.tmp")
        try:
            shutil.copyfile(src, tmp)
            if _sha256_file(src) != _sha256_file(tmp):
                raise ValueError(f"Crash original copy mismatch for {src}")
            os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)


def _recover_and_repack_unsealed(src_path: Path, dst_path: Path, level: int, crash_dir: Path, day: str) -> dict:
    """Stream-recover an unsealed zstd file in 1 MiB chunks directly onto dst_path (F:)."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_name(f".{dst_path.name}.tmp")
    count, seq_from, seq_to = 0, None, None
    earliest = latest = None
    content_sha = hashlib.sha256()
    inflate = zstd.ZstdDecompressor().decompressobj()
    cctx = zstd.ZstdCompressor(level=level)
    buf, broken = b"", False
    try:
        with src_path.open("rb") as fin, tmp_path.open("wb") as fout:
            with cctx.stream_writer(fout, closefd=False) as writer:
                while not broken and (chunk := fin.read(_CHUNK_BYTES)):
                    try:
                        buf += inflate.decompress(chunk)
                    except zstd.ZstdError:
                        broken = True
                    *lines, buf = buf.split(b"\n")
                    for raw_line in lines:
                        if not raw_line.strip():
                            continue
                        try:
                            frame = json.loads(raw_line)
                            seq, raw = frame["seq"], frame["raw"]
                            if type(seq) is not int or seq <= 0 or (seq_to is not None and seq != seq_to + 1):
                                raise ValueError("invalid seq")
                            if "sha256" in frame and hashlib.sha256(raw.encode()).hexdigest() != frame["sha256"]:
                                raise ValueError("bad per-line sha256")
                            stamp = iso(parse_ts(frame["t"]))
                            seq = _emit_verified_line(frame, content_sha, writer)
                        except (ValueError, KeyError, TypeError, AttributeError):
                            broken = True
                            break
                        seq_from = seq if seq_from is None else seq_from
                        earliest = stamp if earliest is None else min(earliest, stamp)
                        latest = stamp if latest is None else max(latest, stamp)
                        seq_to = seq
                        count += 1
            fout.flush()
            os.fsync(fout.fileno())
        complete = inflate.eof and not broken and not buf
        alias = None if complete else f"{day}/{dst_path.name.removesuffix('.jsonl.zst')}.recovered.jsonl.zst"
        final_dst = dst_path if complete else dst_path.with_name(Path(alias).name)
        os.replace(tmp_path, final_dst)
    finally:
        tmp_path.unlink(missing_ok=True)
    if not complete:
        _archive_crash_original(src_path, crash_dir, day)
    new_sha, new_bytes = _verify_repacked_file(final_dst, (count, content_sha.hexdigest()))
    return {
        "src": str(src_path), "dst": str(final_dst), "lines": count,
        "seq_from": seq_from, "seq_to": seq_to, "content_sha256": content_sha.hexdigest(),
        "new_sha256": new_sha, "new_bytes": new_bytes, "unsealed": True, "complete": complete,
        "sealed_relpath": alias, "earliest": earliest, "latest": latest,
    }


def _repack_worker(args: tuple[str, str, bool, int, str, str]) -> dict:
    src, dst, is_unsealed, level, crash_dir, day = args
    if is_unsealed:
        return _recover_and_repack_unsealed(Path(src), Path(dst), level, Path(crash_dir), day)
    return repack_segment_file(Path(src), Path(dst), level=level, crash_dir=Path(crash_dir), day=day)


def _quarantine_rows(
    db: MarketDB, table: str, cols: list[str], ref_idx: list[int],
    inst_id: str, lo: str, hi: str, seg_id: str, first: int | None, last: int | None, now: datetime,
) -> None:
    prefix = seg_id + "#"
    for row in db.c.execute(
        f"SELECT rowid, * FROM {table} WHERE instrument_id=? AND ts_avail>=? AND ts_avail<=?",
        (inst_id, lo, hi),
    ):
        rid, vals = row[0], row[1:]
        if not any(vals[i] and vals[i].startswith(prefix) for i in ref_idx):
            continue
        bad = any(
            vals[i] and vals[i].startswith(prefix)
            and (first is None or not re.fullmatch(r"[1-9][0-9]{0,17}", vals[i][len(prefix):])
                 or not first <= int(vals[i][len(prefix):]) <= last)
            for i in ref_idx
        )
        if bad:
            payload = json.dumps(dict(zip(cols, vals, strict=True)), sort_keys=True)
            db.c.execute(
                "INSERT INTO segment_quarantine(table_name,old_rowid,segment_id,recorded_at,payload_json) VALUES(?,?,?,?,?)",
                (table, rid, seg_id, iso(now), payload),
            )
            db.c.execute(f"DELETE FROM {table} WHERE rowid=?", (rid,))


def _quarantine_crash_tail(db: MarketDB, seg_id: str, res: dict, now: datetime) -> None:
    if res["complete"] or not res["earliest"] or not res["latest"]:
        return
    lo = res["earliest"]
    hi = iso(parse_ts(res["latest"]) + timedelta(hours=1))
    first, last = res["seq_from"], res["seq_to"]
    instruments = [r[0] for r in db.c.execute("SELECT instrument_id FROM instruments")]
    for table, refs in (("book_top", ("depth_ref", "bid_ref", "ask_ref")), ("trades", ("seg_ref",))):
        cols = [r[1] for r in db.c.execute(f"PRAGMA table_info({table})")]
        ref_idx = [cols.index(r) for r in refs]
        for inst_id in instruments:
            _quarantine_rows(db, table, cols, ref_idx, inst_id, lo, hi, seg_id, first, last, now)


def _repack_day(
    db: MarketDB, raw_dir: Path, dest_dir: Path, day: str, *, level: int, workers: int,
    superseded: set[str], unsealed: set[str], manifest_path: Path,
) -> dict:
    day_src = raw_dir / day
    files = sorted(day_src.glob("*.jsonl.zst"))
    if not files:
        return {"day": day, "files": 0, "before_bytes": 0, "after_bytes": 0}
    crash_dir = dest_dir.parent / "raw-crash-originals"
    jobs: list[tuple[str, str, bool, int, str, str]] = []
    before_bytes = sum(f.stat().st_size for f in files)
    for src in files:
        rel = f"{day}/{src.name}"
        if rel in superseded:
            _archive_crash_original(src, crash_dir, day)
        else:
            jobs.append((str(src), str(dest_dir / day / src.name), rel in unsealed, level, str(crash_dir), day))
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_repack_worker, jobs))
    else:
        results = [_repack_worker(job) for job in jobs]
    now = datetime.now(UTC)
    after_bytes = sum(r["new_bytes"] for r in results)
    db.c.execute("BEGIN IMMEDIATE")
    try:
        for res in results:
            src_rel = f"{day}/{Path(res['src']).name}"
            if res["unsealed"]:
                db.add_segment(
                    src_rel, Path(res["dst"]), res["seq_from"] or 0, res["seq_to"] or 0,
                    res["new_sha256"], res["new_bytes"], now, sealed_relpath=res["sealed_relpath"],
                )
                _quarantine_crash_tail(db, src_rel, res, now)
                if res["sealed_relpath"]:
                    ws = parse_ts(res["earliest"]) if res["earliest"] else None
                    we = parse_ts(res["latest"]) if res["latest"] else None
                    db.add_quality(now, None, "CRASH_TAIL_RECOVERED", src_rel, window_start=ws, window_end=we)
                db.add_quality(now, None, "SEGMENT_RECOVERED", f"{src_rel}: {res['lines']} verified records, seq {res['seq_from']}..{res['seq_to']}")
            else:
                db.c.execute(
                    "UPDATE segments SET sha256=?, bytes=? WHERE seg_id=? OR sealed_relpath=?",
                    (res["new_sha256"], res["new_bytes"], src_rel, src_rel),
                )
        db.c.commit()
    except BaseException:
        db.c.rollback()
        raise
    with manifest_path.open("a", encoding="utf-8") as mf:
        for res in results:
            mf.write(json.dumps({"day": day, **res}) + "\n")
    shutil.rmtree(day_src)
    return {"day": day, "files": len(results), "before_bytes": before_bytes, "after_bytes": after_bytes}


def repack_raw(
    db_path: Path, raw_dir: Path, dest_dir: Path, *, level: int = 9, workers: int = 4, keep_days: int = 0,
) -> dict:
    """Seal unclosed segments & repack closed raw/ days onto dest_dir in parallel, then prune D: raw."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    db = MarketDB(db_path, history=False)
    try:
        db.c.execute("INSERT OR IGNORE INTO archive_roots(root) VALUES (?)", (str(dest_dir.resolve()),))
        sealed_rows = db.c.execute(
            "SELECT seg_id, sealed_relpath FROM segments WHERE sealed_relpath IS NOT NULL",
        ).fetchall()
        superseded = {seg_id for seg_id, rel in sealed_rows if rel and rel != seg_id}
        unsealed = {seg_id for seg_id, in db.c.execute("SELECT seg_id FROM segments WHERE sha256 IS NULL")}
        cutoff = (datetime.now(UTC) - timedelta(days=keep_days)).strftime("%Y%m%d") if keep_days > 0 else "99999999"
        days = sorted(d.name for d in raw_dir.iterdir() if d.is_dir() and _DAY_DIR_RE.fullmatch(d.name) and d.name < cutoff) if raw_dir.is_dir() else []
        manifest_path = dest_dir / "repack-manifest.jsonl"
        totals = {"days": 0, "files": 0, "before_bytes": 0, "after_bytes": 0}
        for day in days:
            stat = _repack_day(
                db, raw_dir, dest_dir, day, level=level, workers=workers,
                superseded=superseded, unsealed=unsealed, manifest_path=manifest_path,
            )
            totals["days"] += 1
            totals["files"] += stat["files"]
            totals["before_bytes"] += stat["before_bytes"]
            totals["after_bytes"] += stat["after_bytes"]
            print(json.dumps(stat), flush=True)
        check = verify_segments(db, [raw_dir, dest_dir])
        if check["missing"] or check["mismatched"]:
            raise ValueError(f"Segment verification failed after repack: {check}")
        return {**totals, "verify": check}
    finally:
        db.c.close()


def _hot_instruments(conn: sqlite3.Connection) -> list[str]:
    rows = [r[0] for r in conn.execute("SELECT instrument_id FROM instruments ORDER BY instrument_id")]
    if rows:
        return rows
    found: set[str] = set()
    for table in COLD_TABLES:
        found.update(r[0] for r in conn.execute(f"SELECT DISTINCT instrument_id FROM packed_{table}"))
    return sorted(found)


def _uncovered_spans(
    existing: list[tuple[date, date]], first_day: date, before_day: date,
) -> list[tuple[date, date]]:
    if first_day >= before_day:
        return []
    cursor = first_day
    spans: list[tuple[date, date]] = []
    for s, e in sorted(existing):
        if e <= cursor or s >= before_day:
            continue
        if cursor < s:
            spans.append((cursor, min(s, before_day)))
        cursor = max(cursor, e)
    if cursor < before_day:
        spans.append((cursor, before_day))
    return spans


def _span_extremes(conn: sqlite3.Connection, table: str, col: str, where: str, params: tuple) -> list[str]:
    r1 = conn.execute(f"SELECT {col} FROM {table} WHERE {where} ORDER BY {col} ASC LIMIT 1", params).fetchone()
    if not r1 or r1[0] is None:
        return []
    r2 = conn.execute(f"SELECT {col} FROM {table} WHERE {where} ORDER BY {col} DESC LIMIT 1", params).fetchone()
    return [r1[0], r2[0]] if r2 and r2[0] is not None else [r1[0]]


def _instrument_bounds(conn: sqlite3.Connection, instrument: str, before_iso: str) -> tuple[date, date] | None:
    stamps: list[str] = []
    for table, col in (("book_top", "ts_avail"), ("trades", "ts_avail")):
        stamps.extend(_span_extremes(conn, table, col, f"instrument_id=? AND {col}<?", (instrument, before_iso)))
    res_rows = conn.execute(
        """
        WITH RECURSIVE r(res) AS (
            SELECT (SELECT resolution FROM packed_candle_vintages WHERE instrument_id=? ORDER BY resolution ASC LIMIT 1)
            UNION ALL
            SELECT (SELECT resolution FROM packed_candle_vintages WHERE instrument_id=? AND resolution > r.res ORDER BY resolution ASC LIMIT 1)
            FROM r WHERE r.res IS NOT NULL
        ) SELECT res FROM r WHERE res IS NOT NULL
        """,
        (instrument, instrument),
    ).fetchall()
    for (res,) in res_rows:
        stamps.extend(
            _span_extremes(
                conn, "packed_candle_vintages", "t",
                "instrument_id=? AND resolution=? AND t<?", (instrument, res, before_iso),
            ),
        )
    if not stamps:
        return None
    mn = date.fromisoformat(min(stamps)[:10])
    mx = date.fromisoformat(max(stamps)[:10]) + timedelta(days=1)
    return mn, mx


def _logical_counts(db_path: Path) -> dict[str, int]:
    targets = ("packed_book_top", "packed_trades", "packed_candle_vintages", "market_history_partitions", "segments")
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=30.0)) as conn:
        present = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {t: (conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] if t in present else 0) for t in targets}


def _vacuum_and_swap(db_path: Path, staging_dir: Path) -> dict:
    compact_db = staging_dir / "market.compact.db"
    compact_db.unlink(missing_ok=True)
    before_counts = _logical_counts(db_path)
    with closing(sqlite3.connect(db_path, isolation_level=None, timeout=30.0)) as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("VACUUM INTO ?", (str(compact_db),))
    with closing(sqlite3.connect(compact_db, timeout=30.0)) as check_conn:
        if check_conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Compacted market.db failed integrity_check")
    backup = db_path.with_name(f"{db_path.name}.pre-curate.bak")
    for attempt in range(10):
        try:
            shutil.move(db_path, backup)
            break
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.5)
    try:
        for suffix in ("-wal", "-shm"):
            Path(f"{db_path}{suffix}").unlink(missing_ok=True)
        shutil.move(compact_db, db_path)
        after_counts = _logical_counts(db_path)
        if after_counts != before_counts:
            raise ValueError(f"Row-count parity mismatch after vacuum: {before_counts} != {after_counts}")
    except BaseException:
        if not db_path.exists() and backup.exists():
            shutil.move(backup, db_path)
        raise
    backup.unlink(missing_ok=True)
    return {"before_counts": before_counts, "after_counts": after_counts}


def retire_market(db_path: Path, staging_dir: Path, *, before_day: date) -> dict:
    """Checkpoint WAL, export closed hot days to Parquet+Zstd partitions, cutover, and VACUUM INTO."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    before_iso = f"{before_day.isoformat()}T00:00:00Z"
    with closing(sqlite3.connect(db_path, isolation_level=None, timeout=30.0)) as conn:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        has_cat = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (CATALOG,)).fetchone()
        existing_map: dict[str, list[tuple[date, date]]] = {}
        if has_cat:
            for iid, s, e in conn.execute(f"SELECT DISTINCT instrument_id, starts_at, ends_at FROM {CATALOG}"):
                existing_map.setdefault(iid, []).append((date.fromisoformat(s[:10]), date.fromisoformat(e[:10])))
        instruments = _hot_instruments(conn)
        plans: list[tuple[str, date, date]] = []
        for iid in instruments:
            bounds = _instrument_bounds(conn, iid, before_iso)
            if bounds is None:
                continue
            for span_start, span_end in _uncovered_spans(existing_map.get(iid, []), bounds[0], min(bounds[1], before_day)):
                plans.append((iid, span_start, span_end))
    print(json.dumps({"planned_partitions": len(plans)}), flush=True)
    retired = 0
    for iid, s_day, e_day in plans:
        part_dir = staging_dir / "parquet" / f"{iid.replace(':', '_')}_{s_day}_{e_day}"
        shutil.rmtree(part_dir, ignore_errors=True)
        export_exact(db_path, s_day, e_day, iid, part_dir)
        cutover(db_path, part_dir)
        shutil.rmtree(part_dir, ignore_errors=True)
        retired += 1
        if retired % 10 == 0 or retired == len(plans):
            print(json.dumps({"retired": retired, "total": len(plans), "last": iid}), flush=True)
    vac = _vacuum_and_swap(db_path, staging_dir)
    return {"partitions_retired": retired, **vac}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("repack-raw", "curate-all"):
        p = sub.add_parser(name)
        p.add_argument("--db", type=Path, required=True)
        p.add_argument("--raw", type=Path, required=True)
        p.add_argument("--dest", type=Path, required=True)
        p.add_argument("--level", type=int, default=9)
        p.add_argument("--workers", type=int, default=4)
        p.add_argument("--keep-days", type=int, default=0)
        if name == "curate-all":
            p.add_argument("--staging", type=Path, required=True)
            p.add_argument("--before", type=date.fromisoformat, default=None)
    p_ret = sub.add_parser("retire-market")
    p_ret.add_argument("--db", type=Path, required=True)
    p_ret.add_argument("--staging", type=Path, required=True)
    p_ret.add_argument("--before", type=date.fromisoformat, required=True)
    args = parser.parse_args(argv)
    if args.cmd in ("repack-raw", "curate-all"):
        res = repack_raw(args.db, args.raw, args.dest, level=args.level, workers=args.workers, keep_days=args.keep_days)
        print(json.dumps({"repack": res}), flush=True)
    if args.cmd in ("retire-market", "curate-all"):
        before_day = args.before or (datetime.now(UTC).date() - timedelta(days=getattr(args, "keep_days", 2)))
        res = retire_market(args.db, args.staging, before_day=before_day)
        print(json.dumps({"retire": res}), flush=True)


if __name__ == "__main__":
    main()
