"""Record commands before execution and retain their exact output bytes."""

import gzip
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

WORKER = Path(__file__).resolve().parent
ROOT = WORKER.parents[5]


def main():
    name, command = sys.argv[1], sys.argv[2:]
    paths = [ROOT / "gym-core" / path for path in (
        "src/gym/services/thesis_lifecycle.py", "src/gym/services/thesis_lifecycle_state.py",
        "tests/test_thesis_lifecycle.py")]
    receipt_path = WORKER / (name + ".json")
    if receipt_path.exists():
        raise ValueError("use a new receipt name; earlier execution evidence is immutable")
    receipt = {
        "status": "STARTED", "command": command, "cwd": str(ROOT / "gym-core"),
        "PYTHONPATH": str(ROOT / "gym-core/src"), "started_utc": datetime.now(UTC).isoformat(),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths},
    }
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    checkpoint = WORKER / "checkpoint.json"
    state = json.loads(checkpoint.read_text())
    state.update(last_command=receipt_path.name, last_command_status="STARTED")
    checkpoint.write_text(json.dumps(state, indent=2) + "\n")
    log_path = WORKER / (name + ".log")
    with log_path.open("wb") as output:
        result = subprocess.run(command, cwd=ROOT / "gym-core", env={**os.environ, "PYTHONPATH": receipt["PYTHONPATH"]},
                                stdout=output, stderr=subprocess.STDOUT, check=False)
    data = log_path.read_bytes()
    compressed = WORKER / (name + ".log.gz")
    compressed.write_bytes(gzip.compress(data, mtime=0))
    log_path.unlink()
    receipt.update(status="COMPLETE", exit_code=result.returncode, completed_utc=datetime.now(UTC).isoformat(),
                   log=compressed.name, encoding="gzip; SHA-256 refers to original decompressed bytes",
                   log_sha256=hashlib.sha256(data).hexdigest())
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    state.update(last_command_status="COMPLETE", last_command_exit_code=result.returncode)
    checkpoint.write_text(json.dumps(state, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "head", "command", "exit_code", "log_sha256")}, indent=2))
    print(data.decode()[-6000:])
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
