"""Lease journal encoding and balance checks shared by commit and replay."""

import json
from dataclasses import asdict

from ...domain.accounting.capital import (
    LEASE_EVENT_KINDS,
    LEASE_PREFIX,
    CapitalAdmissionDenied,
    LeaseAllocation,
    LeaseEvent,
    LeaseEventKind,
    LeaseGrant,
    apply_lease_event,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    LedgerAccount,
    transfer,
)
from ...domain.accounting.order_attempt import OrderEventKind
from ...domain.accounting.sale_proceeds import is_sale_proceeds, release_sale_proceeds
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import iso, parse_ts

_RESERVATION = AccountClass.RESERVATION_HOLD
_AVAILABLE = AccountClass.ASSET_AVAILABLE


def lease_payload(tx):
    if tx.capital_lease_id is not None:
        return {"capital_lease_id": tx.capital_lease_id}
    if tx.lease_event is None:
        return {}
    body = asdict(tx.lease_event)
    if tx.lease_event.grant is not None:
        grant = body["grant"]
        grant["expires_at"] = iso(tx.lease_event.grant.expires_at)
        grant["quanta"] = str(tx.lease_event.grant.quanta)
        if grant["additional_allocations"]:
            for allocation in grant["additional_allocations"]:
                allocation["quanta"] = str(allocation["quanta"])
        else:
            del grant["additional_allocations"]
        if grant["strategy_id"] is None:
            del grant["strategy_id"]
    return {"lease_event": body}


def read_lease_event(body):
    if body is None:
        return None
    grant = body["grant"]
    if grant is not None:
        grant = LeaseGrant(**{
            **grant, "scale": AssetScaleSpec(**grant["scale"]),
            "expires_at": parse_ts(grant["expires_at"]), "quanta": int(grant["quanta"]),
            "additional_allocations": tuple(
                LeaseAllocation(AssetScaleSpec(**allocation["scale"]), int(allocation["quanta"]))
                for allocation in grant.get("additional_allocations", ())
            ),
        })
    return LeaseEvent(body["lease_id"], LeaseEventKind(body["kind"]), grant)


def capital_account(account):
    return account.account_class == _RESERVATION and account.sub_key.startswith(LEASE_PREFIX)


def lease_rows(db, scope, lease_id):
    return db.execute(
        "SELECT ts_committed,payload_json FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND idempotency_key IN (?,?,?) ORDER BY seq",
        (*scope, *(lease_key(kind, lease_id) for kind in LeaseEventKind)),
    )


def lease_key(kind, lease_id):
    return f"lease:{kind.value}:{lease_id}"


def load_lease(db, scope, lease_id):
    state = None
    for at, data in lease_rows(db, scope, lease_id):
        state = apply_lease_event(state, read_lease_event(json.loads(data)["lease_event"]), parse_ts(at))
    return state


def linked_orders(db, scope, lease_id):
    return tuple(row[0] for row in db.execute(
        "SELECT json_extract(payload_json,'$.order_event.order_id') FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND event_kind='RESERVE_CREATE' "
        "AND json_extract(payload_json,'$.capital_lease_id')=? ORDER BY seq", (*scope, lease_id),
    ))


def funding_lease(db, scope, order_id):
    row = db.execute(
        "SELECT json_extract(payload_json,'$.capital_lease_id') FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND idempotency_key=?",
        (*scope, "admit:" + order_id),
    ).fetchone()
    return row[0] if row else None


def check_lease_effect(tx, state, balances, at, *, unsettled=False):
    if tx.lease_event is None:
        _check_funding(tx, state, at)
        return None
    event = tx.lease_event
    if tx.event_kind != event.kind.value or tx.idempotency_key != lease_key(event.kind, event.lease_id):
        raise AccountingInvariantError("capital lease requires its canonical transaction identity")
    try:
        after = apply_lease_event(state, event, at, unsettled_orders=unsettled)
    except ValueError as error:
        raise AccountingInvariantError(str(error)) from error
    if tx.postings != _lease_postings(event, after.grant, balances):
        raise AccountingInvariantError("capital lease postings disagree with its scoped state")
    return after


def _check_funding(tx, state, at):
    lease_postings = [post for post in tx.postings if capital_account(post.account)]
    if tx.capital_lease_id is None:
        if tx.idempotency_key.startswith("lease:") or tx.event_kind in LEASE_EVENT_KINDS:
            raise AccountingInvariantError("capital lifecycle identities require a typed event")
        if tx.order_event is not None and tx.order_event.kind in (OrderEventKind.SETTLED, OrderEventKind.VOID_UNSENT):
            return
        if lease_postings:
            raise AccountingInvariantError("capital holds require a typed lease effect")
        return
    if (state is None or not state.usable_at(at) or state.lease_id != tx.capital_lease_id
            or tx.event_kind != "RESERVE_CREATE" or tx.idempotency_key != "admit:" + tx.order_event.order_id):
        raise AccountingInvariantError("order admission requires an active capital lease and canonical identity")
    funded_scales = {allocation.scale for allocation in state.grant.allocations}
    incoming = [post for post in tx.postings if not capital_account(post.account)]
    if (not incoming or len({post.account.scale for post in incoming}) != len(incoming)
            or any(post.delta_quanta <= 0 or post.account.scale not in funded_scales for post in incoming)):
        raise AccountingInvariantError("lease-funded order may only spend its assigned assets and capital")
    expected = tuple(posting for post in incoming for posting in transfer(
        post.account.scale, post.delta_quanta, _RESERVATION, _RESERVATION,
        source_key=LEASE_PREFIX + state.lease_id, destination_key=tx.order_event.order_id,
    ))
    if tx.postings != expected:
        raise AccountingInvariantError("lease-funded order may only spend its assigned asset and capital")


def _lease_postings(event, grant, balances):
    key = LEASE_PREFIX + event.lease_id
    if event.kind == LeaseEventKind.GRANT:
        return tuple(posting for row in grant.allocations
                     for posting in transfer(row.scale, row.quanta, _AVAILABLE, _RESERVATION, destination_key=key))
    if event.kind == LeaseEventKind.RELEASE:
        return tuple(
            posting for row in grant.allocations
            if (amount := balances.get(LedgerAccount(row.scale, _RESERVATION, key), 0))
            for posting in transfer(row.scale, amount, _RESERVATION, _AVAILABLE, source_key=key)
        )
    return ()


def check_lease_send(order_event, state, at):
    if order_event.kind == OrderEventKind.BEGIN_SEND and (state is None or not state.usable_at(at)):
        raise CapitalAdmissionDenied("lease expired or revoking before order transmission")


def return_order_residual(tx, owner, balances):
    if tx.order_event is None or tx.order_event.kind not in (OrderEventKind.SETTLED, OrderEventKind.VOID_UNSENT):
        return
    if owner is None:
        if any(capital_account(post.account) for post in tx.postings):
            raise AccountingInvariantError("unleased orders cannot credit capital holds")
        return
    order_id = tx.order_event.order_id
    expected = tuple(
        posting for account, qty in sorted(balances.items(), key=lambda item: item[0].scale.asset)
        if account.account_class == _RESERVATION and account.sub_key == order_id and qty
        for posting in transfer(
            account.scale, qty, _RESERVATION, _RESERVATION,
            source_key=order_id, destination_key=LEASE_PREFIX + owner,
        )
    )
    for posting in tx.postings:
        if is_sale_proceeds(posting.account):
            expected += release_sale_proceeds(posting.account, -posting.delta_quanta)
    if tx.postings != expected:
        raise AccountingInvariantError("settlement must return the full residual to its funding account")
