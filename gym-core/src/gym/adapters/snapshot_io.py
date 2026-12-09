"""Read-only SQLite snapshot and append-only record readers."""
import json
import math
from contextlib import contextmanager
from pathlib import Path


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate journal object key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"nonfinite journal constant: {value}")


def _finite_float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("journal number is outside finite float range")
    return result


def _validate_depth(obj):
    pending = [(obj, 1)]
    while pending:
        value, depth = pending.pop()
        if isinstance(value, (dict, list)):
            if depth > 64:
                raise ValueError("journal nesting exceeds 64 containers")
            children = value.values() if isinstance(value, dict) else value
            pending.extend((child, depth + 1) for child in children if isinstance(child, (dict, list)))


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
                obj = json.loads(line.decode("utf-8"), object_pairs_hook=_unique_object,
                                 parse_constant=_reject_constant, parse_float=_finite_float)
                _validate_depth(obj)
            except (ValueError, RecursionError):
                corrupt += 1
                continue
            if isinstance(obj, dict):
                rows.append(obj)
            else:
                corrupt += 1
    return rows, corrupt


@contextmanager
def readonly_snapshot(con):
    """Hold one read transaction across the complete decision."""
    con.execute("BEGIN DEFERRED")
    try:
        yield con
    finally:
        if con.in_transaction:
            con.rollback()
