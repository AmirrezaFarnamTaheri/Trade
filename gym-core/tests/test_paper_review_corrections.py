"""Counterexamples from the 10 December 2026 published-head review."""

import copy
import sqlite3
from datetime import timedelta

import pytest

from gym.services import paper_workspace as workspace
from gym.services import persistent_paper as account
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import proposal
from tests.test_paper_workspace import request
from tests.test_persistent_paper import opening
from tests.test_persistent_paper_recovery import records, setup


@pytest.mark.parametrize("cutoff,consumed", [(60, 100), (100, 80)])
def test_new_operation_cannot_precede_predecessor_availability_and_rejection_adds_nothing(
        tmp_path, monkeypatch, cutoff, consumed):
    root, _, value, run = setup(tmp_path, monkeypatch)
    value.update(as_of=(START + timedelta(seconds=30)).isoformat(),
                 expires_at=(START + timedelta(minutes=5)).isoformat(), proposals=[])
    value["mandate"]["max_quote_age_seconds"] = 300
    monkeypatch.setattr(account, "now_utc", lambda: START + timedelta(seconds=90))
    previous = run()
    assert previous["report"]["status"] == "NO_ACTION"
    before = records(root)
    next_request = copy.deepcopy(value)
    next_request.update(request_id="new-clock-witness", expected_account_revision=2,
                        as_of=(START + timedelta(seconds=cutoff)).isoformat(), proposals=[proposal()])
    monkeypatch.setattr(account, "now_utc", lambda: START + timedelta(seconds=consumed))
    with pytest.raises(ValueError):
        account.persistent_paper_decision(root, next_request, evidence_root=tmp_path / "evidence")
    assert records(root) == before
    assert account.read_paper_account(root, "case-1") == previous
    assert run() == previous  # exact completed requests retain historical retrieval
    assert records(root) == before


@pytest.mark.parametrize("kind", ["empty", "foreign", "future"])
def test_failed_workspace_inspection_preserves_existing_journal_bytes_and_schema(tmp_path, kind):
    journal = tmp_path / "experiments.sqlite3"
    journal.touch()
    with sqlite3.connect(journal) as database:
        if kind == "foreign":
            database.execute("CREATE TABLE unrelated(value TEXT)")
        if kind == "future":
            database.execute("PRAGMA user_version=2")
    before = journal.read_bytes()
    with pytest.raises(ValueError):
        workspace.paper_workspace(tmp_path, request())
    assert journal.read_bytes() == before
    with sqlite3.connect(journal) as database:
        assert database.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        assert database.execute("PRAGMA user_version").fetchone()[0] == (2 if kind == "future" else 0)
        assert database.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == (
            [("unrelated",)] if kind == "foreign" else [])


def test_workspace_preserves_valid_delete_mode_journal_and_sees_live_wal(tmp_path):
    initial = account.initialize_paper_account(tmp_path, opening())
    journal = tmp_path / "experiments.sqlite3"
    with sqlite3.connect(journal) as database:
        assert database.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
    before = journal.read_bytes()
    assert workspace.paper_workspace(tmp_path, request())["accounts"][0]["state_id"] == initial["state_id"]
    assert journal.read_bytes() == before
    with ExperimentRegistry(tmp_path, store="demo"):
        second = account.initialize_paper_account(tmp_path, {**opening(), "initialization_id": "wal-account",
                                                            "account_id": "case-2"})
        assert (tmp_path / "experiments.sqlite3-wal").stat().st_size > 0
        view = workspace.paper_workspace(tmp_path, {**request(), "account_ids": ["case-2"]})
        assert view["accounts"][0]["state_id"] == second["state_id"]


@pytest.mark.parametrize("surface", ["account", "controller", "producer"])
def test_related_paper_readers_do_not_initialize_an_empty_existing_journal(tmp_path, surface):
    from gym.services.paper_controller import read_paper_controller
    from gym.services.paper_market_producer import read_paper_market_producer

    journal = tmp_path / "experiments.sqlite3"
    journal.touch()
    readers = {"account": account.read_paper_account, "controller": read_paper_controller,
               "producer": read_paper_market_producer}
    with pytest.raises(ValueError, match="initialized current-schema"):
        readers[surface](tmp_path, "case-1")
    assert journal.read_bytes() == b""


def test_shared_read_only_registry_refuses_writes(tmp_path):
    from gym.services.readonly_experiment_registry import ReadOnlyExperimentRegistry

    account.initialize_paper_account(tmp_path, opening())
    with ReadOnlyExperimentRegistry(tmp_path, store="demo") as reader:
        with pytest.raises(sqlite3.OperationalError, match="readonly|read-only"):
            reader.conn.execute("PRAGMA user_version=2")
        assert reader.conn.execute("PRAGMA user_version").fetchone()[0] == 1
