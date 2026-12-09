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
    receipt = {"status": "STARTED", "command": command, "cwd": str(ROOT / "gym-core"),
               "PYTHONPATH": environment["PYTHONPATH"], "started_utc": datetime.now(UTC).isoformat(),
               "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "worktree_status": tracked, "log": name + ".log"}
    path = WORKER / (name + ".json")
    path.write_text(json.dumps(receipt, indent=2) + "\n")
    with (WORKER / receipt["log"]).open("w") as output:
        result = subprocess.run(command, cwd=ROOT / "gym-core", env=environment, stdout=output, stderr=subprocess.STDOUT)
    data = (WORKER / receipt["log"]).read_bytes()
    receipt.update(status="COMPLETE", exit_code=result.returncode,
                   completed_utc=datetime.now(UTC).isoformat(), log_sha256=hashlib.sha256(data).hexdigest())
    path.write_text(json.dumps(receipt, indent=2) + "\n")
    checkpoint = WORKER / "checkpoint.json"
    state = json.loads(checkpoint.read_text())
    state.update(last_command_receipt=path.name, last_command_exit_code=result.returncode)
    checkpoint.write_text(json.dumps(state, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
    print(data.decode()[-6000:])
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
