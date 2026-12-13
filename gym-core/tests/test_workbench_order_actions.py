"""Public order commands and the workspace agree on pending capital and settlement."""

import json
from datetime import timedelta

from gym.cli import main
from gym.services.paper_workspace import paper_workspace
from gym.services.persistent_paper import read_paper_account
from tests.test_paper_order_actions import action, admission, native_order, setup
from tests.test_paper_workspace import request as workspace_request
from tests.test_workbench_cli import write


def test_order_cli_retains_cancelled_capital_until_exact_settlement(tmp_path, monkeypatch, capsys):
    root, clock, initial = setup(tmp_path, monkeypatch)

    def command(value, evidence=False):
        args = ["workbench", "paper-order-action", str(root), write(tmp_path / "action.json", value)]
        if evidence:
            args += ["--evidence-root", str(tmp_path / "evidence")]
        assert main(args) == 0
        return json.loads(capsys.readouterr().out)

    admitted = admission()
    current = command(admitted, evidence=True)
    order_id = current["pending_order_ids"][0]
    original_holds = native_order(current)["residual_holds"]
    for event, quantity in (("WORKING", None), ("BEGIN_CANCEL", None), ("CANCEL_ACK", None), ("TERMINAL", 0)):
        clock[0] += timedelta(seconds=1)
        current = command(action({"type": "OBSERVE", "order_id": order_id, "event": event,
                                  "quantity_quanta": quantity}, revision=current["revision"], at=clock[0]))
    visible = paper_workspace(root, workspace_request())["accounts"][0]
    assert visible["pending_order_ids"] == [order_id]
    assert visible["order_continuity"]["orders"][0]["cancellation"] == "ACKNOWLEDGED"
    assert visible["order_continuity"]["orders"][0]["residual_holds"] == original_holds
    clock[0] += timedelta(seconds=1)
    settlement = action({"type": "SETTLE", "order_id": order_id, "filled_quanta": 0,
                         "residual_holds": original_holds}, revision=current["revision"], at=clock[0])
    settled = command(settlement)
    assert settled["pending_order_ids"] == []
    assert native_order(settled)["settlement"] == "SETTLED"
    cash = [row for row in settled["report"]["account"]["balances"] if row["class"] == "ASSET_AVAILABLE"]
    assert cash == [row for row in initial["report"]["account"]["balances"] if row["class"] == "ASSET_AVAILABLE"]
    assert command(settlement) == settled
    assert command(admitted)["revision"] == 2
    assert read_paper_account(root, "case-1") == settled
