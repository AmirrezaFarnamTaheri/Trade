"""One public invocation owns actual source and decision child processes."""

import json

from gym.cli import main
from gym.services.persistent_paper import read_paper_account
from tests.test_paper_controller_contracts import plan
from tests.test_paper_market_producer import current_inputs
from tests.test_workbench_cli import write


def test_native_controller_cli_generates_executes_and_retries_without_new_work(tmp_path, capsys):
    root, producer, _, _ = current_inputs(tmp_path)
    controls = plan()
    controls.update(max_cycles=1, max_new_cycles=1, wall_seconds=60, worker_seconds=30,
                    execution_policy="DECLARED_ENTRY_EXIT_V1")
    args = ["workbench", "paper-controller-native", str(root), write(tmp_path / "controls.json", controls),
            "--producer", write(tmp_path / "producer.json", producer), "--market-root", str(tmp_path / "market"),
            "--inbox-root", str(tmp_path / "inbox"), "--evidence-root", str(tmp_path / "evidence"),
            "--delivery-root", str(tmp_path / "delivery"), "--max-source-attempts", "2"]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "COMPLETED"
    assert result["producer_workers_started"] == result["workers_started"] == 1
    saved = read_paper_account(root, "case-1")
    assert saved["revision"] == 2
    assert main(args) == 0
    retry = json.loads(capsys.readouterr().out)
    assert retry["state"] == "COMPLETED"
    assert retry["producer_workers_started"] == retry["workers_started"] == 0
    assert read_paper_account(root, "case-1") == saved
