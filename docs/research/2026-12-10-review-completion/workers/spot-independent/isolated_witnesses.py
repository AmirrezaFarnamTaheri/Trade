"""Isolated /2 requests share the corrected pre-registration simulation boundary."""

from datetime import timedelta

import pytest

from gym.services import decision_workflow
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import source_fixture
from tests.test_paper_instruments import versioned_decision


@pytest.mark.parametrize("invalid", ["expires-before-settlement", "insufficient-fill-budget"])
def test_isolated_invalid_contract_does_not_register(tmp_path, monkeypatch, invalid):
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    monkeypatch.setattr(decision_workflow, "now_utc", lambda: START)
    request = versioned_decision()
    request["schema"] = "tradinggym-paper-decision-workflow/2"
    request.pop("expected_account_revision")
    request["mandate"]["opening_cash"] = "1000"
    if invalid == "expires-before-settlement":
        request["instruments"][0]["effective_to"] = (START + timedelta(seconds=1)).isoformat()
    else:
        request["instruments"][0]["rules"]["max_expected_partial_fills"] = 1
        request["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    root = tmp_path / "isolated"
    with pytest.raises(ValueError):
        decision_workflow.paper_decision_workflow(root, request, evidence_root=tmp_path / "evidence")
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone() == (0,)
