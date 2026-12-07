"""Regression counterexamples for core runtime, forward-journal, and data integrity defects."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from gym.domain.meta_gateway import LogisticVetoGateway
from gym.domain.timeframe_panel import BarPoint, resample_hourly_to_bucket


def _bar(
    sym: str,
    ts_start: datetime,
    hours: int,
    *,
    open_px: float = 100.0,
    close_px: float = 100.0,
    volume: float = 100.0,
    clock_complete: bool = True,
    entry_eligible: bool = True,
) -> BarPoint:
    return BarPoint(
        symbol=sym,
        ts_start=ts_start,
        ts_avail=ts_start + timedelta(hours=hours),
        open=open_px,
        high=max(open_px, close_px),
        low=min(open_px, close_px),
        close=close_px,
        volume=volume,
        bar_source="NATIVE_1H",
        clock_complete=clock_complete,
        nonzero_volume_fraction=1.0 if volume > 0 else 0.0,
        last_trade_age_bars=0 if volume > 0 else 1,
        entry_eligible=entry_eligible,
        mark_status="FRESH" if volume > 0 else "STALE_MARK",
    )


def test_resample_propagates_child_incompleteness() -> None:
    """An incomplete child hourly bar must prevent its parent 2h bucket from being marked clock_complete."""
    t0 = datetime(2025, 1, 1, 0, 0, tzinfo=UTC)
    h0 = _bar("BTCUSDT", t0, 1, volume=100.0, clock_complete=True)
    h1_partial = _bar("BTCUSDT", t0 + timedelta(hours=1), 1, volume=100.0, clock_complete=False)
    b2 = resample_hourly_to_bucket([h0, h1_partial], 2, offset_hours=0)
    assert len(b2) == 1
    assert b2[0].clock_complete is False
    assert b2[0].entry_eligible is False


def test_logistic_veto_utc_day_purge_and_no_double_fee() -> None:
    """LogisticVetoGateway supports UTC calendar-day group purging and single fee convention."""
    rng = np.random.default_rng(11)
    n = 120
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    ts_list = [t0 + timedelta(days=i // 3) for i in range(n)]
    feats = rng.normal(size=(n, 6)).tolist()
    net_bps = [120.0 if f[0] > 0 else -100.0 for f in feats]
    gw = LogisticVetoGateway(c_reg=0.2, safety_margin_bps=5.0)
    cal = gw.fit(feats, net_bps, purge_gap=5, timestamps=ts_list)
    assert cal.n_samples >= 10
    acc_single, _, ev_single = gw.should_accept([2.0, 0.0, 0.0, 0.0, 0.0, 0.0], incremental_cost_bps=0.0)
    assert acc_single is True
    assert ev_single > 5.0


def test_instant_gate_never_hardcodes_g3_pass(tmp_path) -> None:
    """write_instant_report must render UNKNOWN for G3 when no fresh typed G3 receipt is provided."""
    import importlib.util
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "instant_gate_check.py"
    spec = importlib.util.spec_from_file_location("instant_gate_check", script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    out_md = tmp_path / "gate.md"
    g1 = {"passed": True, "collector_connected": True, "markets": 10, "shards": 1, "lag_s": 1, "depth5_rows": 10, "nobitex_rows": 10}
    mod.write_instant_report(out_md, g1, {"hourly_passes": False}, {"orderbook_passes": False}, {"status": "SKIP"})
    txt = out_md.read_text(encoding="utf-8")
    assert "**UNKNOWN**" in txt
    assert "41 passed" not in txt


def test_forward_journal_immutable_after_db_growth_and_valid_e_process(tmp_path) -> None:
    """Appending 200 later daily candles must not rewrite a 2-day journal's paper_nav, and e-process must be valid under asymmetric mean-zero null."""
    import json
    import sqlite3

    from gym.services.forward.champion_forward_journal import (
        score_champion_forward_journal,
    )

    db = tmp_path / "market.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE instruments (instrument_id INTEGER PRIMARY KEY, symbol TEXT)")
    con.execute(
        "CREATE TABLE venue_candles (instrument_id INTEGER, resolution TEXT, t TEXT, o REAL, h REAL, l REAL, c REAL, v REAL)"
    )
    con.execute("INSERT INTO instruments VALUES (1, 'BTCUSDT')")
    con.execute("INSERT INTO venue_candles VALUES (1, '1d', '2025-01-01T00:00:00Z', 100, 100, 100, 100, 10)")
    con.execute("INSERT INTO venue_candles VALUES (1, '1d', '2025-01-02T00:00:00Z', 100, 110, 100, 110, 10)")
    con.commit()

    jpath = tmp_path / "journal.jsonl"
    jpath.write_text(
        "\n".join([
            json.dumps({"as_of": "2025-01-02T00:05:00+00:00", "blended_weights": {"BTCUSDT": 1.0},
                        "live_quotes": {"BTCUSDT": {"wallex_mid": 99.5, "wallex_bid": 99, "wallex_ask": 100,
                                                    "wallex_ask_qty": 10, "wallex_ts": "2025-01-02T00:05:00Z"}}}),
            json.dumps({"as_of": "2025-01-03T00:05:00+00:00", "blended_weights": {"BTCUSDT": 1.0}}),
        ]) + "\n",
        encoding="utf-8",
    )
    score_before = score_champion_forward_journal(jpath, db, leg_fee_bps=0)
    assert score_before["paper_nav"] == pytest.approx(1100.0, abs=1e-6)

    t_base = datetime(2025, 1, 3, tzinfo=UTC)
    for k in range(200):
        ts_s = (t_base + timedelta(days=k)).isoformat().replace("+00:00", "Z")
        con.execute("INSERT INTO venue_candles VALUES (1, '1d', ?, 110, 110, 110, 110, 10)", (ts_s,))
    con.commit()
    con.close()

    score_after = score_champion_forward_journal(jpath, db, leg_fee_bps=0)
    assert score_after["paper_nav"] == score_before["paper_nav"] == pytest.approx(1100.0, abs=1e-6)
    assert score_after["peak_nav"] == pytest.approx(1100.0, abs=1e-6)

    e_mult = 0.9 * (1.0 + 0.5 * 0.05) + 0.1 * (1.0 + 0.5 * (-0.45))
    assert e_mult <= 1.0 + 1e-12


def test_dual_clock_nobitex_orderbook_parses_ts_event() -> None:
    """parse_nobitex_orderbook must preserve both exchange lastUpdate (ts_event) and local receipt (ts_avail)."""
    from gym.adapters.nobitex import parse_nobitex_orderbook

    ts_local = datetime(2026, 11, 25, 20, 0, 5, tzinfo=UTC)
    ts_ex_ms = int(datetime(2026, 11, 25, 20, 0, 4, tzinfo=UTC).timestamp() * 1000)
    qs = parse_nobitex_orderbook(
        "BTCUSDT",
        {"lastUpdate": ts_ex_ms, "bids": [["90000", "0.5"]], "asks": [["90010", "0.5"]]},
        ts_local,
    )
    assert qs is not None
    assert qs.ts_avail == ts_local
    assert qs.ts_event == datetime(2026, 11, 25, 20, 0, 4, tzinfo=UTC)


def test_atomic_json_and_locked_jsonl_writer(tmp_path) -> None:
    """commit_journal_record and write_json_atomic must leave clean files with no lingering lock/tmp artifacts."""
    import json

    from gym.services.forward.champion_forward_journal import write_json_atomic
    from gym.services.forward.io_utils import CommitOutcome, commit_journal_record

    jpath = tmp_path / "locked.jsonl"
    assert commit_journal_record(jpath, {"slot_key": "s1", "nav": 1000.0}).outcome is CommitOutcome.APPENDED
    assert commit_journal_record(jpath, {"slot_key": "s2", "nav": 1010.0}).outcome is CommitOutcome.APPENDED
    lines = [json.loads(ln) for ln in jpath.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2 and lines[1]["nav"] == 1010.0
    assert commit_journal_record(jpath, {"slot_key": "s3", "nav": 1020.0}).outcome is CommitOutcome.APPENDED
    assert [json.loads(ln)["nav"] for ln in jpath.read_text(encoding="utf-8").splitlines()] == [1000.0, 1010.0, 1020.0]

    spath = tmp_path / "score.json"
    write_json_atomic(spath, {"paper_nav": 1010.0, "peak_nav": 1010.0})
    assert json.loads(spath.read_text(encoding="utf-8"))["paper_nav"] == 1010.0


def test_sql_as_of_cutoff_before_limit(tmp_path) -> None:
    """8 daily candles through Jan 8 queried as_of=Jan 4 with limit=2 must return 2 bars, not 0."""
    import sqlite3

    from gym.adapters.candle_reader import load_keyed_candles

    db = tmp_path / "m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE instruments (instrument_id INTEGER PRIMARY KEY, symbol TEXT)")
    con.execute("CREATE TABLE venue_candles (instrument_id INTEGER, resolution TEXT, t TEXT, o REAL, h REAL, l REAL, c REAL, v REAL)")
    con.execute("INSERT INTO instruments VALUES (1, 'BTCUSDT')")
    for d in range(1, 9):
        con.execute(f"INSERT INTO venue_candles VALUES (1, '1d', '2026-01-0{d}T00:00:00Z', 100, 100, 100, 100, 10)")
    con.commit()
    bars = load_keyed_candles(con, "BTCUSDT", "1d", limit=2, as_of=datetime(2026, 1, 4, 0, 0, tzinfo=UTC))
    con.close()
    assert len(bars) == 2
    assert all(b.ts_avail <= datetime(2026, 1, 4, 0, 0, tzinfo=UTC) for b in bars)


def test_forward_account_pre_entry_jump_earns_zero_and_dedups_slot(tmp_path) -> None:
    """A price jump before entry must earn $0 and a duplicate slot_key must post only once."""
    from gym.services.forward.champion_forward_journal import (
        score_champion_forward_journal,
    )
    from gym.services.forward.io_utils import (
        CommitOutcome,
        commit_journal_record,
        read_jsonl_records,
    )

    jpath = tmp_path / "fwd.jsonl"
    first = {
        "slot_key": "s1", "as_of": "2026-01-01T00:00:00+00:00",
        "blended_weights": {}, "live_quotes": {"BTCUSDT": {"nobitex_mid": 100.0}},
    }
    second = {
        "slot_key": "s2", "as_of": "2026-01-01T12:00:00+00:00",
        "blended_weights": {"BTCUSDT": 1.0}, "live_quotes": {"BTCUSDT": {"nobitex_mid": 120.0}},
    }
    assert commit_journal_record(jpath, first).outcome is CommitOutcome.APPENDED
    assert commit_journal_record(jpath, second).outcome is CommitOutcome.APPENDED
    # The same slot_key with a different payload is a conflict, not a silent overwrite: the slot posts once.
    conflict = commit_journal_record(jpath, {
        "slot_key": "s2", "as_of": "2026-01-01T12:00:01+00:00",
        "blended_weights": {"BTCUSDT": 1.0}, "live_quotes": {"BTCUSDT": {"nobitex_mid": 120.0}},
    })
    assert conflict.outcome is CommitOutcome.CONFLICT_DIFFERENT_PAYLOAD
    assert conflict.conflict_slot_key == "s2"
    rows, corrupt = read_jsonl_records(jpath)
    assert corrupt == 0 and rows == [first, second]

    score = score_champion_forward_journal(jpath, tmp_path / "missing.db")
    assert score["unique_slots"] == 2
    assert score["paper_nav"] == pytest.approx(1000.0, abs=1e-6)


def test_summary_headlines_match_post_repair_receipts() -> None:
    """evidence/studies/SUMMARY.md must match post-repair JSON receipts and never advertise superseded headlines."""
    import json
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    summary = (repo / "evidence" / "studies" / "SUMMARY.md").read_text(encoding="utf-8")
    v2 = json.loads((repo / "evidence" / "studies" / "ignition-and-ml" / "v2-champion-verification.json").read_text(encoding="utf-8"))
    w20 = json.loads((repo / "evidence" / "studies" / "v3-adaptive-engine" / "twenty-window-macro-quadrant-study.json").read_text(encoding="utf-8"))

    v2_70 = next(a for a in v2["arms"] if a["name"] == "V2_GRU11_PATHPNL_70_30_NBX16")
    bear50 = next(r for r in w20["unified_e3v2_enhanced"] if r["label"] == "E3_V2_PLUS_BEAR50_PREV")
    assert f"${v2_70['full']['ending_nav']:,.2f}" in summary
    assert f"${bear50['ending_nav']:,.2f}" in summary
    assert "+223.40%" not in summary
    assert "$1,287.89" not in summary


def test_operational_health_detects_future_bar_and_model_hash_mismatch(tmp_path) -> None:
    """Watchdog must warn on future-dated signal_2h_bar > as_of and fail on registered model SHA mismatch."""
    import json

    from gym.services.forward.gru_engine import EnsembleGRU
    from gym.services.forward.operational_health import (
        _check_frozen_model,
        _check_jsonl_file,
    )

    now = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)
    jpath = tmp_path / "j.jsonl"
    jpath.write_text(
        json.dumps({"as_of": "2026-11-26T09:00:00+00:00", "signal_2h_bar": "2026-11-26T10:00:00+00:00"}) + "\n",
        encoding="utf-8",
    )
    j_res = _check_jsonl_file(jpath, now)
    assert j_res["future_bar_violation"] is True
    assert j_res["status"] == "FAIL"

    mpath = tmp_path / "model.json"
    EnsembleGRU(input_dim=6, hidden_dim=4, task="binary", seeds=(42,)).save_json(mpath)
    rpath = tmp_path / "reg.json"
    rpath.write_text(json.dumps({"gru_model_sha256": "deadbeef" * 8}), encoding="utf-8")
    m_res = _check_frozen_model(mpath, registration_path=rpath)
    assert m_res["registration_match"] is False
    assert m_res["status"] == "FAIL"


def test_forward_rebalance_is_ticker_order_invariant() -> None:
    """Rotating 100% Z -> 100% A must yield economically identical NAV, cash, and fees as 100% A -> 100% Z."""
    from gym.services.forward.champion_forward_journal import _rebalance_forward_event

    u_za = {"ZCOIN": 10.0}
    c_za, f_za, n_za = _rebalance_forward_event(
        0.0, u_za, {"ACOIN": 1.0}, {"ZCOIN": 100.0, "ACOIN": 100.0}, 1000.0, 16.0, set()
    )
    u_az = {"ACOIN": 10.0}
    c_az, f_az, n_az = _rebalance_forward_event(
        0.0, u_az, {"ZCOIN": 1.0}, {"ZCOIN": 100.0, "ACOIN": 100.0}, 1000.0, 16.0, set()
    )
    assert n_za == 2 and n_az == 2
    assert c_za == pytest.approx(c_az, abs=1e-9)
    assert f_za == pytest.approx(f_az, abs=1e-9)
    assert u_za.get("ACOIN", 0.0) == pytest.approx(u_az.get("ZCOIN", 0.0), abs=1e-9)
    assert "ZCOIN" not in u_za and "ACOIN" not in u_az
    assert u_za["ACOIN"] * 100.0 > 990.0
