"""The public paper command preserves its native lineage and exact retries."""

import json

from gym.cli import main
from gym.services import decision_workflow as workflow
from tests.support import START
from tests.test_decision_workflow import proposal, request, source_fixture
from tests.test_workbench_cli import write


def test_paper_workflow_cli_reconciles_and_replays_immutable_receipt(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    evidence = tmp_path / "evidence"
    _, observation = source_fixture(evidence)
    value = request()
    value["proposals"] = [proposal()]
    path = write(tmp_path / "request.json", value)
    args = ["workbench", "paper-workflow", str(tmp_path / "runs"), path,
            "--evidence-root", str(evidence), "--store", "demo"]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    report = result["report"]
    assert report["status"] == "SIMULATED"
    assert report["account"]["reconciliation_breaks"] == 0
    assert report["source_observation_ids"] == [observation]
    assert report["financial_account_updated"] is report["funded_authority"] is False
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == result


def test_paper_workflow_cli_rejects_noncanonical_json_before_initialization(tmp_path, capsys):
    path, root = tmp_path / "request.json", tmp_path / "absent"
    path.write_text('{"schema":"a","schema":"b"}', encoding="utf-8")
    assert main(["workbench", "paper-workflow", str(root), str(path),
                 "--evidence-root", str(tmp_path / "missing")]) == 2
    assert "duplicate" in capsys.readouterr().err
    assert not root.exists()
