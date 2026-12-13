"""Execute fixed schema scripts without releasing the caller's migration lock."""
import sqlite3
from contextlib import closing, contextmanager
from functools import lru_cache
from time import monotonic, sleep


def enable_wal(conn: sqlite3.Connection) -> None:
    # First-open journal changes can return BUSY without honoring busy_timeout.
    deadline = monotonic() + 5
    while True:
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as error:
            if getattr(error, "sqlite_errorcode", None) != sqlite3.SQLITE_BUSY or monotonic() >= deadline:
                raise
            sleep(0.01)


def execute_schema(conn: sqlite3.Connection, script: str) -> None:
    # executescript commits first, even inside an explicit transaction.
    statement = ""
    for char in script:
        statement += char
        if char == ";" and sqlite3.complete_statement(statement):
            conn.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError("incomplete SQLite schema statement")


def preflight_schema(conn, inspect):
    """Reject an unsupported layout before changing persistent journal settings.

    This is not a migration lock: the caller must inspect again under its
    write transaction before any DDL. Always release the read snapshot.
    """
    conn.execute("BEGIN")
    try:
        return inspect(conn)
    finally:
        conn.rollback()


@contextmanager
def immediate_transaction(conn):
    """Commit a successful explicit write or roll back on every interruption."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def owned_schema_version(conn, layouts, error, *, exact=True):
    """Recognize version-specific owned tables; an unversioned new store is empty.

    This is a layout preflight, not a substitute for the owner's column,
    trigger, identity, replay or integrity validation.
    """
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    required = layouts.get(version)
    if required is None:
        raise error
    tables = {name for (name,) in conn.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'"
    )}
    if not version and not required:
        if conn.execute("SELECT 1 FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' LIMIT 1").fetchone():
            raise error
    elif not required <= tables or (exact and required != tables):
        raise error
    return version


def schema_layout(conn):
    """Describe owned columns and named guards without examining business rows.

    Table-level unique constraints and foreign keys are checked by their
    structure, independently of generated autoindex names. Explicit indexes
    and triggers are checked against the owner's fixed DDL.
    """
    layout = {}
    for kind, name, table, sql in conn.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'"
    ):
        if kind == "table":
            columns = tuple(tuple(row) for row in conn.execute("SELECT * FROM pragma_table_xinfo(?)", (name,)))
            unique_constraints = tuple(sorted([
                tuple(tuple(row) for row in conn.execute("SELECT * FROM pragma_index_xinfo(?)", (index,)))
                for (index,) in conn.execute("SELECT name FROM pragma_index_list(?) WHERE origin='u'", (name,))
            ], key=repr))
            foreign_keys = tuple(tuple(row) for row in conn.execute("SELECT * FROM pragma_foreign_key_list(?)", (name,)))
            value = columns, unique_constraints, foreign_keys
        else:
            # SQLite retains the original named-object definition. Permit
            # whitespace differences, but not a same-name replacement guard.
            value = table, " ".join((sql or "").split())
            if kind == "index":
                unique = conn.execute('SELECT "unique" FROM pragma_index_list(?) WHERE name=?',
                                      (table, name)).fetchone()[0]
                value += (unique,)
        layout[kind, name] = value
    return layout


def layout_from_ddl(*scripts):
    """Derive a reference shape from the historical owner DDL, not duplicated column lists."""
    with closing(sqlite3.connect(":memory:")) as reference:
        for script in scripts:
            reference.executescript(script)
        return schema_layout(reference)


def require_schema_layout(conn, required, error, *, optional=()):
    """Require owned structure and complete optional extension groups.

    Additional explicit performance indexes on owned tables are compatible;
    unknown tables, views or triggers are not. This checks structure, not the
    authenticity of stored records or every table CHECK constraint.
    """
    actual = schema_layout(conn)
    expected = dict(required)
    for group in optional:
        if actual.keys() & group.keys():
            expected.update(group)
    if any(actual.get(key) != value for key, value in expected.items()):
        raise error
    for key in actual.keys() - expected.keys():
        if key[0] != "index" or actual[key][2] or ("table", actual[key][0]) not in expected:
            raise error


@lru_cache(maxsize=64)
def fixed_schema_layout(scripts):
    """Cache reference layouts for fixed, trusted owner DDL only."""
    return layout_from_ddl(*scripts) if scripts else {}


def inspect_versioned_schema(conn, versions, error):
    """Validate complete version-specific structure before any migration."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version not in versions:
        raise error
    require_schema_layout(conn, fixed_schema_layout(versions[version]), error)
    return version
