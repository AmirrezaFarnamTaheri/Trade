"""Research schedule, report and hypothesis schema owner."""

from functools import lru_cache

from ..adapters.sqlite_migrations import (
    execute_schema,
    layout_from_ddl,
    require_schema_layout,
)

SCHEMA = """
CREATE TABLE hypotheses(id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE shadows(id TEXT PRIMARY KEY, opened TEXT NOT NULL, closed TEXT);
CREATE TABLE jobs(id TEXT PRIMARY KEY, body TEXT NOT NULL, next_at TEXT NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)));
CREATE TABLE reports(job_id TEXT NOT NULL REFERENCES jobs(id), due_at TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(job_id,due_at));
CREATE TABLE alerts(id TEXT PRIMARY KEY, body TEXT NOT NULL);
PRAGMA user_version=1;
"""


@lru_cache(maxsize=1)
def _layout():
    return layout_from_ddl(SCHEMA)


def research_ledger_schema_version(conn, *, readonly=False):
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if readonly and version != 1:
        raise ValueError("research ledger is not initialized")
    if version not in (0, 1):
        raise ValueError("unsupported research ledger version")
    error = ValueError("unexpected research ledger schema" if version else "refusing an unversioned existing database")
    require_schema_layout(conn, _layout() if version else {}, error)
    return version


def verify_research_ledger(conn):
    research_ledger_schema_version(conn, readonly=True)
    if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("research ledger integrity check failed")


def migrate_research_ledger(conn):
    if not research_ledger_schema_version(conn):
        execute_schema(conn, SCHEMA)
    verify_research_ledger(conn)
