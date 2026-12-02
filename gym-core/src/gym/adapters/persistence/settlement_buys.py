"""Scoped journal lookups and admission guards for contingent buys."""

import json
from dataclasses import dataclass

from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
)
from ...domain.accounting.order_attempt import OrderEventKind, ParentSettlement
from ...domain.accounting.settlement_buy import (
    CONTINGENT_BUY_PLAN,
    PLAN_PREFIX,
    ContingentBuyPlan,
)
from ...domain.execution.workflows import epoch_ns
from ...domain.model import parse_ts


@dataclass(frozen=True, slots=True)
class FundedSale:
    proof: ParentSettlement
    settled_at_ns: int
    net_quote_quanta: int


def contingent_payload(tx):
    return {"contingent_buy": tx.contingent_buy.body()} if tx.contingent_buy is not None else {}


def pending_buy_keys(db, scope, at_ns, instrument_id=None):
    instrument_filter = " AND json_extract(p.payload_json,'$.contingent_buy.instrument_id')=?" if instrument_id else ""
    rows = db.execute(
        "SELECT json_extract(p.payload_json,'$.contingent_buy.order_id'),"
        "json_extract(p.payload_json,'$.contingent_buy.instrument_id') FROM ledger_transactions p "
        "WHERE (p.environment,p.venue_id,p.account_id,p.event_kind)=(?,?,?,?) "
        "AND CAST(json_extract(p.payload_json,'$.contingent_buy.deadline_ns') AS INTEGER)>? "
        "AND NOT EXISTS (SELECT 1 FROM ledger_transactions a "
        "WHERE (a.environment,a.venue_id,a.account_id,a.idempotency_key)=(p.environment,p.venue_id,p.account_id,"
        "'admit:' || json_extract(p.payload_json,'$.contingent_buy.order_id')))" + instrument_filter + " ORDER BY p.seq",
        (*scope, CONTINGENT_BUY_PLAN, at_ns, *((instrument_id,) if instrument_id else ())),
    )
    return tuple(rows)


def load_contingent_buy(db, scope, order_id, before_seq):
    row = db.execute(
        "SELECT json_extract(payload_json,'$.contingent_buy'),ts_committed FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id,idempotency_key,event_kind)=(?,?,?,?,?) AND seq<?",
        (*scope, PLAN_PREFIX + order_id, CONTINGENT_BUY_PLAN, before_seq),
    ).fetchone()
    return (ContingentBuyPlan.from_body(json.loads(row[0])), epoch_ns(parse_ts(row[1]))) if row else None


def _settled_sale(db, scope, order_id, quote, before_seq):
    row = db.execute(
        "SELECT s.seq,s.tx_sha256,s.ts_committed FROM ledger_transactions s JOIN ledger_transactions a "
        "ON (a.environment,a.venue_id,a.account_id)=(s.environment,s.venue_id,s.account_id) "
        "AND json_extract(a.payload_json,'$.order_event.order_id')=? "
        "AND json_extract(a.payload_json,'$.order_event.kind')='ADMIT' AND a.seq<s.seq "
        "WHERE (s.environment,s.venue_id,s.account_id)=(?,?,?) AND s.seq<? "
        "AND json_extract(s.payload_json,'$.order_event.order_id')=? "
        "AND json_extract(s.payload_json,'$.order_event.kind')='SETTLED' "
        "AND json_extract(a.payload_json,'$.order_event.terms.side')='SELL' "
        "AND json_extract(a.payload_json,'$.order_event.terms.quote.asset')=? "
        "AND json_extract(a.payload_json,'$.order_event.terms.quote.atomic_exponent')=?",
        (order_id, *scope, before_seq, order_id, quote.asset, quote.atomic_exponent),
    ).fetchone()
    if row is None:
        return None
    qty = _realized_quote(db, scope, order_id, quote.asset, row[0])
    return FundedSale(ParentSettlement(order_id, row[1]), epoch_ns(parse_ts(row[2])), qty)


def _realized_quote(db, scope, order_id, asset, settlement_seq):
    rows = db.execute(
        "SELECT t.seq,p.delta_quanta FROM ledger_transactions t JOIN ledger_postings p ON p.tx_seq=t.seq "
        "WHERE (t.environment,t.venue_id,t.account_id)=(?,?,?) "
        "AND json_extract(t.payload_json,'$.order_event.order_id')=? AND p.asset=? AND ("
        "(t.seq<? AND json_extract(t.payload_json,'$.order_event.kind')='FILL' AND p.account_class='ASSET_AVAILABLE') "
        "OR (t.seq=? AND p.account_class='CLEARING_UNSETTLED' AND p.sub_key=?))",
        (*scope, order_id, asset, settlement_seq, settlement_seq, "sale-proceeds:" + order_id),
    )
    return sum(-int(qty) if seq == settlement_seq else int(qty) for seq, qty in rows)


def funded_sales(db, scope, plan, before_seq):
    return tuple(_settled_sale(db, scope, order_id, plan.quote, before_seq) for order_id in plan.sale_order_ids)


def validate_queued_buy(tx, existing_order, available, at_ns, known_through_ns):
    plan = tx.contingent_buy
    if plan is None:
        return
    if existing_order or at_ns < known_through_ns or not at_ns < plan.deadline_ns:
        raise AccountingInvariantError("contingent buy requires an unused order and a future deadline")
    if plan.instrument_id.partition(":")[0] != tx.scope.venue_id or plan.original_cash_quanta > available:
        raise AccountingInvariantError("contingent buy exceeds its original scoped cash or venue")


def validate_contingent_admission(db, scope, tx, at_ns, before_seq):
    event = tx.order_event
    if event is None or event.kind != OrderEventKind.ADMIT:
        return
    queued = load_contingent_buy(db, scope, event.order_id, before_seq)
    if queued is None and event.contingent_buy_sha256 is None:
        return
    if queued is None:
        raise AccountingInvariantError("contingent buy has no earlier queued plan")
    plan, queued_at = queued
    if (event.contingent_buy_sha256 != plan.sha256 or tx.origin_frame_id != plan.frame_id
            or event.terms.side != "BUY" or (event.terms.base, event.terms.quote) != (plan.base, plan.quote)
            or event.quantity_quanta > plan.desired_quanta or event.terms.limit_price is None
            or event.terms.limit_price > plan.price_limit):
        raise AccountingInvariantError("buy exceeds or bypasses its queued plan")
    sales = funded_sales(db, scope, plan, before_seq)
    if any(sale is None or sale.net_quote_quanta <= 0 for sale in sales):
        raise AccountingInvariantError("contingent buy requires positive settled sale proceeds")
    if tuple(sale.proof for sale in sales) != tx.parent_settlements:
        raise AccountingInvariantError("contingent buy requires exactly its named sale settlements")
    new_since = max(queued_at, *(sale.settled_at_ns for sale in sales))
    quote_at = event.quote_available_at_ns
    if not new_since <= quote_at <= at_ns < plan.deadline_ns or at_ns - quote_at > plan.max_book_age_ms * 1_000_000:
        raise AccountingInvariantError("contingent buy quote is stale or precedes its settlements")
    cash = sum(p.delta_quanta for p in tx.postings if p.account.account_class == AccountClass.RESERVATION_HOLD
               and p.account.sub_key == event.order_id and p.account.scale == plan.quote)
    if cash <= 0 or cash > plan.original_cash_quanta + sum(sale.net_quote_quanta for sale in sales):
        raise AccountingInvariantError("contingent buy exceeds its opening budget and net settled sale proceeds")
