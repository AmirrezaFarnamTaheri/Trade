"""Lean operational health diagnostics for TradingGYM storage, feeds, and H2A shadow."""
from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path


def _sqlite_scalar(path: Path, sql: str) -> str | None:
    if not path.exists():
        return None
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)) as con:
        row = con.execute(sql).fetchone()
    return None if row is None or row[0] is None else str(row[0])


def _drive_free_gb(path: Path) -> float | None:
    target = path if path.exists() else path.parent
    if not target.exists():
        return None
    return round(shutil.disk_usage(target).free / (1024**3), 2)


def run_doctor(
    data_dir: Path,
    archive_dir: Path | None = None,
    *,
    quick_check: bool = False,
) -> dict:
    """Inspect market DB, quote feed freshness, H2A shadow state, and drive headroom."""
    live_dir = data_dir / "live" if (data_dir / "live").exists() else data_dir
    market_db = live_dir / "market.db"
    quotes_db = live_dir / "multi_venue_quotes.sqlite3"
    shadow_db = live_dir / "h2a_shadow.sqlite3"

    market_ok: bool | str | None = None
    if market_db.exists():
        if quick_check:
            market_ok = _sqlite_scalar(market_db, "PRAGMA quick_check(1)") == "ok"
        else:
            market_ok = _sqlite_scalar(market_db, "SELECT count(*) FROM sqlite_master") is not None

    return {
        "data_dir": str(data_dir),
        "live_free_gb": _drive_free_gb(live_dir),
        "archive_free_gb": _drive_free_gb(archive_dir) if archive_dir is not None else None,
        "market_db_ok": market_ok,
        "quotes_latest_ts": _sqlite_scalar(quotes_db, "SELECT MAX(ts_avail) FROM venue_quotes"),
        "shadow_latest_bar": _sqlite_scalar(shadow_db, "SELECT MAX(bar_date_utc) FROM shadow_observations"),
    }
