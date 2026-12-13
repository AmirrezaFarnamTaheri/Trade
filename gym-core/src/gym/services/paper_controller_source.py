"""Validate and produce native source inputs in the isolated controller worker."""

import copy

from ..domain.decision_contracts import digest_ref
from ..domain.decision_workflow import integer
from ..domain.market_models import fields
from ..domain.model import now_utc
from ..domain.paper_controller import (
    MANAGED_NATIVE_SCHEMA,
    NATIVE_SCHEMAS,
    require_scheduled_risk,
)
from ..domain.paper_market_producer import NoNewNativeBar
from ..domain.persistent_paper import MAX_REVISIONS
from ..domain.strategy import digest
from .experiment_registry import ExperimentRegistry
from .paper_account_history import pending_account_operations
from .paper_controller_records import cycle_history, get_plan, result_summary
from .paper_controller_risk import require_native_seed_lineage
from .paper_market_producer import (
    produce_paper_controller_input,
    producer_configuration,
    producer_receipt,
    producer_records,
    saved_producer_result,
    verify_producer_record,
)
from .persistent_paper import read_paper_account


def native_request_id(plan_id, seed, sequence):
    return seed["request_id"] if sequence == 1 else "controller-source-" + digest({"plan_id": plan_id, "sequence": sequence})[:40]


def _source_paths(plan):
    return {key: plan["paths"][key] for key in ("market_root", "evidence_root", "inbox_root")}


def verify_source_binding(plan, record, sequence, *, registry=None):
    seed = plan["request"]["native_producer"]
    verify_producer_record(record)
    if (record["sequence"] != sequence
            or producer_configuration(record["request"], record["paths"]) != producer_configuration(seed, _source_paths(plan))
            or record["request_id"] != native_request_id(plan["id"], seed, sequence)):
        raise ValueError("native producer operation differs from its immutable controller source binding")
    if sequence == 1:
        if plan["request"]["schema"] == MANAGED_NATIVE_SCHEMA:
            if registry is None:
                raise ValueError("managed native seed verification requires canonical account history")
            require_native_seed_lineage(registry, plan, record["account_state_id"], record["account_revision"])
        elif record["request"] != seed:
            raise ValueError("native producer operation differs from its immutable controller source binding")


def registered_source(registry, plan, sequence):
    seed = plan["request"]["native_producer"]
    found = [record for record in producer_records(registry, seed["producer_id"]) if record["sequence"] == sequence]
    if found:
        if len(found) != 1:
            raise ValueError("duplicate native producer sequence")
        verify_source_binding(plan, found[0], sequence, registry=registry)
        return found[0]
    return None


def _next_request(root, registry, plan, sequence):
    seed = plan["request"]["native_producer"]
    found = registered_source(registry, plan, sequence)
    if found is not None:
        return found["request"], None
    pending = pending_account_operations(registry, plan["request"]["account_id"])
    account = read_paper_account(root, plan["request"]["account_id"], store=registry.store)
    if pending or account["pending_order_ids"] or account["report"]["account"]["reconciliation_breaks"]:
        return None, {"state": "BLOCKED_NATIVE_RECOVERY", "pending_operation_ids": pending,
            "pending_order_ids": account["pending_order_ids"],
            "reconciliation_breaks": account["report"]["account"]["reconciliation_breaks"]}
    if plan["request"]["schema"] == MANAGED_NATIVE_SCHEMA:
        at = now_utc()
        require_scheduled_risk(plan["request"], account["report"]["account"], at, at)
    if sequence == 1:
        if plan["request"]["schema"] != MANAGED_NATIVE_SCHEMA:
            return copy.deepcopy(seed), None
        require_native_seed_lineage(registry, plan, account["state_id"], account["revision"])
    return {**copy.deepcopy(seed), "request_id": native_request_id(plan["id"], seed, sequence), "sequence": sequence,
            "expected_account_state_id": account["state_id"], "expected_account_revision": account["revision"]}, None


def execute_native_producer_step(root, plan_id, sequence, *, store="demo"):
    """Internal isolated-worker action; recover exact saved source work first."""
    digest_ref(plan_id, "native controller plan")
    integer(sequence, "native producer sequence", 1, MAX_REVISIONS - 1)
    with ExperimentRegistry(root, store=store) as registry:
        supplied = registry.read(plan_id)
        plan = get_plan(registry, supplied["controller_id"])
        if plan["id"] != plan_id or plan["request"]["schema"] not in NATIVE_SCHEMAS:
            raise ValueError("an immutable native controller source plan is required")
        history = cycle_history(registry, plan)
        if history and result_summary(registry, history[-1])["state"] == "PENDING_RECOVERY":
            return {"state": "BLOCKED_NATIVE_RECOVERY", "pending_controller_cycle_id": history[-1]["id"]}
        if sequence != len(history) + 1 or sequence > plan["request"]["max_cycles"]:
            raise ValueError("source generation must follow the next bounded unresolved-free controller sequence")
        request, blocked = _next_request(root, registry, plan, sequence)
    if blocked:
        return blocked
    try:
        produced = produce_paper_controller_input(root, request, store=store, **_source_paths(plan))
    except NoNewNativeBar as error:
        return {"state": "WAITING_FOR_NEW_SOURCE", "reason": str(error)}
    return {"state": "PUBLISHED", "sequence": sequence, **{key: produced[key]
        for key in ("producer_record_id", "result_id", "input_core_sha256")}}


def verify_source_receipt(root, plan, receipt, sequence, store):
    fields(receipt, "state sequence producer_record_id result_id input_core_sha256")
    with ExperimentRegistry(root, store=store) as registry:
        record = registry.read(receipt["producer_record_id"])
        verify_source_binding(plan, record, sequence, registry=registry)
        saved = saved_producer_result(registry, record)
        if saved is None:
            raise ValueError("native producer worker receipt has no immutable publication")
        result = producer_receipt(record, saved)
        if receipt["sequence"] != sequence or any(receipt[key] != result[key]
                for key in ("producer_record_id", "result_id", "input_core_sha256")):
            raise ValueError("native producer worker receipt differs from its saved source")
