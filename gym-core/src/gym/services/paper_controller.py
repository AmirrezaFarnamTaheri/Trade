"""Bounded recurring local-source control of one persistent PAPER account."""

import asyncio
import sqlite3
import time

from ..domain.model import iso, now_utc
from ..domain.paper_controller import (
    MANAGED_NATIVE_SCHEMA,
    MANAGED_SCHEMA,
    MANAGED_SCHEMAS,
    NATIVE_SCHEMA,
    NATIVE_SCHEMAS,
    SCHEMA,
    validate_plan,
)
from ..domain.strategy import digest
from .experiment_registry import ExperimentRegistry
from .local_data_files import publish_bundle, safe_path
from .paper_controller_cycle import saved_controller_cycle
from .paper_controller_inputs import acquire_controller_input
from .paper_controller_records import (
    acquire_cycle,
    append,
    cycle_history,
    read_paper_controller,
    register_plan,
    rows,
)
from .paper_controller_risk import ensure_scheduled_risk
from .paper_controller_source import registered_source, verify_source_receipt
from .paper_market_producer import source_path_identity
from .process_owner import ProcessOwner
from .research_process import (
    CONTROLLER_CYCLE,
    NATIVE_PRODUCER,
    ResearchProcessFailure,
    calculate,
)

__all__ = ["read_paper_controller", "run_native_paper_controller", "run_paper_controller"]


def _status(request):
    return {"schema": request["schema"], "controller_id": request["controller_id"], "account_id": request["account_id"],
            "state": "STARTING", "phase": "STARTING", "exit_code": 2, "started_at": iso(now_utc()),
            "stopped_at": None, "plan_id": None, "invocation_id": None, "new_cycles": 0,
            "workers_started": 0, "deliveries_recovered": 0, "cycles": [], "ownership_acquired": False,
            "worker_may_have_committed": False, "process_liveness": "UNKNOWN", "funded_authority": False,
            "producer_workers_started": 0, "producer_may_have_published": False, "last_producer_result": None,
            "order_submitted": False, "installed_service": False,
            "source": "IMMUTABLE_LOCAL_PRODUCER_INPUTS_WITH_ORIGINAL_CLOCKS",
            "budget_scope": "Workers and polling are bounded; verification and durable cleanup may extend elapsed time."}


def _owner_ok(owner):
    if owner.error is not None:
        raise owner.error


def _deliver(root, cycle, plan, store):
    saved = saved_controller_cycle(root, cycle["id"], store=store)
    if saved is None:
        return None
    path, pin = publish_bundle(plan["paths"]["delivery_root"], {"schema": "tradinggym-paper-controller-delivery/1",
        "controller_id": plan["request"]["controller_id"], "plan_id": plan["id"], "result": saved})
    return {"sequence": cycle["sequence"], "cycle_id": cycle["id"], "state": saved["report"]["state"],
            "result_id": saved["result_id"], "report_sha256": saved["report_sha256"],
            "delivery_path": str(path), "delivery_sha256": pin}


async def _run_owned_worker(root, action, value, store, seconds, owner):
    task = asyncio.create_task(calculate(root, action, value,
                                        store=store, timeout_seconds=seconds, background=True))
    try:
        while not task.done():
            _owner_ok(owner)
            await asyncio.wait({task}, timeout=1)
        _owner_ok(owner)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def _history(root, plan, store):
    with ExperimentRegistry(root, store=store) as registry:
        return cycle_history(registry, plan)


def _recover_deliveries(root, plan, store, outcome):
    pending = None
    outcome["phase"] = "DELIVERY"
    for cycle in _history(root, plan, store):
        delivered = _deliver(root, cycle, plan, store)
        if delivered is None:
            pending = cycle
        else:
            outcome["cycles"].append(delivered)
            outcome["deliveries_recovered"] += 1
    return pending


async def _execute(root, plan, store, outcome, owner, deadline):
    request = plan["request"]
    cycle = _recover_deliveries(root, plan, store, outcome)
    while True:
        _owner_ok(owner)
        if cycle is None and len(outcome["cycles"]) == request["max_cycles"]:
            outcome.update(state="COMPLETED", phase="FINISHED", exit_code=0)
            return
        if time.monotonic() >= deadline:
            outcome.update(state="PAUSED_TIME_BUDGET", phase="WAITING", exit_code=4)
            return
        if cycle is None:
            if request["schema"] in MANAGED_SCHEMAS and outcome["new_cycles"] < request["max_new_cycles"]:
                sequence = len(outcome["cycles"]) + 1
                managed_native = request["schema"] == MANAGED_NATIVE_SCHEMA
                recover_source = False
                if managed_native:
                    with ExperimentRegistry(root, store=store) as registry:
                        recover_source = registered_source(registry, plan, sequence) is not None
                outcome["phase"] = "RISK_POLICY"
                if recover_source:
                    # Resume the original publication before considering a new policy.
                    outcome["risk_policy"] = {"state": "RECOVERING_REGISTERED_SOURCE", "funded_authority": False}
                else:
                    options = {"bind_seed": sequence == 1} if managed_native else {}
                    outcome["risk_policy"] = ensure_scheduled_risk(root, plan, now_utc(), store=store, **options)
                if not recover_source and outcome["risk_policy"]["state"] != "POLICY_CURRENT":
                    outcome.update(state="PAUSED_RISK_POLICY_WINDOW", phase="WAITING_FOR_RISK_POLICY", exit_code=4)
                    return
            cycle, proceed = await _source_cycle(root, plan, store, outcome, owner, deadline)
            if not proceed:
                return
            if cycle is None:
                outcome["phase"] = "WAITING_FOR_NEW_SOURCE" if plan["request"]["schema"] in NATIVE_SCHEMAS else "WAITING_FOR_FRESH_SOURCE"
                await asyncio.sleep(min(request["poll_seconds"], max(0, deadline - time.monotonic())))
                continue
        outcome["phase"] = "WORKER"
        outcome["active_cycle_id"] = cycle["id"]
        outcome["worker_may_have_committed"] = True
        outcome["workers_started"] += 1
        receipt = await _run_owned_worker(root, CONTROLLER_CYCLE, {"cycle_id": cycle["id"]}, store,
                                          min(request["worker_seconds"], max(0.001, deadline - time.monotonic())), owner)
        saved = saved_controller_cycle(root, cycle["id"], store=store)
        if saved is None or receipt != {key: saved[key] for key in ("cycle_id", "result_id", "report_sha256")}:
            raise ValueError("worker receipt differs from committed controller result")
        outcome["worker_may_have_committed"] = False
        outcome["phase"] = "DELIVERY"
        outcome["cycles"].append(_deliver(root, cycle, plan, store))
        cycle = None


async def _source_cycle(root, plan, store, outcome, owner, deadline):
    cycle = _acquire_next(root, plan, store, outcome)
    if cycle is None and outcome["state"] == "PAUSED_CYCLE_BUDGET":
        return None, False
    if cycle is None and plan["request"]["schema"] in NATIVE_SCHEMAS:
        if not await produce_next_owned(root, plan, store, outcome, owner, deadline):
            return None, False
        cycle = _acquire_next(root, plan, store, outcome)
    return cycle, True


def _acquire_next(root, plan, store, outcome):
    if outcome["new_cycles"] >= plan["request"]["max_new_cycles"]:
        outcome.update(state="PAUSED_CYCLE_BUDGET", exit_code=4)
        return None
    outcome["phase"] = "ACQUISITION"
    acquired = acquire_controller_input(plan["paths"]["inbox_root"], len(outcome["cycles"]) + 1)
    if acquired is None:
        return None
    cycle = acquire_cycle(root, plan, acquired, store)
    outcome["new_cycles"] += 1
    return cycle


def _record_invocation(root, plan, store, kind, value, *, parent=None):
    with ExperimentRegistry(root, store=store) as registry:
        if kind == "INVOCATION_STARTED":
            prior = rows(registry, kind, plan["request"]["controller_id"], 1024)
            if len(prior) >= 1024:
                raise ValueError("controller invocation budget exceeded")
            value = {**value, "invocation_number": len(prior) + 1}
        return append(registry, plan, kind, value, parent=parent)


def _finish(root, plan, invocation, store, outcome):
    outcome["stopped_at"] = iso(now_utc())
    outcome["process_liveness"] = "STOPPED" if outcome["ownership_acquired"] else "UNKNOWN"
    if invocation is not None:
        try:
            _record_invocation(root, plan, store, "INVOCATION_FINISHED", {"outcome": outcome}, parent=invocation["id"])
        except (OSError, ValueError, sqlite3.Error) as error:
            outcome.update(state="RECEIPT_RECORDING_FAILED", exit_code=3, recording_error=str(error)[:1000])
    return outcome


async def run_paper_controller(root, request, *, inbox_root, evidence_root, delivery_root, store="demo", market_root=None):
    """Poll fresh explicit local inputs and resume canonical PAPER capital once.

    This is a finite invocation of a resumable controller. It does not install a
    service, infer provider rights, replace observation clocks or submit orders
    outside the existing canonical paper simulator.
    """
    request = validate_plan(request, store)
    root = safe_path(root, directory=True)
    if not (root / "experiments.sqlite3").is_file():
        raise ValueError("an existing canonical account journal is required")
    native = request["schema"] in NATIVE_SCHEMAS
    if native != (market_root is not None):
        raise ValueError("a market root is required only for a native /2 or /4 controller source plan")
    paths = {"inbox_root": str(safe_path(inbox_root, directory=True, create=native)),
             "evidence_root": str(safe_path(evidence_root, directory=True, create=native)),
             "delivery_root": str(safe_path(delivery_root, directory=True, create=True))}
    if native:
        paths["market_root"] = source_path_identity(market_root)
    outcome, plan, invocation = _status(request), None, None
    deadline = time.monotonic() + request["wall_seconds"]
    key = "paper-controller-" + digest(request["account_id"])[:32]
    try:
        with ProcessOwner(root, key, store=store) as owner:
            outcome["ownership_acquired"] = True
            plan = register_plan(root, request, paths, store)
            outcome["plan_id"] = plan["id"]
            invocation = _record_invocation(root, plan, store, "INVOCATION_STARTED", {})
            outcome["invocation_id"] = invocation["id"]
            await _execute(root, plan, store, outcome, owner, deadline)
    except (asyncio.CancelledError, KeyboardInterrupt):
        outcome.update(state="STOPPED", exit_code=130)
    except (OSError, ValueError, sqlite3.Error, ResearchProcessFailure) as error:
        delivery_failed = outcome["phase"] == "DELIVERY"
        state = "DELIVERY_FAILED" if delivery_failed else "PRODUCER_FAILED" if outcome["phase"] == "PRODUCER" else "RUN_FAILED"
        outcome.update(state=state,
                       exit_code=3 if delivery_failed else 2, error=str(error)[:1000])
    return _finish(root, plan, invocation, store, outcome)


async def produce_next_owned(root, plan, store, outcome, owner, deadline):
    """Use the controller's existing process ownership, heartbeats and worker bound."""
    if outcome["producer_workers_started"] >= plan["request"]["max_source_attempts"]:
        outcome.update(state="PAUSED_SOURCE_ATTEMPT_BUDGET", phase="WAITING_FOR_NEW_SOURCE", exit_code=4)
        return False
    sequence = len(outcome["cycles"]) + 1
    outcome.update(phase="PRODUCER", producer_may_have_published=True)
    outcome["producer_workers_started"] += 1
    receipt = await _run_owned_worker(root, NATIVE_PRODUCER, {"plan_id": plan["id"], "sequence": sequence}, store,
        min(plan["request"]["worker_seconds"], max(0.001, deadline - time.monotonic())), owner)
    state = receipt.get("state")
    if state == "PUBLISHED":
        verify_source_receipt(root, plan, receipt, sequence, store)
    elif state not in ("WAITING_FOR_NEW_SOURCE", "BLOCKED_NATIVE_RECOVERY"):
        raise ValueError("unknown native producer worker result")
    outcome.update(producer_may_have_published=False, last_producer_result=receipt)
    if state == "BLOCKED_NATIVE_RECOVERY":
        outcome.update(state=state, phase="WAITING_FOR_NATIVE_RECOVERY", exit_code=4)
        return False
    if time.monotonic() >= deadline:
        outcome.update(state="PAUSED_TIME_BUDGET", phase="WAITING", exit_code=4)
        return False
    return True


async def run_native_paper_controller(root, controller_plan, producer_request, *, market_root,
                                      evidence_root, inbox_root, delivery_root, max_source_attempts=16, store="demo"):
    """Generate genuinely new native sources and continue one canonical PAPER account."""
    controls = validate_plan(controller_plan, store)
    if controls["schema"] not in (SCHEMA, MANAGED_SCHEMA):
        raise ValueError("native controller requires /1 or managed /3 controls plus an explicit producer seed")
    schema = MANAGED_NATIVE_SCHEMA if controls["schema"] == MANAGED_SCHEMA else NATIVE_SCHEMA
    request = {**controls, "schema": schema, "native_producer": producer_request,
               "max_source_attempts": max_source_attempts}
    return await run_paper_controller(root, request, market_root=source_path_identity(market_root),
        evidence_root=evidence_root, inbox_root=inbox_root, delivery_root=delivery_root, store=store)
