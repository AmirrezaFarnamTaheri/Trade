"""Independent interruption and live-read witnesses for consolidated journal owners."""

import sqlite3

import pytest

from gym.services.experiment_registry import ExperimentRegistry
from gym.services.fair_price import FairPriceJournal
from gym.services.probe_budget import ProbeBudgetBook
from gym.services.readonly_experiment_registry import ReadOnlyExperimentRegistry


@pytest.mark.parametrize("kind", ["probe", "experiment"])
def test_interrupt_after_complete_initial_contents_cannot_publish_a_partial_constructor(tmp_path, monkeypatch, kind):
    connect = sqlite3.connect
    path = tmp_path / ("experiments.sqlite3" if kind == "experiment" else "probe.db")

    class Interrupted(sqlite3.Connection):
        def execute(self, sql, *args):
            result = super().execute(sql, *args)
            if ((kind == "probe" and sql.strip().startswith("INSERT INTO probe_limits"))
                    or (kind == "experiment" and sql.strip().upper() == "PRAGMA MAIN.QUICK_CHECK")):
                raise KeyboardInterrupt("after complete initial contents before commit")
            return result

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=Interrupted))
        with pytest.raises(KeyboardInterrupt, match="before commit"):
            if kind == "probe":
                ProbeBudgetBook(path, total_loss_limit="11", quote_asset="USDT")
            else:
                ExperimentRegistry(tmp_path, store="demo")
    with connect(path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (0,)
        assert conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','trigger')").fetchall() == []
    if kind == "probe":
        with ProbeBudgetBook(path, total_loss_limit="11", quote_asset="USDT") as book:
            assert book.remaining() == "11"
    else:
        with ExperimentRegistry(tmp_path, store="demo") as registry:
            assert registry.conn.execute("PRAGMA user_version").fetchone() == (1,)


def test_shared_readonly_owner_allows_caller_snapshot_and_sees_wal_without_writing(tmp_path):
    with ExperimentRegistry(tmp_path, store="demo") as writer:
        first = writer.append("RESEARCH_NOTES", None, {"witness": 1})
        with ReadOnlyExperimentRegistry(tmp_path, store="demo") as reader:
            assert not reader.conn.in_transaction
            reader.conn.execute("BEGIN")
            assert reader.conn.execute("SELECT count(*) FROM events").fetchone() == (1,)
            second = writer.append("RESEARCH_NOTES", None, {"witness": 2})
            assert reader.conn.execute("SELECT count(*) FROM events").fetchone() == (1,)
            assert reader.read(first["id"])["witness"] == 1
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                reader.append("RESEARCH_NOTES", None, {"witness": 3})
            reader.conn.rollback()
            assert reader.read(second["id"])["witness"] == 2
            assert reader.conn.execute("SELECT count(*) FROM events").fetchone() == (2,)


@pytest.mark.parametrize("kind", ["experiment", "fair-price"])
def test_supported_version_number_cannot_turn_a_foreign_file_into_a_journal(tmp_path, kind):
    path = tmp_path / ("experiments.sqlite3" if kind == "experiment" else "fair.db")
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE unrelated(value TEXT); PRAGMA user_version=1;")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="schema|retention"):
        if kind == "experiment":
            ExperimentRegistry(tmp_path, store="demo")
        else:
            FairPriceJournal(path)
    assert path.read_bytes() == before
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
