"""Independent read-only recovery verifier using only the Python standard library."""
import hashlib
import json
import sqlite3
import sys
from pathlib import Path


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def verify(path, expected_head):
    connection = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        previous, count, references, outcomes = None, 0, set(), []
        for sequence, identity, request_id, raw in connection.execute("SELECT seq,sha256,request_id,body FROM events ORDER BY seq"):
            value = json.loads(raw)
            assert sequence == count == value["sequence"]
            assert value["previous_sha256"] == previous
            assert encoded(value) == raw.encode()
            assert hashlib.sha256(raw.encode()).hexdigest() == identity
            if sequence == 0:
                assert value["kind"] == request_id == "CHARTER"
                assert value["charter"]["protocol"]["expected_child_exit"] == 73
            else:
                request = value["request"]
                assert value["request_sha256"] == hashlib.sha256(encoded(request)).hexdigest()
                assert request["expected_previous_sha256"] == previous
                assert request["request_id"] == request_id
                references.update(item["sha256"] for item in request["artifacts"])
                outcomes.extend(item["outcome"] for item in request["commands"])
                assert set(request["dimensions"]) == {"implementation", "tests", "review", "ci", "host", "authority"}
            previous, count = identity, count + 1
        assert previous == expected_head
        snapshots = dict(connection.execute("SELECT sha256,content FROM artifacts"))
        assert set(snapshots) == references
        for identity, content in snapshots.items():
            assert hashlib.sha256(content).hexdigest() == identity
        assert outcomes == ["STARTED", "FAILED"]
        return {"verifier": "stdlib SQLite + canonical JSON/SHA-256; no application imports", "records_verified": count,
                "artifact_snapshots_verified": len(snapshots), "command_outcomes": outcomes, "head_sha256": previous,
                "result": "PASS_SCOPED", "independent_human_review": False}
    finally:
        connection.close()


if __name__ == "__main__":
    print(json.dumps(verify(sys.argv[1], sys.argv[2]), indent=2))
