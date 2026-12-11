"""Verify a frozen investigation export without importing application code.

The caller supplies the externally retained head. This verifies bytes and the
recorded command history, not the truth of self-reported qualification claims.
Only a completed, single-file SQLite export is accepted; no recovery writes or
artifact extraction are performed.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

MAX_BYTES = 64 * 1024 * 1024
DIMENSIONS = {"implementation", "tests", "review", "ci", "host", "authority"}
TRIGGERS = {
    f"{table}_no_{operation.lower()}": (
        f"CREATE TRIGGER {table}_no_{operation.lower()} BEFORE {operation} ON {table} "
        "BEGIN SELECT RAISE(ABORT,'immutable investigation evidence'); END"
    )
    for table in ("events", "artifacts") for operation in ("UPDATE", "DELETE")
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError("nonfinite JSON value: " + value)


def _json(raw):
    value = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_nonfinite)
    encoded(value)  # Reject floating-point exponent overflow too.
    return value


def _bytes(path):
    require(not path.is_symlink() and path.is_file(), "export files must be regular files without symlinks")
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    require(0 < len(raw) <= MAX_BYTES, "export file outside the 64 MiB verifier limit")
    return raw


def _schema(conn):
    require(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "SQLite integrity check failed")
    require(conn.execute("PRAGMA user_version").fetchone()[0] == 1, "unsupported export version")
    require(conn.execute("PRAGMA journal_mode").fetchone()[0] == "memory", "verification requires an isolated snapshot")
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(tables == {"events", "artifacts"}, "unsupported export tables")
    guards = dict(conn.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger'"))
    require(guards == TRIGGERS, "missing or changed immutable-history guards")


def _commands(request, attempts):
    require(set(request["dimensions"]) == DIMENSIONS, "qualification dimensions are incomplete")
    for item in request["commands"]:
        key, outcome = item["attempt_id"], item["outcome"]
        require(outcome in {"STARTED", "PASSED", "FAILED", "ABORTED"}, "unknown command outcome")
        code = item["exit_code"]
        require(code is None or type(code) is int, "invalid command exit code")
        if outcome == "STARTED":
            require(key not in attempts and code is None, "duplicate command start")
        else:
            old = attempts.get(key)
            require(old is not None and old["outcome"] == "STARTED"
                    and old["command"] == item["command"], "command lacks its original unfinished start")
            require(outcome != "PASSED" or code == 0, "successful command has no zero exit")
            require(outcome != "FAILED" or code not in (None, 0), "failed command has no failure exit")
        attempts[key] = item
    if request["status"] == "ACCEPTED_SCOPED":
        require(all(request["dimensions"][key] == "PASSED" for key in ("implementation", "tests", "review"))
                and request["artifacts"] and all(item["outcome"] != "STARTED" for item in attempts.values()),
                "scoped acceptance has unfinished prerequisites")


def _records(conn):
    records, previous, references, attempts, ids = [], None, set(), {}, set()
    for seq, identity, request_id, raw in conn.execute("SELECT seq,sha256,request_id,body FROM events ORDER BY seq"):
        value = _json(raw)
        require(type(seq) is int and seq == len(records) == value["sequence"], "record sequence mismatch")
        require(value["previous_sha256"] == previous, "record chain mismatch")
        require(encoded(value) == raw.encode("utf-8") and sha256(encoded(value)) == identity,
                "record digest or canonical encoding mismatch")
        require(request_id not in ids, "duplicate operation identity")
        if seq == 0:
            require(value["kind"] == request_id == "CHARTER", "missing charter")
        else:
            request = value["request"]
            require(value["kind"] == "CHECKPOINT" and request["request_id"] == request_id,
                    "checkpoint identity mismatch")
            require(request["expected_previous_sha256"] == previous
                    and value["request_sha256"] == sha256(encoded(request)), "request digest mismatch")
            _commands(request, attempts)
            references.update(item["sha256"] for item in request["artifacts"])
        records.append({**value, "sha256": identity})
        previous = identity
        ids.add(request_id)
    require(bool(records), "empty export")
    rows = conn.execute("SELECT sha256,content FROM artifacts").fetchall()
    snapshots = dict(rows)
    require(len(snapshots) == len(rows), "duplicate artifact identity")
    require(set(snapshots) == references, "missing or unreferenced artifact snapshot")
    require(all(type(raw) is bytes and sha256(raw) == key for key, raw in snapshots.items()),
            "artifact digest mismatch")
    return records, attempts, len(snapshots)


def _history(history, records, attempts):
    expected = {
        "schema": "investigation-checkpoint/1", "history": records, "latest": records[-1],
        "charter": records[0]["charter"], "head_sequence": records[-1]["sequence"],
        "head_sha256": records[-1]["sha256"], "attempts": list(attempts.values()),
        "unfinished_attempt_ids": [key for key, item in attempts.items() if item["outcome"] == "STARTED"],
        "funded_authority": False, "independent_custody": False, "process_liveness": "UNKNOWN",
        "qualification_statuses_are_self_reported": True,
    }
    for key, value in expected.items():
        require(key in history and encoded(history[key]) == encoded(value), "history receipt mismatch: " + key)


def verify(directory, expected_head, *, expected_baseline=None):
    require(type(expected_head) is str and re.fullmatch(r"[0-9a-f]{64}", expected_head),
            "an external SHA-256 head anchor is required")
    root = Path(directory)
    require(root.is_dir() and not root.is_symlink(), "export root must be a directory without a symlink")
    database, history_path = root / "investigation.sqlite3", root / "history.json"
    for suffix in ("-wal", "-shm", "-journal"):
        require(not (root / (database.name + suffix)).exists(), "export has an active SQLite sidecar")
    database_raw, history_raw = _bytes(database), _bytes(history_path)
    require(database_raw[:16] == b"SQLite format 3\x00" and database_raw[18:20] == b"\x01\x01",
            "export is not a single-file DELETE-journal SQLite snapshot")
    # Validate exactly the bytes whose digest is reported. Opening the path
    # after hashing it permits a concurrent replace-and-restore to substitute
    # a different database during the query, even if a final reread matches.
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.deserialize(database_raw)
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("BEGIN")
        _schema(conn)
        records, attempts, count = _records(conn)
        require(records[-1]["sha256"] == expected_head, "head differs from external anchor")
        baseline = records[0]["charter"]["baseline_sha"]
        require(expected_baseline is None or baseline == expected_baseline, "baseline mismatch")
        _history(_json(history_raw), records, attempts)
    # Refuse a concurrently changed export rather than certify mixed snapshots.
    require(_bytes(database) == database_raw and _bytes(history_path) == history_raw, "export changed during verification")
    return {
        "schema": "independent-investigation-export-verification/1", "status": "PASS_SCOPED",
        "verifier": "Python standard library; no application imports; exact-byte read-only SQLite snapshot",
        "records_verified": len(records), "unique_artifact_snapshots_verified": count,
        "artifact_references_verified": sum(len(record.get("request", {}).get("artifacts", [])) for record in records),
        "baseline_sha": baseline, "head_sha256": expected_head,
        "database_sha256": sha256(database_raw), "history_sha256": sha256(history_raw),
        "unfinished_attempt_ids": [key for key, item in attempts.items() if item["outcome"] == "STARTED"],
        "independent_human_review": False, "independent_custody": False, "funded_authority": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--expected-baseline")
    args = parser.parse_args()
    try:
        result = verify(args.directory, args.expected_head, expected_baseline=args.expected_baseline)
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
        parser.exit(1, "Export verification failed: " + str(error) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
