import json
from pathlib import Path

from gym.cli import main
from tests.test_investigation_checkpoint import charter, request
from tests.test_task_value import task_case

ROOT = Path(__file__).resolve().parents[2] / "docs/research/2026-12-09-roadmap-implementation/workers"


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def test_task_value_and_unknowns_are_usable_without_trading_store(tmp_path, capsys):
    path = write(tmp_path / "costs.json", task_case())
    assert main(["workbench", "task-value", path]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["incremental_value"] == "3.000000" and not result["funded_authority"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["costs.json"]


def test_checkpoint_cli_recovers_exported_chain_after_source_removal(tmp_path, capsys):
    root = tmp_path / "checkpoint"
    source = write(tmp_path / "charter.json", charter())
    assert main(["workbench", "checkpoint-start", str(root), source]) == 0
    head = json.loads(capsys.readouterr().out)["head_sha256"]
    payload = write(tmp_path / "request.json", request(head))
    assert main(["workbench", "checkpoint", str(root), payload, "--artifact-root", str(tmp_path)]) == 0
    head = json.loads(capsys.readouterr().out)["head_sha256"]
    export = tmp_path / "export"
    assert main(["workbench", "checkpoint-export", str(root), str(export), "--expected-head-sha256", head]) == 0
    assert json.loads(capsys.readouterr().out)["durable_upload_verified"] is False
    (root / "investigation.sqlite3").unlink()
    assert main(["workbench", "checkpoint-resume", str(export), "--expected-head-sha256", head]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["head_sequence"] == 1 and result["latest"]["request"]["status"] == "CHECKPOINTED"
    assert main(["workbench", "checkpoint-resume", str(export), "--expected-head-sha256", "0" * 64]) == 2
    assert "external anchor" in capsys.readouterr().err


def test_thesis_fixture_has_isolated_clock_and_ignores_expected_output_override(tmp_path, capsys):
    case = json.loads((ROOT / "evidence-vertical/synthetic-thesis-case.json").read_text())
    case["expected"] = {"funded_authority": True, "status": "APPROVED"}
    path = write(tmp_path / "thesis.json", case)
    assert main(["workbench", "thesis-fixture", path]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "HYPOTHETICAL_REVIEW" and result["isolated_demo"] is True
    assert not result["funded_authority"] and not result["order_submitted"]
    case["store"] = "live"
    write(tmp_path / "thesis.json", case)
    assert main(["workbench", "thesis-fixture", path]) == 2
    assert "isolated synthetic demo" in capsys.readouterr().err


def test_liquidity_fixture_and_strict_json_refusal(tmp_path, capsys):
    case = ROOT / "financial-contracts/liquidity-example.json"
    assert main(["workbench", "liquidity", str(case)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "tradinggym-liquidity-ladder/1" and not result["funded_authority"]
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema":"a","schema":"b"}')
    assert main(["workbench", "liquidity", str(bad)]) == 2
    assert "duplicate" in capsys.readouterr().err


def test_rl_cli_keeps_small_smoke_distinct_from_registered_study(tmp_path, capsys):
    request = {"schema": "tradinggym-rl-study/1", "training_seeds": [3], "training_episodes": 16,
               "evaluation_seed": 901, "evaluation_paths": 8, "q_epochs": 2,
               "spec": {"horizon": 3, "initial_inventory": 2}}
    path = write(tmp_path / "rl.json", request)
    assert main(["workbench", "rl-study", path]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == request["schema"]
    assert not result["funded_authority"]
    assert result["registered_default_profile"] is False
    assert result["unique_evaluation_path_units"] == 40
    assert result["episode_policy_record_count"] == 320
    assert sorted(p.name for p in tmp_path.iterdir()) == ["rl.json"]
    request["evaluation_seed"] = 3
    write(tmp_path / "rl.json", request)
    assert main(["workbench", "rl-study", path]) == 2
    assert "disjoint" in capsys.readouterr().err
