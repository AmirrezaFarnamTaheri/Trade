"""The public PAPER account CLI preserves authoritative revisions and exact retries."""

import json

from gym.cli import main
from gym.services.persistent_paper_example import create_persistent_paper_example
from tests.test_workbench_cli import write


def test_persistent_account_cli_initializes_continues_and_reads_one_canonical_history(tmp_path, capsys):
    example = create_persistent_paper_example(tmp_path / "evidence")
    root = str(tmp_path / "account")
    initial_path = write(tmp_path / "initial.json", example["initialization"])
    decision_path = write(tmp_path / "decision.json", example["decision"])
    assert main(["workbench", "paper-account-init", root, initial_path]) == 0
    initial = json.loads(capsys.readouterr().out)
    assert initial["revision"] == 1
    decision_args = ["workbench", "paper-account-decision", root, decision_path,
                     "--evidence-root", str(tmp_path / "evidence")]
    assert main(decision_args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["revision"] == 2 and result["previous_state_id"] == initial["state_id"]
    assert result["report"]["status"] == "SIMULATED"
    assert main(["workbench", "paper-account", root, "paper-example"]) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert main(decision_args) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert main(["workbench", "paper-account-init", root, initial_path]) == 0
    assert json.loads(capsys.readouterr().out) == initial
    assert main(["workbench", "paper-account", root, "paper-example", "--store", "live"]) == 2
    assert "not initialized" in capsys.readouterr().err


def test_wrong_revision_cannot_reinitialize_or_advance_account_through_cli(tmp_path, capsys):
    example = create_persistent_paper_example(tmp_path / "evidence")
    root = str(tmp_path / "account")
    initial_path = write(tmp_path / "initial.json", example["initialization"])
    assert main(["workbench", "paper-account-init", root, initial_path]) == 0
    initial = json.loads(capsys.readouterr().out)
    example["decision"]["expected_account_revision"] = 2
    decision_path = write(tmp_path / "decision.json", example["decision"])
    assert main(["workbench", "paper-account-decision", root, decision_path,
                 "--evidence-root", str(tmp_path / "evidence")]) == 2
    assert "revision" in capsys.readouterr().err
    assert main(["workbench", "paper-account", root, "paper-example"]) == 0
    assert json.loads(capsys.readouterr().out) == initial
