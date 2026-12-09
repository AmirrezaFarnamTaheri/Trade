"""Journal reader integrity, physical line boundaries and corruption recovery."""

import json

import pytest

from gym.adapters.snapshot_io import read_jsonl_records


@pytest.mark.parametrize("bad", [
    b'{"evidence":"\xff"}',
    b'{"value":NaN}',
    b'{"value":Infinity}',
    b'{"value":1e309}',
    b'{"value":1,"value":2}',
    b'{"nested":{"value":1,"value":2}}',
    b'{"value":' + b'9' * 5000 + b'}',
    b'{"value":' + b'[' * 1500 + b'0' + b']' * 1500 + b'}',
], ids=["invalid-utf8", "nan", "infinity", "float-overflow", "duplicate-key",
        "nested-duplicate-key", "oversized-integer", "deep-nesting"])
def test_invalid_record_does_not_hide_following_valid_record(tmp_path, bad):
    path = tmp_path / "journal.jsonl"
    path.write_bytes(bad + b'\n{"slot":2}\n')
    assert read_jsonl_records(path) == ([{"slot": 2}], 1)


@pytest.mark.parametrize("separator", ["\u0085", "\u2028", "\u2029"])
def test_unicode_inside_json_strings_is_not_a_physical_line_break(tmp_path, separator):
    path = tmp_path / "journal.jsonl"
    row = {"evidence": "before" + separator + "after"}
    path.write_bytes((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
    assert read_jsonl_records(path) == ([row], 0)


def test_crlf_blank_lines_and_final_record_without_newline(tmp_path):
    path = tmp_path / "journal.jsonl"
    path.write_bytes(b'{"slot":1}\r\n\r\n{"slot":2}')
    assert read_jsonl_records(path) == ([{"slot": 1}, {"slot": 2}], 0)
