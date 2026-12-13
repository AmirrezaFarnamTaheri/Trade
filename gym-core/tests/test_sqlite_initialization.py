"""Concurrent openers must inspect schema versions under the migration lock."""
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from gym.adapters.store import MarketDB
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.external_journal import ExternalJournal
from gym.services.fair_price import FairPriceJournal
from gym.services.holdout_ledger import HoldoutLedger
from gym.services.offline_review_journal import OfflineReviewJournal, ReviewUnsafe
from gym.services.probe_budget import ProbeBudgetBook
from gym.services.research_ledger import ResearchLedger
from gym.services.research_protocol import ResearchProtocol
from gym.services.trial_ledger import TrialLedger
from gym.services.venue_facts import VenueFactsJournal
from tests.test_offline_review_journal import preview

_KINDS = ["market", "research", "protocol", "offline", "experiment", "fair-price", "probe", "venue-facts", "external", "trial", "holdout"]


def _open_store(kind, root, path):
    factories = {"market": lambda: MarketDB(path), "research": lambda: ResearchLedger(path),
                 "protocol": lambda: ResearchProtocol(root), "offline": lambda: OfflineReviewJournal(path),
                 "experiment": lambda: ExperimentRegistry(root, store="demo"), "fair-price": lambda: FairPriceJournal(path),
                 "probe": lambda: ProbeBudgetBook(path, total_loss_limit="100", quote_asset="USDT"),
                 "venue-facts": lambda: VenueFactsJournal(path), "external": lambda: ExternalJournal(path),
                 "trial": lambda: TrialLedger(root), "holdout": lambda: HoldoutLedger(path)}
    return factories[kind]()


@pytest.mark.parametrize("kind", _KINDS)
def test_concurrent_first_open_serializes_schema_inspection(tmp_path, monkeypatch, kind):
    filename = {"protocol": "research_protocol.sqlite3", "experiment": "experiments.sqlite3",
                "trial": "trial_ledger.sqlite3"}.get(kind, "store.db")
    path = tmp_path / filename
    connect = sqlite3.connect
    seed = connect(path)
    seed.execute("PRAGMA journal_mode=WAL")
    seed.close()
    barrier = threading.Barrier(2)
    local = threading.local()

    class ConcurrentConnection(sqlite3.Connection):
        waited = False

        def _wait(self, sql):
            if not self.waited and sql.strip().upper().startswith("BEGIN"):
                self.waited = True
                barrier.wait(timeout=5)

        def execute(self, sql, *args):
            self._wait(sql)
            return super().execute(sql, *args)

        def executescript(self, sql):
            self._wait(sql)
            return super().executescript(sql)

    def tracked_connect(*args, **kwargs):
        conn = connect(*args, **kwargs, factory=ConcurrentConnection)
        local.connections.append(conn)
        return conn

    monkeypatch.setattr(sqlite3, "connect", tracked_connect)

    def open_store():
        local.connections = []
        try:
            _open_store(kind, tmp_path, path)
        finally:
            for conn in local.connections:
                conn.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(open_store) for _ in range(2)]
        for result in results:
            result.result()


@pytest.mark.parametrize("kind", _KINDS)
def test_first_open_retries_transient_wal_lock(tmp_path, monkeypatch, kind):
    connect = sqlite3.connect
    failures = []

    class BusyConnection(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql.strip().upper() == "PRAGMA JOURNAL_MODE=WAL" and not failures:
                failures.append(True)
                error = sqlite3.OperationalError("database is locked")
                error.sqlite_errorcode = sqlite3.SQLITE_BUSY
                raise error
            return super().execute(sql, *args)

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=BusyConnection))
    path = tmp_path / "store.db"
    store = _open_store(kind, tmp_path, path)
    (store.c if kind == "market" else store.conn).close()
    assert failures == [True]


def test_probe_initialization_cannot_commit_schema_without_immutable_limit(tmp_path, monkeypatch):
    connect = sqlite3.connect

    class InterruptedConnection(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql.strip().startswith("INSERT INTO probe_limits"):
                raise OSError("interrupted initial budget publication")
            return super().execute(sql, *args)

    path = tmp_path / "probe.db"
    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=InterruptedConnection))
        with pytest.raises(OSError, match="interrupted"):
            ProbeBudgetBook(path, total_loss_limit="100", quote_asset="USDT")
    with connect(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (0,)
        assert conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == []
    with ProbeBudgetBook(path, total_loss_limit="100", quote_asset="USDT") as book:
        assert book.conn.execute("SELECT quote_asset,total_loss_limit FROM probe_limits").fetchall() == [("USDT", "100")]


@pytest.mark.parametrize("kind", ["experiment", "fair-price"])
@pytest.mark.parametrize("unsupported", ["foreign", "foreign-current", "future"])
def test_initializer_preflight_preserves_unsupported_file(tmp_path, kind, unsupported):
    path = tmp_path / ("experiments.sqlite3" if kind == "experiment" else "store.db")
    with sqlite3.connect(path) as conn:
        if unsupported in ("foreign", "foreign-current"):
            conn.execute("CREATE TABLE unrelated(value TEXT)")
            if unsupported == "foreign-current":
                conn.execute("PRAGMA user_version=1")
        else:
            conn.execute("PRAGMA user_version=999")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        _open_store(kind, tmp_path, path)
    assert path.read_bytes() == before
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)


def test_offline_verification_uses_one_read_snapshot(tmp_path):
    path = tmp_path / "reviews.db"
    with OfflineReviewJournal(path) as writer, OfflineReviewJournal(path) as reader:
        conn = reader.conn

        class ConcurrentReview:
            fired = False

            def execute(self, sql, *args):
                if "FROM ticket_review_events ORDER BY sequence" in sql and not self.fired:
                    self.fired = True
                    key = writer.record(preview())
                    writer.review(key, "REJECT", at="2026-11-01T08:00:11Z")
                return conn.execute(sql, *args)

            def __getattr__(self, name):
                return getattr(conn, name)

        reader.conn = ConcurrentReview()
        try:
            reader._verify()
        except ReviewUnsafe as error:
            pytest.fail(f"valid concurrent review was reported as corruption: {error}")
        finally:
            reader.conn = conn
        assert reader.tickets()[0]["state"] == "REJECTED_OFFLINE"
