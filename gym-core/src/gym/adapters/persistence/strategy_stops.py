"""Scoped strategy stops and custody-safe entry cancellation in the simulated journal."""

import json
from dataclasses import asdict

from ...domain.accounting.capital import (
    LEASE_PREFIX,
    STRATEGY_STOP,
    CapitalAdmissionDenied,
    LeaseEvent,
    LeaseEventKind,
    LeaseState,
    StrategyStop,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    transfer,
)
from ...domain.accounting.order_attempt import (
    CancelLifecycle,
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
)
from .capital_leases import lease_key, load_lease


def strategy_stop_payload(tx):
    return {"strategy_stop": asdict(tx.strategy_stop)} if tx.strategy_stop is not None else {}


def strategy_stop_for(db, scope, strategy_id):
    row = db.execute(
        "SELECT json_extract(payload_json,'$.strategy_stop') FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND event_kind=? "
        "AND json_extract(payload_json,'$.strategy_stop.strategy_id')=? ORDER BY seq DESC LIMIT 1",
        (*scope, STRATEGY_STOP, strategy_id),
    ).fetchone()
    return StrategyStop(**json.loads(row[0])) if row else None


def entry_grant(tx):
    grant = tx.lease_event.grant if tx.lease_event is not None else None
    return grant if grant is not None and grant.rank == 5 else None


def check_entry_grant(grant, stop):
    if stop is not None:
        raise CapitalAdmissionDenied(f"{grant.owner_strategy} is {stop.state}: entry capital is blocked")


def entry_leases(db, scope, strategy_id):
    rows = db.execute(
        "SELECT json_extract(payload_json,'$.lease_event.lease_id') FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND event_kind=? "
        "AND json_extract(payload_json,'$.lease_event.grant.rank')=5 AND "
        "coalesce(json_extract(payload_json,'$.lease_event.grant.strategy_id'),"
        "json_extract(payload_json,'$.lease_event.grant.engine_id'))=? ORDER BY seq",
        (*scope, LeaseEventKind.GRANT.value, strategy_id),
    )
    return [lease for (lease_id,) in rows
            if (lease := load_lease(db, scope, lease_id)).state != LeaseState.EXPIRED_RELEASED]


def revoke_entry_lease(scope, lease):
    event = LeaseEvent(lease.lease_id, LeaseEventKind.REVOKE)
    return AccountingTransaction(scope, lease_key(event.kind, event.lease_id), event.kind.value, (), lease_event=event)


def retired_entry_action(attempt):
    if attempt.lifecycle in (OrderLifecycle.INTENT_LOGGED, OrderLifecycle.NOT_SENT):
        return OrderEventKind.VOID_UNSENT
    if (attempt.lifecycle in (OrderLifecycle.WORKING, OrderLifecycle.UNKNOWN)
            and attempt.filled_quanta < attempt.requested_quanta
            and (attempt.cancellation, attempt.cancel_attempts) in ((CancelLifecycle.NONE, 0), (CancelLifecycle.NOT_SENT, 1))):
        return OrderEventKind.BEGIN_CANCEL
    return None


def close_retired_entry(scope, attempt, kind, lease_id, balances):
    order_id = attempt.order_id
    postings = ()
    if kind == OrderEventKind.VOID_UNSENT:
        key = "void-unsent:" + order_id
        postings = tuple(
            posting for account, qty in sorted(balances.items(), key=lambda item: item[0].scale.asset) if qty
            for posting in transfer(
                account.scale, qty, AccountClass.RESERVATION_HOLD, AccountClass.RESERVATION_HOLD,
                source_key=order_id, destination_key=LEASE_PREFIX + lease_id,
            )
        )
    else:
        key = f"strategy-cancel:{order_id}:{attempt.cancel_attempts + 1}"
    return AccountingTransaction(scope, key, kind.value, postings, order_event=OrderEvent(order_id, kind))
