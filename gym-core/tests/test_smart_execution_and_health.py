"""Unit tests for Operational Health Watchdog and EnsembleGRU JSON export."""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from gym.services.forward.gru_engine import EnsembleGRU
from gym.services.forward.operational_health import run_operational_health_check


def test_ensemble_gru_json_roundtrip_is_bit_accurate(tmp_path: Path) -> None:
    rng = np.random.default_rng(7)
    x = rng.normal(size=(30, 8, 4))
    y = (x[:, -1, 0] > 0).astype(np.float64)
    ens = EnsembleGRU(input_dim=4, hidden_dim=6, task="binary", seeds=(11, 22))
    ens.fit(x, y, epochs=3, batch_size=15, lr=5e-3)
    before = ens.predict(x[:5])

    out_path = tmp_path / "gru-v1.json"
    ens.save_json(out_path, metadata={"strategy": "IGN18_2H"})
    loaded, meta = EnsembleGRU.load_json(out_path)
    after = loaded.predict(x[:5])
    assert meta["strategy"] == "IGN18_2H"
    assert np.allclose(before, after, atol=1e-12)


def test_operational_health_watchdog_reports_ok_on_fresh_fixtures(tmp_path: Path) -> None:
    import hashlib

    from gym.domain.strategies.forward_signals import BASE_13_SYMBOLS
    from gym.services.forward.gru_engine import EnsembleGRU

    now = datetime(2026, 11, 25, 0, 0, tzinfo=UTC)
    live = tmp_path / "data" / "live"
    fwd = tmp_path / "evidence" / "forward"
    (live / "allocation").mkdir(parents=True)
    (live / "models").mkdir(parents=True)
    fwd.mkdir(parents=True)

    # Fresh market.db covering expected 1d universe
    mdb = sqlite3.connect(live / "market.db")
    mdb.execute("CREATE TABLE instruments (instrument_id INTEGER PRIMARY KEY, symbol TEXT)")
    mdb.execute("CREATE TABLE book_top (ts_avail TEXT)")
    mdb.execute("CREATE TABLE trades (ts_avail TEXT)")
    mdb.execute("CREATE TABLE venue_candles (instrument_id INTEGER, resolution TEXT, t INTEGER)")
    fresh_iso = (now - timedelta(minutes=2)).isoformat()
    mdb.execute("INSERT INTO book_top VALUES (?)", (fresh_iso,))
    mdb.execute("INSERT INTO trades VALUES (?)", (fresh_iso,))
    expected_1d = tuple(dict.fromkeys(BASE_13_SYMBOLS + ("PAXGUSDT",)))
    for idx, sym in enumerate(expected_1d, start=1):
        mdb.execute("INSERT INTO instruments VALUES (?, ?)", (idx, sym))
        mdb.execute("INSERT INTO venue_candles VALUES (?, '1d', ?)", (idx, int((now - timedelta(hours=4)).timestamp())))
        mdb.execute("INSERT INTO venue_candles VALUES (?, '1h', ?)", (idx, int((now - timedelta(hours=2)).timestamp())))
    mdb.commit()
    mdb.close()

    # Minimal fresh multi_venue_quotes.sqlite3
    mv = sqlite3.connect(live / "multi_venue_quotes.sqlite3")
    mv.execute("CREATE TABLE venue_quotes (venue TEXT, symbol TEXT, ts_avail TEXT)")
    for s in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "PAXGUSDT"):
        mv.execute("INSERT INTO venue_quotes VALUES ('nobitex', ?, ?)", (s, fresh_iso))
    mv.commit()
    mv.close()

    # Fresh journals + valid frozen GRU weights + matching registrations
    for fn in ("s1-s5-leader-journal.jsonl", "champion-ensemble-journal.jsonl", "champion-v2-journal.jsonl", "mix-journal-v2.jsonl"):
        (live / "allocation" / fn).write_text(json.dumps({"as_of": fresh_iso}) + "\n", encoding="utf-8")
    for mfn, rfn, in_dim, task in (
        ("gru-ignition-v1.json", "champion-v1-registration.json", 6, "binary"),
        ("gru-ignition-v2-pathpnl.json", "champion-v2-registration.json", 11, "regression"),
    ):
        mpath = live / "models" / mfn
        EnsembleGRU(input_dim=in_dim, hidden_dim=4, task=task, seeds=(42,)).save_json(mpath)
        sha = hashlib.sha256(mpath.read_bytes()).hexdigest()
        (fwd / rfn).write_text(json.dumps({"gru_model_sha256": sha}), encoding="utf-8")

    rep = run_operational_health_check(tmp_path / "data", tmp_path / "evidence", now=now)
    assert rep["overall_status"] == "OK"
    assert rep["executor_state"] == "DISARMED"
    assert rep["executor_policy_state"] == "DECLARED_DISARMED"
    assert rep["executor_observed_status"] == "UNKNOWN"
