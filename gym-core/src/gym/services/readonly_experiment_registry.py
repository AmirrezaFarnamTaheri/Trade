"""Inspect existing evidence journals without initialization or schema changes."""

from pathlib import Path

from ..adapters.sqlite_access import open_readonly_sqlite
from .experiment_registry import ExperimentRegistry
from .experiment_registry_schema import verify_schema


class ReadOnlyExperimentRegistry(ExperimentRegistry):
    """Retain live WAL visibility while preventing journal writes.

    Immutable SQLite mode is unsuitable when another owner has committed WAL
    frames. Ordinary read-only mode sees those frames without running the
    write-capable registry constructor or changing the database's journal mode.
    """

    def __init__(self, root, *, store):
        self.root, self.store = Path(root), store
        if store not in ("demo", "live"):
            raise ValueError("invalid experiment store")
        path = self.root / "experiments.sqlite3"
        if path.is_symlink() or not path.is_file():
            raise ValueError("inspection requires an existing non-link experiment journal")
        self.conn = open_readonly_sqlite(path, timeout=5, isolation_level=None)
        try:
            self.conn.execute("PRAGMA query_only=ON")
            self.conn.execute("BEGIN")
            verify_schema(self.conn, schema_error="inspection requires an initialized current-schema experiment journal")
            self.conn.rollback()
        except BaseException:
            self.conn.close()
            raise
