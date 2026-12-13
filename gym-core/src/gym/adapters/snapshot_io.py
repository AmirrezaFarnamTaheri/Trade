"""Read-only SQLite snapshot and append-only record readers."""
import json
from contextlib import contextmanager
from pathlib import Path

from ..domain.model import strict_loads


def _validate_depth(obj):
    pending = [(obj, 1)]
    while pending:
        value, depth = pending.pop()
        if isinstance(value, (dict, list)):
            if depth > 64:
                raise ValueError("journal nesting exceeds 64 containers")
            children = value.values() if isinstance(value, dict) else value
            pending.extend((child, depth + 1) for child in children if isinstance(child, (dict, list)))


def _parse_record(text):
    obj = strict_loads(text, "journal JSON")
    if type(obj) is not dict:
        raise ValueError("journal record must be a JSON object")
    _validate_depth(obj)
    return obj


def encode_jsonl_record(record: dict) -> str:
    """Validate the serialized object before any journal mutation."""
    line = json.dumps(record, sort_keys=True, allow_nan=False)
    _parse_record(line)
    return line


def read_jsonl_records(journal_path: Path) -> tuple[list[dict], int]:
    """Read valid JSONL dict records, counting any torn or corrupt lines instead of crashing."""
    if not journal_path.is_file():
        return [], 0
    rows: list[dict] = []
    corrupt = 0
    with journal_path.open("rb") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                rows.append(_parse_record(line.decode("utf-8")))
            except (ValueError, RecursionError):
                corrupt += 1
    return rows, corrupt


def read_legacy_jsonl(path: Path) -> list:
    """Preserve legacy forward-journal parsing: malformed records fail the read."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


@contextmanager
def readonly_snapshot(con):
    """Hold one read transaction across the complete decision."""
    con.execute("BEGIN DEFERRED")
    try:
        yield con
    finally:
        if con.in_transaction:
            con.rollback()
