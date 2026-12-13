"""Native immutable controller records; canonical accounts retain financial authority."""

from pathlib import Path

from ..domain.decision_contracts import digest_ref, identifier
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_controller import (
    MANAGED_SCHEMAS,
    MAX_INPUT_BYTES,
    NATIVE_SCHEMAS,
    require_scheduled_risk,
    risk_schedule,
    validate_input,
    validate_plan,
)
from ..domain.paper_financial_actions import require_account_risk_policy
from ..domain.paper_instruments import MULTI_QUOTE_ACCOUNT_SCHEMA, account_instruments
from ..domain.persistent_paper import FAMILY as ACCOUNT_FAMILY
from ..domain.persistent_paper import validate_decision
from ..domain.strategy import digest
from .experiment_registry import ExperimentRegistry
from .local_data_files import canonical
from .paper_account_history import read_account_history
from .paper_account_verification import verify_account_state
from .paper_snapshot_pages import JournalRecordSequence
from .readonly_experiment_registry import ReadOnlyExperimentRegistry
from .trading.reproducibility import compute_reproducibility_manifest

FAMILY = "PAPER_ACCOUNT_CONTROLLER_V1"


def engine_identity():
    package = Path(__file__).resolve().parents[1]
    return compute_reproducibility_manifest(package, ("gym.services.paper_controller_cycle",),
                                            lockfile=package.parents[1] / "uv.lock")


def rows(registry, kind, controller_id, maximum=128):
    found = registry.conn.execute("SELECT id FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.controller_id')=? ORDER BY seq LIMIT ?",
        (FAMILY, kind, registry.store, controller_id, maximum + 1)).fetchall()
    if len(found) > maximum:
        raise ValueError("controller record budget exceeded")
    return JournalRecordSequence(registry, [row[0] for row in found])


def child(registry, parent, kind):
    found = registry.conn.execute("SELECT id,body FROM events WHERE parent=? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? LIMIT 2",
        (parent, FAMILY, kind, registry.store)).fetchall()
    if len(found) > 1:
        raise ValueError("duplicate controller child identity")
    if not found:
        return None
    record, parent_record = registry.read_record(*found[0]), registry.read(parent)
    if (parent_record.get("family") != FAMILY
            or any(record.get(key) != parent_record.get(key) for key in ("controller_id", "account_id"))):
        raise ValueError("controller child scope differs from its immutable parent")
    return record


def append(registry, plan, kind, value, *, parent=None):
    if set(value) & {"family", "record_type", "controller_id", "account_id"}:
        raise ValueError("controller records cannot override their immutable scope")
    return registry.append("RESEARCH_NOTES", parent or plan["id"], {"family": FAMILY, "record_type": kind,
        "controller_id": plan["request"]["controller_id"], "account_id": plan["request"]["account_id"], **value})


def register_plan(root, request, paths, store):
    request = validate_plan(request, store)
    with ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            found = rows(registry, "PLAN", request["controller_id"], 1)
            binding = {"request": request, "paths": paths, "store": store}
            if found:
                plan = found[0]
                if plan["binding_sha256"] != digest(binding):
                    raise ValueError("controller ID is bound to another immutable plan or source path")
            else:
                history = read_account_history(registry, request["account_id"])
                if not history or any(history[0]["opening_declaration"][key] != request[key]
                                      for key in ("owner_id", "mandate_id", "account_id")):
                    raise ValueError("controller requires the existing declared account scope")
                opening = history[0]["opening_declaration"]
                selected = request.get("quote_asset", "USDT")
                if opening["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA:
                    if request["schema"] not in MANAGED_SCHEMAS or selected not in {
                            bundle.quote.asset for bundle in account_instruments(opening).values()}:
                        raise ValueError("multi-quote controller requires a managed plan and a declared quote sleeve")
                elif opening["quote_asset"] != selected:
                    raise ValueError("controller quote must match its immutable account quote")
                if request["schema"] in MANAGED_SCHEMAS:
                    for mandate in risk_schedule(request):
                        require_account_risk_policy(opening, mandate.policy)
                plan = registry.append("EXPERIMENT", None, {"family": FAMILY, "record_type": "PLAN",
                    "controller_id": request["controller_id"], "account_id": request["account_id"],
                    "request": request, "paths": paths, "binding_sha256": digest(binding), "funded_authority": False})
            registry.conn.commit()
            return plan
        except BaseException:
            registry.conn.rollback()
            raise


def get_plan(registry, controller_id):
    found = rows(registry, "PLAN", controller_id, 1)
    if not found:
        raise ValueError("unknown controller identity")
    plan = found[0]
    validate_plan(plan["request"], registry.store)
    if any(plan.get(key) != plan["request"][key] for key in ("controller_id", "account_id")):
        raise ValueError("controller plan scope mismatch")
    if plan["binding_sha256"] != digest({"request": plan["request"], "paths": plan["paths"], "store": registry.store}):
        raise ValueError("controller plan identity mismatch")
    return plan


def verify_cycle(plan, cycle):
    if (cycle["family"] != FAMILY or cycle["record_type"] != "CYCLE" or cycle["parent"] != plan["id"]
            or cycle["store"] != plan["store"] or any(cycle[key] != plan["request"][key]
                                                     for key in ("controller_id", "account_id"))):
        raise ValueError("controller cycle lineage mismatch")
    value = validate_input(cycle["input"])
    if plan["request"]["schema"] in NATIVE_SCHEMAS and "source_context" not in value:
        raise ValueError("native controller requires its registered native source context")
    if (value["producer_id"] != plan["request"]["producer_id"]
            or any(value["decision"]["mandate"][key] != plan["request"][key]
                   for key in ("owner_id", "mandate_id", "account_id"))
            or value["decision"]["mandate"]["quote_asset"] != plan["request"].get("quote_asset", "USDT")):
        raise ValueError("controller input scope differs from its immutable plan")
    if cycle["sequence"] != value["sequence"] or len(canonical(value)) > MAX_INPUT_BYTES:
        raise ValueError("controller cycle sequence or size mismatch")
    from hashlib import sha256
    if sha256(canonical(value)).hexdigest() != cycle["input_sha256"]:
        raise ValueError("controller frozen source identity mismatch")
    return cycle


def cycle_history(registry, plan):
    found = rows(registry, "CYCLE", plan["request"]["controller_id"], plan["request"]["max_cycles"])
    for number, cycle in enumerate(found, 1):
        verify_cycle(plan, cycle)
        if cycle["sequence"] != number:
            raise ValueError("controller cycle sequence is incomplete")
        if number < len(found) and child(registry, cycle["id"], "RESULT") is None:
            raise ValueError("controller advanced beyond an unresolved cycle")
    return found


def acquire_cycle(root, plan, acquired, store):
    with ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            history = cycle_history(registry, plan)
            if history and child(registry, history[-1]["id"], "RESULT") is None:
                raise ValueError("controller must recover its unresolved cycle first")
            if acquired["input"]["sequence"] != len(history) + 1 or len(history) >= plan["request"]["max_cycles"]:
                raise ValueError("controller source sequence or cycle budget exceeded")
            if acquired["input"]["decision"]["mandate"]["quote_asset"] != plan["request"].get("quote_asset", "USDT"):
                raise ValueError("controller input quote differs from its immutable plan")
            cycle = append(registry, plan, "CYCLE", {**acquired, "sequence": len(history) + 1,
                "acquired_at": iso(now_utc()), "source_identity": engine_identity()})
            registry.conn.commit()
            return cycle
        except BaseException:
            registry.conn.rollback()
            raise


def native_result(registry, state_id, report_sha256):
    digest_ref(state_id, "native state ID")
    state = registry.read(state_id)
    if (state.get("family") != ACCOUNT_FAMILY or state.get("record_type") != "ACCOUNT_STATE"
            or state.get("report_sha256") != report_sha256):
        raise ValueError("controller receipt differs from its canonical state")
    history = read_account_history(registry, state["account_id"])
    position = next((index for index, row in enumerate(history) if row["id"] == state_id), None)
    if position is None:
        raise ValueError("controller receipt is not a canonical account state")
    return verify_account_state(state, ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:position]],
                              registry=registry)


def verify_prepared(plan, cycle, prepared):
    request = prepared["request"]
    validate_decision(request)
    if (prepared["request_sha256"] != digest(request) or request["request_id"] != "controller-" + cycle["id"][:48]
            or any(request["mandate"][key] != plan["request"][key] for key in ("owner_id", "mandate_id", "account_id"))
            or request["mandate"]["quote_asset"] != plan["request"].get("quote_asset", "USDT")
            or prepared["expected_state_id"] != prepared["budget"]["account_state_id"]):
        raise ValueError("controller prepared request differs from its immutable operation or scope")


def _completion(registry, plan, cycle, report):
    required = {"native_state_id", "native_report_sha256", "native_request_id", "native_revision", "native_status"}
    if not required <= set(report):
        raise ValueError("completed controller result requires every native identity field")
    prepared = child(registry, cycle["id"], "PREPARED")
    if prepared is None:
        raise ValueError("completed controller result lacks its immutable prepared operation")
    verify_prepared(plan, cycle, prepared)
    native = native_result(registry, report["native_state_id"], report["native_report_sha256"])
    if plan["request"]["schema"] in MANAGED_SCHEMAS:
        prior = registry.read(prepared["expected_state_id"])
        verified = native_result(registry, prior["id"], prior["report_sha256"])
        require_scheduled_risk(plan["request"], verified["report"]["account"],
                               instant(prepared["request"]["as_of"]), instant(prepared["prepared_at"]))
        require_scheduled_risk(plan["request"], verified["report"]["account"],
                               instant(prepared["request"]["as_of"]), instant(native["report"]["consumed_at"]))
    bindings = ((native["request_id"], "controller-" + cycle["id"][:48]),
        (native["request_id"], report["native_request_id"]), (native["revision"], report["native_revision"]),
        (native["report"]["status"], report["native_status"]),
        (native["previous_state_id"], prepared["expected_state_id"]),
        (native["revision"], prepared["request"]["expected_account_revision"] + 1),
        (report.get("budget"), prepared["budget"]), (report.get("signal_trace"), prepared["signal_trace"]),
        (report.get("execution_policy"), plan["request"]["execution_policy"]))
    if (any(actual != expected for actual, expected in bindings)
            or any(native[key] != plan["request"][key] for key in ("owner_id", "mandate_id", "account_id"))):
        raise ValueError("controller result differs from its prepared native operation, scope or status")
    _completion_registration(registry, plan, prepared, native)
    filled = {order["proposal_id"] for order in native["report"].get("orders", []) if order.get("fills")}
    consumed = sorted({row["signal_id"] for row in prepared["signal_trace"] if row["proposal_id"] in filled})
    if report.get("consumed_signal_ids") != consumed:
        raise ValueError("controller consumed signals differ from actual canonical fills")
    return native


def _completion_registration(registry, plan, prepared, native):
    state = registry.read(native["state_id"])
    registration = registry.read(state["parent"])
    expected = digest({"request": prepared["request"], "evidence_root": plan["paths"]["evidence_root"], "store": registry.store})
    bindings = ((registration.get("family"), ACCOUNT_FAMILY), (registration.get("record_type"), "DECISION"),
        (registration.get("parent"), prepared["expected_state_id"]),
        (registration.get("previous_state_id"), prepared["expected_state_id"]),
        (registration.get("previous_revision"), prepared["request"]["expected_account_revision"]),
        (registration.get("account_id"), plan["request"]["account_id"]),
        (registration.get("request_id"), prepared["request"]["request_id"]),
        (registration.get("request"), prepared["request"]), (registration.get("request_sha256"), expected),
        (native["report"].get("request_sha256"), expected),
        (native["report"].get("inputs_sha256"), registration.get("inputs_sha256")))
    if any(actual != expected for actual, expected in bindings):
        raise ValueError("controller completion does not match its canonical native registration")


def verified_cycle_result(registry, plan, cycle):
    verify_cycle(plan, cycle)
    result = child(registry, cycle["id"], "RESULT")
    if result is None:
        return None, None
    report = result["report"]
    if type(report) is not dict or result["report_sha256"] != digest(report):
        raise ValueError("controller result identity mismatch")
    state = report.get("state")
    if state not in ("COMPLETED", "BLOCKED_ROLLING_BUDGET", "REFUSED_NO_NATIVE_EFFECT"):
        raise ValueError("unknown controller terminal state")
    if state != "COMPLETED":
        _verify_no_native_effect(registry, plan, cycle, report)
    native = _completion(registry, plan, cycle, report) if state == "COMPLETED" else None
    return result, native


def _verify_no_native_effect(registry, plan, cycle, report):
    if any(key.startswith("native_") for key in report):
        raise ValueError("a non-completed controller result cannot claim a native completion")
    found = registry.conn.execute("SELECT 1 FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='DECISION' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request_id')=? LIMIT 1",
        (ACCOUNT_FAMILY, registry.store, plan["request"]["account_id"], "controller-" + cycle["id"][:48])).fetchone()
    if found:
        raise ValueError("controller result cannot hide a registered native operation")


def result_summary(registry, cycle):
    plan = get_plan(registry, cycle["controller_id"])
    result, _ = verified_cycle_result(registry, plan, cycle)
    if result is None:
        return {"sequence": cycle["sequence"], "cycle_id": cycle["id"], "state": "PENDING_RECOVERY",
                "input_sha256": cycle["input_sha256"]}
    report = result["report"]
    return {"sequence": cycle["sequence"], "cycle_id": cycle["id"], "result_id": result["id"],
            "input_sha256": cycle["input_sha256"], "report_sha256": result["report_sha256"], **report}


def read_paper_controller(root, controller_id, *, store="demo"):
    identifier(controller_id, "controller ID")
    path = Path(root) / "experiments.sqlite3"
    if not path.is_file() or path.is_symlink():
        raise ValueError("an existing regular paper journal is required")
    with ReadOnlyExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN")
        plan = get_plan(registry, controller_id)
        cycles = cycle_history(registry, plan)
        return {"schema": plan["request"]["schema"], "controller_id": controller_id, "account_id": plan["request"]["account_id"],
                "plan_id": plan["id"], "plan": plan["request"], "cycles": [result_summary(registry, row) for row in cycles],
                "next_sequence": len(cycles) + 1, "max_cycles": plan["request"]["max_cycles"],
                "funded_authority": False, "process_liveness": "NOT_INFERRED_FROM_RECEIPTS"}
