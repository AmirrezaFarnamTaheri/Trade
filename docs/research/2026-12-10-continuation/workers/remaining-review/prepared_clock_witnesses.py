"""Completed historical retrieval must survive a new-execution clock refusal."""

import sqlite3
from datetime import timedelta

from gym.domain.model import parse_ts
from gym.services import autonomous_paper as coordinator
from gym.services.experiment_registry import ExperimentRegistry
from tests.test_autonomous_runner_plan import prepared_plan


def test_completed_prepared_result_remains_readable_after_clock_rollback(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    identity = value["jobs"][0]["registration_id"]
    saved = coordinator.resume_autonomous_paper_research(root, identity)
    with ExperimentRegistry(root, store="demo") as registry:
        at = parse_ts(registry.read(identity)["recorded_at"])
    monkeypatch.setattr(coordinator, "now_utc", lambda: at - timedelta(days=1))
    assert coordinator.saved_autonomous_paper_result(root, identity) == saved
    assert coordinator.resume_autonomous_paper_research(root, identity) == saved
    with sqlite3.connect(root / "experiments.sqlite3") as connection:
        assert connection.execute(
            "SELECT count(*) FROM events WHERE json_extract(body,'$.record_type')='RESULT'"
        ).fetchone()[0] == 1
