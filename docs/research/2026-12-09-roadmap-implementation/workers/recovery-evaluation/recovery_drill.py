"""Create a bounded interruption/export receipt, then erase the original store."""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from gym.services import investigation_checkpoint as ledger


def crash_child(state, source, payload):
    original = ledger._append

    def interrupted(*args):
        original(*args)
        os._exit(73)

    ledger._append = interrupted
    ledger.checkpoint(state, json.loads(Path(payload).read_text()), artifact_root=source)


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    repo = Path(__file__).resolve().parents[5]
    source_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    state, source = output / "state", output / "working"
    source.mkdir()
    content = b"Synthetic negative result retained after process interruption.\n"
    (source / "result.txt").write_bytes(content)
    content_hash = hashlib.sha256(content).hexdigest()
    charter = {"initiative_id": "W08", "run_id": "independent-interruption-drill", "actor": "recovery-worker",
               "baseline_sha": source_sha, "branch": "rnd/recovery-evaluation-2026-12-09",
               "purpose": "Recover an interrupted delegated investigation without losing its negative result",
               "protocol": {"expected_child_exit": 73, "expected_snapshot_sha256": content_hash,
                            "stop": "any chain, snapshot, attempt or externally anchored identity mismatch"},
               "acceptance_criteria": ["Interrupted SQLite transaction leaves the prior head intact",
                                       "Export survives deleting the original store and source", "Separate interpreter reconstructs all evidence"]}
    first = ledger.start(state, charter)
    payload_path = output / "interrupted-request.json"
    child_args = [sys.executable, str(Path(__file__).resolve()), "--crash-child", str(state), str(source), str(payload_path)]
    command = {"attempt_id": "crash-1", "command": shlex.join(child_args), "outcome": "STARTED",
               "exit_code": None, "result": "Registered before launching the synthetic process interruption"}
    request = {"request_id": "register-attempt", "expected_previous_sha256": first["head_sha256"],
               "actor": "recovery-worker", "head_sha": source_sha, "status": "IN_PROGRESS",
               "last_completed": "Frozen protocol and expected result bytes", "next_action": "Launch the registered interruption process",
               "dimensions": {key: "UNKNOWN" for key in ("implementation", "tests", "review", "ci", "host", "authority")},
               "artifacts": [], "commands": [command], "open_questions": ["Actual durable remote readback remains external"], "blockers": []}
    registered = ledger.checkpoint(state, request, artifact_root=source)
    terminal = {**request, "request_id": "retain-failure", "expected_previous_sha256": registered["head_sha256"],
                "status": "FAILED", "last_completed": "Observed controlled process termination",
                "next_action": "Independently reconstruct the exported record and artifact",
                "artifacts": [{"path": "result.txt", "sha256": content_hash}],
                "commands": [{**command, "outcome": "FAILED", "exit_code": 73, "result": "Observed synthetic termination at the pre-commit boundary"}]}
    payload_path.write_text(json.dumps(terminal, indent=2) + "\n")
    child = subprocess.run(child_args, check=False, capture_output=True, text=True, timeout=20)
    assert child.returncode == 73, child.stderr
    after_crash = ledger.resume(state, expected_head_sha256=registered["head_sha256"])
    assert after_crash["unfinished_attempt_ids"] == ["crash-1"]
    committed = ledger.checkpoint(state, terminal, artifact_root=source)
    assert ledger.checkpoint(state, terminal, artifact_root=source)["idempotent"] is True
    exported = ledger.export(state, output / "export", expected_head_sha256=committed["head_sha256"])
    shutil.rmtree(state)
    shutil.rmtree(source)
    resumed = ledger.resume(output / "export", expected_baseline_sha=source_sha, expected_head_sha256=committed["head_sha256"])
    assert resumed["unfinished_attempt_ids"] == []
    ledger.restore_artifact(output / "export", content_hash, output / "restored-result.txt")
    assert (output / "restored-result.txt").read_bytes() == content
    independent = subprocess.run([sys.executable, str(Path(__file__).with_name("verify_store.py")),
                                  str(output / "export" / "investigation.sqlite3"), committed["head_sha256"]],
                                 check=False, capture_output=True, text=True, timeout=20)
    assert independent.returncode == 0, independent.stderr
    receipt = {"source_commit": source_sha, "interrupted_process_exit": child.returncode,
               "head_before_interrupt": registered["head_sha256"], "head_after_interrupt": after_crash["head_sha256"],
               "final_head": committed["head_sha256"], "original_store_and_working_files_deleted": True,
               "restored_artifact_sha256": content_hash, "idempotent_retry": True,
               "export": exported, "independent_reconstruction": json.loads(independent.stdout),
               "scope": "Synthetic local interruption and recovery only; no human review, durable remote receipt, holdout custody, host qualification or financial authority implied."}
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "--crash-child":
        crash_child(*sys.argv[2:])
    else:
        run(Path(sys.argv[1]).resolve())
