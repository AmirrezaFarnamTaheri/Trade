"""Read-only SQLite snapshot and append-only record readers."""
import json
from contextlib import contextmanager
from pathlib import Path


def read_jsonl_records(journal_path: Path) -> tuple[list[dict], int]:
    """Read valid JSONL dict records, counting any torn or corrupt lines instead of crashing."""
    if not journal_path.is_file():
        return [], 0
    rows: list[dict] = []
    corrupt = 0
    for ln in journal_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except json.JSONDecodeError:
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
