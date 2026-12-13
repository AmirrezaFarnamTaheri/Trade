"""Order, lot, maker ladder, and risk-input persistence audit helpers."""

import json
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256

from ...domain.accounting.capital import LEASE_PREFIX, validate_lease_id
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    LedgerAccount,
)
from ...domain.accounting.lot_projection import (
    LotEvent,
    LotIdentity,
    LotMutation,
    ThesisLot,
    ThesisLotProjection,
)
from ...domain.accounting.order_attempt import (
    MAKER_REFRESH_TRIGGERED,
    ArbitrageOrderTerms,
    MakerOrderTerms,
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
    apply_order_event,
    maker_order_ids,
)
from ...domain.execution.workflows import BarrierSpec
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import (
    iso,
    parse_ts,
)
from ...domain.spot_risk import SpotRiskDenied, validate_minimum_proceeds
from .store_contracts import (
    _OWNED,
    MAX_ARBITRAGE_UNWIND_ATTEMPTS,
    ObservedFactCommand,
    _account_key,
    _encode,
    _scope,
)


def _record_break(db, scope, timestamp, reason, event_id, evidence):
    db.execute(
        "INSERT OR IGNORE INTO reconciliation_breaks(environment,venue_id,account_id,detected_at,reason_code,obs_event_id,"
        "payload_sha256,evidence) VALUES (?,?,?,?,?,?,?,?)",
        (*scope, timestamp, reason, event_id, sha256(evidence).hexdigest(), evidence),
    )


def _record_observation(db, scope, command: ObservedFactCommand):
    tx = command.transaction
    digest = sha256(command.payload).hexdigest()
    key = (*scope, command.obs_event_id)
    existing = db.execute(
        "SELECT event_kind,payload_sha256,idempotency_key FROM observed_venue_events WHERE "
        "(environment,venue_id,account_id,obs_event_id)=(?,?,?,?)", key,
    ).fetchone()
    if existing is not None:
        return existing == (tx.event_kind, digest, tx.idempotency_key)
    db.execute(
        "INSERT INTO observed_venue_events(environment,venue_id,account_id,obs_event_id,idempotency_key,event_kind,"
        "origin_frame_id,ts_recv,payload,payload_sha256) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (*key, tx.idempotency_key, tx.event_kind, tx.origin_frame_id, iso(command.ts_recv), command.payload, digest),
    )
    return True


def _write_postings(db, scope, seq, transaction, balances):
    for account, balance in balances.items():
        db.execute("INSERT OR IGNORE INTO asset_scales(asset,atomic_exponent) VALUES (?,?)",
                   (account.scale.asset, account.scale.atomic_exponent))
        db.execute(
            "INSERT INTO ledger_balances(environment,venue_id,account_id,asset,account_class,sub_key,balance_quanta) "
            "VALUES (?,?,?,?,?,?,?) ON CONFLICT(environment,venue_id,account_id,asset,account_class,sub_key) "
            "DO UPDATE SET balance_quanta=excluded.balance_quanta",
            (*scope, *_account_key(account), str(balance)),
        )
    db.executemany(
        "INSERT INTO ledger_postings(tx_seq,idx,asset,account_class,sub_key,delta_quanta) VALUES (?,?,?,?,?,?)",
        [(seq, index, *_account_key(row.account), str(row.delta_quanta)) for index, row in enumerate(transaction.postings)],
    )


def _lot_body(value):
    body = asdict(value)
    body["identity"] = value.identity.body()
    return {key: str(item) if key.endswith("_quanta") else item for key, item in body.items()}


def _lot_from_body(body, kind):
    values = {key: int(item) if key.endswith("_quanta") else item for key, item in body.items()}
    identity = values["identity"].copy()
    if "barrier" in identity:
        identity["barrier"] = BarrierSpec.from_body(identity["barrier"])
    values["identity"] = LotIdentity(**identity)
    if kind is LotEvent:
        values["mutation"] = LotMutation(values["mutation"])
    lot = kind(**values)
    if _encode(_lot_body(lot)) != _encode(body):
        raise ValueError("noncanonical lot values")
    return lot


def _scope_lots(db, scope):
    return {
        lot_id: _lot_from_body(json.loads(body), ThesisLot)
        for lot_id, body in db.execute(
            "SELECT lot_id,lot_json FROM thesis_lots_projection WHERE (environment,venue_id,account_id)=(?,?,?) ORDER BY lot_id",
            scope,
        )
    }


def _apply_lots(existing, events, seq):
    changed = {}
    for event in events:
        key = event.identity.lot_id
        try:
            changed[key] = ThesisLotProjection.apply(changed.get(key, existing.get(key)), event, seq)
        except ValueError as error:
            raise AccountingInvariantError(str(error)) from error
    return changed


def _ownership(lots, owned):
    required: dict[str, int] = {}
    for lot in lots.values():
        if lot.identity.position_side == "LONG":
            asset = lot.identity.holding_asset
            required[asset] = required.get(asset, 0) + lot.open_quanta
    if any(qty > owned.get(asset, 0) for asset, qty in required.items()):
        raise AccountingInvariantError("open lots exceed physical ownership")


def _owned_quantities(balances):
    totals: dict[str, int] = {}
    for (asset, cls, _), value in balances.items():
        if cls in _OWNED:
            totals[asset] = totals.get(asset, 0) + value
    return totals


def _verify_lot_commit(db, scope, existing, changed, balances):
    if not existing and not changed:
        return
    physical = {
        (asset, cls, sub): int(value) for asset, cls, sub, value in db.execute(
            "SELECT asset,account_class,sub_key,balance_quanta FROM ledger_balances WHERE "
            "(environment,venue_id,account_id)=(?,?,?)", scope,
        )
    }
    physical.update((_account_key(account), balance) for account, balance in balances.items())
    _ownership(existing | changed, _owned_quantities(physical))


def _write_lots(db, scope, seq, events, changed):
    db.executemany(
        "INSERT INTO ledger_lot_events(tx_seq,lot_event_idx,lot_id,event_json) VALUES (?,?,?,?)",
        [(seq, idx, row.identity.lot_id, _encode(_lot_body(row))) for idx, row in enumerate(events)],
    )
    db.executemany(
        "INSERT INTO thesis_lots_projection(environment,venue_id,account_id,lot_id,holding_asset,lot_json) "
        "VALUES (?,?,?,?,?,?) ON CONFLICT(environment,venue_id,account_id,lot_id) DO UPDATE SET lot_json=excluded.lot_json",
        [(*scope, lot_id, lot.identity.holding_asset, _encode(_lot_body(lot))) for lot_id, lot in changed.items()],
    )


def _order_body(event):
    body = asdict(event)
    if event.protective_lot_id is None:
        del body["protective_lot_id"]
    if event.barrier_trigger_sha256 is None:
        del body["barrier_trigger_sha256"]
    if event.contingent_buy_sha256 is None:
        del body["contingent_buy_sha256"], body["quote_available_at_ns"]
    else:
        body["quote_available_at_ns"] = str(event.quote_available_at_ns)
    if event.quantity_quanta is not None:
        body["quantity_quanta"] = str(event.quantity_quanta)
    if event.terms is not None:
        if event.terms.maker is None:
            del body["terms"]["maker"]
        else:
            body["terms"]["maker"]["cancel_drift_bps"] = format(event.terms.maker.cancel_drift_bps, "f")
            if event.terms.maker.replaces_ladder_id is None:
                del body["terms"]["maker"]["replaces_ladder_id"]
            if event.terms.maker.reference_mid is None:
                del body["terms"]["maker"]["reference_mid"], body["terms"]["maker"]["instrument_id"]
            else:
                body["terms"]["maker"]["reference_mid"] = format(event.terms.maker.reference_mid, "f")
        arb = event.terms.arbitrage
        if arb is None:
            del body["terms"]["arbitrage"]
        else:
            body["terms"]["arbitrage"].update(
                observed_through=iso(arb.observed_through), recovery_qty_quanta=str(arb.recovery_qty_quanta),
                recovery_limit_price=format(arb.recovery_limit_price, "f"),
                max_unhedged_notional_quote=format(arb.max_unhedged_notional_quote, "f"),
            )
            if arb.reporting_asset is None:
                del body["terms"]["arbitrage"]["reporting_asset"], body["terms"]["arbitrage"]["reporting_marks"]
            else:
                body["terms"]["arbitrage"]["reporting_marks"] = [[asset, format(mark, "f")]
                                                               for asset, mark in arb.reporting_marks]
        if not event.terms.proceeds_on_settlement:
            del body["terms"]["proceeds_on_settlement"]
        limit = event.terms.limit_price
        if limit is None:
            del body["terms"]["limit_price"]
        else:
            body["terms"]["limit_price"] = format(limit, "f")
    return body


def _read_order(body):
    fields = dict(body)
    fields["kind"] = OrderEventKind(fields["kind"])
    if fields["quantity_quanta"] is not None:
        fields["quantity_quanta"] = int(fields["quantity_quanta"])
    if "quote_available_at_ns" in fields:
        fields["quote_available_at_ns"] = int(fields["quote_available_at_ns"])
    if (terms := fields["terms"]) is not None:
        limit = terms.get("limit_price")
        maker = terms.get("maker")
        if maker is not None:
            maker = dict(maker)
            maker["cancel_drift_bps"] = Decimal(maker["cancel_drift_bps"])
            if "reference_mid" in maker:
                maker["reference_mid"] = Decimal(maker["reference_mid"])
            maker = MakerOrderTerms(**maker)
        arb = terms.get("arbitrage")
        if arb is not None:
            arb = ArbitrageOrderTerms(**{
                **arb, "observed_through": parse_ts(arb["observed_through"]),
                "recovery_qty_quanta": int(arb["recovery_qty_quanta"]),
                "recovery_limit_price": Decimal(arb["recovery_limit_price"]),
                "max_unhedged_notional_quote": Decimal(arb["max_unhedged_notional_quote"]),
                "reporting_marks": tuple((asset, Decimal(value)) for asset, value in arb.get("reporting_marks", ())),
            })
        fields["terms"] = SpotOrderTerms(AssetScaleSpec(**terms["base"]), AssetScaleSpec(**terms["quote"]),
                                         terms["side"], Decimal(limit) if limit is not None else None,
                                         terms.get("proceeds_on_settlement", False), maker, arb)
    result = OrderEvent(**fields)
    if _order_body(result) != body:
        raise ValueError("noncanonical order event")
    return result


def _previous_attempt(db, scope, order_id):
    attempt = None
    rows = db.execute(
        "SELECT json_extract(payload_json,'$.order_event') FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) "
        "AND json_extract(payload_json,'$.order_event.order_id')=? ORDER BY seq",
        (*scope, order_id),
    )
    for (body,) in rows:
        attempt = apply_order_event(attempt, _read_order(json.loads(body)))
    return attempt


def _protective_orders(db, scope, lot_id):
    rows = db.execute(
        "SELECT json_extract(payload_json,'$.order_event.order_id') FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND event_kind='RESERVE_CREATE' "
        "AND json_extract(payload_json,'$.order_event.protective_lot_id')=?",
        (*scope, lot_id),
    )
    for (order_id,) in rows:
        yield _previous_attempt(db, scope, order_id)


def _scope_balances(db, scope):
    return tuple(
        (LedgerAccount(AssetScaleSpec(asset, exponent), AccountClass(cls), sub), int(qty))
        for asset, exponent, cls, sub, qty in db.execute(
            "SELECT b.asset,s.atomic_exponent,b.account_class,b.sub_key,b.balance_quanta "
            "FROM ledger_balances b JOIN asset_scales s ON s.asset=b.asset "
            "WHERE (b.environment,b.venue_id,b.account_id)=(?,?,?) AND b.balance_quanta!='0'", scope,
        )
    )


def _scope_risk_inputs(db, scope):
    balances = _scope_balances(db, scope)
    attempts = {}
    rows = db.execute(
        "SELECT json_extract(a.payload_json,'$.order_event') FROM ledger_transactions a "
        "WHERE (a.environment,a.venue_id,a.account_id)=(?,?,?) "
        "AND json_extract(a.payload_json,'$.order_event.order_id') IS NOT NULL AND NOT EXISTS ("
        "SELECT 1 FROM ledger_transactions z WHERE (z.environment,z.venue_id,z.account_id)"
        "=(a.environment,a.venue_id,a.account_id) AND json_extract(z.payload_json,'$.order_event.order_id')"
        "=json_extract(a.payload_json,'$.order_event.order_id') "
        "AND json_extract(z.payload_json,'$.order_event.kind') IN ('SETTLED','VOID_UNSENT')) ORDER BY a.seq", scope,
    )
    for (raw,) in rows:
        event = _read_order(json.loads(raw))
        attempts[event.order_id] = apply_order_event(attempts.get(event.order_id), event)
    return balances, tuple(attempts.values())


def _risk_order_reserve(tx):
    order = tx.order_event
    if order is None or order.kind != OrderEventKind.ADMIT:
        raise ValueError("spot risk assessment requires order admission")
    quote = order.terms.quote
    return sum(
        posting.delta_quanta for posting in tx.postings
        if posting.account.account_class == AccountClass.RESERVATION_HOLD
        and posting.account.sub_key == order.order_id and posting.account.scale == quote
    )


def _enforce_spot_risk(risk, tx, balances, attempts):
    quote_reserve = _risk_order_reserve(tx)
    order = tx.order_event
    validate_minimum_proceeds(order.terms, order.quantity_quanta, risk.minimum_quote_proceeds)
    funding = _admission_funding(tx) if risk.policy.cash_marks else ()
    report = risk.assess(tuple(balances), tuple(attempts), order.terms, order.quantity_quanta, quote_reserve,
                         funding=funding)
    if not report.allowed:
        raise SpotRiskDenied(report.reason)


def _admission_funding(tx):
    """Derive exact source debits from the journal effect, not proposed risk inputs."""
    source_class = AccountClass.RESERVATION_HOLD if tx.capital_lease_id else AccountClass.ASSET_AVAILABLE
    source_key = LEASE_PREFIX + tx.capital_lease_id if tx.capital_lease_id else ""
    debits, credits = {}, {}
    for posting in tx.postings:
        account, amount = posting.account, posting.delta_quanta
        if amount < 0 and account.account_class == source_class and account.sub_key == source_key:
            debits[account] = debits.get(account, 0) - amount
        elif amount > 0 and account.account_class == AccountClass.RESERVATION_HOLD and account.sub_key == tx.order_event.order_id:
            credits[account.scale] = credits.get(account.scale, 0) + amount
        else:
            raise AccountingInvariantError("portfolio admission requires exact order funding postings")
    if not debits or {account.scale: amount for account, amount in debits.items()} != credits:
        raise AccountingInvariantError("portfolio admission requires matching order reserves")
    return tuple(debits.items())


def _enforce_portfolio_risk(risk, tx, scope_inputs):
    reserve = _risk_order_reserve(tx)
    order = tx.order_event
    report = risk.assess_scopes(scope_inputs, tx.scope, order.terms, order.quantity_quanta, reserve,
                                funding=_admission_funding(tx))
    if not report.allowed:
        raise SpotRiskDenied(report.reason)


def _maker_group(db, scope, ladder_id, before_seq):
    keys = tuple("admit:" + order_id for order_id in maker_order_ids(ladder_id))
    rows = db.execute(
        "SELECT payload_json FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
        "AND idempotency_key IN (?,?,?,?,?,?) AND seq<? ORDER BY seq", (*scope, *keys, before_seq),
    )
    group = []
    for (raw,) in rows:
        body = json.loads(raw)
        raw_event = body.get("order_event")
        if raw_event is None or raw_event["kind"] != "ADMIT":
            continue
        event = _read_order(raw_event)
        if event.terms.maker is not None and event.terms.maker.ladder_id == ladder_id:
            group.append((event, body["capital_lease_id"]))
    return tuple(group)


def _order_time(db, scope, order_id, kinds, before_seq):
    marks = ",".join("?" for _ in kinds)
    row = db.execute(
        "SELECT ts_committed FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
        "AND json_extract(payload_json,'$.order_event.order_id')=? "
        f"AND json_extract(payload_json,'$.order_event.kind') IN ({marks}) AND seq<? ORDER BY seq LIMIT 1",
        (*scope, order_id, *kinds, before_seq),
    ).fetchone()
    return row[0] if row is not None else None


def _maker_cancel_due(db, scope, attempt, timestamp, before_seq):
    working = _order_time(db, scope, attempt.order_id, ("WORKING",), before_seq)
    if working is None:
        return False
    return parse_ts(timestamp) >= parse_ts(working) + timedelta(milliseconds=attempt.terms.maker.min_quote_lifetime_ms)


def _check_maker_replacement(db, scope, tx, timestamp, before_seq):
    event = tx.order_event
    maker = event.terms.maker
    group = _maker_group(db, scope, maker.replaces_ladder_id, before_seq)
    if not group or any(
        lease != tx.capital_lease_id or (prior.terms.base, prior.terms.quote) != (event.terms.base, event.terms.quote)
        or (prior.terms.maker.instrument_id is not None and prior.terms.maker.instrument_id != maker.instrument_id)
        for prior, lease in group
    ):
        raise AccountingInvariantError("maker replacement must use the settled ladder's account, market and lease")
    for prior, _ in group:
        closed = _order_time(db, scope, prior.order_id, ("VOID_UNSENT", "SETTLED"), before_seq)
        if closed is None or closed > timestamp:
            raise AccountingInvariantError("maker replacement waits for final settlement of every previous quote")
    if _maker_has_successor(db, scope, maker.replaces_ladder_id, before_seq, excluding=maker.ladder_id):
        raise AccountingInvariantError("maker ladder already has a successor")


def _maker_has_successor(db, scope, ladder_id, before_seq, *, excluding=""):
    return db.execute(
        "SELECT 1 FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) AND seq<? "
        "AND event_kind='RESERVE_CREATE' AND json_extract(payload_json,'$.order_event.terms.maker.replaces_ladder_id')=? "
        "AND json_extract(payload_json,'$.order_event.terms.maker.ladder_id')<>? LIMIT 1",
        (*scope, before_seq, ladder_id, excluding),
    ).fetchone() is not None


def _maker_drift_exceeds(maker, mid):
    drift = abs(Fraction(mid) / Fraction(maker.reference_mid) - 1) * 10000
    return bool(drift and drift >= Fraction(maker.cancel_drift_bps))


def _audit_maker_refresh(db, scope, tx, timestamp, before_seq):
    prefix, _, ladder_id = tx.idempotency_key.partition(":")
    if prefix != "maker-refresh" or tx.postings or tx.order_event is not None:
        raise AccountingInvariantError("invalid maker refresh trigger")
    row = db.execute(
        "SELECT payload,ts_recv FROM observed_venue_events WHERE (environment,venue_id,account_id)=(?,?,?) "
        "AND obs_event_id=? AND event_kind=?", (*scope, tx.idempotency_key, MAKER_REFRESH_TRIGGERED),
    ).fetchone()
    group = _maker_group(db, scope, ladder_id, before_seq)
    if row is None or not group:
        raise AccountingInvariantError("maker refresh requires recorded market evidence and a prior ladder")
    event = group[0][0]
    maker = event.terms.maker
    body = json.loads(row[0])
    admission = _order_time(db, scope, event.order_id, ("ADMIT",), before_seq)
    mid = Decimal(body["mid"])
    if (maker.reference_mid is None or body["ladder_id"] != ladder_id or body["instrument_id"] != maker.instrument_id
            or body["available_at"] != row[1] or not admission <= row[1] <= timestamp
            or not mid.is_finite() or mid <= 0 or not _maker_drift_exceeds(maker, mid)):
        raise AccountingInvariantError("maker refresh evidence does not meet the admitted drift threshold")



def _require_arbitrage_recovery(primary, recovery, terms, at):
    if (primary is None or recovery is None or primary.grant.pool_id != "arb-primary"
            or recovery.grant.pool_id != "arb-recovery"
            or primary.grant.owner_strategy != recovery.grant.owner_strategy
            or not recovery.usable_at(at)
            or recovery.grant.expires_at < at + timedelta(seconds=terms.max_unhedged_seconds)):
        raise ValueError("arbitrage recovery lease must cover the unhedged deadline")


def _arbitrage_keys(attempt_id):
    validate_lease_id(attempt_id)
    return tuple(f"admit:arb:{attempt_id}:{index}" for index in range(6))


def _unwind_ids(terms):
    return tuple(
        f"arb-unwind:{terms.attempt_id}:{terms.leg_index}:{index}"
        for index in range(1, MAX_ARBITRAGE_UNWIND_ATTEMPTS + 1)
    )


def _route_order_ids(db, group, before_seq):
    for scope, event, _, _ in group:
        scope_key = _scope(scope)
        yield scope_key, event.order_id
        for order_id in _unwind_ids(event.terms.arbitrage):
            row = db.execute(
                "SELECT 1 FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
                "AND idempotency_key=? AND seq<?", (*scope_key, "admit:" + order_id, before_seq),
            ).fetchone()
            if row:
                yield scope_key, order_id


def _order_fill_rows(db, scope_key, order_id, before_seq=2**63 - 1):
    return db.execute(
        "SELECT seq,ts_committed,payload_json FROM ledger_transactions WHERE "
        "(environment,venue_id,account_id)=(?,?,?) AND json_extract(payload_json,'$.order_event.order_id')=? "
        "AND event_kind='FILL' AND seq<?", (*scope_key, order_id, before_seq),
    )
