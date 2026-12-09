"""Invalid forward evidence cannot mutate existing journal or receipt files."""

import pytest

from gym.adapters.snapshot_io import read_jsonl_records
from gym.services.forward.io_utils import append_jsonl_locked, write_json_atomic


def deep_value():
    value = 0
    for _ in range(65):
        value = [value]
    return value


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), deep_value(), object()],
                         ids=["nan", "inf", "negative-inf", "deep", "not-json"])
def test_rejected_record_cannot_modify_existing_journal(tmp_path, value):
    path = tmp_path / "journal.jsonl"
    initial = b'{"slot_key":"a"}'
    path.write_bytes(initial)
    with pytest.raises((ValueError, TypeError)):
        append_jsonl_locked(path, {"slot_key": "b", "value": value})
    assert path.read_bytes() == initial


def test_invalid_atomic_json_cannot_replace_previous_receipt(tmp_path):
    path = tmp_path / "receipt.json"
    path.write_bytes(b'{"value":1}')
    with pytest.raises(ValueError):
        write_json_atomic(path, {"value": float("nan")})
    assert path.read_bytes() == b'{"value":1}'


def test_valid_append_remains_readable_and_deduplicated(tmp_path):
    path = tmp_path / "journal.jsonl"
    path.write_bytes(b'{"slot_key":"a"}')
    row = {"slot_key": "b", "value": 1.25, "text": "before\u2028after"}
    assert append_jsonl_locked(path, row)
    assert not append_jsonl_locked(path, row)
    assert read_jsonl_records(path) == ([{"slot_key": "a"}, row], 0)
