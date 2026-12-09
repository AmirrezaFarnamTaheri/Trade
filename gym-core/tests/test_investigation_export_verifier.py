"""An independent export reader must reject corruption even under python -O."""

import json
import runpy
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gym.services import investigation_checkpoint as records
from tests.test_investigation_checkpoint import artifact, charter, command, request

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "verify_investigation_export.py"
verify = runpy.run_path(str(SCRIPT))["verify"]


def exported(tmp_path):
    state, source, destination = (tmp_path / name for name in ("state", "source", "export"))
    item = artifact(source / "result.txt", b"recovered result")
    head = records.start(state, charter())["head_sha256"]
    head = records.checkpoint(state, request(head, artifacts=[item], commands=[command()]),
                              artifact_root=source)["head_sha256"]
    records.export(state, destination, expected_head_sha256=head)
    return destination, head


def test_generic_export_is_read_only_and_preserves_unfinished_work(tmp_path):
    root, head = exported(tmp_path)
    before = {path.name: path.read_bytes() for path in root.iterdir()}
    checked = verify(root, head, expected_baseline=charter()["baseline_sha"])
    assert checked["records_verified"] == 2
    assert checked["unique_artifact_snapshots_verified"] == 1
    assert checked["unfinished_attempt_ids"] == ["attempt-1"]
    assert checked["funded_authority"] is checked["independent_custody"] is False
    assert {path.name: path.read_bytes() for path in root.iterdir()} == before


@pytest.mark.parametrize("damage", ["anchor", "baseline", "artifact", "history", "guard", "duplicate", "sidecar"])
def test_rejects_changed_export_and_wrong_external_identity(tmp_path, damage):
    root, head = exported(tmp_path)
    baseline = charter()["baseline_sha"]
    if damage == "anchor":
        head = "0" * 64
    elif damage == "baseline":
        baseline = "0" * 40
    elif damage in ("artifact", "guard"):
        with sqlite3.connect(root / "investigation.sqlite3") as conn:
            sql = conn.execute("SELECT sql FROM sqlite_master WHERE name='artifacts_no_update'").fetchone()[0]
            conn.execute("DROP TRIGGER artifacts_no_update")
            if damage == "artifact":
                conn.execute("UPDATE artifacts SET content=?", (b"different bytes",))
                conn.execute(sql)
    elif damage == "history":
        path = root / "history.json"
        history = json.loads(path.read_text())
        history["unfinished_attempt_ids"] = []
        path.write_text(json.dumps(history))
    elif damage == "duplicate":
        path = root / "history.json"
        path.write_text('{"funded_authority":true,' + path.read_text()[1:])
    else:
        (root / "investigation.sqlite3-wal").write_bytes(b"not a frozen snapshot")
    with pytest.raises(ValueError):
        verify(root, head, expected_baseline=baseline)


def test_optimized_python_still_checks_anchor(tmp_path):
    root, _ = exported(tmp_path)
    result = subprocess.run([sys.executable, "-O", str(SCRIPT), str(root), "--expected-head", "0" * 64],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert "head differs from external anchor" in result.stderr


def test_corrupt_duplicate_artifact_cannot_hide_behind_valid_row(tmp_path):
    root, head = exported(tmp_path)
    with sqlite3.connect(root / "investigation.sqlite3") as conn:
        row = conn.execute("SELECT sha256,content FROM artifacts").fetchone()
        guards = list(conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='artifacts'"))
        conn.execute("DROP TABLE artifacts")
        conn.execute("CREATE TABLE artifacts(sha256 TEXT, content BLOB)")
        conn.execute("INSERT INTO artifacts VALUES(?, ?)", (row[0], b"corrupt duplicate"))
        conn.execute("INSERT INTO artifacts VALUES(?, ?)", row)
        for (sql,) in guards:
            conn.execute(sql)
    with pytest.raises(ValueError, match="duplicate artifact identity"):
        verify(root, head)


def test_replace_and_restore_cannot_certify_corrupt_captured_bytes(tmp_path, monkeypatch):
    root, head = exported(tmp_path)
    database = root / "investigation.sqlite3"
    valid = database.read_bytes()
    with sqlite3.connect(database) as conn:
        guard = conn.execute("SELECT sql FROM sqlite_master WHERE name='artifacts_no_update'").fetchone()[0]
        conn.execute("DROP TRIGGER artifacts_no_update")
        conn.execute("UPDATE artifacts SET content=?", (b"corrupted captured bytes",))
        conn.execute(guard)
    captured = database.read_bytes()
    original_connect = sqlite3.connect

    def replace_and_restore(path, *args, **kwargs):
        old = root / "saved-corrupt.sqlite3"
        database.rename(old)
        database.write_bytes(valid)
        try:
            connection = original_connect(path, *args, **kwargs)
        finally:
            database.unlink()
            old.rename(database)
        return connection

    monkeypatch.setattr(sqlite3, "connect", replace_and_restore)
    with pytest.raises(ValueError, match="artifact digest mismatch"):
        verify(root, head)
    assert database.read_bytes() == captured


def test_completed_command_history_is_compared_to_export_receipt(tmp_path):
    root, head = exported(tmp_path)
    head = records.checkpoint(root, request(head, key="complete", commands=[command("PASSED", 0)]),
                              artifact_root=tmp_path)["head_sha256"]
    final = tmp_path / "complete"
    records.export(root, final, expected_head_sha256=head)
    assert verify(final, head)["unfinished_attempt_ids"] == []
    # The old JSON describes an earlier, valid prefix, not this new database.
    (final / "history.json").write_bytes((root / "history.json").read_bytes())
    with pytest.raises(ValueError, match="history receipt mismatch"):
        verify(final, head)
