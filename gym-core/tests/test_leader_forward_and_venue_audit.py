"""Tests for S1+S5 prospective forward journal and offline research dashboard."""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from gym.services.forward.leader_forward_journal import record_s1_s5_leader_journal


def test_leader_forward_journal_refuses_v1_control_path(tmp_path: Path) -> None:
    import pytest

    with pytest.raises(ValueError, match="v1 control"):
        record_s1_s5_leader_journal(tmp_path / "market.db", tmp_path / "mix-journal.jsonl")


def test_leader_forward_journal_writes_registration_and_handles_missing_candles(tmp_path: Path) -> None:
    db = tmp_path / "market.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE instruments (instrument_id INTEGER PRIMARY KEY, symbol TEXT)")
    con.execute("CREATE TABLE venue_candles (instrument_id INTEGER, resolution TEXT, t TEXT, o TEXT, h TEXT, l TEXT, c TEXT, v TEXT)")
    con.commit()
    con.close()

    reg = tmp_path / "reg.json"
    res = record_s1_s5_leader_journal(
        db, tmp_path / "s1-s5-leader-journal.jsonl", registration_path=reg, as_of=datetime(2026, 11, 24, tzinfo=UTC)
    )
    assert res["status"] == "INSUFFICIENT_CANDLES"
    reg_data = json.loads(reg.read_text(encoding="utf-8"))
    assert reg_data["strategy_id"] == "S1_S5_DROP_S2_ADMM_LEADER"
    assert reg_data["funded_authority"] is False
    assert reg_data["executor_state"] == "DISARMED"


def test_research_dashboard_bins_returns_and_renders_offline_html(tmp_path: Path) -> None:
    from gym.services.forward.research_dashboard import (
        compute_return_histogram,
        generate_research_dashboard,
    )

    hist = compute_return_histogram([-0.08, -0.01, 0.0, 0.004, 0.09])
    assert hist["stats"]["n"] == 5
    assert hist["counts"][0] == 1  # <-6% overflow tail
    assert hist["counts"][-1] == 1  # >+6% overflow tail

    out_html = tmp_path / "dashboard.html"
    res = generate_research_dashboard(tmp_path, out_html, db_path=None)
    html = out_html.read_text(encoding="utf-8")
    assert res["bytes"] > 5000
    assert "DISARMED" in html
    assert "http://" not in html and "https://" not in html
    assert "c-hist" in html and "c-strat" in html and "c-venue" in html
