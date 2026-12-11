"""Schema ownership and SQLite-only storage must not depend on raw compression."""

import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from gym.adapters.store import MIGRATIONS, MarketDB
from gym.services.research_jobs import ResearchJobStore
from gym.services.research_ledger import ResearchLedger
from gym.services.research_protocol import ResearchProtocol


def test_sqlite_owners_are_independent_of_archive_codec(tmp_path):
    # Run in a new interpreter even when the real dependency is installed.
    source = Path(__file__).resolve().parents[1] / "src"
    code = '''
import builtins
import sys
from pathlib import Path

original_import = builtins.__import__
def guarded_import(name, *args, **kwargs):
    if name == "zstandard" or name.startswith("zstandard."):
        raise ModuleNotFoundError("archive codec intentionally unavailable", name=name)
    return original_import(name, *args, **kwargs)
builtins.__import__ = guarded_import
from gym.adapters.store import MarketDB, SegmentWriter
from gym.services.research_protocol import ResearchProtocol
from gym.services.research_ledger import ResearchLedger
from gym.services.research_jobs import ResearchJobStore
from gym.services.research_process import MULTICURRENCY_WORKER_SECONDS
from gym.services.research_backup import status
from gym.services.market_quality import ingestion_clock_metrics
from gym.services.l2_replay_inputs import FIDELITIES
from gym.domain.model import now_utc
root = Path(sys.argv[1])
market = MarketDB(root / "market.db")
assert market.schema_version == 8
assert status(root) is None
assert ingestion_clock_metrics(market)["samples"] == 0
assert "L2_DEPTH" in FIDELITIES
with ResearchLedger(root / "research.sqlite3") as ledger:
    assert ledger.conn.execute("PRAGMA user_version").fetchone() == (1,)
with ResearchProtocol(root) as protocol:
    assert protocol.conn.execute("PRAGMA user_version").fetchone() == (2,)
queue = ResearchJobStore(root)
assert queue.recent() == []
assert MULTICURRENCY_WORKER_SECONDS == 1800
raw = root / "raw"
try:
    SegmentWriter(raw, market).write("test", "{}", now_utc())
except ModuleNotFoundError as error:
    assert error.name == "zstandard"
else:
    raise AssertionError("archive write must require the actual codec")
assert not raw.exists(), "unavailable codec must fail before creating raw files"
assert market.c.execute("SELECT count(*) FROM segments").fetchone() == (0,)
market.c.close()
'''
    env = {**os.environ, "PYTHONPATH": str(source)}
    result = subprocess.run([sys.executable, "-c", code, str(tmp_path)], env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


def _store_path(root, kind):
    return root / {"market": "market.db", "ledger": "research.sqlite3",
                   "protocol": "research_protocol.sqlite3", "jobs": "research-jobs.sqlite3"}[kind]


def _open(root, kind):
    path = _store_path(root, kind)
    if kind == "market":
        MarketDB(path).c.close()
    elif kind == "ledger":
        with ResearchLedger(path):
            pass
    elif kind == "protocol":
        with ResearchProtocol(root):
            pass
    else:
        ResearchJobStore(root)


@pytest.mark.parametrize("kind", ["market", "ledger", "protocol", "jobs"])
@pytest.mark.parametrize("version", [0, 1, 999])
def test_foreign_schema_rejected_before_journal_mutation(tmp_path, kind, version):
    path = _store_path(tmp_path, kind)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE foreign_owner(value TEXT)")
        conn.execute("INSERT INTO foreign_owner VALUES('preserve')")
        conn.execute(f"PRAGMA user_version={version}")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        _open(tmp_path, kind)
    assert path.read_bytes() == before
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert conn.execute("SELECT value FROM foreign_owner").fetchone() == ("preserve",)


@pytest.mark.parametrize("kind,table,column", [
    ("market", "trades", "price"), ("ledger", "hypotheses", "body"),
    ("protocol", "observations", "body"), ("jobs", "research_jobs", "outcome_json"),
])
def test_current_owned_names_with_wrong_columns_are_not_adopted(tmp_path, kind, table, column):
    path = _store_path(tmp_path, kind)
    _open(tmp_path, kind)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(f"ALTER TABLE {table} RENAME COLUMN {column} TO unexpected_column")
        conn.execute("PRAGMA journal_mode=DELETE")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        _open(tmp_path, kind)
    assert path.read_bytes() == before


def test_protocol_v1_upgrade_keeps_observation_identity_and_unknown_receipt(tmp_path):
    path = _store_path(tmp_path, "protocol")
    with ResearchProtocol(tmp_path) as protocol:
        protocol.conn.execute("INSERT INTO observations VALUES('original','{}','2026-01-01T00:00:00Z',NULL)")
        protocol.conn.execute("ALTER TABLE observations DROP COLUMN received_at")
        protocol.conn.execute("PRAGMA user_version=1")
    with ResearchProtocol(tmp_path) as protocol:
        assert protocol.conn.execute("PRAGMA user_version").fetchone() == (2,)
        assert protocol.conn.execute("SELECT * FROM observations").fetchone() == (
            "original", "{}", "2026-01-01T00:00:00Z", None)
        with pytest.raises(sqlite3.IntegrityError, match="immutable observation"):
            protocol.conn.execute("UPDATE observations SET body='changed'")


@pytest.mark.parametrize("version", range(1, 9))
def test_market_migration_preserves_rows_at_each_historical_version(tmp_path, version):
    path = _store_path(tmp_path, "market")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript("".join(MIGRATIONS[:version]) + f"PRAGMA user_version={version};")
        conn.execute("INSERT INTO instruments(instrument_id,symbol) VALUES('wallex:BTCUSDT','BTCUSDT')")
    with closing(MarketDB(path).c) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (8,)
        assert conn.execute("SELECT instrument_id,symbol FROM instruments").fetchall() == [("wallex:BTCUSDT", "BTCUSDT")]
        assert conn.execute("PRAGMA quick_check").fetchone() == ("ok",)


@pytest.mark.parametrize("kind", ["market", "ledger", "protocol", "jobs"])
def test_concurrent_first_open_retains_one_schema(tmp_path, kind):
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_open, tmp_path, kind) for _ in range(4)]
        for future in futures:
            future.result(timeout=15)
    _open(tmp_path, kind)
    with closing(sqlite3.connect(_store_path(tmp_path, kind))) as conn:
        assert conn.execute("PRAGMA quick_check").fetchone() == ("ok",)


def test_queue_does_not_recreate_missing_database_on_write(tmp_path):
    store = ResearchJobStore(tmp_path)
    store.path.unlink()
    with pytest.raises(sqlite3.OperationalError):
        store.submit("campaign-status", {})
    assert not store.path.exists()


def test_queue_refuses_foreign_replacement_on_write(tmp_path):
    store = ResearchJobStore(tmp_path)
    store.path.unlink()
    with closing(sqlite3.connect(store.path)) as conn, conn:
        conn.execute("CREATE TABLE foreign_owner(value TEXT)")
        conn.execute("PRAGMA user_version=1")
    before = store.path.read_bytes()
    with pytest.raises(ValueError):
        store.recover()
    assert store.path.read_bytes() == before


def test_extra_unique_index_is_not_a_compatible_performance_index(tmp_path):
    path = _store_path(tmp_path, "jobs")
    _open(tmp_path, "jobs")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE UNIQUE INDEX foreign_rule ON research_jobs(state)")
        conn.execute("PRAGMA journal_mode=DELETE")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        _open(tmp_path, "jobs")
    assert path.read_bytes() == before


def test_nonunique_performance_index_remains_compatible(tmp_path):
    path = _store_path(tmp_path, "jobs")
    _open(tmp_path, "jobs")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE INDEX custom_created_at ON research_jobs(created_at)")
    store = ResearchJobStore(tmp_path)
    store.submit("campaign-status", {})
    assert len(store.recent()) == 1
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT 1 FROM sqlite_schema WHERE name='custom_created_at'").fetchone() == (1,)


def test_same_name_protocol_retention_trigger_cannot_be_substituted(tmp_path):
    path = _store_path(tmp_path, "protocol")
    _open(tmp_path, "protocol")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("DROP TRIGGER frozen_observation")
        conn.execute("CREATE TRIGGER frozen_observation BEFORE UPDATE ON observations BEGIN SELECT 1; END")
        conn.execute("PRAGMA journal_mode=DELETE")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        _open(tmp_path, "protocol")
    assert path.read_bytes() == before


def test_market_partial_optional_metadata_guards_refused(tmp_path):
    path = _store_path(tmp_path, "market")
    _open(tmp_path, "market")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("DROP TRIGGER public_venue_metadata_update")
        conn.execute("PRAGMA journal_mode=DELETE")
    before = path.read_bytes()
    for options in ({}, {"readonly": True}, {"publication_writer": True}):
        with pytest.raises(ValueError):
            MarketDB(path, **options)
        assert path.read_bytes() == before


def test_interrupted_market_migration_retains_previous_layout(tmp_path, monkeypatch):
    from gym.adapters import store

    path = _store_path(tmp_path, "market")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript("".join(MIGRATIONS[:7]) + "PRAGMA user_version=7;")
        conn.execute("INSERT INTO instruments(instrument_id,symbol) VALUES('wallex:BTCUSDT','BTCUSDT')")

    def interrupted(conn, script):
        conn.execute(script.split(";", 1)[0])
        raise OSError("interrupted schema transaction")

    with monkeypatch.context() as fault:
        fault.setattr(store, "execute_schema", interrupted)
        with pytest.raises(OSError, match="interrupted"):
            MarketDB(path)
    with closing(MarketDB(path, readonly=True).c) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (7,)
        assert "ts_pub" not in {row[1] for row in conn.execute("PRAGMA table_info(book_top)")}
        assert conn.execute("SELECT symbol FROM instruments").fetchone() == ("BTCUSDT",)
    with closing(MarketDB(path).c) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (8,)


def test_interrupted_protocol_migration_rolls_back_receipt_column(tmp_path, monkeypatch):
    from gym.services import research_protocol_schema as schema

    path = _store_path(tmp_path, "protocol")
    with ResearchProtocol(tmp_path) as protocol:
        protocol.conn.execute("INSERT INTO observations VALUES('original','{}','2026-01-01T00:00:00Z',NULL)")
        protocol.conn.execute("ALTER TABLE observations DROP COLUMN received_at")
        protocol.conn.execute("PRAGMA user_version=1")
    original = schema.protocol_schema_version

    def interrupted(conn):
        version = original(conn)
        if version == 2:
            raise OSError("interrupted after DDL")
        return version

    with monkeypatch.context() as fault:
        fault.setattr(schema, "protocol_schema_version", interrupted)
        with pytest.raises(OSError, match="interrupted"):
            ResearchProtocol(tmp_path)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (1,)
        assert conn.execute("SELECT * FROM observations").fetchone() == ("original", "{}", "2026-01-01T00:00:00Z")
    with ResearchProtocol(tmp_path) as protocol:
        assert protocol.conn.execute("SELECT received_at FROM observations").fetchone() == (None,)


@pytest.mark.parametrize("kind", ["jobs", "ledger"])
def test_table_constraint_replacement_is_refused_without_mutation(tmp_path, kind):
    from gym.services import research_jobs_schema, research_ledger_schema

    if kind == "jobs":
        ddl = research_jobs_schema.SCHEMA.replace("request_key TEXT NOT NULL UNIQUE", "request_key TEXT NOT NULL")
    else:
        ddl = research_ledger_schema.SCHEMA.replace("REFERENCES jobs(id)", "")
    path = _store_path(tmp_path, kind)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(ddl)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        _open(tmp_path, kind)
    assert path.read_bytes() == before
