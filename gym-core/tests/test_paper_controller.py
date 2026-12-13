"""Recurring control preserves canonical capital across source updates and crashes."""

import asyncio
import copy
from datetime import timedelta
from pathlib import Path

import pytest

from gym.domain.model import iso, now_utc
from gym.domain.paper_controller import INPUT_SCHEMA
from gym.domain.strategy import digest
from gym.services import experiment_registry, persistent_paper
from gym.services import paper_controller as controller
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_controller_records as records
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_controller_inputs import publish_controller_input
from gym.services.persistent_paper_example import create_persistent_paper_example
from gym.services.process_owner import ProcessOwner
from gym.services.research_process import ResearchProcessFailure
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_paper_controller_contracts import envelope, plan
from tests.test_persistent_paper import decision, opening


def run(root, value, tmp_path):
    return asyncio.run(controller.run_paper_controller(root, value, inbox_root=tmp_path / "inbox",
        evidence_root=tmp_path / "evidence", delivery_root=tmp_path / "delivery"))


def setup(tmp_path, monkeypatch):
    clock = [START]
    for module in (persistent_paper, experiment_registry, records, cycles):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    initial = persistent_paper.initialize_paper_account(root, opening())
    value = plan()
    value.update(wall_seconds=30, max_cycles=2, max_new_cycles=1)
    fresh = envelope()
    fresh["decision"]["proposals"] = [proposal()]
    publish_controller_input(tmp_path / "inbox", fresh)

    async def inline(root, _action, value, **_kwargs):
        return cycles.execute_controller_cycle(root, value["cycle_id"])

    monkeypatch.setattr(controller, "calculate", inline)
    return root, initial, value, clock, inline


def test_two_fresh_cycles_continue_same_capital_and_cap_aggregate_spend(tmp_path, monkeypatch):
    root, initial, value, clock, _ = setup(tmp_path, monkeypatch)
    first = run(root, value, tmp_path)
    assert first["state"] == "PAUSED_CYCLE_BUDGET"
    bought = persistent_paper.read_paper_account(root, "case-1")
    assert bought["revision"] == initial["revision"] + 1
    clock[0] += timedelta(seconds=10)
    second = envelope(2)
    second["produced_at"] = second["decision"]["as_of"] = iso(clock[0])
    second["decision"]["markets"][0].update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
    second["decision"]["proposals"] = [{**proposal(), "target_weight": "0"}]
    publish_controller_input(tmp_path / "inbox", second)
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "COMPLETED" and outcome["new_cycles"] == 1
    sold = persistent_paper.read_paper_account(root, "case-1")
    assert sold["revision"] == 3 and sold["previous_state_id"] == bought["state_id"]
    assert sold["report"]["orders"][0]["side"] == "SELL"
    actual = sum(fill["fill"]["quote_quanta"] for result in (bought, sold) for order in result["report"]["orders"] for fill in order["fills"])
    assert actual <= 700000000
    monkeypatch.setattr(controller, "calculate", lambda *_args, **_kwargs: pytest.fail("completed trial reran"))
    retry = run(root, value, tmp_path)
    assert retry["deliveries_recovered"] == 2 and retry["workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == sold


def test_real_isolated_worker_reads_new_source_and_commits_canonical_account(tmp_path):
    fresh = create_persistent_paper_example(tmp_path / "evidence")
    root = tmp_path / "account"
    persistent_paper.initialize_paper_account(root, fresh["initialization"])
    request = create_persistent_paper_example(tmp_path / "evidence")["decision"]
    del request["request_id"], request["expected_account_revision"]
    value = plan()
    value.update(max_cycles=1, wall_seconds=60, worker_seconds=30,
        **{key: request["mandate"][key] for key in ("owner_id", "mandate_id", "account_id")})
    source = {"schema": INPUT_SCHEMA, "producer_id": value["producer_id"], "sequence": 1,
              "produced_at": iso(now_utc()), "decision": request, "signals": [],
              "rights": {"basis": "synthetic-example", "allowed_uses": ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"],
                         "expires_at": request["expires_at"]}}
    publish_controller_input(tmp_path / "inbox", source)
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "COMPLETED", outcome
    saved = cycles.saved_controller_cycle(root, outcome["cycles"][0]["cycle_id"])
    assert saved["native_result"]["revision"] == 2
    assert saved["native_result"]["report"]["status"] == "SIMULATED"
    assert saved["report"]["funded_authority"] is False


def test_preexisting_manual_decision_exhausts_controller_rolling_decision_cap(tmp_path, monkeypatch):
    root, _, value, clock, _ = setup(tmp_path, monkeypatch)
    prior = decision()
    prior["proposals"] = [proposal()]
    saved = persistent_paper.persistent_paper_decision(root, prior, evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=10)
    value.update(max_cycles=1)
    value["rolling"]["max_decisions"] = 1
    result = run(root, value, tmp_path)
    assert result["cycles"][0]["state"] == "BLOCKED_ROLLING_BUDGET"
    assert persistent_paper.read_paper_account(root, "case-1") == saved
    cycle = cycles.saved_controller_cycle(root, result["cycles"][0]["cycle_id"])
    assert cycle["report"]["budget"]["included_state_ids"] == [saved["state_id"]]


def test_lost_worker_ack_recovers_delivery_before_any_fresh_input(tmp_path, monkeypatch):
    root, _, value, _, inline = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1

    async def lost(*args, **kwargs):
        await inline(*args, **kwargs)
        raise ResearchProcessFailure("lost reply after native and controller commit", terminated=True)

    monkeypatch.setattr(controller, "calculate", lost)
    failed = run(root, value, tmp_path)
    assert failed["state"] == "RUN_FAILED" and failed["worker_may_have_committed"]
    saved = persistent_paper.read_paper_account(root, "case-1")
    monkeypatch.setattr(controller, "calculate", lambda *_args, **_kwargs: pytest.fail("reexecuted committed cycle"))
    recovered = run(root, value, tmp_path)
    assert recovered["state"] == "COMPLETED" and recovered["deliveries_recovered"] == 1
    assert persistent_paper.read_paper_account(root, "case-1") == saved


def test_native_commit_before_controller_receipt_recovers_without_second_effect(tmp_path, monkeypatch):
    root, _, value, _, _ = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    original = cycles._published
    monkeypatch.setattr(cycles, "_published", lambda *_args: (_ for _ in ()).throw(OSError("receipt unavailable")))
    failed = run(root, value, tmp_path)
    assert failed["state"] == "RUN_FAILED"
    saved = persistent_paper.read_paper_account(root, "case-1")
    assert saved["revision"] == 2
    monkeypatch.setattr(cycles, "_published", original)
    monkeypatch.setattr(cycles, "persistent_paper_decision", lambda *_args, **_kwargs: pytest.fail("native effect repeated"))
    monkeypatch.setattr(cycles, "engine_identity", lambda: pytest.fail("completed native receipt needed new engine"))
    recovered = run(root, value, tmp_path)
    assert recovered["state"] == "COMPLETED"
    assert persistent_paper.read_paper_account(root, "case-1") == saved


def test_delivery_failure_keeps_effects_and_corrupt_file_is_not_overwritten(tmp_path, monkeypatch):
    root, _, value, _, _ = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    with monkeypatch.context() as broken:
        broken.setattr(controller, "publish_bundle", lambda *_args: (_ for _ in ()).throw(OSError("disk")))
        failed = run(root, value, tmp_path)
    assert failed["state"] == "DELIVERY_FAILED" and not failed["worker_may_have_committed"]
    recovered = run(root, value, tmp_path)
    path = Path(recovered["cycles"][0]["delivery_path"])
    path.write_bytes(b"corrupt")
    assert run(root, value, tmp_path)["state"] == "DELIVERY_FAILED"
    assert path.read_bytes() == b"corrupt"


def test_source_age_refusal_consumes_no_financial_revision(tmp_path, monkeypatch):
    root, initial, value, clock, _ = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    clock[0] += timedelta(seconds=61)
    result = run(root, value, tmp_path)
    assert result["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    saved = cycles.saved_controller_cycle(root, result["cycles"][0]["cycle_id"])
    assert "stale" in saved["report"]["reason"]
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_concurrent_manual_change_refuses_stale_expected_revision(tmp_path, monkeypatch):
    root, _, value, _, _ = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    native = cycles.persistent_paper_decision

    def interleave(account_root, request, **kwargs):
        manual = decision()
        manual["proposals"] = []
        native(account_root, manual, **kwargs)
        return native(account_root, request, **kwargs)

    monkeypatch.setattr(cycles, "persistent_paper_decision", interleave)
    result = run(root, value, tmp_path)
    saved = persistent_paper.read_paper_account(root, "case-1")
    assert saved["revision"] == 2 and saved["report"]["status"] == "NO_ACTION"
    assert result["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"


def test_cancellation_waits_for_child_exit_and_retains_uncertain_cycle(tmp_path, monkeypatch):
    root, _, value, _, _ = setup(tmp_path, monkeypatch)

    async def scenario():
        started, stopped = asyncio.Event(), asyncio.Event()

        async def worker(*_args, **_kwargs):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        monkeypatch.setattr(controller, "calculate", worker)
        task = asyncio.create_task(controller.run_paper_controller(root, value, inbox_root=tmp_path / "inbox",
            evidence_root=tmp_path / "evidence", delivery_root=tmp_path / "delivery"))
        await asyncio.wait_for(started.wait(), 10)
        task.cancel()
        result = await task
        assert stopped.is_set() and result["exit_code"] == 130
        assert result["worker_may_have_committed"]
        assert controller.read_paper_controller(root, value["controller_id"])["cycles"][0]["state"] == "PENDING_RECOVERY"

    asyncio.run(scenario())


def test_process_ownership_and_plan_identity_are_enforced(tmp_path, monkeypatch):
    root, _, value, _, _ = setup(tmp_path, monkeypatch)
    key = "paper-controller-" + digest(value["account_id"])[:32]
    with ProcessOwner(root, key, store="demo"):
        result = run(root, value, tmp_path)
    assert not result["ownership_acquired"] and "another local process" in result["error"]
    value["max_cycles"] = 1
    assert run(root, value, tmp_path)["state"] == "COMPLETED"
    changed = copy.deepcopy(value)
    changed["rolling"]["max_notional_quote"] = "1000"
    assert "immutable plan" in run(root, changed, tmp_path)["error"]


def test_empty_inbox_pauses_at_wall_bound_without_native_operation(tmp_path, monkeypatch):
    root, initial, value, _, _ = setup(tmp_path, monkeypatch)
    for path in (tmp_path / "inbox").glob("000001-*.json"):
        path.unlink()
    value["wall_seconds"] = 1
    result = run(root, value, tmp_path)
    assert result["state"] == "PAUSED_TIME_BUDGET" and result["workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    with ExperimentRegistry(root, store="demo") as registry:
        assert not records.rows(registry, "CYCLE", value["controller_id"])


def test_filled_signal_cannot_reenter_after_a_later_exit(tmp_path, monkeypatch):
    root, _, value, clock, _ = setup(tmp_path, monkeypatch)
    # Use a separate input namespace before first registration; explicit signal
    # identity binds the proposal and its original availability clock.
    for path in (tmp_path / "inbox").iterdir():
        path.unlink()
    value.update(max_cycles=3, execution_policy="DECLARED_ENTRY_EXIT_V1")
    value["rolling"]["max_notional_quote"] = "3000"
    source = envelope()
    source["decision"]["proposals"] = [proposal()]
    source["signals"] = [{"signal_id": "enter-1", "instrument_id": "paper:BTCUSDT", "action": "ENTRY",
                          "available_at": iso(START)}]
    publish_controller_input(tmp_path / "inbox", source)
    assert run(root, value, tmp_path)["state"] == "PAUSED_CYCLE_BUDGET"
    for sequence, action in ((2, "EXIT"), (3, "ENTRY")):
        clock[0] += timedelta(seconds=10)
        fresh = copy.deepcopy(source)
        fresh.update(sequence=sequence, produced_at=iso(clock[0]))
        fresh["decision"]["as_of"] = iso(clock[0])
        fresh["decision"]["markets"][0].update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
        if action == "EXIT":
            fresh["signals"][0].update(signal_id="exit-1", action="EXIT")
            fresh["decision"]["proposals"][0]["target_weight"] = "0"
        publish_controller_input(tmp_path / "inbox", fresh)
        result = run(root, value, tmp_path)
        assert result["exit_code"] in (0, 4), result
    latest = persistent_paper.read_paper_account(root, "case-1")
    assert latest["revision"] == 4 and latest["report"]["status"] == "NO_ACTION"
    assert all(row["asset"] != "BTC" or int(row["quanta"]) == 0 for row in latest["report"]["account"]["balances"]
               if row["class"] == "ASSET_AVAILABLE")
    assert all(lot["open_quanta"] == 0 for lot in latest["report"]["account"]["lots"])
    first = cycles.saved_controller_cycle(root, result["cycles"][0]["cycle_id"])
    assert first["report"]["consumed_signal_ids"] == ["enter-1"]


def test_parallel_exact_cycle_execution_promotes_one_state_and_one_receipt(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from gym.services.paper_controller_inputs import acquire_controller_input

    root, _, value, _, _ = setup(tmp_path, monkeypatch)
    paths = {key + "_root": str(tmp_path / key) for key in ("inbox", "evidence", "delivery")}
    registered = records.register_plan(root, value, paths, "demo")
    cycle = records.acquire_cycle(root, registered, acquire_controller_input(tmp_path / "inbox", 1), "demo")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: cycles.execute_controller_cycle(root, cycle["id"]), range(2)))
    assert results[0] == results[1]
    assert persistent_paper.read_paper_account(root, "case-1")["revision"] == 2
    with ExperimentRegistry(root, store="demo") as registry:
        assert len(records.rows(registry, "RESULT", value["controller_id"])) == 1


def test_unfinished_cycle_refuses_engine_change_without_reacquiring_input(tmp_path, monkeypatch):
    root, initial, value, _, inline = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1

    async def unavailable(*_args, **_kwargs):
        raise ResearchProcessFailure("child unavailable", terminated=True)

    monkeypatch.setattr(controller, "calculate", unavailable)
    assert run(root, value, tmp_path)["state"] == "RUN_FAILED"
    monkeypatch.setattr(controller, "calculate", inline)
    monkeypatch.setattr(cycles, "engine_identity", lambda: {"changed": True})
    monkeypatch.setattr(controller, "acquire_controller_input", lambda *_args: pytest.fail("reacquired an unfinished input"))
    result = run(root, value, tmp_path)
    assert result["state"] == "RUN_FAILED" and "source/runtime identity" in result["error"]
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_a_previous_signal_id_cannot_be_rebound_to_exit(tmp_path, monkeypatch):
    root, _, value, clock, _ = setup(tmp_path, monkeypatch)
    for path in (tmp_path / "inbox").iterdir():
        path.unlink()
    value["execution_policy"] = "DECLARED_ENTRY_EXIT_V1"
    source = envelope()
    source["decision"]["proposals"] = [proposal()]
    source["signals"] = [{"signal_id": "bound-signal", "instrument_id": "paper:BTCUSDT", "action": "ENTRY",
                          "available_at": iso(START)}]
    publish_controller_input(tmp_path / "inbox", source)
    assert run(root, value, tmp_path)["state"] == "PAUSED_CYCLE_BUDGET"
    saved = persistent_paper.read_paper_account(root, "case-1")
    clock[0] += timedelta(seconds=10)
    changed = copy.deepcopy(source)
    changed.update(sequence=2, produced_at=iso(clock[0]))
    changed["decision"]["as_of"] = iso(clock[0])
    changed["decision"]["markets"][0].update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
    changed["signals"][0]["action"] = "EXIT"
    changed["decision"]["proposals"][0]["target_weight"] = "0"
    publish_controller_input(tmp_path / "inbox", changed)
    result = run(root, value, tmp_path)
    assert result["cycles"][-1]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == saved


@pytest.mark.parametrize("expiry", ["SOURCE_AGE", "RIGHTS"])
def test_prepared_without_native_registration_rechecks_source_on_retry(tmp_path, monkeypatch, expiry):
    root, initial, value, clock, inline = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    if expiry == "SOURCE_AGE":
        value["source_max_age_seconds"] = 1
    else:
        for path in (tmp_path / "inbox").iterdir():
            path.unlink()
        source = envelope()
        source["decision"]["proposals"] = [proposal()]
        source["rights"]["expires_at"] = iso(START + timedelta(seconds=1))
        publish_controller_input(tmp_path / "inbox", source)
    native = cycles.persistent_paper_decision
    monkeypatch.setattr(cycles, "persistent_paper_decision", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("before native registration")))
    assert run(root, value, tmp_path)["state"] == "RUN_FAILED"
    monkeypatch.setattr(cycles, "persistent_paper_decision", native)
    clock[0] += timedelta(seconds=2)
    result = run(root, value, tmp_path)
    assert result["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == initial
