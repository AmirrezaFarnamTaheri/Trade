"""Single owner for versioned research protocol observations and retention guards."""

from functools import lru_cache

from ..adapters.sqlite_migrations import (
    execute_schema,
    layout_from_ddl,
    require_schema_layout,
)

SCHEMA_V1 = """
CREATE TABLE evaluations(id TEXT PRIMARY KEY, body TEXT NOT NULL, registered_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('REGISTERED','CONSUMED','EVALUATED','INCOMPLETE','FAILED')), result TEXT);
CREATE TABLE outcomes(run_id TEXT PRIMARY KEY, body TEXT NOT NULL, resolved_at TEXT);
CREATE TABLE observations(id TEXT PRIMARY KEY,body TEXT NOT NULL,known_at TEXT NOT NULL);
CREATE TRIGGER retain_observation BEFORE DELETE ON observations
    BEGIN SELECT RAISE(ABORT,'retain observation'); END;
CREATE TRIGGER frozen_observation BEFORE UPDATE ON observations
    BEGIN SELECT RAISE(ABORT,'immutable observation'); END;
CREATE TRIGGER frozen_evaluation BEFORE UPDATE OF body,registered_at ON evaluations
    BEGIN SELECT RAISE(ABORT,'frozen evaluation'); END;
CREATE TRIGGER retain_evaluation BEFORE DELETE ON evaluations
    BEGIN SELECT RAISE(ABORT,'retain evaluation'); END;
CREATE TRIGGER retain_outcome BEFORE DELETE ON outcomes
    BEGIN SELECT RAISE(ABORT,'retain outcome'); END;
CREATE TRIGGER resolved_outcome BEFORE UPDATE ON outcomes WHEN OLD.resolved_at IS NOT NULL
    BEGIN SELECT RAISE(ABORT,'resolved outcome is immutable'); END;
PRAGMA user_version=1;
"""

_ADD_RECEIPT = "ALTER TABLE observations ADD COLUMN received_at TEXT; PRAGMA user_version=2;"


@lru_cache(maxsize=3)
def _layout(version):
    if version == 0:
        return {}
    return layout_from_ddl(SCHEMA_V1, _ADD_RECEIPT) if version == 2 else layout_from_ddl(SCHEMA_V1)


def protocol_schema_version(conn):
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, 1, 2):
        raise ValueError("unsupported protocol schema")
    error = ValueError("invalid protocol schema" if version else "refusing an existing unversioned protocol database")
    require_schema_layout(conn, _layout(version), error)
    return version


def migrate_protocol_schema(conn):
    version = protocol_schema_version(conn)
    if not version:
        execute_schema(conn, SCHEMA_V1)
    if version < 2:
        # Preserve old bodies, IDs and known_at gates; never invent receipt time.
        execute_schema(conn, _ADD_RECEIPT)
    protocol_schema_version(conn)
    if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("protocol integrity check failed")
