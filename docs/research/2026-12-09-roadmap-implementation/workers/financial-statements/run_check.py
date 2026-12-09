"""Record STARTED before a subprocess and COMPLETE only after its exit.

Run from the worktree root; arguments after the receipt name are a command.
No environment values other than explicit source and temp locations are saved.
"""
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

WORKER = Path(__file__).resolve().parent
ROOT = WORKER.parents[4]


def main():
    name, command = sys.argv[1], sys.argv[2:]
    environment = {**os.environ, "PYTHONPATH": str(ROOT / "gym-core/src")}
    tracked = subprocess.check_output(["git", "status", "--short"], cwd=ROOT, text=True)
    sources = sorted((ROOT / "gym-core/src/gym").glob("*/financial_statement*.py"))
    sources += [ROOT / "gym-core/src/gym/adapters/financial_xml.py"]
    sources += sorted((ROOT / "gym-core/tests").glob("test_financial_statement*.py"))
    sources += sorted((ROOT / "gym-core/tests/fixtures/financial_statements").glob("*"))
    hashes = {str(source.relative_to(ROOT)): hashlib.sha256(source.read_bytes()).hexdigest() for source in sources}
    receipt = {"status": "STARTED", "command": command, "cwd": str(ROOT / "gym-core"),
               "PYTHONPATH": environment["PYTHONPATH"], "started_utc": datetime.now(UTC).isoformat(),
               "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "worktree_status": tracked, "log": name + ".log", "source_sha256": hashes,
               "source_manifest_sha256": hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()}
    path = WORKER / (name + ".json")
    path.write_text(json.dumps(receipt, indent=2) + "\n")
    checkpoint = WORKER / "checkpoint.json"
    state = json.loads(checkpoint.read_text())
    state.update(last_command_receipt=path.name, last_command_status="STARTED", last_command_exit_code=None)
    checkpoint.write_text(json.dumps(state, indent=2) + "\n")
    with (WORKER / receipt["log"]).open("w") as output:
        result = subprocess.run(command, cwd=ROOT / "gym-core", env=environment, stdout=output, stderr=subprocess.STDOUT)
    data = (WORKER / receipt["log"]).read_bytes()
    receipt.update(status="COMPLETE", exit_code=result.returncode,
                   completed_utc=datetime.now(UTC).isoformat(), log_sha256=hashlib.sha256(data).hexdigest())
    path.write_text(json.dumps(receipt, indent=2) + "\n")
    state = json.loads(checkpoint.read_text())
    state.update(last_command_receipt=path.name, last_command_status="COMPLETE", last_command_exit_code=result.returncode)
    checkpoint.write_text(json.dumps(state, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "command", "head", "exit_code", "log_sha256", "source_manifest_sha256")}, indent=2))
    print(data.decode()[-6000:])
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
