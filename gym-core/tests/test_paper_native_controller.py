"""Bounded native generation and canonical control share one owned invocation."""

import asyncio
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB
from gym.domain.model import BookTop, iso
from gym.domain.paper_controller import NATIVE_SCHEMA
from gym.services import paper_controller as controller
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_controller_source as source
from gym.services import paper_market_producer as producer
from gym.services import persistent_paper
from gym.services.research_process import CONTROLLER_CYCLE, NATIVE_PRODUCER
from gym.services.research_protocol import ResearchProtocol
from tests.support import START
from tests.test_paper_controller_contracts import plan
from tests.test_paper_market_producer import current_inputs, setup
from tests.test_persistent_paper import decision


def run(root, controls, value, tmp_path, *, attempts=4):
    return asyncio.run(controller.run_native_paper_controller(root, controls, value,
        market_root=tmp_path / "market", evidence_root=tmp_path / "evidence", inbox_root=tmp_path / "inbox",
        delivery_root=tmp_path / "delivery", max_source_attempts=attempts))


def new_falling_cut(tmp_path, clock):
    market = MarketDB(tmp_path / "market" / "market.db")
    for i in range(31, 61):
        bid = Decimal(160 - i)
        market.add_book_top(BookTop("BTCUSDT", START + timedelta(seconds=i * 10), bid, bid + 1,
            Decimal(100), Decimal(100), frozenset()), "SYNTHETIC_NEW_CUT")
    clock[0] = START + timedelta(minutes=10)
    market.c.execute("UPDATE collector_publication SET through=?", (iso(clock[0]),))
    market.c.close()


def inline(monkeypatch, *, after_cycle=None):
    async def execute(root, action, request, **_kwargs):
        if action == NATIVE_PRODUCER:
            return source.execute_native_producer_step(root, request["plan_id"], request["sequence"])
        assert action == CONTROLLER_CYCLE
        result = cycles.execute_controller_cycle(root, request["cycle_id"])
        if after_cycle:
            after_cycle()
        return result
    monkeypatch.setattr(controller, "calculate", execute)


def test_one_native_invocation_generates_buy_then_exit_against_the_same_account(tmp_path, monkeypatch):
    root, initial, value, controls, clock = setup(tmp_path, monkeypatch)
    controls["max_new_cycles"] = 2
    completed = []

    def update_source():
        completed.append(persistent_paper.read_paper_account(root, "case-1"))
        if len(completed) == 1:
            new_falling_cut(tmp_path, clock)

    inline(monkeypatch, after_cycle=update_source)
    result = run(root, controls, value, tmp_path)
    assert result["state"] == "COMPLETED" and result["schema"] == NATIVE_SCHEMA
    assert result["producer_workers_started"] == result["workers_started"] == 2
    assert [row["revision"] for row in completed] == [2, 3]
    assert [row["report"]["orders"][0]["side"] for row in completed] == ["BUY", "SELL"]
    produced = producer.read_paper_market_producer(root, value["producer_id"])["records"]
    assert [row["account_state_id"] for row in produced] == [initial["state_id"], completed[0]["state_id"]]
    assert [row["result"]["original_bar_clocks"]["BTCUSDT"] for row in produced] == [iso(START + timedelta(minutes=5)), iso(clock[0])]
    monkeypatch.setattr(controller, "calculate", lambda *_args, **_kwargs: pytest.fail("completed invocation launched another worker"))
    assert run(root, controls, value, tmp_path)["state"] == "COMPLETED"
    assert persistent_paper.read_paper_account(root, "case-1") == completed[-1]


def test_unchanged_closed_bar_waits_without_minting_equivalent_source_or_financial_work(tmp_path, monkeypatch):
    root, _, value, controls, clock = setup(tmp_path, monkeypatch)
    controls["max_new_cycles"] = 2
    inline(monkeypatch, after_cycle=lambda: clock.__setitem__(0, clock[0] + timedelta(seconds=3)))
    result = run(root, controls, value, tmp_path, attempts=3)
    assert result["state"] == "PAUSED_SOURCE_ATTEMPT_BUDGET" and result["exit_code"] == 4
    assert result["producer_workers_started"] == 3 and result["workers_started"] == 1
    assert result["last_producer_result"]["state"] == "WAITING_FOR_NEW_SOURCE"
    assert len(producer.read_paper_market_producer(root, value["producer_id"])["records"]) == 1
    assert persistent_paper.read_paper_account(root, "case-1")["revision"] == 2


def test_source_registration_is_recovered_before_any_new_snapshot(tmp_path, monkeypatch):
    root, _, value, controls, _ = setup(tmp_path, monkeypatch)
    controls["max_cycles"] = 1
    inline(monkeypatch)
    with monkeypatch.context() as failure:
        failure.setattr(producer, "_publish", lambda *_args: (_ for _ in ()).throw(OSError("publication interrupted")))
        result = run(root, controls, value, tmp_path)
    assert result["state"] == "PRODUCER_FAILED" and result["producer_may_have_published"]
    assert result["worker_may_have_committed"] is False
    monkeypatch.setattr(producer, "freeze_source", lambda *_args: pytest.fail("pending source registration was replaced"))
    assert run(root, controls, value, tmp_path)["state"] == "COMPLETED"
    assert len(producer.read_paper_market_producer(root, value["producer_id"])["records"]) == 1
    assert persistent_paper.read_paper_account(root, "case-1")["revision"] == 2


def test_committed_native_cycle_recovery_precedes_any_new_source(tmp_path, monkeypatch):
    root, _, value, controls, clock = setup(tmp_path, monkeypatch)
    controls["max_cycles"] = 1
    inline(monkeypatch)
    with monkeypatch.context() as failure:
        failure.setattr(cycles, "_published", lambda *_args: (_ for _ in ()).throw(OSError("cycle receipt interrupted")))
        result = run(root, controls, value, tmp_path)
    assert result["state"] == "RUN_FAILED" and result["worker_may_have_committed"]
    committed = persistent_paper.read_paper_account(root, "case-1")
    clock[0] += timedelta(days=2)
    monkeypatch.setattr(producer, "produce_paper_controller_input", lambda *_args, **_kwargs: pytest.fail("new source before native recovery"))
    result = run(root, controls, value, tmp_path)
    assert result["state"] == "COMPLETED" and result["producer_workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == committed


def test_unresolved_manual_native_operation_blocks_new_source_before_acquisition(tmp_path, monkeypatch):
    from gym.services import persistent_paper_decisions

    root, initial, value, controls, clock = setup(tmp_path, monkeypatch)
    manual = decision()
    manual.update(as_of=iso(clock[0]), expires_at=iso(clock[0] + timedelta(minutes=5)))
    manual["markets"][0].update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
    (tmp_path / "evidence").mkdir()
    with ResearchProtocol(tmp_path / "evidence", clock=lambda: clock[0]):
        pass
    with monkeypatch.context() as failure:
        failure.setattr(persistent_paper_decisions, "_publish", lambda *_args: (_ for _ in ()).throw(OSError("native publication interrupted")))
        with pytest.raises(OSError):
            persistent_paper.persistent_paper_decision(root, manual, evidence_root=tmp_path / "evidence")
    inline(monkeypatch)
    monkeypatch.setattr(producer, "freeze_source", lambda *_args: pytest.fail("source read while canonical operation unresolved"))
    result = run(root, controls, value, tmp_path)
    assert result["state"] == "BLOCKED_NATIVE_RECOVERY" and result["exit_code"] == 4
    assert result["last_producer_result"]["pending_operation_ids"]
    assert producer.read_paper_market_producer(root, value["producer_id"])["records"] == []
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_cancellation_waits_for_producer_exit_and_retains_source_uncertainty(tmp_path, monkeypatch):
    root, _, value, controls, _ = setup(tmp_path, monkeypatch)
    started, stopped = asyncio.Event(), asyncio.Event()

    async def pending(_root, action, _request, **_kwargs):
        assert action == NATIVE_PRODUCER
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(controller, "calculate", pending)

    async def cancel():
        task = asyncio.create_task(controller.run_native_paper_controller(root, controls, value,
            market_root=tmp_path / "market", evidence_root=tmp_path / "evidence", inbox_root=tmp_path / "inbox",
            delivery_root=tmp_path / "delivery"))
        await started.wait()
        task.cancel()
        return await task

    result = asyncio.run(cancel())
    assert stopped.is_set() and result["state"] == "STOPPED" and result["exit_code"] == 130
    assert result["producer_may_have_published"] and not result["worker_may_have_committed"]


def test_real_owned_producer_and_controller_workers_use_actual_receipt_clocks(tmp_path):
    root, value, observed, end = current_inputs(tmp_path)
    controls = plan()
    controls.update(max_cycles=1, max_new_cycles=1, wall_seconds=60, worker_seconds=30,
                    execution_policy="DECLARED_ENTRY_EXIT_V1")
    result = run(root, controls, value, tmp_path)
    assert result["state"] == "COMPLETED", result
    assert result["producer_workers_started"] == result["workers_started"] == 1
    output = producer.read_paper_market_producer(root, value["producer_id"])["records"][0]["result"]
    assert output["original_bar_clocks"] == {"BTCUSDT": iso(end)}
    assert output["envelope"]["decision"]["markets"][0]["available_at"] == iso(observed)
    assert persistent_paper.read_paper_account(root, "case-1")["revision"] == 2
