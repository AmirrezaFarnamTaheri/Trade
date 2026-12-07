"""Validated paths, run artifacts and immutable operator-decision storage."""
import json
import os
import re
import sqlite3
import tempfile
import threading
from contextlib import closing, nullcontext
from decimal import Decimal, InvalidOperation
from pathlib import Path

import zstandard as zstd

from ..domain.model import iso, strict_loads
from ..domain.strategy import digest

RUN_INDEX = ".run-index.sqlite3"
_COMPRESSED = ".json.zst"
_VERIFIED_LIMIT = 16 * 1024 * 1024


def _plain_run_path(root, run_id):
    if not re.fullmatch(r"[0-9a-f]{16}", run_id):
        raise ValueError("run id must be 16 lowercase hex digits")
    return Path(root) / (run_id + ".json")


def run_path(root, run_id):
    plain = _plain_run_path(root, run_id)
    packed = plain.with_suffix(_COMPRESSED)
    return packed if packed.is_file() else plain


def read_run_bytes(path, *, limit=None):
    """Decode the original run bytes. Verified readers limit decompressed bytes."""
    try:
        source = path.open("rb")
    except FileNotFoundError:
        if path.suffix != ".json":
            raise
        path = path.with_suffix(_COMPRESSED)
        source = path.open("rb")
    with source:
        if path.name.endswith(_COMPRESSED):
            with zstd.ZstdDecompressor().stream_reader(source, read_across_frames=True) as decoded:
                body = decoded.read() if limit is None else decoded.read(limit + 1)
        else:
            body = source.read() if limit is None else source.read(limit + 1)
    if limit is not None and len(body) > limit:
        raise ValueError("run source exceeds size bound")
    return body


def _same_run(path, text):
    stored = read_run_bytes(path).decode("utf-8")
    if stored == text:
        return True
    # Direct and scheduled workflows can serialize the same mapping in different key orders.
    try:
        return json.dumps(strict_loads(stored), sort_keys=True, allow_nan=False) == json.dumps(
            strict_loads(text), sort_keys=True, allow_nan=False)
    except ValueError:
        return False


def save_run(out: dict, root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = run_path(root, out["run_id"])
    text = json.dumps(out, ensure_ascii=False, indent=1, default=str)
    if path.exists():
        if not _same_run(path, text):
            raise ValueError(f"run {out['run_id']} already exists with different results")
        return path
    compressed = (root / RUN_INDEX).is_file()
    if compressed:
        path = path.with_suffix(_COMPRESSED)
    data = text.encode("utf-8")
    if compressed:
        data = zstd.ZstdCompressor(level=7).compress(data)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=root, delete=False) as f:
            temporary = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if not _same_run(path, text):
                raise ValueError(f"run {out['run_id']} already exists with different results") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    if compressed:
        try:
            row = run_index_row(path, out)
            if row is not None:
                with closing(sqlite3.connect(root / RUN_INDEX, timeout=1)) as db, db:
                    db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?)", row)
        except (sqlite3.Error, OSError):
            pass  # The committed artifact remains readable while the index is unavailable.
    return path


_RUN_FILE = re.compile(r"[0-9a-f]{16}\.json(?:\.zst)?")
_SUMMARIES: dict[str, tuple[int, dict, dict]] = {}  # run rows and filter metadata, valid while mtime matches
_SUMMARY_LOCK = threading.Lock()
RUN_FILTER_FIELDS = ("date_from", "date_to", "model", "fee_rate", "evidence_stage", "benchmark", "data_gaps", "status")


def _run_filter_metadata(record):
    inputs, result = record["inputs"], record["result"]
    end = result.get("end") or {}
    cost = inputs.get("cost") or {}
    evidence = record.get("evidence") or {}
    return {
        "date": (inputs.get("from") or "")[:10],
        "model": inputs.get("position_model") or (inputs.get("params") or {}).get("position_model") or inputs.get("engine"),
        "fee_rate": cost.get("fee_rate", inputs.get("fee_rate")),
        "evidence_stage": evidence.get("evidence_tier") or record.get("evidence_tier"),
        "benchmark": tuple((record.get("baselines") or {}).keys()),
        "data_gaps": evidence.get("data_gap_status") or result.get("data_gap_status"),
        "status": end.get("valuation_status") or result.get("status"),
    }


def _matches_run_filters(metadata, filters):
    for field, value in filters.items():
        if field == "date_from":
            if not metadata["date"] or metadata["date"] < value:
                return False
        elif field == "date_to":
            if not metadata["date"] or metadata["date"] > value:
                return False
        elif field == "benchmark":
            if value.casefold() not in {str(name).casefold() for name in metadata["benchmark"] or ("UNKNOWN",)}:
                return False
        elif field == "fee_rate" and metadata[field] is not None:
            try:
                if Decimal(str(metadata[field])) != Decimal(value):
                    return False
            except InvalidOperation:
                return False
        elif str(metadata[field] if metadata[field] is not None else "UNKNOWN").casefold() != value.casefold():
            return False
    return True


def run_summary(record):
    return ({"run_id": record["run_id"], "inputs": record["inputs"], "end": record["result"]["end"]},
            _run_filter_metadata(record))


def run_index_row(path, record):
    if "inputs" not in record or not isinstance(record.get("result"), dict) or "end" not in record["result"]:
        return None
    summary = json.dumps(run_summary(record), ensure_ascii=False, default=str, separators=(",", ":")).encode()
    return path.name, path.stat().st_mtime_ns, zstd.ZstdCompressor(level=7).compress(summary)


def _read_index(db, path, stamp):
    if db is None:
        return None
    try:
        row = db.execute("SELECT summary FROM runs WHERE name=? AND mtime_ns=?", (path.name, stamp)).fetchone()
        return json.loads(zstd.ZstdDecompressor().decompress(row[0])) if row else None
    except (sqlite3.Error, ValueError, zstd.ZstdError):
        return None  # The files are authoritative and the index can be rebuilt.


def list_runs(root: Path, limit: int = 50, offset: int = 0, symbol: str | None = None, strategy: str | None = None,
              filters: dict | None = None) -> list[dict]:
    """Newest runs first, optionally filtered. Polled every few seconds: only changed files are parsed."""
    try:
        with os.scandir(root) as scan:  # DirEntry.stat() comes from the directory listing on Windows
            by_id = {}
            for entry in scan:
                if _RUN_FILE.fullmatch(entry.name):
                    key = entry.name[:16]
                    if key not in by_id or entry.name.endswith(_COMPRESSED):
                        by_id[key] = entry
    except FileNotFoundError:
        return []
    entries = []
    for entry in by_id.values():
        path = Path(entry.path)
        try:
            stamp = entry.stat().st_mtime_ns
        except FileNotFoundError:
            path = path.with_suffix(_COMPRESSED)
            stamp = path.stat().st_mtime_ns
        entries.append((path, stamp))
    entries.sort(key=lambda row: row[1], reverse=True)
    if symbol is None and strategy is None and not filters:
        entries = entries[offset:offset + limit]
        offset = 0
    rows = []
    index = root / RUN_INDEX
    try:
        db = sqlite3.connect(index.resolve().as_uri() + "?mode=ro", uri=True, timeout=1) if index.is_file() else None
    except sqlite3.Error:
        db = None
    with _SUMMARY_LOCK, (closing(db) if db is not None else nullcontext()):
        for path, stamp in entries:
            cached = _SUMMARIES.get(str(path))
            if cached is None or cached[0] != stamp:
                summary = _read_index(db, path, stamp)
                if summary is None:
                    summary = run_summary(json.loads(read_run_bytes(path)))
                cached = (stamp, *summary)
                _SUMMARIES[str(path)] = cached
            inputs = cached[1]["inputs"]
            if ((symbol is None or inputs.get("symbol") == symbol or symbol in (inputs.get("symbols") or ()))
                    and (strategy is None or inputs.get("strategy") == strategy)
                    and _matches_run_filters(cached[2], filters or {})):
                if offset:
                    offset -= 1
                elif len(rows) < limit:
                    rows.append(cached[1])
                else:
                    break
        if len(_SUMMARIES) > 4 * len(entries) + 1000:  # forget deleted runs once the cache clearly outgrows the folder
            for stale in _SUMMARIES.keys() - {str(path) for path, _ in entries}:
                del _SUMMARIES[stale]
    return rows


def load_run(root: Path, run_id: str) -> dict:
    path = run_path(root, run_id)
    record = json.loads(read_run_bytes(path))
    evidence_path = root / (run_id + ".evidence.json")
    record["evidence"] = json.loads(evidence_path.read_text("utf-8")) if evidence_path.exists() else None
    record["capital_decisions"] = [
        json.loads(decision.read_text("utf-8"))
        for decision in sorted(root.glob(run_id + "-*.decision.json"))
    ]
    return record


def load_verified_run(root, run_id, *, store):
    """Read one bounded native artifact once; fingerprints are integrity, not source authentication."""
    if type(run_id) is not str or store not in ("live", "demo"):
        raise ValueError("invalid run reference or store")
    path = run_path(root, run_id)
    if path.is_symlink() or not path.is_file():
        raise ValueError("run source must be a bounded regular artifact")
    try:
        raw = read_run_bytes(path, limit=_VERIFIED_LIMIT)
        out = json.loads(raw)
        live_session = out["inputs"].get("kind") == "live-session"
        portfolio = out["inputs"].get("kind") == "portfolio"
        if portfolio and (out.get("mode") != "PORTFOLIO" or any(k in out for k in ("baselines", "ranking", "fx"))):
            raise ValueError("portfolio cannot contain independent replay comparisons")
        if live_session and (out["baselines"] != {} or out["fx"] is not None or "ranking" in out):
            raise ValueError("live session cannot contain replay comparisons")
        outputs = out["result"] if live_session or portfolio else {k: out[k] for k in ("result", "baselines", "ranking", "fx")}
        if (out["run_id"] != run_id or digest(out["inputs"])[:16] != run_id
                or digest(outputs)[:16] != out["outputs_digest"]):
            raise ValueError("run digest mismatch")
        if out["inputs"]["store"] != store:
            raise ValueError("run source store mismatch")
        if portfolio:
            from ..domain.performance import performance, sampled_drawdown
            out["performance"] = {k: v for k, v in performance(out, sampled_drawdown(out)).items() if k not in ("ledger", "trades")}
        return out
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, KeyError, TypeError, AttributeError, zstd.ZstdError):
        raise ValueError("invalid run artifact structure") from None

def record_decision(root, out, claim, cap, currency, note, now):
    cap = Decimal(cap)
    if not cap.is_finite() or cap < 0 or claim not in ("NONE", "EXPERIMENTAL"):
        raise ValueError("claim must be NONE/EXPERIMENTAL; cap must be finite and nonnegative")
    if currency not in ("USDT", "TMN") or not note.strip():
        raise ValueError("currency must be USDT/TMN and a decision note is required")
    if out["inputs"]["store"] == "demo" and claim != "NONE":
        raise ValueError("DEMO cannot support any strategy claim")
    if (out["inputs"]["store"] == "demo" or claim == "NONE") and cap:
        raise ValueError("DEMO/NONE cannot support any capital")
    rec = {"run_id": out["run_id"], "outputs_digest": out["outputs_digest"], "at": iso(now),
           "claim": claim, "full_loss_ceiling": str(cap), "currency": currency, "note": note,
           "permission": "RECORD_ONLY_NOT_EXECUTION_AUTHORITY"}
    path = run_path(root, out["run_id"]).with_name(out["run_id"] + "-" + digest(rec)[:16] + ".decision.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Each decision is immutable; separate files avoid concurrent JSONL append corruption.
    with path.open("x", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    return path
