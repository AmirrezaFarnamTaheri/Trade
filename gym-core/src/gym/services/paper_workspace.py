"""A bounded, coherent view of verified PAPER accounts and dated assessments."""

from collections import defaultdict
from pathlib import Path

from ..domain.decision_contracts import identifier
from ..domain.market_models import fields, instant
from ..domain.model import iso, now_utc
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_treasury_reassessment import _assessments, _pending, _response
from .persistent_paper import _history, _verified_response

SCHEMA = "tradinggym-paper-workspace/1"
BALANCE_CLASSES = frozenset(("ASSET_AVAILABLE", "RESERVATION_HOLD", "ASSET_IN_TRANSIT",
                             "CLEARING_UNSETTLED", "SUSPENSE_UNRECONCILED"))


def _validate(request):
    fields(request, "owner_id mandate_id account_ids history_limit")
    for key in ("owner_id", "mandate_id"):
        identifier(request[key], key)
    accounts, limit = request["account_ids"], request["history_limit"]
    if type(accounts) is not list or not 1 <= len(accounts) <= 8:
        raise ValueError("workspace requires 1..8 explicit account IDs")
    for account_id in accounts:
        identifier(account_id, "account ID")
    if len(set(accounts)) != len(accounts):
        raise ValueError("workspace account IDs must be distinct")
    if type(limit) is not int or not 1 <= limit <= 25:
        raise ValueError("workspace history limit must be 1..25")


def _assessment(registry, history, at):
    rows = _assessments(registry, history[-1]["account_id"])
    if not rows:
        return None
    record = rows[-1]
    state = next((row for row in history if row["id"] == record["parent"]), None)
    if state is None:
        raise ValueError("workspace treasury assessment source is missing")
    if state != history[-1]:
        _verified_response(state, ancestor_heads=[row["financial_journal_snapshot"]["head"]
                           for row in history if row["revision"] < state["revision"]])
    response = _response(record, state)
    report, request = response["report"], record["request"]
    return {"record_id": response["record_id"], "report_sha256": response["report_sha256"],
            "account_revision": state["revision"], "as_of": report["as_of"],
            "consumed_at": report["consumed_at"], "expires_at": request["expires_at"],
            "matches_current_revision": state["id"] == history[-1]["id"],
            "within_declared_time_window": instant(report["consumed_at"]) <= at < instant(request["expires_at"]),
            "physical_cash_backing_quanta": str(report["physical_cash_backing_quanta"]),
            "required_reserve_quanta": str(report["required_reserve_quanta"]),
            "physical_cash_backing_shortfall_quanta": str(report["physical_cash_backing_shortfall_quanta"]),
            "effective_access_status": report["effective_access_status"], "findings": report["findings"],
            "facts_authenticity_verified": False}


def _timeline(history, limit):
    return [{"state_id": row["id"], "revision": row["revision"], "request_id": row["request_id"],
             "decision_as_of": row["decision_as_of"], "recorded_at": row["recorded_at"],
             "status": row["report"]["status"], "report_sha256": row["report_sha256"],
             "financial_head": row["financial_journal_snapshot"]["head"],
             "financial_account_updated": row["report"].get("financial_account_updated", False)}
            for row in history[-limit:][::-1]]


def _account(registry, account_id, request, at):
    history = _history(registry, account_id)
    if not history:
        raise ValueError("workspace account is not initialized")
    latest = history[-1]
    opening = latest["opening_declaration"]
    if any(opening[key] != request[key] for key in ("owner_id", "mandate_id")):
        raise ValueError("workspace cannot combine different declared owners or mandates")
    response = _verified_response(latest, ancestor_heads=[row["financial_journal_snapshot"]["head"]
                                                        for row in history[:-1]])
    report = response["report"]
    account = report["account"]
    return {"account_id": account_id, "state_id": response["state_id"], "revision": response["revision"],
            "report_sha256": response["report_sha256"], "scope": account["scope"],
            "decision_as_of": response["decision_as_of"], "recorded_at": response["recorded_at"],
            "financial_head": report["financial_head"], "journal_through": account["journal_through"],
            "clock_before_latest_record": at < instant(response["recorded_at"]),
            "balances": [row for row in account["balances"] if row["class"] in BALANCE_CLASSES],
            "open_lots": [row for row in account["lots"] if int(row["open_quanta"]) != 0],
            "outstanding_orders": [row for row in account["orders"] if row["state"] != "CLOSED"],
            "pending_decision_ids": _pending(registry, account_id),
            "latest_treasury_assessment": _assessment(registry, history, at),
            "treasury_state": response["treasury"],
            "pending_treasury_movements": response["pending_treasury_movements"],
            "history": _timeline(history, request["history_limit"]),
            "earlier_revisions": max(0, len(history) - request["history_limit"])}


def _totals(accounts):
    amounts = defaultdict(int)
    for account in accounts:
        for row in account["balances"]:
            amounts[(row["asset"], row["atomic_exponent"], row["class"])] += int(row["quanta"])
    return [{"asset": asset, "atomic_exponent": exponent, "class": kind, "quanta": str(value)}
            for (asset, exponent, kind), value in sorted(amounts.items())]


def paper_workspace(root, request, *, store="demo"):
    """Read one journal snapshot without appending events or valuing missing prices."""
    _validate(request)
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with journal_lock(Path(root) / "persistent-paper"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN")
        try:
            at = now_utc()
            through = registry.conn.execute("SELECT COALESCE(MAX(seq),0) FROM events WHERE "
                "json_extract(body,'$.store')=?", (store,)).fetchone()[0]
            accounts = [_account(registry, key, request, at) for key in request["account_ids"]]
            return {"schema": SCHEMA, "store": store, "through": through, "observed_at": iso(at),
                    "owner_id": request["owner_id"], "mandate_id": request["mandate_id"],
                    "accounts": accounts, "totals_by_asset_and_balance_class": _totals(accounts),
                    "valuation": "UNAVAILABLE_WITHOUT_EXPLICIT_FRESH_MARKS",
                    "scope": "SELECTED_CANONICAL_PAPER_ACCOUNTS", "read_only": True,
                    "financial_account_updated": False, "funded_authority": False,
                    "owner_authenticated": False, "external_account_state_verified": False}
        finally:
            registry.conn.rollback()
