"""The durable worker queue's schema, independent of process supervision."""

from functools import lru_cache

from ..adapters.sqlite_migrations import (
    execute_schema,
    layout_from_ddl,
    require_schema_layout,
)

SCHEMA = """
CREATE TABLE research_jobs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE, request_key TEXT NOT NULL UNIQUE, request_json TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('QUEUED','RUNNING','COMPLETED','FAILED','CANCELLED','INTERRUPTED')),
    cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0,1)),
    created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, outcome_json TEXT
);
CREATE INDEX idx_research_jobs_queue ON research_jobs(state,seq);
PRAGMA user_version=1;
"""


@lru_cache(maxsize=1)
def _layout():
    return layout_from_ddl(SCHEMA)


def jobs_schema_version(conn, *, allow_empty=False):
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    error = ValueError("unsupported research jobs schema")
    if version != 1 and not (allow_empty and version == 0):
        raise error
    require_schema_layout(conn, _layout() if version else {}, error)
    return version


def migrate_jobs_schema(conn):
    if not jobs_schema_version(conn, allow_empty=True):
        execute_schema(conn, SCHEMA)
    jobs_schema_version(conn)
    if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("research jobs integrity check failed")
