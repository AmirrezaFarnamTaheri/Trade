"""Public commands and coherent read-only views share canonical account owners."""

import json
from datetime import timedelta

from gym.cli import main
from gym.services import paper_workspace as workspace
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.persistent_paper import read_paper_account
from tests.test_paper_account_transfers import (
    acknowledgement,
    setup_accounts,
    transfer_request,
)
from tests.test_portfolio_horizon_review import setup as horizon_setup
from tests.test_workbench_cli import write


def test_public_cli_migrates_and_settles_both_accounts_without_rewriting_opening(tmp_path, monkeypatch, capsys):
    root, clock, initial, destination = setup_accounts(tmp_path, monkeypatch)
    for account in (initial, destination):
        value = {"schema": "tradinggym-paper-history-migration/1", "account_id": account["account_id"],
                 "request_id": "migrate-" + account["account_id"], "owner_id": account["owner_id"],
                 "mandate_id": account["mandate_id"], "expected_account_revision": 1}
        arguments = ["workbench", "paper-history-migrate", str(root), write(tmp_path / (value["request_id"] + ".json"), value)]
        assert main(arguments) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["status"] == "HISTORY_STORAGE_ENABLED"
        assert read_paper_account(root, account["account_id"]) == account
        assert main(arguments) == 0
        assert json.loads(capsys.readouterr().out) == result
    value = transfer_request(clock)
    args = ["workbench", "paper-account-transfer", str(root), write(tmp_path / "transfer.json", value)]
    assert main(args) == 0
    pending = json.loads(capsys.readouterr().out)
    request = {"owner_id": initial["owner_id"], "mandate_id": initial["mandate_id"],
               "account_ids": ["case-1", "destination"], "history_limit": 5}
    view = workspace.paper_workspace(root, request)
    assert all(row["history_storage"]["mode"] == "PAGED" for row in view["accounts"])
    assert all(row["pending_account_transfers"][0]["amount"] == "100.000001" for row in view["accounts"])
    assert main(["workbench", "paper-account-transfer", str(root), write(tmp_path / "settle.json", acknowledgement(clock))]) == 0
    settled = json.loads(capsys.readouterr().out)
    assert settled["destination"]["revision"] == 3
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == pending
    assert main(["workbench", "paper-history-storage", str(root), "case-1"]) == 0
    storage = json.loads(capsys.readouterr().out)
    assert storage["revisions"] == 3 and storage["paged_revisions"] == 2
    assert not any(row["pending_account_transfers"] for row in workspace.paper_workspace(root, request)["accounts"])


def test_horizon_commands_and_workspace_keep_saved_identity_and_display_expiry(tmp_path, monkeypatch, capsys):
    root, initial, value, clock = horizon_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(workspace, "now_utc", lambda: clock["at"])
    arguments = ["workbench", "portfolio-horizon-review", str(root), write(tmp_path / "horizons.json", value)]
    assert main(arguments) == 0
    original = json.loads(capsys.readouterr().out)
    inspect = ["workbench", "portfolio-horizon-read", str(root), original["record_id"]]
    assert main(inspect) == 0
    assert json.loads(capsys.readouterr().out) == original
    request = {"owner_id": initial["owner_id"], "mandate_id": initial["mandate_id"],
               "account_ids": [initial["account_id"]], "history_limit": 5}
    with ExperimentRegistry(root, store="demo") as registry:
        before = registry.conn.execute("SELECT id,body FROM events ORDER BY seq").fetchall()
    live = workspace.paper_workspace(root, request)["accounts"][0]["latest_horizon_review"]
    assert live["fresh_at_inspection"] and live["observational_only"]
    clock["at"] += timedelta(minutes=20)
    expired = workspace.paper_workspace(root, request)["accounts"][0]["latest_horizon_review"]
    assert not expired["fresh_at_inspection"] and expired["record_id"] == live["record_id"]
    assert main(inspect) == 0
    assert json.loads(capsys.readouterr().out) == original
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT id,body FROM events ORDER BY seq").fetchall() == before
    assert read_paper_account(root, initial["account_id"]) == initial
