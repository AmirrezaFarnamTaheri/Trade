"""Kill selected safety mutations against the live Python risk and execution tests."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
CASES = [
    ("risk/guards.py", "_STOP_SEVERITY[next_mode] >", "_STOP_SEVERITY[next_mode] <"),
    ("risk/guards.py", "if lease.is_expired(now):", "if not lease.is_expired(now):"),
    ("risk/guards.py", "if self.lease.is_expired(now):", "if not self.lease.is_expired(now):"),
    ("risk/guards.py", "if realized_loss_quote >=", "if False and realized_loss_quote >="),
    ("risk/guards.py", "if self.epoch < min_epoch:", "if False:"),
    ("risk/guards.py", "if not hmac.compare_digest(", "if hmac.compare_digest("),
    ("risk/guards.py", "if self.head_sha256 !=", "if self.head_sha256 =="),
    ("risk/guards.py", "if now_ms - self.signed_at_ms >", "if False and now_ms - self.signed_at_ms >"),
    ("execution/order_state.py", "if prior_digest != digest:", "if False:"),
]


def check():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(CORE / "src/gym", root / "gym", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(CORE / "tests/test_execution_and_risk_guards.py", root / "test_guards.py")
        for file, old, new in [("risk/guards.py", "", ""), *CASES]:
            path = root / "gym" / file
            original = path.read_text(encoding="utf-8")
            if old and original.count(old) != 1:
                raise ValueError(f"Stale mutation: {old}")
            path.write_text(original.replace(old, new), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", "-m", "pytest", "-q", "test_guards.py"],
                env={**os.environ, "PYTHONPATH": tmp}, cwd=root, capture_output=True, text=True,
            )
            if result.returncode != int(bool(old)) or (old and "FAILED test_guards.py::" not in result.stdout):
                raise RuntimeError(f"Unexpected result for {old!r}: {result.stdout} {result.stderr}")
            path.write_text(original, encoding="utf-8")
            print("Verified", old or "baseline")


if __name__ == "__main__":
    check()
