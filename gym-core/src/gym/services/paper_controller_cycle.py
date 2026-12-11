"""One recoverable controller cycle composed with canonical paper decisions."""

import copy
from decimal import Decimal
from pathlib import Path

from ..domain.decision_contracts import digest_ref
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_controller import (
    MANAGED_SCHEMAS,
    require_fresh_input,
    require_scheduled_risk,
)
from ..domain.paper_instruments import declared_quote
from ..domain.persistent_paper import FAMILY as ACCOUNT_FAMILY
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_controller_policy import gate_proposals, rolling_budget, signal_history
from .paper_controller_records import (
    append,
    child,
    engine_identity,
    get_plan,
    verified_cycle_result,
    verify_cycle,
    verify_prepared,
)
from .persistent_paper import persistent_paper_decision, read_paper_account
from .persistent_paper_decisions import _decision_response, _saved


def _native_registration(registry, plan, prepared):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='DECISION' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request_id')=? LIMIT 2",
        (ACCOUNT_FAMILY, registry.store, plan["request"]["account_id"], prepared["request"]["request_id"])).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate canonical controller operation")
    registration = registry.read_record(*rows[0]) if rows else None
    if registration is not None:
        identity = digest({"request": prepared["request"], "evidence_root": plan["paths"]["evidence_root"], "store": registry.store})
        if identity != registration["request_sha256"]:
            raise ValueError("controller native operation identity mismatch")
    return registration


def _prepare(root, registry, plan, cycle, consumed_at):
    prepared = child(registry, cycle["id"], "PREPARED")
    if prepared is not None:
        verify_prepared(plan, cycle, prepared)
        # PREPARED only freezes orchestration inputs. Historical recovery starts
        # after native registration has captured evidence and permissions. A
        # child lost before registration still requires currently usable input.
        if _native_registration(registry, plan, prepared) is None:
            require_fresh_input(cycle["input"], plan["request"], consumed_at)
            _verify_producer(root, registry, plan, cycle)
            if plan["request"]["schema"] in MANAGED_SCHEMAS:
                account = read_paper_account(root, plan["request"]["account_id"], store=registry.store)
                require_scheduled_risk(plan["request"], account["report"]["account"],
                                       instant(prepared["request"]["as_of"]), consumed_at)
            if consumed_at < instant(prepared["prepared_at"]):
                raise ValueError("controller clock precedes prepared input receipt")
        return prepared
    require_fresh_input(cycle["input"], plan["request"], consumed_at)
    if consumed_at < instant(cycle["acquired_at"]):
        raise ValueError("controller clock precedes its acquired receipt")
    account = read_paper_account(root, plan["request"]["account_id"], store=registry.store)
    _verify_producer(root, registry, plan, cycle, account)
    require_scheduled_risk(plan["request"], account["report"]["account"],
                           instant(cycle["input"]["decision"]["as_of"]), consumed_at)
    budget = rolling_budget(registry, plan, account, consumed_at)
    request = copy.deepcopy(cycle["input"]["decision"])
    # Each separate BUY order can round its cumulative principal upward by less
    # than one quote quantum. Reserve that bounded headroom before native sizing.
    remaining = max(0, budget["remaining_principal_quote_quanta"] - len(request["markets"]))
    budget["rounding_headroom_quanta"] = len(request["markets"])
    if remaining == 0 or budget["remaining_decisions"] == 0:
        return {"blocked_budget": budget}
    request.update(request_id="controller-" + cycle["id"][:48], expected_account_revision=account["revision"])
    request["mandate"]["max_total_notional"] = str(min(Decimal(request["mandate"]["max_total_notional"]), declared_quote(request).amount(remaining)))
    consumed = signal_history(registry, plan, cycle) if cycle["input"]["signals"] else set()
    request["proposals"], trace = gate_proposals(cycle["input"], plan["request"]["execution_policy"], account,
                                               consumed_signals=consumed)
    return append(registry, plan, "PREPARED", {"request": request, "request_sha256": digest(request),
        "expected_state_id": account["state_id"], "budget": budget, "signal_trace": trace,
        "prepared_at": iso(consumed_at)}, parent=cycle["id"])


def _verify_producer(root, registry, plan, cycle, account=None):
    if "source_context" not in cycle["input"]:
        return
    from .paper_market_producer import verify_producer_input
    if plan["request"]["execution_policy"] != "DECLARED_ENTRY_EXIT_V1":
        raise ValueError("native producer signals require the explicit entry/exit controller policy")
    account = account or read_paper_account(root, plan["request"]["account_id"], store=registry.store)
    seed = plan["request"].get("native_producer")
    paths = {key: plan["paths"][key] for key in ("market_root", "evidence_root", "inbox_root")} if seed else None
    verify_producer_input(root, registry, cycle["input"], account, seed=seed, paths=paths)
    if seed:
        from .paper_controller_source import verify_source_binding
        verify_source_binding(plan, registry.read(cycle["input"]["source_context"]["producer_record_id"]),
                              cycle["sequence"], registry=registry)


def _finish(registry, plan, cycle, report):
    old = child(registry, cycle["id"], "RESULT")
    if old is not None:
        return old
    body = {"funded_authority": False, "order_submitted": False,
            "source_authenticity_verified": False, "declared_source_rights_verified": False,
            "scope": "PERSISTENT_CANONICAL_PAPER_ONLY", **report}
    return append(registry, plan, "RESULT", {"report": body, "report_sha256": digest(body)}, parent=cycle["id"])


def _published(registry, plan, cycle, prepared, native):
    filled = {order["proposal_id"] for order in native["report"].get("orders", []) if order.get("fills")}
    consumed = sorted({row["signal_id"] for row in prepared["signal_trace"] if row["proposal_id"] in filled})
    return _finish(registry, plan, cycle, {"state": "COMPLETED", "native_state_id": native["state_id"],
        "native_report_sha256": native["report_sha256"], "native_request_id": native["request_id"],
        "native_revision": native["revision"], "native_status": native["report"]["status"],
        "budget": prepared["budget"], "signal_trace": prepared["signal_trace"], "consumed_signal_ids": consumed,
        "execution_policy": plan["request"]["execution_policy"]})


def _receipt(cycle, result):
    return {"cycle_id": cycle["id"], "result_id": result["id"], "report_sha256": result["report_sha256"]}


def _recover_completed(registry, plan, cycle):
    saved, _ = verified_cycle_result(registry, plan, cycle)
    if saved is not None:
        return saved
    prepared = child(registry, cycle["id"], "PREPARED")
    if prepared is None:
        return None
    verify_prepared(plan, cycle, prepared)
    registration = _native_registration(registry, plan, prepared)
    native = _saved(registry, registration) if registration else None
    if native is None:
        return None
    return _published(registry, plan, cycle, prepared, _decision_response(native, registration))


def _execute(root, registry, plan, cycle):
    if engine_identity() != cycle["source_identity"]:
        raise ValueError("unfinished controller cycle requires its acquired source/runtime identity")
    prepared = None
    try:
        prepared = _prepare(root, registry, plan, cycle, now_utc())
        if "blocked_budget" in prepared:
            return _finish(registry, plan, cycle, {"state": "BLOCKED_ROLLING_BUDGET", "budget": prepared["blocked_budget"]})
        # PREPARED is durably retained before entering the independent native
        # account transaction. Expected revision closes the read/submit race.
        native = persistent_paper_decision(root, prepared["request"],
            evidence_root=plan["paths"]["evidence_root"], store=registry.store)
        return _published(registry, plan, cycle, prepared, native)
    except ValueError as error:
        if prepared is not None and "request" in prepared and _native_registration(registry, plan, prepared) is not None:
            raise  # Registered/uncertain operations retain exact recovery identity.
        return _finish(registry, plan, cycle, {"state": "REFUSED_NO_NATIVE_EFFECT", "reason": str(error)[:1000]})


def execute_controller_cycle(root, cycle_id, *, store="demo"):
    """Resume the exact acquired cycle, returning a small durable receipt."""
    digest_ref(cycle_id, "controller cycle ID")
    with (research_decimal_context(160), journal_lock(Path(root) / ("controller-cycle-" + cycle_id)),
          ExperimentRegistry(root, store=store) as registry):
        cycle = registry.read(cycle_id)
        plan = get_plan(registry, cycle["controller_id"])
        verify_cycle(plan, cycle)
        result = _recover_completed(registry, plan, cycle)
        if result is None:
            result = _execute(Path(root), registry, plan, cycle)
        return _receipt(cycle, result)


def saved_controller_cycle(root, cycle_id, *, store="demo"):
    """Verify a completed cycle and its original native state without re-execution."""
    with ExperimentRegistry(root, store=store) as registry:
        cycle = registry.read(cycle_id)
        plan = get_plan(registry, cycle["controller_id"])
        result, native = verified_cycle_result(registry, plan, cycle)
        if result is None:
            return None
        report = result["report"]
        return {**_receipt(cycle, result), "sequence": cycle["sequence"], "report": report,
                "native_result": native, "input_sha256": cycle["input_sha256"]}
