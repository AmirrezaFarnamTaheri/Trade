"""One schema contract for mutable and read-only experiment-journal owners."""

JOURNAL_SCHEMAS = ("main", "peer", "peer2", "peer3", "peer4", "peer5", "peer6", "peer7")

SCHEMA = """
CREATE TABLE events(seq INTEGER PRIMARY KEY,id TEXT UNIQUE NOT NULL,kind TEXT NOT NULL,parent TEXT,body TEXT NOT NULL);
CREATE TRIGGER frozen_event BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
CREATE TRIGGER retain_event BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'retain event'); END;
PRAGMA user_version=1;
"""


def schema_version(conn, *, allow_empty=False, schema_error="invalid experiment schema or retention triggers", schema="main"):
    """Inspect supported structure; an empty file is eligible for initialization."""
    if schema not in JOURNAL_SCHEMAS:
        raise ValueError("invalid experiment schema name")
    version = conn.execute(f"PRAGMA {schema}.user_version").fetchone()[0]
    tables = {row[0] for row in conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='table'")}
    triggers = {row[0] for row in conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type='trigger'")}
    if allow_empty and version == 0 and not tables and not triggers:
        return version
    if version != 1 or tables != {"events"} or triggers != {"frozen_event", "retain_event"}:
        raise ValueError(schema_error)
    return version


def verify_schema(conn, *, schema_error="invalid experiment schema or retention triggers", schema="main"):
    """Validate the supported journal without changing its connection mode."""
    schema_version(conn, schema_error=schema_error, schema=schema)
    if conn.execute(f"PRAGMA {schema}.quick_check").fetchone()[0] != "ok":
        raise ValueError("experiment integrity check failed")
