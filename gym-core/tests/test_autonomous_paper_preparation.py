"""Frozen preparation separates scheduling from financial research execution."""

import copy
import sqlite3
from datetime import timedelta

import pytest

from gym.services import autonomous_paper as coordinator
from gym.services.experiment_registry import ExperimentRegistry
from tests.test_autonomous_paper import native_fixture, request


def test_prepared_replay_uses_its_snapshot_after_original_source_disappears(tmp_path):
    source, root = tmp_path / "source", tmp_path / "runs"
    native_fixture(source).c.close()
    value = request()
    prepared = coordinator.prepare_autonomous_paper_research(root, value, market_root=source)
    assert coordinator.saved_autonomous_paper_result(root, prepared["registration_id"]) is None
    (source / "market.db").unlink()
    result = coordinator.resume_autonomous_paper_research(root, prepared["registration_id"])
    assert result["report"]["accounts"][0]["generated_intents"]
    assert result == coordinator.saved_autonomous_paper_result(root, prepared["registration_id"])
    assert result == coordinator.resume_autonomous_paper_research(root, prepared["registration_id"])
    with sqlite3.connect(root / "experiments.sqlite3") as connection:
        assert connection.execute("SELECT json_extract(body,'$.record_type') FROM events ORDER BY seq").fetchall() == [
            ("REGISTRATION",), ("RESULT",)]


def test_prepare_binds_request_identity_and_resume_refuses_another_store(tmp_path):
    source, root = tmp_path / "source", tmp_path / "runs"
    native_fixture(source).c.close()
    value = request()
    prepared = coordinator.prepare_autonomous_paper_research(root, value, market_root=source)
    assert prepared == coordinator.prepare_autonomous_paper_research(root, value, market_root=source)
    changed = copy.deepcopy(value)
    changed["accounts"][0]["opening_cash"] = "1100"
    with pytest.raises(ValueError, match="different inputs"):
        coordinator.prepare_autonomous_paper_research(root, changed, market_root=source)
    with pytest.raises(ValueError, match="store mismatch"):
        coordinator.resume_autonomous_paper_research(root, prepared["registration_id"], store="live")
    with pytest.raises(ValueError, match="unknown autonomous"):
        coordinator.resume_autonomous_paper_research(root, "0" * 64)
    with ExperimentRegistry(root, store="demo") as registry:
        other = registry.append("EXPERIMENT", None, {"description": "unrelated"})
    with pytest.raises(ValueError, match="frozen autonomous"):
        coordinator.resume_autonomous_paper_research(root, other["id"])


def test_unfinished_registration_refuses_changed_engine_without_losing_identity(tmp_path, monkeypatch):
    source, root = tmp_path / "source", tmp_path / "runs"
    native_fixture(source).c.close()
    prepared = coordinator.prepare_autonomous_paper_research(root, request(), market_root=source)
    with monkeypatch.context() as altered:
        altered.setattr(coordinator, "_engine_identity", lambda: {"engine": "changed"})
        with pytest.raises(ValueError, match="registered code/runtime"):
            coordinator.resume_autonomous_paper_research(root, prepared["registration_id"])
    assert coordinator.saved_autonomous_paper_result(root, prepared["registration_id"]) is None
    result = coordinator.resume_autonomous_paper_research(root, prepared["registration_id"])
    assert result["registration_id"] == prepared["registration_id"]
    with monkeypatch.context() as altered:
        altered.setattr(coordinator, "_engine_identity", lambda: {"engine": "changed"})
        assert coordinator.saved_autonomous_paper_result(root, prepared["registration_id"]) == result


def test_saved_result_read_does_not_create_an_unknown_journal(tmp_path):
    with pytest.raises(ValueError, match="existing autonomous"):
        coordinator.saved_autonomous_paper_result(tmp_path / "absent", "0" * 64)
    assert not (tmp_path / "absent").exists()


def test_prepared_execution_cannot_start_before_its_registered_clock(tmp_path, monkeypatch):
    source, root = tmp_path / "source", tmp_path / "runs"
    native_fixture(source).c.close()
    prepared = coordinator.prepare_autonomous_paper_research(root, request(), market_root=source)
    with ExperimentRegistry(root, store="demo") as registry:
        registration = registry.read(prepared["registration_id"])
    earlier = coordinator.parse_ts(registration["recorded_at"]) - timedelta(seconds=1)
    with monkeypatch.context() as altered:
        altered.setattr(coordinator, "now_utc", lambda: earlier)
        with pytest.raises(ValueError, match="clock cannot precede"):
            coordinator.resume_autonomous_paper_research(root, prepared["registration_id"])
    assert coordinator.saved_autonomous_paper_result(root, prepared["registration_id"]) is None
    result = coordinator.resume_autonomous_paper_research(root, prepared["registration_id"])
    assert result["registration_id"] == prepared["registration_id"]
