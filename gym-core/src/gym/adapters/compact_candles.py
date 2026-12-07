"""Compact candle values while retaining the existing text query interface."""

from .compact_market import pack, unpack_sql

COLUMNS = ("instrument_id", "resolution", "t", "o", "h", "l", "c", "v", "fetched_at")
FIELDS = ",".join(COLUMNS)
VALUES = COLUMNS[3:8]
TABLES = {
    "venue_candles": COLUMNS[:3],
    "candle_vintages": (*COLUMNS[:3], "fetched_at"),
}
MARKS = ",".join("?" for _ in COLUMNS)


def pack_candle(row):
    return (*row[:3], *(pack("price", value) for value in row[3:8]), row[8])


def compact_candle_tables(connection):
    """Rewrite both tables atomically. The caller must own the maintenance window."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        for table, keys in TABLES.items():
            packed = f"packed_{table}"
            declarations = ",".join(f"{name} {'ANY' if name in VALUES else 'TEXT'}" for name in COLUMNS)
            key_sql = ",".join(keys)
            connection.execute(
                f"CREATE TABLE {packed}({declarations},PRIMARY KEY({key_sql})) STRICT, WITHOUT ROWID"
            )
            # Traverse the legacy primary key in the same order as the destination.
            rows = connection.execute(f"SELECT {FIELDS} FROM {table} ORDER BY {key_sql}")
            count = 0
            while batch := rows.fetchmany(65536):
                connection.executemany(
                    f"INSERT INTO {packed}({FIELDS}) VALUES({MARKS})", map(pack_candle, batch)
                )
                count += len(batch)
                if count % (65536 * 32) == 0:
                    print(f"{table}: copied {count} rows", flush=True)
            projection = ",".join(
                f"{unpack_sql('price', name)} AS {name}" if name in VALUES else name
                for name in COLUMNS
            )
            matches = " AND ".join(f"d.{name}=s.{name}" for name in keys)
            unequal = " OR ".join(f"d.{name} IS NOT s.{name}" for name in VALUES + ("fetched_at",))
            if connection.execute(
                f"SELECT 1 FROM {table} s LEFT JOIN (SELECT {projection} FROM {packed}) d ON {matches} "
                f"WHERE d.instrument_id IS NULL OR {unequal} LIMIT 1"
            ).fetchone():
                raise ValueError(f"{table} changed during compact encoding")
            connection.execute(f"DROP TABLE {table}")
            connection.execute(f"CREATE VIEW {table} AS SELECT {projection} FROM {packed}")
            if table == "candle_vintages":
                for event, trigger, message in (
                    ("UPDATE", "freeze_candle_vintage", "immutable candle vintage"),
                    ("DELETE", "retain_candle_vintage", "retain candle vintage"),
                ):
                    for target, timing, name in (
                        (packed, "BEFORE", trigger),
                        (table, "INSTEAD OF", f"{trigger}_view"),
                    ):
                        connection.execute(
                            f"CREATE TRIGGER {name} {timing} {event} ON {target} "
                            f"BEGIN SELECT RAISE(ABORT,'{message}'); END"
                        )
            print(f"{table}: verified {count} rows", flush=True)
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
