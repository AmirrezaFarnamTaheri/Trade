"""Archived GRU training must not ingest later prices or later-received revisions."""
import sqlite3
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from gym.domain.model import iso
from gym.services.forward import (
    champion_forward_journal,
    champion_v2_journal,
    forward_helpers,
)

CUTOFF = datetime(2025, 1, 10, 5, tzinfo=UTC)
SYMBOL = "BTCUSDT"


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "market.db"
    with sqlite3.connect(path) as con:
        con.executescript("""
            CREATE TABLE instruments(instrument_id TEXT PRIMARY KEY, symbol TEXT);
            CREATE TABLE venue_candles(instrument_id TEXT, resolution TEXT, t TEXT,
                o TEXT,h TEXT,l TEXT,c TEXT,v TEXT);
            CREATE TABLE candle_vintages(instrument_id TEXT, resolution TEXT, t TEXT,
                o TEXT,h TEXT,l TEXT,c TEXT,v TEXT, fetched_at TEXT);
            INSERT INTO instruments VALUES ('wallex:BTCUSDT','BTCUSDT');
        """)
        def add(resolution, at, close, fetched, *, latest):
            row = ("wallex:BTCUSDT", resolution, iso(at), str(close), str(close), str(close), str(close), "10")
            con.execute("INSERT INTO candle_vintages VALUES (?,?,?,?,?,?,?,?,?)", (*row, iso(fetched)))
            if latest:
                con.execute("INSERT INTO venue_candles VALUES (?,?,?,?,?,?,?,?)", row)
        midnight = CUTOFF.replace(hour=0)
        yesterday = midnight - timedelta(days=1)
        add("1d", yesterday, 100, midnight, latest=False)
        add("1d", yesterday, 900, CUTOFF + timedelta(hours=1), latest=True)
        add("1d", midnight, 999, CUTOFF + timedelta(days=1), latest=True)
        # Two closed 2h buckets, one incomplete bucket at the cutoff, and a future bar.
        for hour in range(7):
            start = midnight + timedelta(hours=hour)
            received = start + timedelta(hours=1)
            if hour == 1:
                add("1h", start, 101, received, latest=False)
                add("1h", start, 901, CUTOFF + timedelta(hours=2), latest=True)
            elif hour == 3:
                add("1h", start, 103, CUTOFF + timedelta(hours=2), latest=True)
            else:
                add("1h", start, 100 + hour, received, latest=True)
    return path


@pytest.mark.parametrize("version", [1, 2])
def test_training_reads_freeze_vintage_and_only_complete_closed_buckets(archive, tmp_path, monkeypatch, version):
    module = champion_forward_journal if version == 1 else champion_v2_journal
    train = module.train_and_freeze_gru_ignition if version == 1 else module.train_and_freeze_v2_gru
    monkeypatch.setattr(module, "BASE_13_SYMBOLS", (SYMBOL,))
    monkeypatch.setattr(module, "IGNITION_18_CRYPTO", (SYMBOL,))
    def slow(panel, _symbols, **_kwargs):
        assert [bar.close for bar in panel[SYMBOL]] == [100]
        return {}
    def extract(panel, _symbols, _breadth):
        assert [(bar.ts_avail, bar.close) for bar in panel[SYMBOL]] == [(CUTOFF.replace(hour=2), 101)]
        empty = ([], [], np.empty((0,)), np.empty((0,)))
        return empty if version == 1 else (*empty, np.empty((0,)))
    monkeypatch.setattr(module, "compute_slow_sleeves", slow)
    monkeypatch.setattr(module, "_extract_2h_breakout_sequences" if version == 1 else "_extract_11feat_coiled_spring_dataset", extract)
    if version == 2:
        monkeypatch.setattr(module, "extract_daily_breadth", lambda _: {})
    output = tmp_path / "weights.json"
    with pytest.raises(RuntimeError, match="Insufficient pre-cutoff"):
        train(archive, output, as_of=CUTOFF)
    assert not output.exists()


def test_missing_archived_versions_are_not_replaced_by_latest_rows(archive):
    with sqlite3.connect(archive) as con:
        con.execute("DELETE FROM candle_vintages")
    daily, hourly = forward_helpers.load_gru_training_panels(archive, (SYMBOL,), (SYMBOL,), CUTOFF)
    assert daily == {SYMBOL: []} and hourly == {SYMBOL: []}


def test_training_cutoff_requires_timezone(archive):
    with pytest.raises(ValueError, match="zoned"):
        forward_helpers.load_gru_training_panels(archive, (SYMBOL,), (SYMBOL,), CUTOFF.replace(tzinfo=None))


def test_training_snapshot_uses_one_read_transaction_and_pre_limit_cutoff(archive, monkeypatch):
    original = forward_helpers.load_keyed_candles
    seen = []
    def load(con, symbol, resolution, **kwargs):
        assert con.in_transaction
        assert kwargs["as_of"] == kwargs["knowledge_as_of"] == CUTOFF
        seen.append((con, resolution))
        rows = original(con, symbol, resolution, **kwargs)
        if resolution == "1d":
            with sqlite3.connect(archive) as writer:
                writer.execute("UPDATE candle_vintages SET c='777' WHERE resolution='1h'")
        return rows
    with sqlite3.connect(archive) as con:
        con.execute("PRAGMA journal_mode=WAL")
    monkeypatch.setattr(forward_helpers, "load_keyed_candles", load)
    daily, hourly = forward_helpers.load_gru_training_panels(archive, (SYMBOL,), (SYMBOL,), CUTOFF)
    assert len(seen) == 2 and seen[0][0] is seen[1][0]
    assert daily[SYMBOL][0].close == 100
    assert hourly[SYMBOL][0].close == 101
