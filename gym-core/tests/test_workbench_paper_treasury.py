"""The public treasury command records a read-only, scope-bound canonical assessment."""

import copy
import json

from gym.cli import main
from tests.test_paper_treasury_reassessment import setup
from tests.test_workbench_cli import write


def test_treasury_cli_preserves_reserved_cash_and_returns_exact_prior_assessment(tmp_path, capsys, monkeypatch):
    root, initial, value, _ = setup(tmp_path, monkeypatch, cash="300")
    path = write(tmp_path / "treasury.json", value)
    command = ["workbench", "paper-treasury-reassess", str(root), path, "--store", "demo"]
    assert main(command) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["report"]["account_state_id"] == initial["state_id"]
    assert result["report"]["physical_cash_backing_shortfall_quanta"] == 0
    assert result["report"]["protected_treasury_quote_quanta"] == 300000000
    assert result["report"]["canonical_available_quote_quanta"] == 0
    assert result["report"]["reservation_changed"] is result["report"]["financial_account_updated"] is False
    assert main(command) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert main(["workbench", "paper-account", str(root), value["account_id"]]) == 0
    assert json.loads(capsys.readouterr().out) == initial


def test_treasury_cli_rejects_rebinding_facts_and_other_store_without_account_mutation(tmp_path, capsys, monkeypatch):
    root, initial, value, run = setup(tmp_path, monkeypatch)
    original = run()
    changed = copy.deepcopy(value)
    changed["facts"]["minimum_buffer"] = "200"
    path = write(tmp_path / "changed.json", changed)
    assert main(["workbench", "paper-treasury-reassess", str(root), path]) == 2
    assert "bound to different facts" in capsys.readouterr().err
    path = write(tmp_path / "original.json", value)
    assert main(["workbench", "paper-treasury-reassess", str(root), path, "--store", "live"]) == 2
    assert "not initialized" in capsys.readouterr().err
    assert run() == original
    assert main(["workbench", "paper-account", str(root), value["account_id"]]) == 0
    assert json.loads(capsys.readouterr().out) == initial
