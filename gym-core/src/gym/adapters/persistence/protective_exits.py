"""Checks shared by commitment and audit of lot-bound protective spot exits."""

from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
)
from ...domain.accounting.lot_projection import protective_exit_lot_event
from ...domain.accounting.order_attempt import OrderEventKind, OrderLifecycle


def other_lot_reductions(tx, prior):
    is_fill = tx.order_event is not None and tx.order_event.kind == OrderEventKind.FILL
    protected_fill = prior.protective_lot_id if is_fill and prior is not None else None
    return {event.identity.lot_id for event in tx.lot_events
            if event.delta_quanta < 0 and event.identity.lot_id != protected_fill}


def verify_lot_has_no_unsettled_exit(orders):
    if any(order.lifecycle != OrderLifecycle.CLOSED for order in orders):
        raise AccountingInvariantError("protective lot already has an unsettled exit")


def verify_protective_admission(tx, lot, stop, lease, others):
    event = tx.order_event
    terms = event.terms
    if (lot is None or stop is None or lease is None or lease.grant.rank != stop.protective_rank
            or lease.grant.engine_id != stop.protective_engine_id or lease.grant.owner_strategy != stop.strategy_id):
        raise AccountingInvariantError("protective exit requires the lot's assigned engine, rank and capital lease")
    if (lot.identity.position_side != "LONG" or lot.identity.holding_asset != terms.base.asset
            or lot.identity.cost_basis_asset != terms.quote.asset):
        raise AccountingInvariantError("protective exit requires the lot's spot and cost basis denominations")
    locked = sum(post.delta_quanta for post in tx.postings
                 if post.account.sub_key == event.order_id and post.account.scale == terms.base
                 and post.account.account_class == AccountClass.RESERVATION_HOLD)
    if not event.quantity_quanta <= locked <= lot.open_quanta:
        raise AccountingInvariantError("protective exit exceeds its open lot or lacks base reserves")
    verify_lot_has_no_unsettled_exit(others)


def protective_fill_lot_event(tx, attempt, lot):
    base, quote = attempt.terms.base, attempt.terms.quote
    removed = -sum(post.delta_quanta for post in tx.postings
                   if post.account.scale == base and post.account.sub_key == attempt.order_id
                   and post.account.account_class == AccountClass.RESERVATION_HOLD)
    proceeds = sum(post.delta_quanta for post in tx.postings if post.account.scale == quote
                   and post.account.account_class in (AccountClass.ASSET_AVAILABLE, AccountClass.CLEARING_UNSETTLED))
    if removed < tx.order_event.quantity_quanta:
        raise AccountingInvariantError("protective fill must debit the sold lot")
    try:
        return protective_exit_lot_event(lot, removed, proceeds)
    except ValueError as error:
        raise AccountingInvariantError(str(error)) from error


def verify_protective_fill(tx, attempt, lot):
    if tx.lot_events != (protective_fill_lot_event(tx, attempt, lot),):
        raise AccountingInvariantError("protective fill must reduce the assigned lot at its original cost basis")
