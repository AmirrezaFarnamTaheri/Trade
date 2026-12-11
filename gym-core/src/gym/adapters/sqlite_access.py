"""Literal-path, non-creating SQLite inspection shared by runtime readers."""

import sqlite3
from contextlib import closing
from pathlib import Path


def readonly_uri(path: Path, *, immutable: bool = False) -> str:
    """Encode a filesystem path, not caller-supplied SQLite URI options.

    Immutable mode is only for independently verified quiescent snapshots.
    Normal inspection must see committed WAL frames from a live owner.
    """
    return Path(path).absolute().as_uri() + ("?mode=ro&immutable=1" if immutable else "?mode=ro")


def open_readonly_sqlite(path: Path, *, timeout: float = 5.0,
                         isolation_level: str | None = "", immutable: bool = False) -> sqlite3.Connection:
    """Open an existing file without allowing creation or financial mutations."""
    return sqlite3.connect(readonly_uri(path, immutable=immutable), uri=True,
                           timeout=timeout, isolation_level=isolation_level)


def open_existing_writable_sqlite(path: Path, *, timeout: float = 5.0,
                                  isolation_level: str | None = "") -> sqlite3.Connection:
    """Open for an explicit mutation, but never recreate a missing journal."""
    return sqlite3.connect(Path(path).absolute().as_uri() + "?mode=rw", uri=True,
                           timeout=timeout, isolation_level=isolation_level)


def copy_sqlite_snapshot(source: Path, destination: Path) -> None:
    """Copy a committed SQLite snapshot, including live WAL data.

    Callers own destination isolation, semantic verification and artifact bounds.
    """
    with closing(open_readonly_sqlite(source)) as reader, closing(sqlite3.connect(destination)) as copied:
        reader.backup(copied)
