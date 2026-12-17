"""Tests for the lean five-desk CLI and ops doctor diagnostics."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from gym.cli import main
from gym.ops.doctor import run_doctor


def _seed_live_dbs(live: Path) -> None:
    live.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(live / "market.db") as con:
        con.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY)")
    with sqlite3.connect(live / "multi_venue_quotes.sqlite3") as con:
        con.execute("CREATE TABLE venue_quotes (ts_avail TEXT)")
        con.execute("INSERT INTO venue_quotes VALUES ('2026-12-16T20:00:00Z')")
    with sqlite3.connect(live / "h2a_shadow.sqlite3") as con:
        con.execute("CREATE TABLE shadow_observations (bar_date_utc TEXT)")
        con.execute("INSERT INTO shadow_observations VALUES ('2026-12-15')")
        con.execute("CREATE TABLE shadow_decisions (arm_id TEXT, bar_date_utc TEXT)")
        con.execute("INSERT INTO shadow_decisions VALUES ('H2A_15', '2026-12-15')")


def test_run_doctor_and_cli_dispatch(tmp_path: Path, capsys) -> None:
    data_dir = tmp_path / "data"
    live = data_dir / "live"
    _seed_live_dbs(live)

    diag = run_doctor(data_dir, tmp_path, quick_check=True)
    assert diag["market_db_ok"] is True
    assert diag["quotes_latest_ts"] == "2026-12-16T20:00:00Z"
    assert diag["shadow_latest_bar"] == "2026-12-15"

    assert main(["--data", str(data_dir), "doctor", "--archive", str(tmp_path)]) == 0
    doc_out = json.loads(capsys.readouterr().out)
    assert doc_out["market_db_ok"] is True

    assert main(["--data", str(data_dir), "paper"]) == 0
    paper_out = json.loads(capsys.readouterr().out)
    assert paper_out["exists"] is True
    assert paper_out["arms"] == [{"arm": "H2A_15", "latest": "2026-12-15", "bars": 1}]
