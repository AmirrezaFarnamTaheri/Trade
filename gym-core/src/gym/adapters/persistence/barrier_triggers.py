"""Validate and reload the first protective trigger from the simulated journal."""

import json

from ...domain.accounting.double_entry_ledger import AccountingInvariantError
from ...domain.accounting.lot_projection import LotMutation
from ...domain.execution.workflows import (
    PROTECTIVE_BARRIER_TRIGGER,
    BarrierTrigger,
    PositionBarrierWorkflow,
    epoch_ns,
)
from ...domain.strategy import digest


def barrier_instrument(scope, identity):
    instrument = identity.origin_instrument_id
    if ":" not in instrument:
        instrument = f"{scope.venue_id}:{instrument}"
    if not instrument.startswith(scope.venue_id + ":"):
        raise AccountingInvariantError("protective lot belongs to a different venue")
    return instrument


def verify_trigger(scope, lot, stop, trigger, at, known_through):
    if lot is None or not lot.open_quanta or stop is None:
        raise AccountingInvariantError("barrier trigger requires an open lot assigned to protection")
    if known_through is not None and at < known_through:
        raise AccountingInvariantError("barrier trigger precedes the known scoped state")
    expected = PositionBarrierWorkflow.evaluate(lot.identity, barrier_instrument(scope, lot.identity),
                                               trigger.quote, epoch_ns(at))
    if expected != trigger:
        raise AccountingInvariantError("barrier trigger disagrees with the lot's frozen prices or clock")


def verify_triggered_exit(order, trigger, at):
    if (trigger is None or trigger.triggered_at_ns > epoch_ns(at)
            or order.barrier_trigger_sha256 != digest(trigger.body())):
        raise AccountingInvariantError("protective exit does not bind an available barrier trigger")


def trigger_payload(tx):
    return {"barrier_trigger": tx.barrier_trigger.body()} if tx.barrier_trigger is not None else {}


def load_trigger(db, scope, lot_id):
    row = db.execute(
        "SELECT json_extract(payload_json,'$.barrier_trigger') FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id,idempotency_key)=(?,?,?,?) AND event_kind=?",
        (*scope, "protective-barrier:" + lot_id, PROTECTIVE_BARRIER_TRIGGER),
    ).fetchone()
    return BarrierTrigger.from_body(json.loads(row[0])) if row else None


def verify_no_protective_transfer(lot_events, find_stop):
    if any(event.mutation == LotMutation.INTERNAL_XFER_OUT and event.identity.barrier is not None
           and find_stop(event.identity.strategy_id) is not None
           for event in lot_events):
        raise AccountingInvariantError("a lot assigned to a protective barrier cannot be transferred out")
