"""Bounded local execution and recoverable delivery of frozen paper requests."""

import asyncio
import sqlite3
import time

from ..domain.model import iso, now_utc, parse_observation_time
from .autonomous_paper import saved_autonomous_paper_result
from .autonomous_runner_plan import (
    SCHEMA,
    preflight,
    record_invocation,
    register_plan,
    validate_plan,
)
from .local_data_files import canonical, publish_bundle, safe_path
from .process_owner import ProcessOwner
from .research_process import AUTONOMOUS_RESUME, ResearchProcessFailure, calculate

MAX_REPORT_BYTES = 16 * 1024 * 1024 + 8192


def _result(request, store):
    return {"schema": SCHEMA, "runner_id": request["runner_id"], "store": store,
            "state": "STARTING", "phase": "STARTING", "exit_code": 2,
            "started_at": iso(now_utc()), "stopped_at": None, "plan_id": None,
            "invocation_id": None, "jobs_executed": 0, "reports_recovered": 0,
            "jobs": [{"job_id": job["job_id"], "registration_id": job["registration_id"],
                      "state": "PENDING"} for job in request["jobs"]],
            "worker_may_have_committed": False, "ownership_acquired": False,
            "process_liveness": "UNKNOWN", "installed_service": False,
            "funded_authority": False, "order_submitted": False,
            "account_continuation": "INDEPENDENT_FROZEN_RESEARCH_REQUESTS",
            "delivery": "IMMUTABLE_LOCAL_FILES_ONLY",
            "budget_scope": "Waits and isolated workers are bounded; source verification and durable cleanup may extend elapsed time."}


def _owner_ok(owner):
    if owner.error is not None:
        raise owner.error


def _deliver(root, job, row, plan_id, store, delivery_root):
    saved = saved_autonomous_paper_result(root, job["registration_id"], store=store)
    if saved is None:
        raise ValueError("a committed autonomous result is required for delivery")
    if saved["record_id"] != row["record_id"] or saved["registration_id"] != job["registration_id"]:
        raise ValueError("delivery does not match the verified committed autonomous result")
    body = {"schema": "tradinggym-autonomous-runner-delivery/1", "plan_id": plan_id,
            "job_id": job["job_id"], "store": store, "result": saved,
            "funded_authority": False, "order_submitted": False}
    if len(canonical(body)) > MAX_REPORT_BYTES:
        raise ValueError("autonomous local report exceeds its bounded delivery size")
    path, pin = publish_bundle(delivery_root, body)
    row.update(state="COMPLETED", record_id=saved["record_id"], report_sha256=saved["report_sha256"],
               delivery_path=str(path), delivery_sha256=pin)
    return saved


async def _wait_until(job, owner, deadline):
    not_before = parse_observation_time(job["not_before"])
    while True:
        _owner_ok(owner)
        delay = (not_before - now_utc()).total_seconds()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        if delay <= 0:
            return True
        await asyncio.sleep(min(5, delay, remaining))


async def _worker(root, job, store, timeout, owner):
    task = asyncio.create_task(calculate(root, AUTONOMOUS_RESUME,
        {"registration_id": job["registration_id"]}, store=store, timeout_seconds=timeout, background=True))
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


def _recover_deliveries(root, request, states, delivery_root, store, result):
    result["phase"] = "DELIVERY"
    # Preserve every verified commit before attempting any fallible publication.
    for row in result["jobs"]:
        record_id = states[row["job_id"]]["result_id"]
        if record_id is not None:
            row.update(state="COMMITTED", record_id=record_id)
    for job, row in zip(request["jobs"], result["jobs"], strict=True):
        if row["state"] == "COMMITTED":
            _deliver(root, job, row, result["plan_id"], store, delivery_root)
            result["reports_recovered"] += 1
    result["phase"] = "PREFLIGHT"
    if any(state["result_id"] is None and not state["current_engine_matches"] for state in states.values()):
        raise ValueError("unfinished runner requests require their registered code/runtime identity")


async def _execute(root, request, delivery_root, store, result, owner, deadline):
    for job, row in zip(request["jobs"], result["jobs"], strict=True):
        if row["state"] == "COMPLETED":
            continue
        if result["jobs_executed"] >= request["max_jobs"]:
            result.update(state="PAUSED_JOB_BUDGET", exit_code=4)
            return
        result["phase"] = "WAITING"
        if not await _wait_until(job, owner, deadline):
            result.update(state="PAUSED_TIME_BUDGET", exit_code=4)
            return
        # Waiting does not reserve a worker budget or prove continued ownership.
        _owner_ok(owner)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            result.update(state="PAUSED_TIME_BUDGET", exit_code=4)
            return
        result["phase"] = "WORKER"
        row["state"] = "RUNNING"
        result["worker_may_have_committed"] = True
        receipt = await _worker(root, job, store, min(request["worker_seconds"], remaining), owner)
        result["jobs_executed"] += 1
        result["phase"] = "RESULT_VERIFICATION"
        saved = saved_autonomous_paper_result(root, job["registration_id"], store=store)
        if saved is None or receipt != {key: saved[key] for key in (
                "record_id", "registration_id", "request_id", "report_sha256")}:
            raise ValueError("worker receipt does not match the committed autonomous result")
        row.update(state="COMMITTED", record_id=saved["record_id"])
        result["worker_may_have_committed"] = False
        result["phase"] = "DELIVERY"
        _deliver(root, job, row, result["plan_id"], store, delivery_root)
        _owner_ok(owner)
    result.update(state="COMPLETED", phase="FINISHED", exit_code=0)


def _finish(root, plan, invocation, store, result):
    result["stopped_at"] = iso(now_utc())
    result["process_liveness"] = "STOPPED" if result["ownership_acquired"] else "UNKNOWN"
    for row in result["jobs"]:
        if row["state"] == "RUNNING":
            row["state"] = "OUTCOME_UNCERTAIN"
    if invocation is not None:
        try:
            record_invocation(root, plan, "INVOCATION_FINISHED", {"result": result}, store, parent=invocation["id"])
        except (OSError, ValueError, sqlite3.Error) as error:
            result.update(state="RECEIPT_RECORDING_FAILED", exit_code=3, recording_error=str(error)[:1000])
    return result


async def run_autonomous_runner(root, request, *, delivery_root, store="demo"):
    """Resume exact prepared identities; never create a new financial trial on retry.

    The list is ordered and finite. Each request was frozen by
    ``prepare_autonomous_paper_research`` before being admitted here. All source
    pins are checked before any worker starts. Existing committed results are
    delivered first; waiting, job budgets and uncertain outcomes stay explicit.
    """
    request = validate_plan(request, store)
    root = safe_path(root, directory=True)
    delivery_root = safe_path(delivery_root, directory=True, create=True)
    safe_path(root / "processes", directory=True, create=True)
    result, plan, invocation = _result(request, store), None, None
    deadline = time.monotonic() + request["wall_seconds"]
    try:
        with ProcessOwner(root, "autonomous-runner", store=store) as owner:
            result["ownership_acquired"] = True
            plan = register_plan(root, request, store)
            result["plan_id"] = plan["id"]
            invocation = record_invocation(root, plan, "INVOCATION_STARTED", {"runner_id": request["runner_id"]}, store)
            result["invocation_id"] = invocation["id"]
            result["phase"] = "PREFLIGHT"
            states = preflight(root, request, store)
            _recover_deliveries(root, request, states, delivery_root, store, result)
            await _execute(root, request, delivery_root, store, result, owner, deadline)
    except (asyncio.CancelledError, KeyboardInterrupt):
        result.update(state="STOPPED", exit_code=130)
    except (OSError, ValueError, sqlite3.Error, ResearchProcessFailure) as error:
        delivery_failed = result["phase"] == "DELIVERY"
        result.update(state="DELIVERY_FAILED" if delivery_failed else "RUN_FAILED",
                      exit_code=3 if delivery_failed else 2, error=str(error)[:1000])
    return _finish(root, plan, invocation, store, result)
