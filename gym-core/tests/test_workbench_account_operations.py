"""Public CLI operations retain canonical revisions and immutable recovered results."""

import json

from gym.cli import main
from gym.domain.model import iso, now_utc
from gym.domain.paper_controller import INPUT_SCHEMA
from gym.services.persistent_paper import read_paper_account
from gym.services.persistent_paper_example import create_persistent_paper_example
from tests.test_paper_controller_contracts import plan
from tests.test_paper_treasury_actions import operation, setup
from tests.test_paper_treasury_actions_contract import acknowledge, initiation
from tests.test_workbench_cli import write


def test_treasury_cli_does_not_discharge_principal_before_acknowledgement(tmp_path, monkeypatch, capsys):
    root, clock, initial = setup(tmp_path, monkeypatch)
    value = operation(clock, 1, initiation())
    arguments = ["workbench", "paper-treasury-action", str(root), write(tmp_path / "initiate.json", value)]
    assert main(arguments) == 0
    pending = json.loads(capsys.readouterr().out)
    assert pending["revision"] == initial["revision"] + 1
    assert len(pending["pending_treasury_movements"]) == 1
    value = operation(clock, 2, acknowledge(outcome="SETTLED"))
    assert main(["workbench", "paper-treasury-action", str(root), write(tmp_path / "settle.json", value)]) == 0
    settled = json.loads(capsys.readouterr().out)
    assert settled["revision"] == 3 and settled["pending_treasury_movements"] == []
    assert main(arguments) == 0
    assert json.loads(capsys.readouterr().out) == pending
    assert read_paper_account(root, "case-1") == settled


def test_portfolio_review_cli_uses_native_evidence_without_advancing_account(tmp_path, monkeypatch, capsys):
    from tests.test_portfolio_evidence_review import setup as review_setup

    root, evidence, initial, value, _, _, _ = review_setup(tmp_path, monkeypatch)
    arguments = ["workbench", "portfolio-evidence-review", str(root), write(tmp_path / "review.json", value),
                 "--evidence-root", str(evidence)]
    assert main(arguments) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["report"]["source_account"]["state_id"] == initial["state_id"]
    assert result["report"]["items"][0]["gross_exposure_share"] == "1/11"
    assert main(arguments) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert read_paper_account(root, "case-1") == initial


def test_controller_public_cli_publishes_executes_reads_and_recovers_real_worker(tmp_path, capsys):
    example = create_persistent_paper_example(tmp_path / "evidence")
    root = tmp_path / "account"
    assert main(["workbench", "paper-account-init", str(root),
                 write(tmp_path / "opening.json", example["initialization"])]) == 0
    initial = json.loads(capsys.readouterr().out)
    # A new source computation follows publication of the opening account.
    native = create_persistent_paper_example(tmp_path / "evidence")["decision"]
    del native["request_id"], native["expected_account_revision"]
    controller = plan()
    controller.update(max_cycles=1, wall_seconds=60, worker_seconds=30,
        **{key: native["mandate"][key] for key in ("owner_id", "mandate_id", "account_id")})
    envelope = {"schema": INPUT_SCHEMA, "producer_id": controller["producer_id"], "sequence": 1,
        "produced_at": iso(now_utc()), "decision": native, "signals": [],
        "rights": {"basis": "synthetic-cli-evidence", "allowed_uses": ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"],
                   "expires_at": native["expires_at"]}}
    assert main(["workbench", "paper-controller-publish", str(tmp_path / "inbox"),
                 write(tmp_path / "source.json", envelope)]) == 0
    published = json.loads(capsys.readouterr().out)
    assert published["sequence"] == 1
    args = ["workbench", "paper-controller", str(root), write(tmp_path / "plan.json", controller),
            "--inbox-root", str(tmp_path / "inbox"), "--evidence-root", str(tmp_path / "evidence"),
            "--delivery-root", str(tmp_path / "delivery")]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "COMPLETED" and result["workers_started"] == 1
    current = read_paper_account(root, initial["account_id"])
    assert current["revision"] == 2 and current["previous_state_id"] == initial["state_id"]
    assert main(["workbench", "paper-controller-read", str(root), controller["controller_id"]]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["next_sequence"] == 2 and status["cycles"][0]["state"] == "COMPLETED"
    assert main(args) == 0
    repeated = json.loads(capsys.readouterr().out)
    assert repeated["workers_started"] == 0 and repeated["deliveries_recovered"] == 1
    assert read_paper_account(root, initial["account_id"]) == current


def test_native_producer_cli_keeps_original_bar_clocks_and_canonical_account_binding(tmp_path, monkeypatch, capsys):
    from tests.test_paper_market_producer import setup as producer_setup

    root, initial, value, controls, _ = producer_setup(tmp_path, monkeypatch)
    args = ["workbench", "paper-controller-produce", str(root), write(tmp_path / "producer.json", value),
            "--market-root", str(tmp_path / "market"), "--evidence-root", str(tmp_path / "evidence"),
            "--inbox-root", str(tmp_path / "inbox")]
    assert main(args) == 0
    original = json.loads(capsys.readouterr().out)
    assert original["envelope"]["source_context"]["account_state_id"] == initial["state_id"]
    assert original["envelope"]["signals"][0]["action"] == "ENTRY"
    assert read_paper_account(root, initial["account_id"]) == initial
    controls["max_cycles"] = 1
    assert main(["workbench", "paper-controller", str(root), write(tmp_path / "controls.json", controls),
                 "--inbox-root", str(tmp_path / "inbox"), "--evidence-root", str(tmp_path / "evidence"),
                 "--delivery-root", str(tmp_path / "delivery")]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "COMPLETED"
    current = read_paper_account(root, initial["account_id"])
    assert current["revision"] == 2
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == original
    assert read_paper_account(root, initial["account_id"]) == current
    assert main(["workbench", "paper-producer-read", str(root), value["producer_id"]]) == 0
    saved = json.loads(capsys.readouterr().out)
    assert saved["records"][0]["state"] == "PUBLISHED"
    assert saved["records"][0]["result"] == {key: item for key, item in original.items() if key != "delivery"}
