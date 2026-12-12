"""One explicit lifecycle step in a private copy of the canonical native journal."""

import json
from contextlib import closing
from dataclasses import asdict, replace
from datetime import timedelta
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.financial_store import FinancialStore, ObservedFactCommand
from ..adapters.sqlite_access import open_readonly_sqlite
from ..domain.accounting.double_entry_ledger import AccountingTransaction
from ..domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from ..domain.accounting.order_attempt import OrderEvent, OrderEventKind
from ..domain.decision_contracts import PlannedClock
from ..domain.instruments.lot_math import ceil_fraction, floor_fraction
from ..domain.market_models import instant
from ..domain.paper_instruments import MULTI_QUOTE_ACCOUNT_SCHEMA
from ..domain.paper_order_actions import admission_instruction
from ..domain.persistent_paper_treasury import reserved_quanta, treasury_state
from ..domain.strategy import digest
from .decision_workflow_simulation import PaperDecisionSimulation, _sell_fifo_lots
from .paper_order_projection import order_projection
from .persistent_paper_snapshots import (
    account_projection,
    account_scope,
    capture_journal,
    require_history_prefix,
    restore_journal,
)
from .trading.capital_arbiter import CapitalLeaseService
from .trading.workflow_oms import SpotFill, WorkflowOMS


def _fill_rows(path, order_id):
    with closing(open_readonly_sqlite(path)) as database:
        return database.execute("SELECT seq,tx_sha256 FROM ledger_transactions WHERE event_kind='FILL' "
            "AND json_extract(payload_json,'$.order_event.order_id')=? ORDER BY seq", (order_id,)).fetchall()


def _admit(path, registration, previous):
    operation = registration["request"]["operation"]
    simulation = PaperDecisionSimulation(path, operation["decision"], registration["pinned_sources"],
        existing_account=True, protected_quote_quanta=reserved_quanta(treasury_state(previous)),
        execution_at=instant(registration["consumed_at"]), lease_seconds=operation["lease_seconds"],
        max_fill_events=operation["max_fill_events"],
        account_opening=(previous["opening_declaration"]
                         if previous["opening_declaration"]["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA else None))
    _pending_contexts(simulation, operation["lease_seconds"])
    plan = simulation.plan()
    if len(plan.intents) != 1:
        raise ValueError("explicit order admission requires exactly one feasible native target intent")
    replacement = operation["replaces_order_id"]
    if replacement is not None:
        _replacement(simulation, replacement, plan.intents[0])
    simulation.admit(plan.intents[0], 0)
    if len(simulation.pending) != 1:
        reason = simulation.orders[0]["reason"] if simulation.orders else "NO_NATIVE_ORDER"
        raise ValueError("explicit order admission was refused by native feasibility or risk: " + reason)
    report, lease_id, terms, _, rules = simulation.pending[0]
    contract = {"order_id": report["order_id"], "symbol": report["symbol"], "side": terms.side,
        "proposal_id": report["proposal_id"], "lease_id": lease_id, "fee_rate": str(rules.taker_fee_rate),
        "max_fill_events": operation["max_fill_events"], "admitted_at": registration["consumed_at"],
        "replaces_order_id": replacement, "decision_sha256": digest(operation["decision"])}
    return contract, {"status": "ORDER_ADMITTED", "orders": simulation.orders,
                      "admitted_decisions": 1, "new_principal_quote_quanta": 0,
                      "native_receipts": [report["admission_receipt"]], "planner": simulation.planning_report(plan)}


def _pending_contexts(simulation, lease_seconds):
    """Use declared service windows, with no synthetic two-second settlement promise."""
    for key, context in simulation.contexts.items():
        proposal = next(row for row in simulation.request["proposals"] if row["proposal_id"] == key)
        end = simulation.at + timedelta(seconds=lease_seconds)
        horizons = {"execution": end, "settlement": end,
                    "holding": simulation.at + timedelta(seconds=proposal["horizon_seconds"])}
        clocks = tuple(PlannedClock(clock.name, "INTERVAL", simulation.at, horizons[clock.name],
            "Declared PAPER service window; actual fills and settlement require later explicit observations")
            if clock.name in horizons else clock for clock in context.timing.clocks)
        simulation.contexts[key] = replace(context, timing=replace(context.timing, clocks=clocks))


def _replacement(simulation, order_id, intent):
    previous = simulation.store.attempt(simulation.scope, order_id)
    if previous is None or previous.lifecycle != "CLOSED" or previous.settlement != "SETTLED":
        raise ValueError("replacement requires a native CLOSED and SETTLED parent")
    symbol = previous.terms.base.asset + previous.terms.quote.asset
    if (symbol, previous.terms.side) != (intent.symbol, intent.side):
        raise ValueError("replacement must retain its settled parent instrument and side")


def _event(operation):
    if operation["type"] == "OBSERVE":
        return OrderEvent(operation["order_id"], OrderEventKind(operation["event"]), operation["quantity_quanta"])
    if operation["type"] == "FILL":
        return OrderEvent(operation["order_id"], OrderEventKind.FILL, operation["quantity_quanta"])
    if operation["type"] == "VOID_UNSENT":
        return OrderEvent(operation["order_id"], OrderEventKind.VOID_UNSENT)
    return None


def _fill(oms, contract, operation, evidence_id, at):
    order_id = operation["order_id"]
    attempt = oms.store.attempt(oms.scope, order_id)
    if len(_fill_rows(oms.store.path, order_id)) >= contract["max_fill_events"]:
        raise ValueError("observation exceeds the admitted maximum fill count")
    quantity, terms = operation["quantity_quanta"], attempt.terms
    per_quantum = Fraction(terms.limit_price) * Fraction(10**terms.quote.atomic_exponent, 10**terms.base.atomic_exponent)
    rounding = ceil_fraction if terms.side == "BUY" else floor_fraction
    principal = rounding((attempt.filled_quanta + quantity) * per_quantum) - rounding(attempt.filled_quanta * per_quantum)
    fee = ceil_fraction(quantity * per_quantum * Fraction(contract["fee_rate"]))
    fill = SpotFill(evidence_id, quantity, principal, terms.quote, fee)
    if terms.side == "SELL":
        lots = _sell_fifo_lots(oms.store.lots(oms.scope), terms.base.asset, quantity, principal - fee)
    else:
        lot = LotIdentity(order_id, "paper-decision", "paper-spot", contract["proposal_id"], terms.base.asset,
                          "paper:" + contract["symbol"], terms.quote.asset)
        lots = (LotEvent(lot, LotMutation.ADD if attempt.filled_quanta else LotMutation.OPEN, quantity,
                        attempt.filled_quanta + quantity, principal + fee),)
    receipt = oms.fill(order_id, fill, at=at, lot_events=lots)
    return receipt, {"symbol": contract["symbol"], "side": terms.side, "order_id": order_id,
                     "fills": [{"at": at.isoformat(), "fill": asdict(fill), "receipt": asdict(receipt)}]}


def _settle(oms, operation, evidence_id, evidence, at):
    order_id = operation["order_id"]
    attempt = oms.store.attempt(oms.scope, order_id)
    scales = {scale.asset: scale for scale in (attempt.terms.base, attempt.terms.quote)}
    if set(operation["residual_holds"]) - scales.keys():
        raise ValueError("settlement residual names an asset outside the admitted instrument")
    residual = {scales[asset]: quantity for asset, quantity in operation["residual_holds"].items()}
    fill_proof = digest({"kind": "CANONICAL_NATIVE_FILLS", "order_id": order_id,
                         "receipts": _fill_rows(oms.store.path, order_id), "filled_quanta": attempt.filled_quanta})
    balance_proof = digest({"kind": "DECLARED_PAPER_BALANCE_ACKNOWLEDGEMENT", "order_id": order_id,
                            "residual_holds": operation["residual_holds"], "evidence": evidence})
    event = OrderEvent(order_id, OrderEventKind.SETTLED, operation["filled_quanta"], fill_proof, balance_proof)
    receipt = oms.settle(evidence_id, event, residual, at=at)
    return receipt, _release(oms, order_id, at)


def _release(oms, order_id, at):
    lease_id = oms.store.order_funding_lease(oms.scope, order_id)
    capital = CapitalLeaseService(oms.store, oms.scope)
    revoked = capital.revoke(lease_id, at=at)
    lease = oms.store.capital_lease(oms.scope, lease_id)
    from ..domain.accounting.capital import LEASE_PREFIX
    from ..domain.accounting.double_entry_ledger import AccountClass, LedgerAccount

    residual = {row.scale.asset: oms.store.balance(oms.scope, LedgerAccount(
        row.scale, AccountClass.RESERVATION_HOLD, LEASE_PREFIX + lease_id)) for row in lease.grant.allocations}
    return [asdict(revoked), asdict(capital.release(lease_id, residual, at=at))]


def _apply_observation(oms, contract, request, at):
    operation = request["operation"]
    order_id = operation["order_id"]
    if oms.store.attempt(oms.scope, order_id) is None:
        raise ValueError("order action cannot reference an order outside its native account")
    evidence_id = "paper-observation:" + digest({"account_id": request["account_id"],
                                                "observation_id": request["evidence"]["observation_id"]})[:48]
    result = {"status": "ORDER_OBSERVATION_APPLIED", "orders": [], "admitted_decisions": 0,
              "new_principal_quote_quanta": 0, "native_receipts": []}
    before = FinancialStore.scope_snapshot(oms.store.path, oms.scope)
    try:
        if operation["type"] == "FILL":
            receipt, fill = _fill(oms, contract, operation, evidence_id, at)
            result.update(orders=[fill], new_principal_quote_quanta=fill["fills"][0]["fill"]["quote_quanta"])
        elif operation["type"] == "SETTLE":
            receipt, released = _settle(oms, operation, evidence_id, request["evidence"], at)
            result["native_receipts"].extend(released)
        elif operation["type"] == "VOID_UNSENT":
            receipt = oms.void_unsent(order_id, oms.store.reservations(oms.scope, order_id), at=at)
            result["native_receipts"].extend(_release(oms, order_id, at))
        else:
            receipt = oms.observe(evidence_id, _event(operation), at=at)
        result["native_receipts"].insert(0, asdict(receipt))
    except ValueError as error:
        if admission_instruction(request) or operation["type"] == "VOID_UNSENT" or operation.get("event") == "BEGIN_CANCEL":
            raise
        if oms.store.verify() != before.head:
            raise
        _quarantine(oms, request, evidence_id, at, before)
        result.update(status="ORDER_OBSERVATION_QUARANTINED", reason=str(error), failure_class=type(error).__name__)
    return result


def _quarantine(oms, request, evidence_id, at, before):
    after = FinancialStore.scope_snapshot(oms.store.path, oms.scope)
    if after.reconciliation_breaks > before.reconciliation_breaks:
        return
    event = _event(request["operation"])
    transaction = AccountingTransaction(oms.scope, "quarantine:" + evidence_id, "PAPER_ORDER_OBSERVATION", (), order_event=event)
    raw = json.dumps({"simulation": True, "operation": request["operation"], "evidence": request["evidence"]},
                     sort_keys=True, separators=(",", ":")).encode()
    oms.store.quarantine_observation(ObservedFactCommand(transaction, evidence_id, raw, at))


def replay_order_action(registration, previous):
    with TemporaryDirectory(prefix="tradinggym-order-action-") as temporary:
        directory, scope = Path(temporary), account_scope(registration["account_id"])
        path = directory / "financial.sqlite3"
        restore_journal(previous["financial_journal_snapshot"], registration["account_id"], path)
        if registration["request"]["operation"]["type"] == "ADMIT":
            contract, report = _admit(path, registration, previous)
        else:
            contract = registration["order_contract"]
            oms = WorkflowOMS(FinancialStore(path), scope)
            report = _apply_observation(oms, contract, registration["request"], instant(registration["consumed_at"]))
        financial = FinancialStore(path)
        require_history_prefix(path, [previous["financial_journal_snapshot"]["head"]])
        artifact = capture_journal(financial, scope, directory / "snapshot.sqlite3", retain_reconciliation=True)
        report.update(account=account_projection(path, registration["account_id"]), financial_head=artifact["head"],
                      order_continuity=order_projection(FinancialStore.scope_snapshot(path, scope)))
        if previous["opening_declaration"]["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA:
            order = next(row for row in report["order_continuity"]["orders"] if row["order_id"] == contract["order_id"])
            report["principal_quote"] = order["quote"]
        return contract, json.loads(json.dumps(report, default=str, allow_nan=False)), artifact
