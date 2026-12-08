"""Recoverable local investigation evidence; never a trading or promotion gate.

Each call closes a FULL-synchronous SQLite transaction. Artifact bytes live in
the same transaction as their checkpoint, so an interrupted writer publishes
all of a checkpoint or none of it. Copy/export the complete store to approved
durable storage; local hashes and self-reported statuses are not custody.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from ..adapters.atomic_text import write_text

_FILE = "investigation.sqlite3"
_DIMENSIONS = frozenset(("implementation", "tests", "review", "ci", "host", "authority"))
_DIMENSION_STATES = frozenset(("UNKNOWN", "NOT_STARTED", "IN_PROGRESS", "PASSED", "FAILED", "BLOCKED", "NOT_APPLICABLE"))
_STATES = frozenset(("IN_PROGRESS", "CHECKPOINTED", "BLOCKED", "FAILED", "REVIEW_PENDING", "ACCEPTED_SCOPED", "SUPERSEDED", "REJECTED", "DEFERRED"))
_MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
_MAX_PAYLOAD_BYTES = 64 * 1024
_TRIGGERS = {
    f"{table}_no_{operation.lower()}": f"CREATE TRIGGER {table}_no_{operation.lower()} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'immutable investigation evidence'); END"
    for table in ("events", "artifacts") for operation in ("UPDATE", "DELETE")
}


class CheckpointConflict(ValueError):
    """The request refers to a different immutable charter, request or head."""


class CheckpointCorruption(ValueError):
    """Stored history or its content snapshots cannot be verified."""


def _encode(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError("investigation payload must contain finite JSON values") from error


def _digest(value):
    return hashlib.sha256(_encode(value).encode()).hexdigest()


def _fields(value, names):
    if type(value) is not dict or set(value) != set(names.split()):
        raise ValueError(f"require exactly these fields: {names}")


def _text(value, label, maximum=4000):
    if type(value) is not str or not value.strip() or len(value) > maximum or "\0" in value:
        raise ValueError(f"invalid {label}")


def _hash(value, label, *, commit=False):
    pattern = r"(?:[0-9a-f]{40}|[0-9a-f]{64})" if commit else r"[0-9a-f]{64}"
    if type(value) is not str or not re.fullmatch(pattern, value):
        raise ValueError(f"invalid {label}")


def _texts(values, label, *, nonempty=False):
    if type(values) is not list or len(values) > 64 or (nonempty and not values):
        raise ValueError(f"invalid {label}")
    for value in values:
        _text(value, label)


def _portable_path(value):
    _text(value, "artifact path", 512)
    path = PurePosixPath(value)
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"{prefix}{n}" for prefix in ("COM", "LPT") for n in range(1, 10))}
    if (not path.parts or path.is_absolute() or path.as_posix() != value or any(c in value for c in '\\<>:"|?*') or any(ord(c) < 32 for c in value)
            or any(part in (".", "..") or part.endswith((".", " ")) or part.split(".")[0].upper() in reserved for part in path.parts)):
        raise ValueError("artifact path must be portable and relative without traversal")
    return path


def _charter(value):
    _fields(value, "initiative_id run_id actor baseline_sha branch purpose protocol acceptance_criteria")
    for key in ("initiative_id", "run_id", "actor", "branch", "purpose"):
        _text(value[key], key)
    _hash(value["baseline_sha"], "baseline commit", commit=True)
    if type(value["protocol"]) is not dict or not value["protocol"]:
        raise ValueError("need an immutable nonempty protocol")
    _texts(value["acceptance_criteria"], "acceptance criteria", nonempty=True)
    if len(_encode(value).encode()) > _MAX_PAYLOAD_BYTES:
        raise ValueError("charter exceeds the 64 KiB budget")


def _commands(values):
    if type(values) is not list or len(values) > 64:
        raise ValueError("need at most 64 command observations per checkpoint")
    for value in values:
        _fields(value, "attempt_id command outcome exit_code result")
        for key in ("attempt_id", "command", "result"):
            _text(value[key], key)
        outcome, code = value["outcome"], value["exit_code"]
        if outcome not in ("STARTED", "PASSED", "FAILED", "ABORTED"):
            raise ValueError("invalid command outcome")
        if code is not None and type(code) is not int:
            raise ValueError("exit code must be an integer or null")
        if (outcome == "STARTED" and code is not None or outcome == "PASSED" and code != 0
                or outcome == "FAILED" and (code is None or code == 0)):
            raise ValueError("command outcome and exit code disagree")


def _request(value):
    _fields(value, "request_id expected_previous_sha256 actor head_sha status last_completed next_action dimensions artifacts commands open_questions blockers")
    for key in ("request_id", "actor", "last_completed", "next_action"):
        _text(value[key], key)
    _hash(value["expected_previous_sha256"], "previous checkpoint hash")
    _hash(value["head_sha"], "source head commit", commit=True)
    if type(value["status"]) is not str or value["status"] not in _STATES:
        raise ValueError("invalid checkpoint status")
    dimensions = value["dimensions"]
    if type(dimensions) is not dict or set(dimensions) != _DIMENSIONS or any(type(v) is not str or v not in _DIMENSION_STATES for v in dimensions.values()):
        raise ValueError("record all six qualification dimensions separately")
    artifacts = value["artifacts"]
    if type(artifacts) is not list or len(artifacts) > 16:
        raise ValueError("need at most 16 artifact snapshots per checkpoint")
    for item in artifacts:
        _fields(item, "path sha256")
        _portable_path(item["path"])
        _hash(item["sha256"], "artifact hash")
    if len({item["path"] for item in artifacts}) != len(artifacts):
        raise ValueError("duplicate artifact path in checkpoint")
    _commands(value["commands"])
    _texts(value["open_questions"], "open question")
    _texts(value["blockers"], "blocker")
    if len(_encode(value).encode()) > _MAX_PAYLOAD_BYTES:
        raise ValueError("checkpoint exceeds the 64 KiB metadata budget")


def _schema(conn, create):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    fresh = create and not tables and version == 0
    if fresh:
        conn.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, sha256 TEXT UNIQUE NOT NULL, request_id TEXT UNIQUE NOT NULL, body TEXT NOT NULL)")
        conn.execute("CREATE TABLE artifacts(sha256 TEXT PRIMARY KEY, content BLOB NOT NULL)")
        for sql in _TRIGGERS.values():
            conn.execute(sql)
        conn.execute("PRAGMA user_version=1")
        tables, version = {"events", "artifacts"}, 1
    triggers = dict(conn.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger'"))
    if tables != {"events", "artifacts"} or version != 1 or triggers != _TRIGGERS:
        raise CheckpointCorruption("unsupported schema or missing immutable-history guards")
    if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise CheckpointCorruption("investigation store integrity check failed")
    if not fresh and conn.execute("SELECT 1 FROM events LIMIT 1").fetchone() is None:
        raise CheckpointCorruption("initialized investigation store lost its charter")


@contextmanager
def _db(root, *, create=False, write=False):
    root = Path(root)
    if root.is_symlink():
        raise ValueError("investigation root must not be a symlink")
    if create:
        root.mkdir(parents=True, exist_ok=True)
    path = root / _FILE
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("investigation store must be a regular file")
    if not create and not path.is_file():
        raise FileNotFoundError("investigation has not been started")
    conn = sqlite3.connect(path, isolation_level=None, timeout=10)
    try:
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
            raise CheckpointCorruption("checkpoint export requires a single-file DELETE-journal store")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        _schema(conn, create)
        yield conn
        conn.commit() if write else conn.rollback()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _attempts(records):
    attempts = {}
    for record in records[1:]:
        for item in record["request"]["commands"]:
            old = attempts.get(item["attempt_id"])
            if old is None and item["outcome"] != "STARTED":
                raise ValueError("register each command attempt before recording its result")
            if old is not None and (old["outcome"] != "STARTED" or item["outcome"] == "STARTED" or old["command"] != item["command"]):
                raise ValueError("command attempt is already terminal or its command changed")
            attempts[item["attempt_id"]] = item
        request = record["request"]
        if request["status"] == "ACCEPTED_SCOPED" and (
                any(request["dimensions"][key] != "PASSED" for key in ("implementation", "tests", "review"))
                or not request["artifacts"] or any(value["outcome"] == "STARTED" for value in attempts.values())):
            raise ValueError("scoped acceptance requires implementation/tests/review PASSED, artifacts, and no unfinished attempts")
    return attempts


def _history(conn):
    records, previous, ids = [], None, set()
    try:
        for seq, sha, request_id, encoded in conn.execute("SELECT seq,sha256,request_id,body FROM events ORDER BY seq"):
            record = json.loads(encoded)
            if seq != len(records) or record["sequence"] != seq or record["previous_sha256"] != previous or _digest(record) != sha or _encode(record) != encoded:
                raise CheckpointCorruption("checkpoint chain identity or sequence mismatch")
            if seq == 0:
                _charter(record["charter"])
                if request_id != "CHARTER" or record["kind"] != "CHARTER":
                    raise CheckpointCorruption("invalid charter record")
            else:
                _request(record["request"])
                request = record["request"]
                if (record["kind"] != "CHECKPOINT" or request_id != request["request_id"] or request_id in ids
                        or request["expected_previous_sha256"] != previous or record["request_sha256"] != _digest(request)):
                    raise CheckpointCorruption("checkpoint request identity mismatch")
                for item in request["artifacts"]:
                    row = conn.execute("SELECT content FROM artifacts WHERE sha256=?", (item["sha256"],)).fetchone()
                    if row is None or hashlib.sha256(row[0]).hexdigest() != item["sha256"]:
                        raise CheckpointCorruption("missing or changed artifact snapshot")
            ids.add(request_id)
            records.append({**record, "sha256": sha})
            previous = sha
        _attempts(records)
        expected = {item["sha256"] for record in records[1:] for item in record["request"]["artifacts"]}
        if {row[0] for row in conn.execute("SELECT sha256 FROM artifacts")} != expected:
            raise CheckpointCorruption("unreferenced artifact snapshot outside the checkpoint chain")
    except (KeyError, TypeError, ValueError) as error:
        if isinstance(error, CheckpointCorruption):
            raise
        raise CheckpointCorruption("malformed investigation history") from error
    return records


def _append(conn, record, request_id):
    sha = _digest(record)
    conn.execute("INSERT INTO events(seq,sha256,request_id,body) VALUES(?,?,?,?)", (record["sequence"], sha, request_id, _encode(record)))
    return {**record, "sha256": sha}


def _receipt(record, latest, *, idempotent):
    return {"record": record, "record_sha256": record["sha256"], "head_sha256": latest["sha256"],
            "head_sequence": latest["sequence"], "idempotent": idempotent,
            "funded_authority": False, "independent_custody": False, "qualification_statuses_are_self_reported": True}


def start(root, charter):
    """Freeze an immutable charter; an identical retry returns the prior receipt."""
    _charter(charter)
    with _db(root, create=True, write=True) as conn:
        records = _history(conn)
        if records:
            if _digest(records[0]["charter"]) != _digest(charter):
                raise CheckpointConflict("the investigation charter is already frozen")
            return _receipt(records[0], records[-1], idempotent=True)
        record = _append(conn, {"kind": "CHARTER", "sequence": 0, "previous_sha256": None,
                               "recorded_at": datetime.now(UTC).isoformat(), "charter": charter}, "CHARTER")
        return _receipt(record, record, idempotent=False)


def _snapshot(conn, item, artifact_root):
    root = Path(artifact_root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("artifact root must be a directory without a symlink")
    path = root
    for part in _portable_path(item["path"]).parts:
        path /= part
        if path.is_symlink():
            raise ValueError("artifact paths must not traverse symlinks")
    if not path.is_file() or path.stat().st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("artifact must be a regular file of at most 8 MiB")
    with path.open("rb") as handle:
        content = handle.read(_MAX_ARTIFACT_BYTES + 1)
    if len(content) > _MAX_ARTIFACT_BYTES or hashlib.sha256(content).hexdigest() != item["sha256"]:
        raise CheckpointConflict("artifact changed or does not match the declared hash")
    existing = conn.execute("SELECT content FROM artifacts WHERE sha256=?", (item["sha256"],)).fetchone()
    if existing is not None and existing[0] != content:
        raise CheckpointCorruption("content-addressed artifact collision or corruption")
    if existing is None:
        conn.execute("INSERT INTO artifacts(sha256,content) VALUES(?,?)", (item["sha256"], content))


def checkpoint(root, request, *, artifact_root):
    """Atomically snapshot artifacts and append evidence using a previous-head CAS."""
    _request(request)
    if request["request_id"] == "CHARTER":
        raise ValueError("CHARTER is a reserved request identity")
    with _db(root, write=True) as conn:
        records = _history(conn)
        if not records:
            raise CheckpointCorruption("investigation charter is missing")
        for record in records[1:]:
            if record["request"]["request_id"] == request["request_id"]:
                if record["request_sha256"] != _digest(request):
                    raise CheckpointConflict("request identity was already used with different content")
                return _receipt(record, records[-1], idempotent=True)
        if request["expected_previous_sha256"] != records[-1]["sha256"]:
            raise CheckpointConflict("stale checkpoint head; resume and reconcile before retrying")
        record = {"kind": "CHECKPOINT", "sequence": len(records), "previous_sha256": records[-1]["sha256"],
                  "recorded_at": datetime.now(UTC).isoformat(), "request_sha256": _digest(request), "request": request}
        _attempts([*records, record])
        for item in request["artifacts"]:
            _snapshot(conn, item, artifact_root)
        record = _append(conn, record, request["request_id"])
        return _receipt(record, record, idempotent=False)


def _resume(conn, expected_baseline_sha, expected_head_sha256):
    records = _history(conn)
    if not records:
        raise CheckpointCorruption("investigation charter is missing")
    if expected_baseline_sha is not None and expected_baseline_sha != records[0]["charter"]["baseline_sha"]:
        raise CheckpointConflict("baseline identity differs from the expected source")
    if expected_head_sha256 is not None and expected_head_sha256 != records[-1]["sha256"]:
        raise CheckpointConflict("checkpoint head differs from the external anchor")
    attempts = _attempts(records)
    return {"schema": "investigation-checkpoint/1", "charter": records[0]["charter"], "head_sha256": records[-1]["sha256"],
            "head_sequence": records[-1]["sequence"], "latest": records[-1], "history": records,
            "attempts": list(attempts.values()), "unfinished_attempt_ids": [key for key, value in attempts.items() if value["outcome"] == "STARTED"],
            "funded_authority": False, "independent_custody": False, "process_liveness": "UNKNOWN", "qualification_statuses_are_self_reported": True,
            "scope": "Self-reported local evidence. Preserve an external head anchor and copy/export the verified store to approved durable storage. Hashes alone cannot detect an unanchored rollback or establish independent custody."}


def resume(root, *, expected_baseline_sha=None, expected_head_sha256=None):
    """Verify the complete chain and every referenced snapshot before resuming."""
    with _db(root) as conn:
        return _resume(conn, expected_baseline_sha, expected_head_sha256)


def restore_artifact(root, sha256, destination):
    """Restore one verified snapshot to a new file without overwriting work."""
    _hash(sha256, "artifact hash")
    with _db(root) as conn:
        _resume(conn, None, None)
        row = conn.execute("SELECT content FROM artifacts WHERE sha256=?", (sha256,)).fetchone()
        if row is None:
            raise ValueError("artifact snapshot is not in this investigation")
        with Path(destination).open("xb") as handle:
            handle.write(row[0])
            handle.flush()
            os.fsync(handle.fileno())
    return {"destination": str(destination), "sha256": sha256, "bytes": len(row[0])}


def export(root, destination, *, expected_head_sha256=None):
    """Create a new, independently resumable SQLite copy and JSON history receipt.

    A failed or interrupted export leaves an incomplete directory, which is not
    reported as accepted. Retry with a new destination; never overwrite it.
    """
    destination = Path(destination)
    with _db(root) as conn:
        state = _resume(conn, None, expected_head_sha256)
        destination.mkdir(parents=True, exist_ok=False)
        with closing(sqlite3.connect(destination / _FILE)) as copy:
            conn.backup(copy)
        checked = resume(destination, expected_head_sha256=state["head_sha256"])
        write_text(destination / "history.json", _encode(checked) + "\n")
    return {"destination": str(destination), "head_sha256": checked["head_sha256"],
            "head_sequence": checked["head_sequence"], "artifact_snapshots": sum(len(r.get("request", {}).get("artifacts", [])) for r in checked["history"]),
            "database_sha256": hashlib.sha256((destination / _FILE).read_bytes()).hexdigest(),
            "funded_authority": False, "independent_custody": False, "durable_upload_verified": False}
