"""Adversarial controls for the independent retained-evidence verifier."""
import gzip
import hashlib
import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("independent_rl_recovery_review", HERE / "review_evidence.py")
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)


@pytest.mark.parametrize("damage", ["reported-utility", "training-cash"])
def test_internal_math_mutation_is_rejected_even_when_outer_hash_is_updated(tmp_path, damage):
    source = HERE.parent / "rl-challenger"
    shutil.copyfile(source / "protocol.json", tmp_path / "protocol.json")
    receipt = json.loads((source / "registered-run-receipt.json").read_text())
    result = json.loads(gzip.decompress((source / "registered-result.json.gz").read_bytes()))
    if damage == "reported-utility":
        result["episode_policy_records"][0]["utility"] += 1
    else:
        result["training_runs"][0]["observations"][0]["next"][2] += 1
    raw = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    compressed = gzip.compress(raw, mtime=0)
    receipt.update(compressed_sha256=hashlib.sha256(compressed).hexdigest(),
                   uncompressed_sha256=hashlib.sha256(raw).hexdigest(),
                   compressed_bytes=len(compressed), uncompressed_bytes=len(raw))
    (tmp_path / "registered-result.json.gz").write_bytes(compressed)
    (tmp_path / "registered-run-receipt.json").write_text(json.dumps(receipt))
    with pytest.raises(AssertionError):
        review.review_rl(tmp_path)


def test_valid_prefix_rollback_is_rejected_by_independent_external_anchor(tmp_path):
    source = HERE.parent / "recovery-evaluation/drill"
    shutil.copytree(source, tmp_path / "drill")
    with sqlite3.connect(tmp_path / "drill/export/investigation.sqlite3") as connection:
        guards = dict(connection.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger'"))
        connection.execute("DROP TRIGGER events_no_delete")
        connection.execute("DROP TRIGGER artifacts_no_delete")
        connection.execute("DELETE FROM events WHERE seq=2")
        # A true valid-prefix rollback removes the tail's snapshots and restores
        # schema guards; the external anchor must still detect it.
        connection.execute("DELETE FROM artifacts")
        connection.execute(guards["events_no_delete"])
        connection.execute(guards["artifacts_no_delete"])
    with pytest.raises(AssertionError, match="external head anchor mismatch"):
        review.review_recovery(tmp_path)


def test_optimized_python_cannot_publish_an_unchecked_review(tmp_path):
    output = tmp_path / "must-not-exist.json"
    process = subprocess.run([sys.executable, "-O", str(HERE / "review_evidence.py"), "--output", str(output)],
                             check=False, capture_output=True, text=True, timeout=10)
    assert process.returncode != 0
    assert "require Python assertions enabled" in process.stderr
    assert not output.exists()
