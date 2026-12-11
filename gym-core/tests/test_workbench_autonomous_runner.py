"""Prepared CLI plans resume through the actual isolated paper worker."""

import json

import pytest

from gym.cli import main
from gym.services.autonomous_runner_plan import SCHEMA
from tests.test_autonomous_paper import native_fixture, request
from tests.test_autonomous_paper_shared import shared_request
from tests.test_workbench_cli import write


@pytest.mark.parametrize("request_factory", [request, shared_request])
def test_prepare_and_runner_cli_freeze_before_execution_and_recover_exact_result(tmp_path, capsys, request_factory):
    source, root = tmp_path / "source", tmp_path / "runs"
    native_fixture(source).c.close()
    value = request_factory()
    request_path = write(tmp_path / "request.json", value)
    assert main(["workbench", "autonomous-prepare", str(root), request_path,
                 "--market-root", str(source)]) == 0
    receipt = json.loads(capsys.readouterr().out)
    (source / "market.db").unlink()
    job = {key: receipt[key] for key in ("registration_id", "request_sha256", "source_sha256")}
    plan = {"schema": SCHEMA, "runner_id": "cli-runner", "max_jobs": 1,
            "wall_seconds": 120, "worker_seconds": 60,
            "jobs": [{**job, "job_id": "first", "not_before": "2020-01-01T00:00:00Z"}]}
    plan_path = write(tmp_path / "plan.json", plan)
    arguments = ["workbench", "autonomous-runner", str(root), plan_path,
                 "--delivery-root", str(tmp_path / "delivery")]
    assert main(arguments) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["state"] == "COMPLETED" and first["jobs_executed"] == 1
    delivered = json.loads(next((tmp_path / "delivery").glob("*.json")).read_text())
    assert delivered["result"]["schema"] == value["schema"]
    if request_factory is shared_request:
        assert delivered["result"]["report"]["cross_account_capacity"] == "SHARED_BEST_LEVEL_RECEIPT_BUDGET_V1"
    assert main(arguments) == 0
    retry = json.loads(capsys.readouterr().out)
    assert retry["reports_recovered"] == 1 and retry["jobs_executed"] == 0
    assert retry["jobs"][0]["record_id"] == first["jobs"][0]["record_id"]
