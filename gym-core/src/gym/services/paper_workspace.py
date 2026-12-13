"""A bounded, coherent view of verified PAPER accounts and dated assessments."""

import json
from collections import defaultdict
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from datetime import timedelta
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.portfolio_mandates import assess_reserved_order
from ..domain.accounting.double_entry_ledger import AccountingTransaction
from ..domain.accounting.order_attempt import OrderEvent, OrderEventKind
from ..domain.decision_contracts import digest_ref, identifier
from ..domain.instruments.lot_math import ceil_fraction
from ..domain.market_models import fields, instant
from ..domain.model import iso, now_utc
from ..domain.paper_account_transfers import (
    plan_multilateral_net_settlement,
    project_clearing_cash,
    validate_clearing_plan,
)
from ..domain.paper_financial_actions import (
    pending_cash_fx,
    require_spot_financial_controls,
)
from ..domain.paper_instruments import (
    CASH_SCALES,
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    account_instruments,
    base_scale,
    declared_quote,
    require_available,
)
from ..domain.paper_order_actions import validate_portfolio_guard
from ..domain.persistent_paper import SYMBOLS, account_predecessor_cutoff
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .paper_account_history import (
    pending_account_operations,
    read_account_history,
    require_journal_portfolio_members,
    require_recorded_portfolio_members,
)
from .paper_account_transfer_records import pending_transfers
from .paper_account_verification import verified_account_snapshot, verify_account_state
from .paper_history_policy import (
    account_revision_limit,
    require_revision_capacity,
    require_snapshot_headroom,
    storage_migration,
)
from .paper_treasury_reassessment import _assessments, _pending, _response
from .paper_workspace_activity import controller_activity, portfolio_review_activity
from .persistent_paper_snapshots import account_scope, restore_journal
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
BALANCE_CLASSES = frozenset(("ASSET_AVAILABLE", "RESERVATION_HOLD", "ASSET_IN_TRANSIT",
                             "CLEARING_UNSETTLED", "SUSPENSE_UNRECONCILED"))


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


PORTFOLIO_ASSESSMENT_SCHEMA = "tradinggym-paper-portfolio-assessment/1"


def _assessment_paths(root, peers):
    if not isinstance(peers, (tuple, list)) or len(peers) > 7:
        raise ValueError("portfolio assessment requires at most eight explicit local journals")
    paths, identities = [], set()
    for value in (root, *peers):
        path = Path(value) / "experiments.sqlite3"
        if path.is_symlink() or not path.is_file():
            raise ValueError("portfolio assessment requires existing regular journal files")
        path = path.resolve(strict=True)
        info = path.stat()
        identity = (info.st_dev, info.st_ino)
        if path in paths or identity in identities or info.st_nlink != 1:
            raise ValueError("portfolio assessment requires distinct journals, not aliases or hard links")
        paths.append(path)
        identities.add(identity)
    return paths


def _assessment_members(request, count):
    fields(request, "schema owner_id mandate_id members as_of proposal_account_id risk terms "
           "quantity_quanta quote_reserve_quanta" + (" valuation" if "valuation" in request else ""))
    if request["schema"] != PORTFOLIO_ASSESSMENT_SCHEMA:
        raise ValueError("unsupported PAPER portfolio assessment schema")
    for key in ("owner_id", "mandate_id", "proposal_account_id"):
        identifier(request[key], key)
    members = request["members"]
    if type(members) is not list or not 1 <= len(members) <= 8:
        raise ValueError("portfolio assessment requires 1..8 explicit members")
    account_ids = set()
    for row in members:
        fields(row, "journal_index account_id expected_state_id")
        index = row["journal_index"]
        if type(index) is not int or not 0 <= index < count:
            raise ValueError("portfolio member journal index is outside the supplied roots")
        identifier(row["account_id"], "portfolio member account ID")
        digest_ref(row["expected_state_id"], "expected account state ID")
        if row["account_id"] in account_ids:
            raise ValueError("portfolio assessment requires unique account identities across journals")
        account_ids.add(row["account_id"])
    if request["proposal_account_id"] not in account_ids:
        raise ValueError("proposal account must be a selected portfolio member")
    if any(type(request[key]) is not int or not 0 <= request[key] <= 10**30
           for key in ("quantity_quanta", "quote_reserve_quanta")):
        raise ValueError("bounded exact integer order quantities required")
    return members


def _verified_peer_pairs(registries, histories):
    """Local receipts alone cannot establish that an independently restored peer agrees."""
    from .paper_account_transfer_records import find_batches, read_record
    from .paper_account_transfers import verify_cross_journal_pair

    pairs = set()
    for journal_ref, history in histories:
        for state in history:
            receipt = state["report"].get("paired_transfer", {})
            if "journal_refs" not in receipt:
                continue
            refs = receipt["journal_refs"]
            if (refs[receipt["side"]] != journal_ref or any(ref not in registries for ref in refs.values())):
                raise ValueError("cross-journal settlement counterpart requires both original journal paths")
            key = receipt["coordination_sha256"]
            if key in pairs:
                continue
            local = registries[journal_ref]
            batch = read_record(local, receipt["batch_id"])
            request = batch["request"]
            selected = {side: registries[ref] for side, ref in refs.items()}
            batches = {side: find_batches(registry, "request_id", request["request_id"])
                       for side, registry in selected.items()}
            if any(len(rows) != 1 for rows in batches.values()):
                raise ValueError("cross-journal settlement counterpart is missing or duplicated")
            pair = verify_cross_journal_pair(selected, refs, request, receipt["request_sha256"],
                                             {side: rows[0] for side, rows in batches.items()})
            if pair["coordination_sha256"] != key:
                raise ValueError("cross-journal settlement counterpart identity differs")
            pairs.add(key)
    return sorted(pairs)


def _assessment_state(registry, member, request, at):
    history = read_account_history(registry, member["account_id"])
    if not history:
        raise ValueError("portfolio member is not initialized")
    latest = history[-1]
    if latest["id"] != member["expected_state_id"]:
        raise ValueError("portfolio member state changed since assessment request")
    opening = latest["opening_declaration"]
    if any(opening[key] != request[key] for key in ("owner_id", "mandate_id")):
        raise ValueError("portfolio member has a different declared owner or mandate")
    if account_predecessor_cutoff(latest) > at:
        raise ValueError("portfolio assessment clock precedes a verified member state")
    response, native = verified_account_snapshot(latest, ancestor_heads=[row["financial_journal_snapshot"]["head"]
                                                                          for row in history[:-1]])
    if native.reconciliation_breaks or pending_account_operations(registry, member["account_id"]):
        raise ValueError("portfolio member is unreconciled or has an unfinished registered operation")
    return history, response, native


def _assessment_cash_policy(opening, native, policy):
    quote = declared_quote(opening)
    if quote.asset not in policy.cash_assets:
        raise ValueError("portfolio risk requires every member quote as an explicitly priced cash asset")
    contracts = account_instruments(opening)
    if opening["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA and not {
            contract.quote.asset for contract in contracts.values()} <= set(policy.cash_assets):
        raise ValueError("portfolio risk requires every declared account quote as priced cash")
    bases = {contract.base.asset for contract in contracts.values()} if contracts else {"BTC", "ETH"}
    if bases.intersection(policy.cash_assets):
        raise ValueError("portfolio risk cannot classify a declared traded base as cash")
    for account, amount in native.balances:
        scale = account.scale
        if amount and account.account_class.value in BALANCE_CLASSES and scale.asset in CASH_SCALES.keys() - bases:
            if scale.asset not in policy.cash_assets or scale.atomic_exponent != CASH_SCALES[scale.asset]:
                raise ValueError("portfolio risk requires canonical denomination and explicit marks for held cash")
    return quote, contracts


def _assessment_order(opening, quote, contracts, order, at, quantity, reserve):
    symbol = order.base.asset + order.quote.asset
    expected_quote = contracts[symbol].quote if symbol in contracts else quote
    if order.quote != expected_quote or symbol not in (contracts if contracts else SYMBOLS) or order.base != base_scale(opening, symbol):
        raise ValueError("proposal differs from the account's declared PAPER instrument")
    if contracts:
        require_available(contracts[symbol], at)
    if order.limit_price is None:
        raise ValueError("portfolio scenario requires a bounded limit price")
    minimum = ceil_fraction(Fraction(order.base.amount(quantity)) * Fraction(order.limit_price) * 10**order.quote.atomic_exponent)
    if order.side == "BUY" and reserve < minimum:
        raise ValueError("portfolio quote reserve cannot fund the full limit-price principal")


def _assessment_inputs(registries, refs, members, request, at, order, risk, scenario):
    histories, inputs, projections = [], {}, []
    proposal_scope = account_scope(request["proposal_account_id"])
    for member in members:
        ref = refs[member["journal_index"]]
        history, response, native = _assessment_state(registries[ref], member, request, at)
        histories.append((ref, history))
        opening = history[-1]["opening_declaration"]
        quote, contracts = _assessment_cash_policy(opening, native, risk.policy)
        scope = account_scope(member["account_id"])
        if scope == proposal_scope:
            _assessment_order(opening, quote, contracts, order, at,
                              request["quantity_quanta"], request["quote_reserve_quanta"])
        inputs[scope] = (native.balances, native.orders)
        projection = {"journal_ref": ref, "account_id": member["account_id"], "state_id": response["state_id"],
                      "revision": response["revision"], "report_sha256": response["report_sha256"],
                      "financial_head": response["report"]["financial_head"], "quote_asset": quote.asset}
        if scenario is not None:
            projection["valuation"] = scenario.project(native.balances, gross=True)
        projections.append(projection)
    return inputs, projections, _verified_peer_pairs(registries, histories), proposal_scope


def _guard_inputs(registries, refs, request, *, consumed_at):
    from .paper_clearing import validate_clearing_anchors
    from .paper_fx_batch import validate_batch_anchors
    from .paper_portfolio_enrollment import validate_enrolled_portfolio

    guard, at = request["portfolio_guard"], instant(request["as_of"])
    if guard["journal_refs"] != refs:
        raise ValueError("portfolio guard journal path binding differs")
    for index, ref in enumerate(refs):
        require_journal_portfolio_members(registries[ref], request["owner_id"], request["mandate_id"],
            (member["account_id"] for member in guard["members"] if member["journal_index"] == index))
    risk = parse_portfolio_policy(guard["risk"])
    if not set(risk.policy.cash_assets) <= CASH_SCALES.keys():
        raise ValueError("portfolio guard requires supported cash denominations")
    histories, inputs, member_states = [], {}, {}
    for member in guard["members"]:
        ref = refs[member["journal_index"]]
        history, _, native = _assessment_state(registries[ref], member, request, at)
        histories.append((ref, history))
        member_states[ref, member["account_id"]] = set(history.identities)
        _assessment_cash_policy(history[-1]["opening_declaration"], native, risk.policy)
        inputs[account_scope(member["account_id"])] = (native.balances, native.orders)
    for ref, history in histories:
        require_recorded_portfolio_members(registries[ref], history, member_states)
    enrollment = validate_enrolled_portfolio(registries, request, member_states, risk, consumed_at)
    if enrollment is not None:
        from ..domain.persistent_paper_treasury import pending_movements, treasury_state

        validate_batch_anchors(registries, request, member_states)
        validate_clearing_anchors(registries, request, member_states)
        if any(pending_movements(treasury_state(history[-1])) for _, history in histories):
            raise ValueError("enrolled portfolio has pending treasury movements; settle before new execution")
    return risk, histories, inputs, enrollment, _verified_peer_pairs(registries, histories)


def assess_order_guard(registries, refs, request, contract, artifact, *, consumed_at):
    """Assess the exact unpublished native order while every selected journal is write-locked."""
    risk, _, inputs, enrollment, pairs = _guard_inputs(registries, refs, request, consumed_at=consumed_at)
    guard, proposal = request["portfolio_guard"], account_scope(request["account_id"])
    with TemporaryDirectory(prefix="tradinggym-order-guard-") as temporary:
        planned = restore_journal(artifact, request["account_id"], Path(temporary) / "financial.sqlite3")
    if planned.reconciliation_breaks:
        raise ValueError("portfolio guard cannot authorize an unreconciled order")
    inputs[proposal] = (planned.balances, planned.orders)
    order_id = contract["order_id"]
    scenario = AccountingTransaction(proposal, "portfolio-guard", "RISK_SCENARIO", (),
                                     order_event=OrderEvent(order_id, OrderEventKind.BEGIN_SEND))
    report = assess_reserved_order(scenario, risk, inputs)
    return {"guard_sha256": digest(guard), "journal_refs": refs, "members": guard["members"],
            "order_id": order_id, "financial_head": artifact["head"], "allowed": report.allowed,
            "reason": report.reason, "bounds": risk_bounds(report), "cross_journal_pairs_verified": pairs,
            "atomic_local_publication": True, "funded_authority": False,
            "complete_portfolio_membership_verified": False, "marks_authenticity_verified": False,
            **({"enrollment_sha256": enrollment} if enrollment is not None else {})}


def prepare_enrolled_cash_guard(registries, refs, request, *, consumed_at):
    """Verify all enrolled members before any new native cash instruction is recorded."""
    from ..domain.paper_account_transfers import require_settled_account

    assessment = _guard_inputs(registries, refs, request, consumed_at=consumed_at)
    _, histories, _, enrollment, _ = assessment
    if enrollment is None:
        raise ValueError("guarded cash execution requires a registered enrolled portfolio")
    for _, history in histories:
        require_settled_account(history[-1])
    return assessment


def assess_paired_cash_guard(request, assessment, states):
    """Check both unpublished canonical states as one indivisible cash effect."""
    risk, _, inputs, enrollment, pairs = assessment
    if request["asset"] not in risk.policy.cash_assets:
        raise ValueError("paired transfer requires a registered cash mark")
    planned = {}
    for state in states.values():
        _, native = verified_account_snapshot(state)
        if native.reconciliation_breaks:
            raise ValueError("portfolio guard cannot authorize unreconciled cash transfer")
        _assessment_cash_policy(state["opening_declaration"], native, risk.policy)
        planned[account_scope(state["account_id"])] = (native.balances, native.orders)
    report = risk.policy.assess_cash_batch(inputs, planned)
    if not report.allowed:
        raise ValueError(report.reason)
    guard = request["portfolio_guard"]
    return {"guard_sha256": digest(guard), "journal_refs": guard["journal_refs"], "members": guard["members"],
            "enrollment_sha256": enrollment, "financial_heads": {side: state["financial_journal_snapshot"]["head"]
                                                                  for side, state in states.items()},
            "allowed": report.allowed, "reason": report.reason, "bounds": risk_bounds(report),
            "cross_journal_pairs_verified": pairs, "atomic_local_publication": True, "funded_authority": False,
            "complete_portfolio_membership_verified": False, "marks_authenticity_verified": False}


def _assess_single_cash_guard(request, assessment, artifact):
    risk, histories, inputs, enrollment, pairs = assessment
    target = next(history[-1] for _, history in histories
                  if history[-1]["account_id"] == request["account_id"])
    with TemporaryDirectory(prefix="tradinggym-cash-guard-") as temporary:
        planned = restore_journal(artifact, request["account_id"], Path(temporary) / "financial.sqlite3")
    if planned.reconciliation_breaks:
        raise ValueError("portfolio guard cannot authorize unreconciled cash effect")
    _assessment_cash_policy(target["opening_declaration"], planned, risk.policy)
    report = risk.policy.assess_cash_transition(inputs, account_scope(request["account_id"]),
                                                planned.balances, planned.orders)
    guard = request["portfolio_guard"]
    proof = {"guard_sha256": digest(guard), "journal_refs": guard["journal_refs"], "members": guard["members"],
            "enrollment_sha256": enrollment, "financial_head": artifact["head"], "allowed": report.allowed,
            "reason": report.reason, "bounds": risk_bounds(report), "cross_journal_pairs_verified": pairs,
            "atomic_local_publication": True, "funded_authority": False,
            "complete_portfolio_membership_verified": False, "marks_authenticity_verified": False}
    return proof, planned


def assess_cash_fx_guard(registries, refs, request, artifact, *, consumed_at):
    """Assess the exact unpublished FX or income accrual effect with the enrolled group locked."""
    from .paper_financial_records import require_unused_quote

    assessment = prepare_enrolled_cash_guard(registries, refs, request, consumed_at=consumed_at)
    for registry in registries.values():
        require_unused_quote(registry, request)
    return _assess_single_cash_guard(request, assessment, artifact)[0]


def assess_treasury_guard(request, assessment, artifact, current):
    """Assess immediate reserve/outflow effects and both possible terminal cash outcomes."""
    from ..domain.paper_treasury_transition import outflow_risk_scenarios

    proof, native = _assess_single_cash_guard(request, assessment, artifact)
    if not proof["allowed"]:
        raise ValueError(proof["reason"])
    risk, _, inputs, _, _ = assessment
    scenarios = outflow_risk_scenarios(native.balances, current, request["operation"])
    outcomes = {}
    for outcome, balances in scenarios.items():
        result = risk.policy.assess_cash_transition(inputs, account_scope(request["account_id"]), balances, native.orders)
        if not result.allowed:
            raise ValueError(f"{outcome} treasury outcome: {result.reason}")
        outcomes[outcome] = risk_bounds(result)
    proof["outcome_bounds"] = outcomes
    return proof


@contextmanager
def read_paper_journals(paths, *, store):
    """Coherent read transactions under the existing cooperative journal locks."""
    with ExitStack() as stack:
        # Same lock order as the attached-journal settlement publisher. This
        # serializes cooperating account writers, not external DB manipulation.
        for path in sorted(paths.values()):
            stack.enter_context(journal_lock(path.parent / "persistent-paper"))
        registries = {ref: stack.enter_context(ReadOnlyExperimentRegistry(path.parent, store=store))
                      for ref, path in paths.items()}
        for registry in registries.values():
            registry.conn.execute("BEGIN")
        yield registries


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


def prepare_clearing_plan(registries, refs, request, guard, consumed, *, additional=1):
    """Prepare exact enrolled predecessors and native legs without publication."""
    if type(guard) is not dict:
        raise ValueError("clearing requires an enrolled portfolio guard")
    members, _, scale, _ = validate_clearing_plan(request, consumed_at=consumed)
    validate_portfolio_guard(guard, next(iter(members)))
    guard_members = {row["account_id"]: row["expected_state_id"] for row in guard["members"]}
    if any(guard_members.get(key) != row["expected_state_id"] for key, row in members.items()):
        raise ValueError("clearing participants require matching enrolled guard states")
    assessment = prepare_enrolled_cash_guard(
        registries, refs, {**request, "portfolio_guard": guard}, consumed_at=consumed)
    risk, histories, _, _, _ = assessment
    if scale.asset not in risk.policy.cash_assets:
        raise ValueError("clearing requires an explicit registered cash mark")
    previous = {}
    for ref, history in histories:
        state = history[-1]
        if state["account_id"] in members:
            require_revision_capacity(registries[ref], state, additional=additional)
            require_snapshot_headroom(registries[ref], state)
            previous[state["account_id"]] = state
    positions, plans = plan_multilateral_net_settlement(previous, request, consumed_at=consumed)
    return assessment, positions, plans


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
