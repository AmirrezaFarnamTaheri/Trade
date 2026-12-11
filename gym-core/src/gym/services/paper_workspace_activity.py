"""Bounded recorded controller and review activity for the account workspace."""

from . import paper_controller_records as controllers
from . import portfolio_evidence_review as reviews
from .paper_account_verification import verify_account_state


def controller_activity(registry, history):
    account = history[-1]
    opening = account["opening_declaration"]
    found = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='PLAN' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? ORDER BY seq DESC LIMIT 5",
        (controllers.FAMILY, registry.store, account["account_id"])).fetchall()
    result = []
    for raw in found[:4]:
        saved = registry.read_record(*raw)
        plan = controllers.get_plan(registry, saved["controller_id"])
        if any(plan["request"][key] != opening[key] for key in ("owner_id", "mandate_id", "account_id")):
            raise ValueError("workspace controller crosses its canonical account scope")
        cycles = controllers.cycle_history(registry, plan)
        latest = controllers.result_summary(registry, cycles[-1]) if cycles else None
        if latest and latest.get("native_state_id") is not None:
            _verify_native_cycle(latest, history)
        result.append({"controller_id": saved["controller_id"], "plan_id": saved["id"],
            "max_cycles": plan["request"]["max_cycles"], "next_sequence": len(cycles) + 1,
            "execution_policy": plan["request"]["execution_policy"], "rolling": plan["request"]["rolling"],
            "latest_cycle": latest, "process_liveness": "NOT_INFERRED_FROM_RECEIPTS"})
    return {"controllers": result, "older_controllers_omitted": len(found) > 4, "limit": 4}


def _verify_native_cycle(latest, history):
    state = next((row for row in history if row["id"] == latest["native_state_id"]), None)
    if state is None or state["report_sha256"] != latest["native_report_sha256"]:
        raise ValueError("workspace cycle does not refer to this canonical account history")
    verify_account_state(state, ancestor_heads=[row["financial_journal_snapshot"]["head"]
                       for row in history if row["revision"] < state["revision"]])


def portfolio_review_activity(registry, history):
    _, latest, _ = reviews._records(registry, history[-1]["account_id"], None)
    if latest is None:
        return None
    result = reviews._response(registry, latest)
    report = result["report"]
    source = next((row for row in history if row["id"] == latest["parent"]), None)
    if source is None:
        raise ValueError("workspace review refers to an unknown account revision")
    return {"record_id": result["record_id"], "report_sha256": result["report_sha256"],
            "account_revision": source["revision"], "matches_current_revision": source["id"] == history[-1]["id"],
            "as_of": report["as_of"], "consumed_at": report["consumed_at"], "recorded_at": latest["recorded_at"],
            "status": report["status"], "gross_holding_value_quote": report["gross_holding_value_quote"],
            "missing_mark_assets": report["missing_mark_assets"], "routing": report["routing"],
            "items": [{key: item[key] for key in ("event_id", "category", "severity", "status",
                "horizon_seconds", "review_due_at", "affected_gross_quote", "gross_exposure_share")}
                      for item in report["items"]],
            "review_performed": False, "source_rechecked_at_workspace_read": False,
            "scope": "RECORDED_REVIEW_SUMMARY_NOT_A_CURRENT_EVIDENCE_ASSESSMENT"}
