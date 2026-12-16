"""Low-footprint dual-venue collector: 4h/1d candles + L5 orderbook snapshots (<500 MB/year)."""
from __future__ import annotations

import json
import sqlite3
import ssl
import urllib.request
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

USER_AGENT = "TraderBot/TradingGYM-LeanCollector-1.0"
DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT", "XAUTUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "TRXUSDT", "LINKUSDT")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS lean_candles (
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    resolution TEXT NOT NULL,
    bar_ts_utc TEXT NOT NULL,
    o REAL NOT NULL,
    h REAL NOT NULL,
    l REAL NOT NULL,
    c REAL NOT NULL,
    v REAL NOT NULL,
    PRIMARY KEY (venue, symbol, resolution, bar_ts_utc)
) STRICT, WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS lean_l5_books (
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    ts_utc TEXT NOT NULL,
    bid REAL NOT NULL,
    ask REAL NOT NULL,
    bids_json TEXT NOT NULL,
    asks_json TEXT NOT NULL,
    PRIMARY KEY (venue, symbol, ts_utc)
) STRICT, WITHOUT ROWID;
"""


def _fetch_json(url: str, timeout: float = 10.0) -> dict:
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_wallex_l5(payload: dict, symbol: str, ts_utc: str) -> tuple | None:
    res = payload.get("result") or {}
    bids = [(float(x["price"]), float(x["quantity"])) for x in (res.get("bid") or [])[:5] if float(x["price"]) > 0]
    asks = [(float(x["price"]), float(x["quantity"])) for x in (res.get("ask") or [])[:5] if float(x["price"]) > 0]
    if not bids or not asks:
        return None
    bids.sort(key=lambda r: r[0], reverse=True)
    asks.sort(key=lambda r: r[0])
    return ("wallex", symbol, ts_utc, bids[0][0], asks[0][0], json.dumps(bids), json.dumps(asks))


def parse_nobitex_l5(payload: dict, symbol: str, ts_utc: str) -> tuple | None:
    bids = [(float(p), float(q)) for p, q in (payload.get("bids") or [])[:5] if float(p) > 0 and float(q) > 0]
    asks = [(float(p), float(q)) for p, q in (payload.get("asks") or [])[:5] if float(p) > 0 and float(q) > 0]
    if not bids or not asks:
        return None
    bids.sort(key=lambda r: r[0], reverse=True)
    asks.sort(key=lambda r: r[0])
    return ("nobitex", symbol, ts_utc, bids[0][0], asks[0][0], json.dumps(bids), json.dumps(asks))


def collect_snapshot(
    db_path: Path,
    symbols: tuple[str, ...] = DEFAULT_SYMBOLS,
    *,
    dry_run: bool = False,
    fetcher=_fetch_json,
    now: datetime | None = None,
) -> dict:
    ts_utc = (now or datetime.now(UTC)).isoformat(timespec="seconds").replace("+00:00", "Z")
    book_rows: list[tuple] = []
    for sym in symbols:
        w_raw = fetcher(f"https://api.wallex.ir/v1/depth?symbol={sym}")
        if (row := parse_wallex_l5(w_raw, sym, ts_utc)) is not None:
            book_rows.append(row)
        n_raw = fetcher(f"https://apiv2.nobitex.ir/v3/orderbook/{sym}")
        if (row := parse_nobitex_l5(n_raw, sym, ts_utc)) is not None:
            book_rows.append(row)
    if dry_run:
        return {"ts_utc": ts_utc, "dry_run": True, "books_fetched": len(book_rows)}
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path, timeout=15.0)) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.executemany("INSERT OR IGNORE INTO lean_l5_books VALUES(?,?,?,?,?,?,?)", book_rows)
        conn.commit()
    return {"ts_utc": ts_utc, "dry_run": False, "books_written": len(book_rows)}
