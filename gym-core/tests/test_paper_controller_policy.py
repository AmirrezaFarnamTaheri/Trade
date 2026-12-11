"""Budget arithmetic is independently checked in integer quote quanta."""

from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services import experiment_registry, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_controller_policy import gate_proposals, rolling_budget
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_paper_controller_contracts import envelope, plan
from tests.test_persistent_paper import decision, opening


def test_rolling_counts_manual_native_fills_and_no_action_once(tmp_path, monkeypatch):
    clock = [START]
    monkeypatch.setattr(persistent_paper, "now_utc", lambda: clock[0])
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: clock[0])
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    persistent_paper.initialize_paper_account(root, opening())
    value = decision()
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    value["proposals"] = [proposal()]
    first = persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=10)
    value.update(request_id="second", expected_account_revision=2, as_of=iso(clock[0]), proposals=[])
    second = persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": plan()}, second, clock[0])
        principal = sum(fill["fill"]["quote_quanta"] for order in first["report"]["orders"] for fill in order["fills"])
        assert budget["committed_principal_quote_quanta"] == principal
        assert budget["remaining_principal_quote_quanta"] == 700000000 - principal
        assert budget["committed_decisions"] == 2
        assert budget["included_state_ids"] == [first["state_id"], second["state_id"]]
        with pytest.raises(ValueError, match="changed"):
            rolling_budget(registry, {"request": plan()}, first, clock[0])
        with pytest.raises(ValueError, match="clock"):
            rolling_budget(registry, {"request": plan()}, second, START)
        expired = rolling_budget(registry, {"request": plan()}, second, clock[0] + timedelta(days=1))
        assert expired["committed_decisions"] == expired["committed_principal_quote_quanta"] == 0


def test_declared_entry_hold_exit_preserves_existing_positions():
    value = envelope()
    value["decision"]["proposals"] = [proposal()]
    value["signals"] = [{"signal_id": "signal-1", "instrument_id": "paper:BTCUSDT", "action": "ENTRY",
                         "available_at": iso(START)}]
    account = {"report": {"account": {"balances": [{"asset": "BTC", "class": "ASSET_AVAILABLE", "quanta": 1}]}}}
    retained, trace = gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)
    assert retained == [] and trace[0]["decision"] == "PRESERVE_POSITION"
    account["report"]["account"]["balances"] = []
    assert gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)[0] == [proposal()]
    value["signals"][0]["action"] = "HOLD"
    assert gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)[0] == []
    value["signals"][0]["action"] = "EXIT"
    with pytest.raises(ValueError, match="zero target"):
        gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)
    value["decision"]["proposals"][0]["target_weight"] = "0"
    assert gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)[0][0]["target_weight"] == "0"
    with pytest.raises(ValueError, match="borrow"):
        gate_proposals(value, "DECLARED_POLICY_TARGETS_V1", account)
    value["signals"] = []
    with pytest.raises(ValueError, match="every proposed"):
        gate_proposals(value, "DECLARED_ENTRY_EXIT_V1", account)


def test_controller_cycle_reuses_native_history_and_retains_exact_retry(tmp_path, monkeypatch):
    from gym.services import paper_controller_cycle as cycles
    from gym.services import paper_controller_records as records
    from gym.services.paper_controller_inputs import (
        acquire_controller_input,
        publish_controller_input,
    )

    monkeypatch.setattr(persistent_paper, "now_utc", lambda: START)
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: START)
    monkeypatch.setattr(records, "now_utc", lambda: START)
    monkeypatch.setattr(cycles, "now_utc", lambda: START)
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    persistent_paper.initialize_paper_account(root, opening())
    paths = {"inbox_root": str(tmp_path / "inbox"), "evidence_root": str(tmp_path / "evidence"), "delivery_root": str(tmp_path / "delivery")}
    registered = records.register_plan(root, plan(), paths, "demo")
    value = envelope()
    value["decision"]["proposals"] = [proposal()]
    publish_controller_input(tmp_path / "inbox", value)
    cycle = records.acquire_cycle(root, registered, acquire_controller_input(tmp_path / "inbox", 1), "demo")
    receipt = cycles.execute_controller_cycle(root, cycle["id"])
    saved = cycles.saved_controller_cycle(root, cycle["id"])
    assert receipt["result_id"] == saved["result_id"]
    assert saved["native_result"]["revision"] == 2
    monkeypatch.setattr(cycles, "engine_identity", lambda: pytest.fail("completed cycle inspected changed code"))
    assert cycles.execute_controller_cycle(root, cycle["id"]) == receipt
    assert records.read_paper_controller(root, "daily-controller")["cycles"][0]["native_revision"] == 2


def test_non_usdt_controller_rolls_exact_quote_budget_and_replays(tmp_path, monkeypatch):
    from gym.services import paper_controller_cycle as cycles
    from gym.services import paper_controller_records as records
    from gym.services.paper_controller_inputs import (
        acquire_controller_input,
        publish_controller_input,
    )
    from tests.test_paper_instruments import denominated_account, denominated_decision

    for module in (persistent_paper, experiment_registry, records, cycles):
        monkeypatch.setattr(module, "now_utc", lambda: START)
    root = tmp_path / "account"
    source_fixture(tmp_path / "evidence", symbol="SOLTMN")
    persistent_paper.initialize_paper_account(root, denominated_account("TMN", 0))
    paths = {"inbox_root": str(tmp_path / "inbox"), "evidence_root": str(tmp_path / "evidence"),
             "delivery_root": str(tmp_path / "delivery")}
    with pytest.raises(ValueError, match="quote"):
        records.register_plan(root, plan(), paths, "demo")
    contract = {**plan(), "quote_asset": "TMN"}
    registered = records.register_plan(root, contract, paths, "demo")
    value = envelope()
    native = denominated_decision("TMN", 0)
    del native["request_id"], native["expected_account_revision"]
    value["decision"] = native
    publish_controller_input(tmp_path / "inbox", value)
    cycle = records.acquire_cycle(root, registered, acquire_controller_input(tmp_path / "inbox", 1), "demo")
    receipt = cycles.execute_controller_cycle(root, cycle["id"])
    saved = cycles.saved_controller_cycle(root, cycle["id"])
    final = saved["native_result"]
    assert final["report"]["status"] == "SIMULATED"
    principal = sum(fill["fill"]["quote_quanta"] for order in final["report"]["orders"] for fill in order["fills"])
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": contract}, final, START)
        assert budget["remaining_principal_quote_quanta"] == 700 - principal
        assert budget["committed_decisions"] == 1
    assert cycles.execute_controller_cycle(root, cycle["id"]) == receipt
