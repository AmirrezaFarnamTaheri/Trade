"""Normalize explicit OHLCV files without conferring receipt or execution authority."""

import csv
import io
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..adapters.candle_reader import reference_candle_vintages
from ..adapters.nobitex import RIALS_PER_TOMAN
from ..adapters.sqlite_access import open_readonly_sqlite
from ..domain.market_models import fields
from ..domain.model import iso, parse_ts
from ..domain.strategy import digest
from .local_data_files import read_pinned

MAX_ROWS = 50_000
_COMMON = "path sha256 format source_venue symbol base quote source_price_unit volume_unit period_seconds"


def exact(value, name, *, positive=False):
    if (type(value) is not str or len(value) > 64
            or re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", value) is None):
        raise ValueError(f"{name} requires a bounded exact decimal string")
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"invalid {name}") from None
    if (not result.is_finite() or result < 0 or (positive and result == 0)
            or abs(result.as_tuple().exponent) > 24 or result.adjusted() > 20):
        raise ValueError(f"invalid or unbounded {name}")
    return result


def number(value):
    return format(value, "f")


def timestamp(value):
    if type(value) is not str or len(value) > 40:
        raise ValueError("source time requires a bounded zoned ISO timestamp")
    fraction = re.search(r"\.([0-9]+)", value)
    if fraction and len(fraction[1]) > 6 and any(digit != "0" for digit in fraction[1][6:]):
        raise ValueError("source timestamp exceeds microsecond precision")
    return parse_ts(value)


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")
    return value


def csv_rows(raw):
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        names = reader.fieldnames
        if not names or len(names) != len(set(names)) or len(names) > 64:
            raise ValueError("CSV requires distinct bounded column names")
        rows = []
        for row in reader:
            if None in row or None in row.values() or len(rows) >= MAX_ROWS:
                raise ValueError("malformed CSV row or row limit exceeded")
            rows.append(row)
    except (UnicodeDecodeError, csv.Error) as error:
        raise ValueError("invalid bounded UTF-8 CSV") from error
    if not rows:
        raise ValueError("local CSV has no rows")
    return rows


def _dataset_units(item):
    if (type(item["source_venue"]) is not str or re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", item["source_venue"]) is None
            or type(item["base"]) is not str or re.fullmatch(r"[A-Z0-9]{1,20}", item["base"]) is None
            or item["quote"] not in ("USDT", "TMN") or item["symbol"] != item["base"] + item["quote"]):
        raise ValueError("explicit canonical source venue, base, quote and symbol required")
    unit = item["source_price_unit"]
    if unit == item["quote"]:
        divisor = Decimal(1)
    elif unit in ("IRR", "RLS") and item["quote"] == "TMN" and item["source_venue"] == "nobitex":
        divisor = RIALS_PER_TOMAN
    else:
        raise ValueError("ambiguous currency unit; only explicit Nobitex rial-to-toman conversion is supported")
    if item["volume_unit"] not in ("BASE", "QUOTE"):
        raise ValueError("volume unit must explicitly be BASE or QUOTE")
    integer(item["period_seconds"], "period seconds", 1, 31 * 86400)
    return divisor


def _source_start(value, time_format):
    if time_format == "ISO8601":
        return timestamp(value)
    if time_format not in ("UNIX_SECONDS", "UNIX_MILLISECONDS"):
        raise ValueError("unsupported source timestamp format")
    micros = exact(value, "epoch timestamp") * (1_000_000 if time_format == "UNIX_SECONDS" else 1000)
    if micros != micros.to_integral_value():
        raise ValueError("source timestamp exceeds microsecond precision")
    try:
        return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=int(micros))
    except OverflowError:
        raise ValueError("source timestamp is out of range") from None


def _csv_config(item):
    fields(item["columns"], "start open high low close volume received_at available_at")
    columns = item["columns"]
    for key, name in columns.items():
        if name is None and key in ("received_at", "available_at"):
            continue
        if type(name) is not str or not 1 <= len(name) <= 64:
            raise ValueError("CSV columns require explicit bounded names")
    selected = [name for name in columns.values() if name is not None]
    if len(set(selected)) != len(selected):
        raise ValueError("one source CSV column cannot serve multiple semantic fields")
    policy = item["availability"]
    fields(policy, "mode lag_seconds")
    integer(policy["lag_seconds"], "modeled availability lag", 0, 86400)
    if policy["mode"] not in ("SOURCE_RECEIPTS", "UNKNOWN", "MODELED_PERIOD_END"):
        raise ValueError("unsupported CSV availability policy")
    receipts = [columns[k] is not None for k in ("received_at", "available_at")]
    if (policy["mode"] == "SOURCE_RECEIPTS") != all(receipts) or any(receipts) != all(receipts):
        raise ValueError("receipt mode requires both source clocks; other modes require neither")
    if policy["mode"] != "MODELED_PERIOD_END" and policy["lag_seconds"]:
        raise ValueError("receipt or unknown clocks cannot have an invented lag")


def _clock(item, row, end):
    mode, columns = item["availability"]["mode"], item["columns"]
    if mode == "SOURCE_RECEIPTS":
        received, available = (timestamp(row[columns[k]]) for k in ("received_at", "available_at"))
        if not end <= received <= available:
            raise ValueError("closed OHLCV requires period end <= receipt <= availability")
        return received, available, "SOURCE_DECLARED_RECEIPT"
    if mode == "MODELED_PERIOD_END":
        return None, end + timedelta(seconds=item["availability"]["lag_seconds"]), "MODELED_PERIOD_END"
    return None, None, "RECEIPT_UNKNOWN"


def _bar(item, row, start, received, available, basis, divisor):
    values = {key: exact(row[key], key, positive=True) / divisor for key in ("open", "high", "low", "close")}
    for key, value in values.items():
        exact(number(value), "normalized " + key, positive=True)
    if not values["low"] <= min(values["open"], values["close"]) <= max(values["open"], values["close"]) <= values["high"]:
        raise ValueError("OHLC values do not form a valid range")
    volume = exact(row["volume"], "volume")
    base_volume = number(volume) if item["volume_unit"] == "BASE" else None
    quote_volume = number(volume / divisor) if item["volume_unit"] == "QUOTE" else None
    if quote_volume is not None:
        exact(quote_volume, "normalized quote volume")
    end = start + timedelta(seconds=item["period_seconds"])
    body = {"source_venue": item["source_venue"], "symbol": item["symbol"], "base": item["base"], "quote": item["quote"],
            "period_start": iso(start), "period_end": iso(end), "received_at": iso(received), "available_at": iso(available),
            "availability_basis": basis, "source_sha256": item["sha256"], "source_row_sha256": digest(row),
            "source_price_unit": item["source_price_unit"], "price_divisor": number(divisor),
            "volume_unit": item["volume_unit"], "base_volume": base_volume, "quote_volume": quote_volume,
            **{key: number(value) for key, value in values.items()}}
    return {**body, "bar_sha256": digest(body)}


def _csv_bars(item, raw, divisor):
    _csv_config(item)
    out = []
    for original in csv_rows(raw):
        if not all(name in original for name in item["columns"].values() if name is not None):
            raise ValueError("requested CSV column is absent")
        row = {key: original[name] for key, name in item["columns"].items() if name is not None}
        start = _source_start(row["start"], item["time_format"])
        received, available, basis = _clock(item, original, start + timedelta(seconds=item["period_seconds"]))
        out.append(_bar(item, row, start, received, available, basis, divisor))
    return out, 0


def _native_rows(item, raw, start, end, through):
    # Read the exact pinned bytes in a disposable immutable snapshot. Unlike
    # deserialize(), this also accepts an offline, checkpointed WAL-mode file.
    with tempfile.TemporaryDirectory(prefix="local-data-snapshot-") as temporary:
        snapshot = Path(temporary) / "source.sqlite3"
        snapshot.write_bytes(raw)
        conn = open_readonly_sqlite(snapshot, immutable=True)
        with closing(conn):
            return _query_native_rows(conn, item, start, end, through)


def _query_native_rows(conn, item, start, end, through):
    conn.execute("PRAGMA query_only=ON")
    conn.execute("PRAGMA trusted_schema=OFF")
    conn.set_progress_handler(lambda: 1, 10_000_000)
    if conn.execute("SELECT type FROM sqlite_schema WHERE name='candle_vintages'").fetchone() != ("table",):
        raise ValueError("native input requires the physical immutable candle_vintages table")
    instrument = item["source_venue"] + ":" + item["symbol"]
    pattern = ("[0-9]" * 4 + "-" + "[0-9]" * 2 + "-" + "[0-9]" * 2 + "T" + "[0-9]" * 2
               + ":" + "[0-9]" * 2 + ":" + "[0-9]" * 2 + "." + "[0-9]" * 6 + "Z")
    if conn.execute("SELECT 1 FROM candle_vintages WHERE instrument_id=? AND resolution=? "
                    "AND (t NOT GLOB ? OR fetched_at NOT GLOB ? OR t IS NULL OR fetched_at IS NULL) LIMIT 1",
                    (instrument, item["resolution"], pattern, pattern)).fetchone():
        raise ValueError("native candle timestamps must be canonical UTC to preserve parsed period or knowledge bounds")
    rows = reference_candle_vintages(conn, item["source_venue"] + ":" + item["symbol"], item["resolution"],
                                    start, end, through).fetchmany(MAX_ROWS + 1)
    if not rows or len(rows) > MAX_ROWS:
        raise ValueError("native candle query is empty or exceeds the row limit")
    return rows


def _native_bars(item, raw, divisor):
    from ..domain.timeframe_panel import resolution_timedelta

    if resolution_timedelta(item["resolution"]) != timedelta(seconds=item["period_seconds"]):
        raise ValueError("native resolution must match the declared period")
    start, end, through = (timestamp(item[key]) for key in ("start", "end", "through"))
    if not start < end <= through:
        raise ValueError("native candle bounds require start < end <= through")
    rows = _native_rows(item, raw, start, end, through)
    out, forming = [], 0
    for values in rows:
        row = dict(zip(("start", "received_at", "open", "high", "low", "close", "volume"), values, strict=True))
        at, received = timestamp(row["start"]), timestamp(row["received_at"])
        if not start <= at < end or received > through:
            raise ValueError("native candle row lies outside the parsed period or knowledge bounds")
        if received < at + timedelta(seconds=item["period_seconds"]):
            forming += 1
            continue
        out.append(_bar(item, row, at, received, received, "RETAINED_NATIVE_FETCH_RECEIPT", divisor))
    return out, forming


def validate_dataset_descriptor(item):
    if type(item) is not dict:
        raise ValueError("local dataset descriptor must be an object")
    if item.get("format") == "OHLCV_CSV_V1":
        fields(item, _COMMON + " columns time_format availability")
    elif item.get("format") == "NATIVE_CANDLE_VINTAGES_SQLITE":
        fields(item, _COMMON + " resolution start end through")
    else:
        raise ValueError("unsupported explicit local dataset format")
    divisor = _dataset_units(item)
    if item["format"] == "OHLCV_CSV_V1":
        _csv_config(item)
        if item["time_format"] not in ("ISO8601", "UNIX_SECONDS", "UNIX_MILLISECONDS"):
            raise ValueError("unsupported source timestamp format")
    return divisor


def load_dataset(item):
    divisor = validate_dataset_descriptor(item)
    path, raw = read_pinned(item["path"], item["sha256"])
    if item["format"] == "NATIVE_CANDLE_VINTAGES_SQLITE":
        sidecars = [path.with_name(path.name + suffix) for suffix in ("-wal", "-shm", "-journal")]
        if any(sidecar.exists() or sidecar.is_symlink() for sidecar in sidecars):
            raise ValueError("native input must be an offline self-contained SQLite snapshot")
        try:
            bars, forming = _native_bars(item, raw, divisor)
        except sqlite3.Error as error:
            raise ValueError("invalid or over-budget native candle snapshot") from error
    else:
        bars, forming = _csv_bars(item, raw, divisor)
    if not bars:
        raise ValueError("dataset has no closed usable research bars")
    keys = [(row["period_start"], row["available_at"]) for row in bars]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate candle period/availability vintage")
    bars.sort(key=lambda row: (row["period_start"], row["available_at"] or ""))
    return bars, {"path": str(path), "sha256": item["sha256"], "bytes": len(raw), "format": item["format"],
                  "symbol": item["symbol"], "rows": len(bars), "forming_rows_excluded": forming,
                  "source_price_unit": item["source_price_unit"], "quote": item["quote"],
                  "price_divisor": number(divisor), "volume_unit": item["volume_unit"]}
