"""Build or reconcile a compact market database on a separate volume."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from gym.adapters.compact_market import compact_market_tables, pack
from gym.adapters.store import MIGRATIONS

PACKED = frozenset({"book_top", "trades"})


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def schema(connection, kind):
    return connection.execute(
        "SELECT name,tbl_name,sql FROM source.sqlite_master WHERE type=? AND sql IS NOT NULL ORDER BY rowid",
        (kind,),
    ).fetchall()


def table_names(connection):
    return [
        name for name, _, _ in schema(connection, "table") if name != "sqlite_sequence"
    ]


def columns(connection, name):
    return [
        row[1] for row in connection.execute(f"PRAGMA source.table_info({quote(name)})")
    ]


def sync_sequence(connection):
    if "sqlite_sequence" in [name for name, _, _ in schema(connection, "table")]:
        connection.execute("DELETE FROM main.sqlite_sequence")
        connection.execute(
            "INSERT INTO main.sqlite_sequence SELECT * FROM source.sqlite_sequence"
        )


def build(connection):
    if schema(connection, "view"):
        raise ValueError("Expected the original market schema")
    connection.execute("PRAGMA main.journal_mode=MEMORY")
    with connection:
        for name, _, ddl in schema(connection, "table"):
            if name in PACKED or name == "sqlite_sequence":
                continue
            connection.execute(ddl)
            table = quote(name)
            names = ",".join(map(quote, columns(connection, name)))
            connection.execute(
                f"INSERT INTO {table}(rowid,{names}) SELECT rowid,{names} FROM source.{table}"
            )
            print(f"Copied {name}", flush=True)
        sync_sequence(connection)
    compact_market_tables(connection, source_schema="source")
    with connection:
        for _, name, ddl in schema(connection, "index") + schema(connection, "trigger"):
            if name not in PACKED:
                connection.execute(ddl)
        connection.execute(f"PRAGMA user_version={len(MIGRATIONS)}")


def differences(connection, name, names):
    table = quote(name)
    unequal = " OR ".join(f"s.{quote(c)} IS NOT d.{quote(c)}" for c in names)
    connection.execute("DELETE FROM temp.changed_rows")
    connection.execute(
        f"INSERT INTO temp.changed_rows SELECT s.rowid FROM source.{table} s "
        f"LEFT JOIN main.{table} d ON s.rowid=d.rowid WHERE d.rowid IS NULL OR {unequal}"
    )
    connection.execute(
        f"INSERT INTO temp.changed_rows SELECT d.rowid FROM main.{table} d "
        f"LEFT JOIN source.{table} s ON s.rowid=d.rowid WHERE s.rowid IS NULL"
    )
    return connection.execute("SELECT COUNT(*) FROM temp.changed_rows").fetchone()[0]


def changed_rows_match(connection, name, names):
    table = quote(name)
    unequal = " OR ".join(f"s.{quote(c)} IS NOT d.{quote(c)}" for c in names)
    mismatch = connection.execute(
        "SELECT 1 FROM temp.changed_rows k "
        f"LEFT JOIN source.{table} s ON s.rowid=k.rowid "
        f"LEFT JOIN main.{table} d ON d.rowid=k.rowid "
        f"WHERE (s.rowid IS NULL) != (d.rowid IS NULL) OR {unequal} LIMIT 1"
    ).fetchone()
    return mismatch is None


def reconcile(connection):
    connection.execute("PRAGMA main.journal_mode=DELETE")
    connection.execute("CREATE TEMP TABLE changed_rows(rowid INTEGER PRIMARY KEY)")
    triggers = schema(connection, "trigger")
    with connection:
        connection.execute("BEGIN")
        if connection.execute(
            "SELECT version FROM compact_market_layout"
        ).fetchone() != (1,):
            raise ValueError("Expected the compact layout in the destination")
        for name, _, _ in triggers:
            connection.execute(f"DROP TRIGGER {quote(name)}")
        for name in table_names(connection):
            names = columns(connection, name)
            changed = differences(connection, name, names)
            if changed:
                target = quote(f"packed_{name}" if name in PACKED else name)
                fields = ",".join(map(quote, names))
                connection.execute(
                    f"DELETE FROM {target} WHERE rowid IN (SELECT rowid FROM temp.changed_rows)"
                )
                query = (
                    f"SELECT rowid,{fields} FROM source.{quote(name)} "
                    "WHERE rowid IN (SELECT rowid FROM temp.changed_rows)"
                )
                if name in PACKED:
                    marks = ",".join("?" for _ in range(len(names) + 1))
                    connection.executemany(
                        f"INSERT INTO {target}(rowid,{fields}) VALUES({marks})",
                        (
                            (
                                row[0],
                                *(
                                    pack(k, v)
                                    for k, v in zip(names, row[1:], strict=True)
                                ),
                            )
                            for row in connection.execute(query)
                        ),
                    )
                else:
                    connection.execute(f"INSERT INTO {target}(rowid,{fields}) {query}")
                # The initial comparison covered every row. Only these keys were mutated.
                if not changed_rows_match(connection, name, names):
                    raise ValueError(f"{name} still differs after reconciliation")
            print(f"{name}: verified, reconciled {changed} rowids", flush=True)
        sync_sequence(connection)
        for _, _, ddl in triggers:
            connection.execute(ddl)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "reconcile"))
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    source, destination = args.source.resolve(), args.destination.resolve()
    if (
        not source.is_file()
        or source == destination
        or source.drive == destination.drive
    ):
        parser.error("Use an existing source and a distinct staging database")
    if destination.exists() != (args.mode == "reconcile"):
        parser.error(
            "Build requires an unused destination. Reconcile requires an existing candidate."
        )
    if destination.name not in {"market-compact.db", "market-compact-test.db"}:
        parser.error("Destination must be explicitly named as a compact candidate")
    with closing(sqlite3.connect(destination, timeout=5, uri=True)) as connection:
        connection.execute(
            "ATTACH DATABASE ? AS source", (source.as_uri() + "?mode=ro",)
        )
        # Repeated rowid lookups benefit from keeping recently read pages on both sides.
        connection.execute("PRAGMA main.cache_size=-262144")
        connection.execute("PRAGMA source.cache_size=-262144")
        if connection.execute("PRAGMA source.user_version").fetchone() != (
            len(MIGRATIONS),
        ):
            raise ValueError("Source schema does not match the running collector")
        (build if args.mode == "build" else reconcile)(connection)
        if connection.execute("PRAGMA main.quick_check").fetchall() != [("ok",)]:
            raise ValueError("Candidate failed SQLite quick_check")
    print(f"verified {destination.stat().st_size} bytes", flush=True)


if __name__ == "__main__":
    main()
