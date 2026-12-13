"""Independent cross-layer review of controller admission and treasury interleaving."""

import copy
from datetime import datetime, timedelta

import pytest

from gym.services import paper_controller_cycle as cycles
from gym.services import persistent_paper
from gym.services import paper_controller_records as records
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_controller_inputs import acquire_controller_input, publish_controller_input
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_paper_controller import run, setup
from tests.test_paper_controller_contracts import envelope
from tests.test_persistent_paper import decision


@pytest.mark.parametrize("expiry", ["SOURCE_AGE", "PERMISSION"])
def test_prepared_without_native_registration_revalidates_source_permission_at_execution(tmp_path, monkeypatch, expiry):
    root, initial, plan, clock, _ = setup(tmp_path, monkeypatch)
    plan["max_cycles"] = 1
    if expiry == "SOURCE_AGE":
        plan["source_max_age_seconds"] = 1
    else:
        for path in (tmp_path / "inbox").iterdir():
            path.unlink()
        source = envelope()
        source["decision"]["proposals"] = [proposal()]
        source["rights"]["expires_at"] = (START + timedelta(seconds=1)).isoformat()
        publish_controller_input(tmp_path / "inbox", source)
    native = cycles.persistent_paper_decision
    monkeypatch.setattr(cycles, "persistent_paper_decision", lambda *a, **k: (_ for _ in ()).throw(OSError("before native registration")))
    paused = run(root, plan, tmp_path)
    assert paused["state"] == "RUN_FAILED"
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    monkeypatch.setattr(cycles, "persistent_paper_decision", native)
    clock[0] += timedelta(seconds=2)
    resumed = run(root, plan, tmp_path)
    assert persistent_paper.read_paper_account(root, "case-1") == initial, (
        "A prepared but never registered native operation must not bypass expired source permission/freshness")
    assert resumed["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"


def test_frozen_acquired_input_survives_inbox_removal_without_rebinding(tmp_path, monkeypatch):
    root, _, plan, _, _ = setup(tmp_path, monkeypatch)
    paths = {key + "_root": str(tmp_path / key) for key in ("inbox", "evidence", "delivery")}
    registered = records.register_plan(root, plan, paths, "demo")
    acquired = acquire_controller_input(tmp_path / "inbox", 1)
    cycle = records.acquire_cycle(root, registered, acquired, "demo")
    for path in (tmp_path / "inbox").iterdir():
        path.unlink()
    receipt = cycles.execute_controller_cycle(root, cycle["id"])
    saved = cycles.saved_controller_cycle(root, cycle["id"])
    assert saved["input_sha256"] == acquired["input_sha256"]
    assert saved["result_id"] == receipt["result_id"]
    assert saved["native_result"]["revision"] == 2
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.read(cycle["id"])["input"] == acquired["input"]


def test_treasury_interleaving_invalidates_prepared_revision_without_creating_native_decision(tmp_path, monkeypatch):
    from gym.services import paper_treasury_actions as treasury_actions
    from tests.test_paper_treasury_actions_contract import request as treasury_request

    root, _, plan, clock, _ = setup(tmp_path, monkeypatch)
    plan["max_cycles"] = 1
    monkeypatch.setattr(treasury_actions, "now_utc", lambda: clock[0])
    original, changed = cycles.persistent_paper_decision, []

    def interleave(account_root, request, **kwargs):
        value = treasury_request({"type": "SET_RESERVE", "treasury": {"minimum_buffer": "900", "liabilities": []},
                                  "reason_ref": "independent-treasury-interleave"})
        changed.append(treasury_actions.apply_paper_treasury_action(account_root, value))
        return original(account_root, request, **kwargs)

    monkeypatch.setattr(cycles, "persistent_paper_decision", interleave)
    result = run(root, plan, tmp_path)
    assert result["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == changed[0]
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.record_type')='DECISION'").fetchone()[0] == 0


def test_pending_transfer_refuses_controller_without_stranding_acknowledgement(tmp_path, monkeypatch):
    from gym.services import paper_treasury_actions as treasury_actions
    from tests.test_paper_treasury_actions_contract import acknowledge, initiation
    from tests.test_paper_treasury_actions_contract import request as treasury_request

    root, _, plan, clock, _ = setup(tmp_path, monkeypatch)
    plan["max_cycles"] = 1
    monkeypatch.setattr(treasury_actions, "now_utc", lambda: clock[0])
    pending = treasury_actions.apply_paper_treasury_action(root, treasury_request(initiation("TRANSFER_INITIATE")))
    outcome = run(root, plan, tmp_path)
    assert outcome["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == pending
    clock[0] += timedelta(seconds=1)
    ack = treasury_request(acknowledge("TRANSFER_ACKNOWLEDGE", "SETTLED"))
    ack.update(request_id="independent-ack", expected_account_revision=2, as_of=clock[0].isoformat())
    ack["operation"]["acknowledgement"].update(observed_at=clock[0].isoformat(), known_at=clock[0].isoformat())
    settled = treasury_actions.apply_paper_treasury_action(root, ack)
    assert settled["revision"] == 3 and not settled["pending_treasury_movements"]


def test_committed_native_recovery_keeps_original_effect_after_rights_expiry(tmp_path, monkeypatch):
    root, _, plan, clock, _ = setup(tmp_path, monkeypatch)
    plan.update(max_cycles=1, source_max_age_seconds=1)
    original = cycles._published
    monkeypatch.setattr(cycles, "_published", lambda *a, **k: (_ for _ in ()).throw(OSError("after native commit")))
    assert run(root, plan, tmp_path)["state"] == "RUN_FAILED"
    state = persistent_paper.read_paper_account(root, "case-1")
    assert state["revision"] == 2
    clock[0] += timedelta(days=2)
    monkeypatch.setattr(cycles, "_published", original)
    monkeypatch.setattr(cycles, "persistent_paper_decision", lambda *a, **k: pytest.fail("repeated committed effect"))
    assert run(root, plan, tmp_path)["state"] == "COMPLETED"
    assert persistent_paper.read_paper_account(root, "case-1") == state


def test_manual_decision_at_exact_rolling_boundary_expires_without_charging_treasury_changes(tmp_path, monkeypatch):
    from gym.services import paper_treasury_actions as treasury_actions
    from tests.test_paper_treasury_actions_contract import request as treasury_request

    root, _, plan, clock, _ = setup(tmp_path, monkeypatch)
    manual = decision()
    manual["proposals"] = []
    prior = persistent_paper.persistent_paper_decision(root, manual, evidence_root=tmp_path / "evidence")
    plan.update(max_cycles=1)
    plan["rolling"].update(window_seconds=10, max_decisions=1)
    clock[0] += timedelta(seconds=10)
    monkeypatch.setattr(treasury_actions, "now_utc", lambda: clock[0])
    reserve = treasury_request({"type": "SET_RESERVE", "treasury": {"minimum_buffer": "100", "liabilities": []}, "reason_ref": "separate-treasury"})
    reserve.update(expected_account_revision=2, as_of=clock[0].isoformat())
    treasury_actions.apply_paper_treasury_action(root, reserve)
    for path in (tmp_path / "inbox").iterdir():
        path.unlink()
    source = envelope()
    source.update(produced_at=clock[0].isoformat())
    source["decision"].update(as_of=clock[0].isoformat(), proposals=[proposal()])
    source["decision"]["markets"][0].update(observed_at=clock[0].isoformat(), available_at=clock[0].isoformat())
    publish_controller_input(tmp_path / "inbox", source)
    outcome = run(root, plan, tmp_path)
    saved = cycles.saved_controller_cycle(root, outcome["cycles"][0]["cycle_id"])
    assert saved["report"]["state"] == "COMPLETED"
    assert saved["report"]["budget"]["committed_decisions"] == 0
    assert prior["state_id"] not in saved["report"]["budget"]["included_state_ids"]
    assert saved["native_result"]["revision"] == 4


def test_two_instrument_principal_rounding_stays_within_exact_rolling_quanta(tmp_path, monkeypatch):
    root, _, plan, _, _ = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence", symbol="ETHUSDT")
    plan["max_cycles"] = 1
    plan["rolling"]["max_notional_quote"] = "0.200000"
    for path in (tmp_path / "inbox").iterdir():
        path.unlink()
    source = envelope()
    source["decision"]["markets"][0].update(bid="7.123456", ask="7.123457")
    source["decision"]["markets"].append({**source["decision"]["markets"][0], "symbol": "ETHUSDT"})
    btc = {**proposal(), "target_weight": "0.0001"}
    eth = copy.deepcopy(btc)
    eth.update(proposal_id="independent-eth", instrument_id="paper:ETHUSDT")
    eth["evidence"][0]["subject"] = "paper:ETHUSDT"
    source["decision"]["proposals"] = [btc, eth]
    publish_controller_input(tmp_path / "inbox", source)
    outcome = run(root, plan, tmp_path)
    saved = cycles.saved_controller_cycle(root, outcome["cycles"][0]["cycle_id"])
    assert saved["report"]["state"] == "COMPLETED"
    orders = saved["native_result"]["report"]["orders"]
    assert len(orders) == 2
    principal = sum(fill["fill"]["quote_quanta"] for order in orders for fill in order["fills"])
    assert 199000 <= principal <= 200000
    assert saved["report"]["budget"]["fees_included"] is False


def test_bridge_and_manual_decisions_share_controller_principal_and_count_budget(tmp_path, monkeypatch):
    from gym.domain.model import iso
    from gym.services import experiment_registry
    from gym.services import paper_controller as controller
    from tests.test_autonomous_paper_bridge import bridge_fixture
    from tests.test_paper_controller_contracts import plan as make_plan

    value, _, _, bridge_run = bridge_fixture(tmp_path, monkeypatch)
    clock = [START + timedelta(minutes=32)]
    for module in (persistent_paper, experiment_registry, records, cycles):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    first = bridge_run()
    principal = sum(fill["fill"]["quote_quanta"] for order in first["report"]["orders"] for fill in order["fills"])
    root = tmp_path / "account"
    clock[0] = max(clock[0], datetime.fromisoformat(first["report"]["account"]["journal_through"])) + timedelta(seconds=1)
    manual = decision()
    manual.update(request_id="independent-manual", expected_account_revision=2, as_of=iso(clock[0]), expires_at=iso(clock[0] + timedelta(minutes=5)), proposals=[])
    manual["markets"] = copy.deepcopy(value["markets"])
    for market in manual["markets"]:
        market.update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
    second = persistent_paper.persistent_paper_decision(root, manual, evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=1)
    source = envelope()
    source["decision"] = copy.deepcopy(manual)
    del source["decision"]["request_id"], source["decision"]["expected_account_revision"]
    source["decision"].update(as_of=iso(clock[0]), proposals=[{**proposal(), "target_weight": "0"}])
    for market in source["decision"]["markets"]:
        market.update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
    source["produced_at"] = iso(clock[0])
    publish_controller_input(tmp_path / "inbox", source)
    plan = make_plan()
    plan.update(max_cycles=1, max_new_cycles=1, wall_seconds=30)
    plan["rolling"].update(max_decisions=3, max_notional_quote=f"{(principal + 2000000) // 1000000}.{(principal + 2000000) % 1000000:06d}")

    async def inline(root, _action, request, **kwargs):
        return cycles.execute_controller_cycle(root, request["cycle_id"])

    monkeypatch.setattr(controller, "calculate", inline)
    outcome = run(root, plan, tmp_path)
    saved = cycles.saved_controller_cycle(root, outcome["cycles"][0]["cycle_id"])
    budget = saved["report"]["budget"]
    assert budget["included_state_ids"] == [first["state_id"], second["state_id"]]
    assert budget["committed_decisions"] == 2 and budget["committed_principal_quote_quanta"] == principal
    assert budget["remaining_decisions"] == 1 and budget["remaining_principal_quote_quanta"] == 2000000
    added = sum(fill["fill"]["quote_quanta"] for order in saved["native_result"]["report"]["orders"] for fill in order["fills"])
    assert 0 < added <= 2000000
