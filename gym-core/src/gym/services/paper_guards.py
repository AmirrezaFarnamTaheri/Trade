"""Tier 2 enrolled PAPER portfolio guard assessment and cross-journal verification."""

from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.portfolio_mandates import assess_reserved_order
from ..domain.accounting.double_entry_ledger import AccountingTransaction
from ..domain.accounting.order_attempt import OrderEvent, OrderEventKind
from ..domain.decision_contracts import digest_ref, identifier
from ..domain.instruments.lot_math import ceil_fraction
from ..domain.market_models import fields, instant
from ..domain.paper_account_transfers import (
    SIDES,
    plan_multilateral_net_settlement,
    require_settled_account,
    validate_clearing_plan,
)
from ..domain.paper_instruments import (
    CASH_SCALES,
    base_scale,
    require_available,
)
from ..domain.paper_order_actions import validate_portfolio_guard
from ..domain.paper_treasury_transition import outflow_risk_scenarios
from ..domain.persistent_paper import SYMBOLS, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import pending_movements, treasury_state
from ..domain.strategy import digest
from .paper_account_history import (
    pending_account_operations,
    read_account_history,
    require_journal_portfolio_members,
    require_recorded_portfolio_members,
)
from .paper_account_transfer_records import (
    RESULT,
    children,
    cross_journal_receipt,
    find_batches,
    read_record,
)
from .paper_account_verification import verified_account_snapshot, verify_account_state
from .paper_clearing_records import validate_clearing_anchors
from .paper_enrollment_records import validate_enrolled_portfolio
from .paper_financial_records import require_unused_quote
from .paper_fx_batch_records import validate_batch_anchors
from .paper_history_policy import require_revision_capacity, require_snapshot_headroom
from .paper_journals import _assessment_cash_policy
from .persistent_paper_snapshots import account_scope, restore_journal
from .trading.account_twin import (
    parse_portfolio_policy,
    risk_bounds,
)

PORTFOLIO_ASSESSMENT_SCHEMA = "tradinggym-paper-portfolio-assessment/1"


def _saved_guard(receipt):
    return {"portfolio_guard": receipt["portfolio_guard"]} if "portfolio_guard" in receipt else {}


def verify_cross_journal_pair(registries, refs, request, identity, batches):
    """Read both actual native histories, including historical retries."""
    local_fields = {"id", "recorded_at", "local_side"}
    shared = {key: value for key, value in batches["source"].items() if key not in local_fields}
    if (shared != {key: value for key, value in batches["destination"].items() if key not in local_fields}
            or shared.get("request") != request or shared.get("request_sha256") != identity
            or shared.get("coordination", {}).get("journal_refs") != refs):
        raise ValueError("cross-journal settlement counterpart or request binding differs")
    receipts, states = {}, {}
    for side in SIDES:
        registry, batch = registries[side], batches[side]
        binding = cross_journal_receipt(batch)
        results = children(registry, batch["id"], RESULT)
        if len(results) != 1 or batch.get("local_side") != side:
            raise ValueError("cross-journal settlement counterpart has no terminal receipt")
        receipt = results[0]
        receipts[side] = {key: value for key, value in receipt.items() if key not in {"id", "parent", "recorded_at"}}
        account = request[side]
        history = read_account_history(registry, account["account_id"])
        revision = account["expected_account_revision"]
        if len(history) <= revision or history[revision]["id"] != receipt["state_ids"].get(side):
            raise ValueError("cross-journal settlement counterpart is absent from canonical history")
        states[side] = verify_account_state(history[revision], ancestor_heads=[row["financial_journal_snapshot"]["head"]
                                                                               for row in history[:revision]])
    receipt = receipts["source"]
    if (receipt != receipts["destination"] or receipt["batch_ids"] != {side: batches[side]["id"] for side in SIDES}
            or receipt["state_ids"] != {side: states[side]["state_id"] for side in SIDES}):
        raise ValueError("cross-journal settlement counterpart receipts disagree")
    return {"schema": "tradinggym-paper-account-transfer-result/2", "transfer_id": request["transfer_id"],
            "request_id": request["request_id"], "request_sha256": identity, "batch_ids": receipt["batch_ids"],
            "coordination_sha256": binding["coordination_sha256"], "source": states["source"],
            "destination": states["destination"], "counterpart_native_histories_verified": True,
            "funded_authority": False, "external_settlement_verified": False, **_saved_guard(receipt)}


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
    assessment = prepare_enrolled_cash_guard(registries, refs, request, consumed_at=consumed_at)
    for registry in registries.values():
        require_unused_quote(registry, request)
    return _assess_single_cash_guard(request, assessment, artifact)[0]


def assess_treasury_guard(request, assessment, artifact, current):
    """Assess immediate reserve/outflow effects and both possible terminal cash outcomes."""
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
