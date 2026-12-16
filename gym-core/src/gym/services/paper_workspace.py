"""A bounded, coherent view of verified PAPER accounts and dated assessments."""

import json
from collections import defaultdict
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

from ..domain.decision_contracts import digest_ref, identifier
from ..domain.market_models import fields, instant
from ..domain.model import iso, now_utc
from ..domain.paper_account_transfers import project_clearing_cash
from ..domain.paper_financial_actions import (
    pending_cash_fx,
    require_spot_financial_controls,
)
from ..domain.paper_instruments import CASH_SCALES
from ..domain.persistent_paper import account_predecessor_cutoff
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .paper_account_history import (
    pending_account_operations,
    read_account_history,
)
from .paper_account_transfer_records import pending_transfers
from .paper_account_verification import verify_account_state
from .paper_guards import (
    PORTFOLIO_ASSESSMENT_SCHEMA as PORTFOLIO_ASSESSMENT_SCHEMA,
)
from .paper_guards import (
    _assessment_inputs,
    _assessment_members,
)
from .paper_guards import (
    _assessment_state as _assessment_state,
)
from .paper_guards import (
    _guard_inputs as _guard_inputs,
)
from .paper_guards import (
    _verified_peer_pairs as _verified_peer_pairs,
)
from .paper_guards import (
    assess_cash_fx_guard as assess_cash_fx_guard,
)
from .paper_guards import (
    assess_order_guard as assess_order_guard,
)
from .paper_guards import (
    assess_paired_cash_guard as assess_paired_cash_guard,
)
from .paper_guards import (
    assess_treasury_guard as assess_treasury_guard,
)
from .paper_guards import (
    prepare_clearing_plan as prepare_clearing_plan,
)
from .paper_guards import (
    prepare_enrolled_cash_guard as prepare_enrolled_cash_guard,
)
from .paper_history_policy import (
    account_revision_limit,
    storage_migration,
)
from .paper_journals import (
    BALANCE_CLASSES as BALANCE_CLASSES,
)
from .paper_journals import (
    _assessment_cash_policy as _assessment_cash_policy,
)
from .paper_journals import (
    _assessment_paths as _assessment_paths,
)
from .paper_journals import (
    read_paper_journals as read_paper_journals,
)
from .paper_treasury_reassessment import _assessments, _pending, _response
from .paper_workspace_activity import controller_activity, portfolio_review_activity
from .persistent_paper_snapshots import account_scope
from .portfolio_horizon_review import horizon_activity
from .readonly_experiment_registry import ReadOnlyExperimentRegistry
from .trading.account_twin import (
    parse_portfolio_order,
    parse_portfolio_policy,
    risk_bounds,
)
from .trading.account_valuation import ValuationScenario, projection_balances

SCHEMA = "tradinggym-paper-workspace/1"
VALUATION_SCHEMA = "tradinggym-paper-workspace/2"


def _validate(request):
    valued = type(request) is dict and request.get("schema") == VALUATION_SCHEMA
    fields(request, "owner_id mandate_id account_ids history_limit" +
           (" schema expected_states valuation" if valued else ""))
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
    if valued:
        states = request["expected_states"]
        if type(states) is not dict or set(states) != set(accounts):
            raise ValueError("workspace valuation requires every selected account state")
        for state in states.values():
            digest_ref(state, "expected account state ID")
        return ValuationScenario.from_request(request["valuation"])
    return None


def _assessment(registry, history, at):
    rows = _assessments(registry, history[-1]["account_id"])
    if not rows:
        return None
    record = rows[-1]
    state = next((row for row in history if row["id"] == record["parent"]), None)
    if state is None:
        raise ValueError("workspace treasury assessment source is missing")
    if state != history[-1]:
        verify_account_state(state, ancestor_heads=[row["financial_journal_snapshot"]["head"]
                           for row in history if row["revision"] < state["revision"]])
    response = _response(record, state)
    report, request = response["report"], record["request"]
    recorded, consumed = instant(record["recorded_at"]), instant(report["consumed_at"])
    access_expiry = request["facts"]["access_expires_at"]
    observed = instant(request["facts"]["observed_at"])
    fresh = timedelta(0) <= at - observed <= timedelta(seconds=request["max_fact_age_seconds"])
    within_window = max(recorded, consumed) <= at < instant(request["expires_at"]) and fresh
    within_window = within_window and (access_expiry is None or at < instant(access_expiry))
    return {"record_id": response["record_id"], "report_sha256": response["report_sha256"],
            "account_revision": state["revision"], "as_of": report["as_of"],
            "consumed_at": report["consumed_at"], "expires_at": request["expires_at"],
            "recorded_at": record["recorded_at"], "access_expires_at": access_expiry,
            "facts_observed_at": request["facts"]["observed_at"],
            "max_fact_age_seconds": request["max_fact_age_seconds"], "facts_fresh_at_read": fresh,
            "matches_current_revision": state["id"] == history[-1]["id"],
            "within_declared_time_window": within_window,
            **({"quote_asset": report["quote_asset"], "quote_exponent": report["quote_exponent"]}
               if report["quote_asset"] != "USDT" else {}),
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


def _paired_movements(registry, account_id):
    result = []
    for key in pending_transfers(registry, account_id):
        request = registry.read(key)["request"]
        result.append({"transfer_id": request["transfer_id"], "registration_id": key,
            "source_account_id": request["source"]["account_id"],
            "destination_account_id": request["destination"]["account_id"],
            "asset": request["asset"], "amount": request["operation"]["amount"], "fee": request["operation"]["fee"],
            "as_of": request["as_of"], "status": "AWAITING_ACKNOWLEDGEMENT"})
    return result


def _financial_controls(account, opening, at):
    pending = pending_cash_fx(account["balances"])
    mandate = account.get("portfolio_risk_mandate")
    blockers = []
    try:
        require_spot_financial_controls(account, opening, at)
    except ValueError as error:
        blockers.append(str(error))
    if not pending and mandate is None and not blockers:
        return {}
    return {"pending_cash_fx": pending, "portfolio_risk_mandate": mandate,
            "spot_financial_controls": {"status": "BLOCKED" if blockers else "NO_KNOWN_FX_OR_MANDATE_BLOCK",
                                        "blockers": blockers, "observational_only": True}}


def _account(registry, account_id, request, at, scenario=None):
    history = read_account_history(registry, account_id)
    if not history:
        raise ValueError("workspace account is not initialized")
    latest = history[-1]
    opening = latest["opening_declaration"]
    if any(opening[key] != request[key] for key in ("owner_id", "mandate_id")):
        raise ValueError("workspace cannot combine different declared owners or mandates")
    response = verify_account_state(latest, ancestor_heads=[row["financial_journal_snapshot"]["head"]
                                                        for row in history[:-1]])
    report = response["report"]
    account = report["account"]
    valuation_rows = ()
    valuation = None
    if scenario is not None:
        if response["state_id"] != request["expected_states"][account_id]:
            raise ValueError("workspace account state changed since valuation request")
        scenario.require_cutoff(account_predecessor_cutoff(latest))
        valuation_rows = projection_balances(account)
        valuation = scenario.project(valuation_rows, unresolved=bool(account["reconciliation_breaks"]), gross=True)
    projection = {"account_id": account_id, "state_id": response["state_id"], "revision": response["revision"],
            "report_sha256": response["report_sha256"], "scope": account["scope"],
            **({"quote_asset": opening["quote_asset"]} if opening["quote_asset"] != "USDT" else {}),
            "decision_as_of": response["decision_as_of"], "recorded_at": response["recorded_at"],
            "financial_head": report["financial_head"], "journal_through": account["journal_through"],
            "clock_before_latest_record": at < instant(response["recorded_at"]),
            "balances": [row for row in account["balances"] if row["class"] in BALANCE_CLASSES],
            **_financial_controls(account, opening, at),
            "open_lots": [row for row in account["lots"] if int(row["open_quanta"]) != 0],
            "outstanding_orders": [row for row in account["orders"] if row["state"] != "CLOSED"],
            "order_continuity": response["order_continuity"], "pending_order_ids": response["pending_order_ids"],
            "pending_decision_ids": _pending(registry, account_id),
            "pending_operation_ids": pending_account_operations(registry, account_id),
            "latest_treasury_assessment": _assessment(registry, history, at),
            "treasury_state": response["treasury"],
            "pending_treasury_movements": response["pending_treasury_movements"],
            "controller_activity": controller_activity(registry, history),
            "latest_portfolio_review": portfolio_review_activity(registry, history),
            "latest_horizon_review": horizon_activity(registry, history, at),
            "instruments": response.get("instruments", []),
            "pending_account_transfers": _paired_movements(registry, account_id),
            "history_storage": {"mode": "PAGED" if storage_migration(registry, account_id) else "LEGACY_INLINE",
                "revision_capacity": account_revision_limit(registry, account_id),
                "snapshot_bytes": latest["financial_journal_snapshot"]["bytes"], "historical_states_rewritten": False},
            "history": _timeline(history, request["history_limit"]),
            "earlier_revisions": max(0, len(history) - request["history_limit"])}
    if valuation is not None:
        projection["valuation"] = valuation
    return projection, valuation_rows, bool(account["reconciliation_breaks"])


def _totals(accounts):
    amounts = defaultdict(int)
    for account in accounts:
        for row in account["balances"]:
            amounts[(row["asset"], row["atomic_exponent"], row["class"])] += int(row["quanta"])
    return [{"asset": asset, "atomic_exponent": exponent, "class": kind, "quanta": str(value)}
            for (asset, exponent, kind), value in sorted(amounts.items())]


def _browser_numbers(value):
    """Preserve integers beyond JavaScript's exact range in the presentation projection."""
    if type(value) is int and abs(value) > 2**53 - 1:
        return str(value)
    if isinstance(value, dict):
        return {key: _browser_numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_browser_numbers(item) for item in value]
    return value


def paper_workspace(root, request, *, store="demo"):
    """Read one journal snapshot without appending events or valuing missing prices."""
    scenario = _validate(request)
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with journal_lock(Path(root) / "persistent-paper"), ReadOnlyExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN")
        try:
            at = now_utc()
            through = registry.conn.execute("SELECT COALESCE(MAX(seq),0) FROM events WHERE "
                "json_extract(body,'$.store')=?", (store,)).fetchone()[0]
            if scenario is not None and scenario.at > at:
                raise ValueError("workspace valuation clock is future at observation")
            results = [_account(registry, key, request, at, scenario) for key in request["account_ids"]]
            accounts = [row[0] for row in results]
            valuation = "UNAVAILABLE_WITHOUT_EXPLICIT_FRESH_MARKS"
            if scenario is not None:
                valuation = scenario.project((balance for _, rows, _ in results for balance in rows),
                                             unresolved=any(row[2] for row in results), gross=True)
                valuation["request_sha256"] = digest(request)
                valuation["expected_states"] = request["expected_states"]
                valuation["declared_treasury_obligations_included_only_if_booked"] = True
            return _browser_numbers({"schema": VALUATION_SCHEMA if scenario is not None else SCHEMA, "store": store, "through": through, "observed_at": iso(at),
                    "owner_id": request["owner_id"], "mandate_id": request["mandate_id"],
                    "accounts": accounts, "totals_by_asset_and_balance_class": _totals(accounts),
                    "valuation": valuation,
                    "scope": "SELECTED_CANONICAL_PAPER_ACCOUNTS", "read_only": True,
                    "financial_account_updated": False, "funded_authority": False,
                    "owner_authenticated": False, "external_account_state_verified": False})
        finally:
            registry.conn.rollback()


def assess_paper_portfolio(root, request, *, peer_roots=(), store="demo"):
    """Selected local journals, exact current states, one scenario; never an admission or a reservation."""
    if type(request) is not dict:
        raise ValueError("portfolio assessment requires an object")
    paths = _assessment_paths(root, peer_roots)
    members = _assessment_members(request, len(paths))
    at = instant(request["as_of"])
    order, risk = parse_portfolio_order(request["terms"]), parse_portfolio_policy(request["risk"])
    if not set(risk.policy.cash_assets) <= CASH_SCALES.keys():
        raise ValueError("portfolio assessment cash policy requires supported cash denominations")
    scenario = ValuationScenario.from_request(request["valuation"]) if "valuation" in request else None
    if scenario is not None and scenario.at != at:
        raise ValueError("portfolio valuation and risk require the same assessment clock")
    refs = [digest(str(path)) for path in paths]
    with read_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        observed = now_utc()
        if at > observed:
            raise ValueError("portfolio assessment clock is future at observation")
        inputs, projections, pairs, proposal_scope = _assessment_inputs(registries, refs, members, request,
                                                                       at, order, risk, scenario)
        report = risk.assess_scopes(inputs, proposal_scope, order, request["quantity_quanta"], request["quote_reserve_quanta"])
        result = {"schema": PORTFOLIO_ASSESSMENT_SCHEMA, "status": "VERIFIED_SELECTED_STATES", "store": store,
                  "owner_id": request["owner_id"], "mandate_id": request["mandate_id"], "as_of": iso(at),
                  "observed_at": iso(observed), "members": projections, "journal_refs": refs,
                  "proposal_account_id": request["proposal_account_id"],
                  "request_sha256": digest({"request": request, "journal_refs": refs, "store": store}),
                  "cross_journal_pairs_verified": pairs, "allowed": report.allowed, "reason": report.reason,
                  "bounds": risk_bounds(report), "scenario_basis": "CALLER_SUPPLIED_MARKS_AND_LIMITS",
                  "scope": "SELECTED_CANONICAL_PAPER_ACCOUNTS", "read_only": True, "atomic_admission": False,
                  "local_order_admission_evaluated": False, "funded_authority": False, "financial_account_updated": False,
                  "owner_authenticated": False, "marks_authenticity_verified": False, "complete_portfolio_membership_verified": False}
        if scenario is not None:
            result["valuation"] = scenario.project((row for balances, _ in inputs.values() for row in balances), gross=True)
        return _browser_numbers(result)


def _preview_clearing_effects(registries, refs, request, guard, consumed):
    assessment, positions, plans = prepare_clearing_plan(registries, refs, request, guard, consumed)
    risk, _, inputs, enrollment, pairs = assessment
    projected = {}
    for key, (_, steps) in plans.items():
        scope = account_scope(key)
        balances, orders = inputs[scope]
        projected[scope] = (project_clearing_cash(scope, balances, steps), orders)
    report = risk.policy.assess_cash_batch(inputs, projected)
    return {"positions": [asdict(position) for position in positions], "allowed": report.allowed,
            "reason": report.reason, "risk_bounds": risk_bounds(report), "enrollment_sha256": enrollment,
            "cross_journal_pairs_verified": pairs}


def preview_paper_clearing(root, packet, *, peer_roots=(), store="demo"):
    """Read-only native multilateral clearing preview of an exact enrolled group."""
    packet = json.loads(json.dumps(packet, allow_nan=False))
    if type(packet) is not dict or "portfolio_guard" not in packet:
        raise ValueError("clearing preview requires its enrolled portfolio guard")
    request = dict(packet)
    guard = request.pop("portfolio_guard")
    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    with read_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        consumed = now_utc()
        result = _preview_clearing_effects(registries, refs, request, guard, consumed)
    return {"schema": request["schema"], "request_sha256": digest({"request": packet, "store": store}),
            "clearing_id": request["clearing_id"], "asset": request["asset"], "as_of": request["as_of"],
            "observed_at": iso(consumed), **result, "read_only": True, "atomic_admission": False,
            "financial_account_updated": False, "external_settlement_verified": False, "funded_authority": False}
