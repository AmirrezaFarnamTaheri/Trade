"""Independent recovery checks for transaction, process and artifact boundaries."""
import copy
import hashlib
import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from gym.services import investigation_checkpoint as ledger


def charter():
    return {"initiative_id": "W08", "run_id": "interruption-drill", "actor": "investigator",
            "baseline_sha": "1" * 40, "branch": "research/test", "purpose": "Reproduce an interrupted analysis",
            "protocol": {"metric": "exact reconstruction", "stop": "any byte mismatch"},
            "acceptance_criteria": ["All negative results retained", "A second process recovers the evidence"]}


def request(head, *, key="step-1", artifacts=None, commands=None):
    return {"request_id": key, "expected_previous_sha256": head, "actor": "investigator", "head_sha": "2" * 40,
            "status": "CHECKPOINTED", "last_completed": "Saved the bounded result", "next_action": "Reproduce in an independent process",
            "dimensions": {key: "UNKNOWN" for key in ("implementation", "tests", "review", "ci", "host", "authority")},
            "artifacts": artifacts or [], "commands": commands or [], "open_questions": ["Remote CI has not run"], "blockers": []}


def artifact(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return {"path": path.name, "sha256": hashlib.sha256(content).hexdigest()}


def command(outcome="STARTED", code=None):
    return {"attempt_id": "attempt-1", "command": "python independent_oracle.py", "outcome": outcome,
            "exit_code": code, "result": "Registered before execution" if outcome == "STARTED" else "Exact observed outcome"}


def test_charter_is_frozen_and_retries_do_not_replace_history(tmp_path):
    first = ledger.start(tmp_path, charter())
    assert ledger.start(tmp_path, charter())["idempotent"] is True
    changed = charter()
    changed["protocol"]["metric"] = "relaxed metric"
    with pytest.raises(ledger.CheckpointConflict, match="frozen"):
        ledger.start(tmp_path, changed)
    assert ledger.resume(tmp_path)["head_sha256"] == first["head_sha256"]


def test_snapshots_restore_deleted_original_and_retries_use_original_receipt(tmp_path):
    source, state = tmp_path / "source", tmp_path / "state"
    spec = artifact(source / "result.bin", b"original result\x00\xff")
    head = ledger.start(state, charter())["head_sha256"]
    req = request(head, artifacts=[spec])
    saved = ledger.checkpoint(state, req, artifact_root=source)
    (source / "result.bin").write_bytes(b"new unreviewed content")
    assert ledger.checkpoint(state, req, artifact_root=source)["idempotent"] is True
    later = ledger.checkpoint(state, request(saved["head_sha256"], key="step-2"), artifact_root=source)
    retry = ledger.checkpoint(state, req, artifact_root=source)
    assert retry["record_sha256"] == saved["record_sha256"]
    assert retry["head_sha256"] == later["head_sha256"]
    (source / "result.bin").unlink()
    recovered = source / "recovered.bin"
    ledger.restore_artifact(state, spec["sha256"], recovered)
    assert recovered.read_bytes() == b"original result\x00\xff"
    with pytest.raises(FileExistsError):
        ledger.restore_artifact(state, spec["sha256"], recovered)


def test_conflicting_request_id_and_stale_cas_leave_history_unchanged(tmp_path):
    head = ledger.start(tmp_path, charter())["head_sha256"]
    req = request(head)
    saved = ledger.checkpoint(tmp_path, req, artifact_root=tmp_path)
    conflict = copy.deepcopy(req)
    conflict["last_completed"] = "Changed claim"
    with pytest.raises(ledger.CheckpointConflict, match="different content"):
        ledger.checkpoint(tmp_path, conflict, artifact_root=tmp_path)
    with pytest.raises(ledger.CheckpointConflict, match="stale"):
        ledger.checkpoint(tmp_path, request(head, key="racing-writer"), artifact_root=tmp_path)
    assert ledger.resume(tmp_path)["head_sha256"] == saved["head_sha256"]


def test_artifact_mutation_before_checkpoint_rolls_back_every_snapshot(tmp_path):
    source, state = tmp_path / "source", tmp_path / "state"
    first = artifact(source / "first.txt", b"first")
    second = artifact(source / "second.txt", b"second")
    head = ledger.start(state, charter())["head_sha256"]
    (source / "second.txt").write_bytes(b"changed")
    with pytest.raises(ledger.CheckpointConflict, match="artifact changed"):
        ledger.checkpoint(state, request(head, artifacts=[first, second]), artifact_root=source)
    assert ledger.resume(state)["head_sequence"] == 0
    with sqlite3.connect(state / "investigation.sqlite3") as conn:
        assert conn.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0] == 0


@pytest.mark.parametrize("path", ["../escape.txt", "/absolute", "a/../escape", "a\\escape", "a//b", "C:drive", "trailing.", ".", "NUL.txt", "line\nbreak"])
def test_artifact_path_traversal_and_nonportable_paths_are_rejected(tmp_path, path):
    head = ledger.start(tmp_path, charter())["head_sha256"]
    with pytest.raises(ValueError, match="path"):
        ledger.checkpoint(tmp_path, request(head, artifacts=[{"path": path, "sha256": "a" * 64}]), artifact_root=tmp_path)
    assert ledger.resume(tmp_path)["head_sequence"] == 0


def test_symlink_artifact_refused(tmp_path):
    target = tmp_path / "target.txt"
    target.write_bytes(b"outside")
    link = tmp_path / "link.txt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("this Windows account cannot create test symlinks")
    head = ledger.start(tmp_path / "state", charter())["head_sha256"]
    with pytest.raises(ValueError, match="symlink"):
        ledger.checkpoint(tmp_path / "state", request(head, artifacts=[{"path": "link.txt", "sha256": hashlib.sha256(b"outside").hexdigest()}]), artifact_root=tmp_path)


def test_failed_and_aborted_commands_remain_visible_with_unfinished_attempts(tmp_path):
    head = ledger.start(tmp_path, charter())["head_sha256"]
    head = ledger.checkpoint(tmp_path, request(head, commands=[command()]), artifact_root=tmp_path)["head_sha256"]
    pending = ledger.resume(tmp_path)
    assert pending["unfinished_attempt_ids"] == ["attempt-1"]
    assert pending["process_liveness"] == "UNKNOWN"
    failed = request(head, key="failed", commands=[command("FAILED", 7)])
    failed["status"] = "FAILED"
    head = ledger.checkpoint(tmp_path, failed, artifact_root=tmp_path)["head_sha256"]
    new = command()
    new["attempt_id"] = "attempt-2"
    aborted = {**new, "outcome": "ABORTED", "result": "Interrupted before producing a result"}
    ledger.checkpoint(tmp_path, request(head, key="aborted", commands=[new, aborted]), artifact_root=tmp_path)
    assert [r["outcome"] for r in ledger.resume(tmp_path)["attempts"]] == ["FAILED", "ABORTED"]
    with pytest.raises(ValueError, match="terminal"):
        ledger.checkpoint(tmp_path, request(ledger.resume(tmp_path)["head_sha256"], key="rewrite", commands=[command("PASSED", 0)]), artifact_root=tmp_path)


def _mutate(path, table, operation, sql):
    name = f"{table}_no_{operation.lower()}"
    with sqlite3.connect(path / "investigation.sqlite3") as conn:
        trigger = conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (name,)).fetchone()[0]
        conn.execute(f"DROP TRIGGER {name}")
        conn.execute(sql)
        conn.execute(trigger)


@pytest.mark.parametrize("damage", ["blob", "missing-blob", "record", "missing-guard", "lost-charter"])
def test_corrupt_state_cannot_resume_append_or_reinitialize(tmp_path, damage):
    source, state = tmp_path / "source", tmp_path / "state"
    spec = artifact(source / "result.bin", b"retained")
    head = ledger.start(state, charter())["head_sha256"]
    saved = ledger.checkpoint(state, request(head, artifacts=[spec]), artifact_root=source)
    if damage == "blob":
        _mutate(state, "artifacts", "UPDATE", "UPDATE artifacts SET content=X'00'")
    elif damage == "missing-blob":
        _mutate(state, "artifacts", "DELETE", "DELETE FROM artifacts")
    elif damage == "record":
        _mutate(state, "events", "UPDATE", "UPDATE events SET body=replace(body,'Saved the bounded result','Invented result') WHERE seq=1")
    elif damage == "lost-charter":
        _mutate(state, "events", "DELETE", "DELETE FROM events")
    else:
        with sqlite3.connect(state / "investigation.sqlite3") as conn:
            conn.execute("DROP TRIGGER events_no_update")
    with pytest.raises(ledger.CheckpointCorruption):
        ledger.resume(state)
    with pytest.raises(ledger.CheckpointCorruption):
        ledger.checkpoint(state, request(saved["head_sha256"], key="cannot-accept"), artifact_root=source)
    with pytest.raises(ledger.CheckpointCorruption):
        ledger.start(state, charter())


def test_external_head_anchor_detects_otherwise_valid_tail_rollback(tmp_path):
    first = ledger.start(tmp_path, charter())
    latest = ledger.checkpoint(tmp_path, request(first["head_sha256"]), artifact_root=tmp_path)
    _mutate(tmp_path, "events", "DELETE", "DELETE FROM events WHERE seq=1")
    with pytest.raises(ledger.CheckpointConflict, match="external anchor"):
        ledger.resume(tmp_path, expected_head_sha256=latest["head_sha256"])
    with pytest.raises(ledger.CheckpointConflict, match="baseline"):
        ledger.resume(tmp_path, expected_baseline_sha="9" * 40)


def test_concurrent_first_open_and_same_request_have_one_committed_identity(tmp_path):
    with ThreadPoolExecutor(max_workers=8) as pool:
        first = list(pool.map(lambda _: ledger.start(tmp_path, charter()), range(8)))
    assert len({r["head_sha256"] for r in first}) == 1
    req = request(first[0]["head_sha256"])
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: ledger.checkpoint(tmp_path, req, artifact_root=tmp_path), range(8)))
    assert sum(not row["idempotent"] for row in results) == 1
    assert ledger.resume(tmp_path)["head_sequence"] == 1


_CHILD = """
import json, os, sys
from pathlib import Path
from gym.services import investigation_checkpoint as m
root, source, payload, mode = sys.argv[1:]
request = json.loads(Path(payload).read_text())
original = m._append
def interrupt(conn, record, request_id):
    if mode == 'before-append':
        os._exit(73)
    answer = original(conn, record, request_id)
    if mode == 'after-append':
        os._exit(73)
    return answer
m._append = interrupt
try:
    m.checkpoint(root, request, artifact_root=source)
except m.CheckpointConflict:
    sys.exit(2)
if mode == 'after-commit':
    os._exit(73)
"""


@pytest.mark.parametrize("boundary", ["before-append", "after-append", "after-commit"])
def test_actual_process_death_and_restart_preserve_atomicity_and_retry_identity(tmp_path, boundary):
    source, state = tmp_path / "source", tmp_path / "state"
    spec = artifact(source / "result.bin", b"interruption evidence")
    head = ledger.start(state, charter())["head_sha256"]
    req = request(head, artifacts=[spec])
    payload = tmp_path / "request.json"
    payload.write_text(json.dumps(req))
    child = subprocess.run([sys.executable, "-c", _CHILD, str(state), str(source), str(payload), boundary], timeout=20, capture_output=True, text=True)
    assert child.returncode == 73, child.stderr
    before_retry = ledger.resume(state)
    assert before_retry["head_sequence"] == (1 if boundary == "after-commit" else 0)
    retry = ledger.checkpoint(state, req, artifact_root=source)
    assert retry["idempotent"] is (boundary == "after-commit")
    assert ledger.resume(state)["head_sequence"] == 1
    restored = tmp_path / "recovered.bin"
    ledger.restore_artifact(state, spec["sha256"], restored)
    assert restored.read_bytes() == b"interruption evidence"


def test_competing_processes_cannot_both_advance_same_head(tmp_path):
    state = tmp_path / "state"
    head = ledger.start(state, charter())["head_sha256"]
    children = []
    for key in ("writer-1", "writer-2"):
        payload = tmp_path / f"{key}.json"
        payload.write_text(json.dumps(request(head, key=key)))
        children.append(subprocess.Popen([sys.executable, "-c", _CHILD, str(state), str(tmp_path), str(payload), "normal"], stdout=subprocess.PIPE, stderr=subprocess.PIPE))
    for child in children:
        child.communicate(timeout=20)
    assert sorted(child.returncode for child in children) == [0, 2]
    assert ledger.resume(state)["head_sequence"] == 1


def test_verified_export_is_self_contained_and_never_grants_authority(tmp_path):
    source, state = tmp_path / "source", tmp_path / "state"
    spec = artifact(source / "result.bin", b"portable retained evidence")
    head = ledger.start(state, charter())["head_sha256"]
    req = request(head, artifacts=[spec])
    req["dimensions"].update(implementation="PASSED", tests="PASSED", review="UNKNOWN", authority="BLOCKED")
    saved = ledger.checkpoint(state, req, artifact_root=source)
    destination = tmp_path / "export"
    receipt = ledger.export(state, destination, expected_head_sha256=saved["head_sha256"])
    assert receipt["durable_upload_verified"] is False
    assert receipt["database_sha256"] == hashlib.sha256((destination / "investigation.sqlite3").read_bytes()).hexdigest()
    restored = ledger.resume(destination, expected_baseline_sha=charter()["baseline_sha"], expected_head_sha256=saved["head_sha256"])
    assert restored["history"] == ledger.resume(state)["history"]
    assert restored["funded_authority"] is False and restored["independent_custody"] is False
    assert restored["latest"]["request"]["dimensions"]["review"] == "UNKNOWN"
    (source / "result.bin").unlink()
    ledger.restore_artifact(destination, spec["sha256"], tmp_path / "restored.bin")
    assert (tmp_path / "restored.bin").read_bytes() == b"portable retained evidence"
    with pytest.raises(FileExistsError):
        ledger.export(state, destination)


def test_failed_export_is_not_accepted_and_cannot_overwrite_partial_destination(tmp_path, monkeypatch):
    state = tmp_path / "state"
    ledger.start(state, charter())
    def interrupted(*_):
        raise OSError("simulated loss before final receipt")
    monkeypatch.setattr(ledger, "write_text", interrupted)
    destination = tmp_path / "incomplete"
    with pytest.raises(OSError, match="simulated loss"):
        ledger.export(state, destination)
    with pytest.raises(FileExistsError):
        ledger.export(state, destination)
    assert ledger.resume(state)["head_sequence"] == 0


def test_invalid_commands_dimensions_and_nonfinite_protocol_are_refused(tmp_path):
    bad = charter()
    bad["protocol"]["threshold"] = float("nan")
    with pytest.raises(ValueError):
        ledger.start(tmp_path, bad)
    head = ledger.start(tmp_path, charter())["head_sha256"]
    req = request(head, commands=[command("PASSED", 0)])
    with pytest.raises(ValueError, match="register"):
        ledger.checkpoint(tmp_path, req, artifact_root=tmp_path)
    req = request(head)
    req["dimensions"].pop("authority")
    with pytest.raises(ValueError, match="six qualification"):
        ledger.checkpoint(tmp_path, req, artifact_root=tmp_path)
    req = request(head, commands=[command("PASSED", 2)])
    with pytest.raises(ValueError, match="disagree"):
        ledger.checkpoint(tmp_path, req, artifact_root=tmp_path)
    assert ledger.resume(tmp_path)["head_sequence"] == 0


def test_frozen_protocol_distinguishes_boolean_and_numeric_values(tmp_path):
    original = charter()
    original["protocol"]["enabled"] = False
    head = ledger.start(tmp_path, original)["head_sha256"]
    changed = copy.deepcopy(original)
    changed["protocol"]["enabled"] = 0
    with pytest.raises(ledger.CheckpointConflict, match="frozen"):
        ledger.start(tmp_path, changed)
    assert ledger.resume(tmp_path)["head_sha256"] == head


@pytest.mark.parametrize("field,value", [("status", []), ("status", True), ("dimensions", {"implementation": []})])
def test_invalid_status_shapes_are_validation_errors(tmp_path, field, value):
    head = ledger.start(tmp_path, charter())["head_sha256"]
    req = request(head)
    req[field] = value
    with pytest.raises(ValueError):
        ledger.checkpoint(tmp_path, req, artifact_root=tmp_path)
    assert ledger.resume(tmp_path)["head_sequence"] == 0


@pytest.mark.parametrize("missing", ["implementation", "tests", "review", "artifact", "unfinished"])
def test_scoped_acceptance_requires_review_evidence_and_no_unfinished_attempts(tmp_path, missing):
    source, state = tmp_path / "source", tmp_path / "state"
    spec = artifact(source / "review.txt", b"Synthetic independent review receipt")
    head = ledger.start(state, charter())["head_sha256"]
    if missing == "unfinished":
        head = ledger.checkpoint(state, request(head, key="begin", commands=[command()]), artifact_root=source)["head_sha256"]
    req = request(head, artifacts=[spec])
    req["status"] = "ACCEPTED_SCOPED"
    req["dimensions"].update(implementation="PASSED", tests="PASSED", review="PASSED")
    if missing in ("implementation", "tests", "review"):
        req["dimensions"][missing] = "UNKNOWN"
    if missing == "artifact":
        req["artifacts"] = []
    with pytest.raises(ValueError, match="scoped acceptance requires"):
        ledger.checkpoint(state, req, artifact_root=source)
    assert ledger.resume(state)["head_sha256"] == head


def test_scoped_acceptance_stays_separate_from_host_and_financial_authority(tmp_path):
    source, state = tmp_path / "source", tmp_path / "state"
    spec = artifact(source / "review.txt", b"Synthetic local review evidence")
    head = ledger.start(state, charter())["head_sha256"]
    req = request(head, artifacts=[spec])
    req["status"] = "ACCEPTED_SCOPED"
    req["dimensions"].update(implementation="PASSED", tests="PASSED", review="PASSED")
    accepted = ledger.checkpoint(state, req, artifact_root=source)
    assert accepted["funded_authority"] is False
    assert accepted["qualification_statuses_are_self_reported"] is True
    later = ledger.checkpoint(state, request(accepted["head_sha256"], key="new-work", commands=[command()]), artifact_root=source)
    # A later open attempt does not rewrite a previously accepted local scope.
    resumed = ledger.resume(state, expected_head_sha256=later["head_sha256"])
    assert resumed["history"][1]["request"]["status"] == "ACCEPTED_SCOPED"
    assert resumed["history"][1]["request"]["dimensions"]["host"] == "UNKNOWN"
    assert resumed["unfinished_attempt_ids"] == ["attempt-1"]
