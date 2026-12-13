"""Transaction, unwind, settlement, and reconciliation audit helpers."""

import json
from dataclasses import asdict, replace
from fractions import Fraction

from ...domain.accounting.arbitrage_exposure import (
    ArbitrageFillDelta,
    measure_arbitrage_exposure,
)
from ...domain.accounting.capital import (
    LEASE_PREFIX,
    StrategyStop,
)
from ...domain.accounting.cash_fx import CashFXEvent
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    AccountingTransaction,
    FinancialEnvironment,
    JournalPosting,
    LedgerAccount,
    LedgerScope,
)
from ...domain.accounting.investment_income import IncomeEvent
from ...domain.accounting.lot_projection import LotEvent
from ...domain.accounting.order_attempt import (
    MAKER_REFRESH_TRIGGERED,
    OrderEventKind,
    OrderLifecycle,
    ParentSettlement,
    apply_order_event,
    require_parent_settlement,
)
from ...domain.accounting.reconciliation import (
    EXTERNAL_ACCOUNT_CHANGE,
    RECONCILIATION_RESOLUTION,
    validate_external_account_change,
)
from ...domain.accounting.sale_proceeds import (
    is_sale_proceeds,
    release_sale_proceeds,
    sale_proceeds_account,
    validate_sale_proceeds,
)
from ...domain.accounting.settlement_buy import ContingentBuyPlan
from ...domain.execution.workflows import BarrierTrigger
from ...domain.instruments.lot_math import (
    ceil_fraction,
    floor_fraction,
)
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import (
    iso,
    parse_ts,
)
from ...domain.spot_risk import SpotAdmissionRisk
from .barrier_triggers import trigger_payload
from .capital_leases import (
    capital_account,
    lease_payload,
    load_lease,
    read_lease_event,
)
from .cash_fx import validate_fx_command, validate_fx_history
from .investment_income import validate_income_command, validate_income_history
from .portfolio_mandates import (
    MandateRegistration,
    validate_mandated_admission,
    validate_registration_command,
    validate_registration_history,
)
from .reconciliation_resolutions import resolution_transaction
from .settlement_buys import contingent_payload
from .store_contracts import (
    ArbitrageRecoverySlot,
    ProposalAdmissionCommand,
    StaleAdmissionError,
    _account_key,
    _digest,
    _encode,
    _portfolio_revision_body,
    _read_portfolio_revisions,
    _scope,
    _scope_seq,
)
from .store_order_audits import (
    _arbitrage_keys,
    _audit_maker_refresh,
    _check_maker_replacement,
    _lot_body,
    _lot_from_body,
    _maker_cancel_due,
    _order_body,
    _order_fill_rows,
    _previous_attempt,
    _read_order,
    _record_break,
    _route_order_ids,
    _unwind_ids,
)
from .store_schema import (
    _lock_evidence_rows,  # noqa: F401
    _migrate_transaction_class,  # noqa: F401
)
from .strategy_stops import strategy_stop_payload


def _recovery_is_encumbered(db, environment, lease_id, at):
    orders = db.execute(
        "SELECT venue_id,account_id,json_extract(payload_json,'$.order_event.order_id') FROM ledger_transactions "
        "WHERE environment=? AND event_kind='RESERVE_CREATE' "
        "AND json_extract(payload_json,'$.order_event.terms.arbitrage.recovery_lease_id')=?",
        (environment, lease_id),
    )
    attempts = [_previous_attempt(db, (environment, venue, account), order_id) for venue, account, order_id in orders]
    if any(row.lifecycle != OrderLifecycle.CLOSED for row in attempts):
        return True
    if not any(row.filled_quanta for row in attempts):
        return False
    terms = attempts[0].terms.arbitrage
    if terms.reporting_asset is None:
        return True
    group = _arbitrage_launch_group(db, FinancialEnvironment(environment), _arbitrage_keys(terms.attempt_id))
    if iso(at) < _route_latest_fact(db, group):
        return True
    if any(_previous_attempt(db, scope, order_id).lifecycle != OrderLifecycle.CLOSED
           for scope, order_id in _route_order_ids(db, group, 2**63 - 1)):
        return True
    return bool(_route_exposure(db, group, at, 2**63 - 1).notional_quote)


def _net_acquired_base(db, scope_key, order):
    base = order.terms.base
    return sum(
        int(quanta)
        for _, _, payload in _order_fill_rows(db, scope_key, order.order_id)
        for asset, account, key, _, quanta in json.loads(payload)["postings"]
        if asset == base.asset and account in ("ASSET_AVAILABLE", "CLEARING_UNSETTLED") and not key.startswith("rebate:")
    )


def _scope_matched_fractions(primaries):
    ratios = {}
    for scope, order in primaries:
        fraction = Fraction(order.filled_quanta, order.requested_quanta)
        ratios[scope] = min(ratios.get(scope, Fraction(1)), fraction)
    return ratios


def _remaining_unwind_base(db, scope_key, primary, matched, attempts):
    reverse_buy = primary.terms.side == "SELL"
    surplus = primary.filled_quanta - int(primary.requested_quanta * matched)
    if not reverse_buy:
        surplus = min(surplus, _net_acquired_base(db, scope_key, primary))
    reversed_base = sum(_net_acquired_base(db, scope_key, order) if reverse_buy else order.filled_quanta
                        for order in attempts)
    return min(max(0, surplus - reversed_base), primary.terms.arbitrage.recovery_qty_quanta)


def _recovery_slot(db, scope, primary, matched, at):
    scope_key = _scope(scope)
    terms = primary.terms.arbitrage
    ids = _unwind_ids(terms)
    attempts = [row for order_id in ids if (row := _previous_attempt(db, scope_key, order_id)) is not None]
    remaining = _remaining_unwind_base(db, scope_key, primary, matched, attempts)
    lease = load_lease(db, scope_key, terms.recovery_lease_id)
    status = "READY"
    if any(order.lifecycle != OrderLifecycle.CLOSED for order in attempts):
        status = "WAITING_UNWIND_SETTLEMENT"
    elif not remaining:
        status = "NO_EXCESS_FILL"
    elif len(attempts) >= len(ids):
        status = "UNWIND_RETRIES_EXHAUSTED"
    elif lease is None or not lease.usable_at(at):
        status = "RECOVERY_LEASE_UNAVAILABLE"
    reserves = _hold_balances(db, scope_key, LEASE_PREFIX + terms.recovery_lease_id)
    return ArbitrageRecoverySlot(
        scope, primary, _scope_seq(db, scope_key), ids[len(attempts)] if status == "READY" else None,
        remaining, tuple((row.scale, qty) for row, qty in reserves.items() if qty), status,
    )


def _route_latest_fact(db, group):
    clocks = []
    for scope_key, order_id in _route_order_ids(db, group, 2**63 - 1):
        row = db.execute(
            "SELECT MAX(ts_committed) FROM ledger_transactions WHERE "
            "(environment,venue_id,account_id)=(?,?,?) AND json_extract(payload_json,'$.order_event.order_id')=?",
            (*scope_key, order_id),
        ).fetchone()
        clocks.append(row[0])
    scope, event, _, _ = group[0]
    row = db.execute(
        "SELECT ts_committed FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) AND idempotency_key=?",
        (*_scope(scope), "arb-risk:" + event.terms.arbitrage.attempt_id),
    ).fetchone()
    if row is not None:
        clocks.append(row[0])
    return max(clocks)


def _fill_cashflows(postings):
    for asset, account, key, exponent, quanta in postings:
        if account in ("RESERVATION_HOLD", "ASSET_AVAILABLE", "CLEARING_UNSETTLED") and not key.startswith("rebate:"):
            yield asset, Fraction(int(quanta), 10**exponent)


def _route_exposure(db, group, at, before_seq):
    terms = group[0][1].terms.arbitrage
    if terms.reporting_asset is None:
        raise ValueError("arbitrage route has no pinned reporting marks")
    fills = []
    for scope_key, order_id in _route_order_ids(db, group, before_seq):
        rows = _order_fill_rows(db, scope_key, order_id, before_seq)
        for sequence, timestamp, payload in rows:
            changes = _fill_cashflows(json.loads(payload)["postings"])
            fills.append((sequence, ArbitrageFillDelta(parse_ts(timestamp), scope_key, tuple(changes))))
    ordered = (row[1] for row in sorted(fills, key=lambda row: row[0]))
    return measure_arbitrage_exposure(
        ordered, at=at, reporting_asset=terms.reporting_asset,
        marks={asset: Fraction(mark) for asset, mark in terms.reporting_marks}, max_seconds=terms.max_unhedged_seconds,
        max_notional=Fraction(terms.max_unhedged_notional_quote),
    )


def _breach_payload(attempt_id, breach):
    return _encode({"attempt_id": attempt_id, "reason": breach.reason, "due_at": iso(breach.due_at),
                    "notional_quote": str(breach.notional_quote)}).encode("ascii")


def _record_unresolved_unwind(db, group, snapshot, at):
    if snapshot.status != "OPEN_EXPOSURE":
        return ()
    active = {_scope(slot.scope) for slot in snapshot.slots
              if slot.status in ("READY", "WAITING_UNWIND_SETTLEMENT")}
    _, event, _, _ = group[0]
    attempt_id = event.terms.arbitrage.attempt_id
    event_id = "arb-unresolved:" + attempt_id
    escalated = []
    for scope in snapshot.exposure.open_scopes:
        if scope in active:
            continue
        row = db.execute(
            "SELECT 1 FROM reconciliation_breaks WHERE (environment,venue_id,account_id)=(?,?,?) AND "
            "obs_event_id=? AND reason_code='ARBITRAGE_UNWIND_UNRESOLVED'", (*scope, event_id),
        ).fetchone()
        if row is None:
            evidence = _encode({
                "attempt_id": attempt_id, "notional_quote": str(snapshot.exposure.notional_quote),
                "slots": [[slot.primary.terms.arbitrage.leg_index, slot.status]
                          for slot in snapshot.slots if _scope(slot.scope) == scope],
            }).encode("ascii")
            _record_break(db, scope, iso(at), "ARBITRAGE_UNWIND_UNRESOLVED", event_id, evidence)
        escalated.append(scope)
    return tuple(escalated)


def _validate_unwind_command(command, snapshot, slot):
    tx = command.transaction
    if (type(command) is not ProposalAdmissionCommand or command.expected_ledger_seq != slot.scope_seq
            or (tx.scope, tx.origin_frame_id, tx.decision_id) != (slot.scope, snapshot.frame_id, snapshot.decision_id)):
        raise StaleAdmissionError("arbitrage unwind does not match scoped route advice")
    _validate_unwind_effect(tx, slot.primary, slot.remaining_base_quanta)


def _validate_unwind_effect(tx, primary, remaining):
    event = tx.order_event
    parent, terms = primary.terms, event.terms
    if (event.kind != OrderEventKind.ADMIT or tx.capital_lease_id != parent.arbitrage.recovery_lease_id
            or terms.arbitrage != parent.arbitrage or terms.side == parent.side
            or (terms.base, terms.quote) != (parent.base, parent.quote)
            or not 0 < event.quantity_quanta <= remaining):
        raise ValueError("arbitrage unwind must reverse a confirmed excess fill from reserved capital")
    limit = parent.arbitrage.recovery_limit_price
    if (terms.side == "BUY" and terms.limit_price > limit) or (terms.side == "SELL" and terms.limit_price < limit):
        raise ValueError("arbitrage unwind cannot exceed the reserved price bound")


def _audit_arbitrage_launch(tx, timestamp, prior_order):
    event = tx.order_event
    if event is None or event.kind != OrderEventKind.BEGIN_SEND or prior_order is None:
        return
    terms = prior_order.terms.arbitrage
    if terms is not None and (
        tx.idempotency_key != "arb-launch:" + event.order_id
        or (not event.order_id.startswith("arb-unwind:") and timestamp > iso(terms.observed_through))
    ):
        raise AccountingInvariantError("arbitrage send is outside coordinated route launch")


def _audit_maker_lifecycle(db, scope, tx, timestamp, before_seq, prior_order):
    if tx.event_kind == MAKER_REFRESH_TRIGGERED:
        _audit_maker_refresh(db, scope, tx, timestamp, before_seq)
    event = tx.order_event
    if event is None:
        return
    if event.kind == OrderEventKind.ADMIT and event.terms.maker is not None and event.terms.maker.replaces_ladder_id:
        _check_maker_replacement(db, scope, tx, timestamp, before_seq)
    if event.kind == OrderEventKind.BEGIN_CANCEL and tx.idempotency_key.startswith("maker-cancel:"):
        if (prior_order is None or prior_order.terms.maker is None
                or not _maker_cancel_due(db, scope, prior_order, timestamp, before_seq)):
            raise AccountingInvariantError("maker cancellation precedes confirmed quote lifetime")


def _settlement_record(db, scope, order_id):
    return db.execute(
        "SELECT tx_sha256,ts_committed FROM ledger_transactions "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND json_extract(payload_json,'$.order_event.order_id')=? "
        "AND json_extract(payload_json,'$.order_event.kind')='SETTLED' ORDER BY seq DESC LIMIT 1",
        (*scope, order_id),
    ).fetchone()


def _parent_payload(tx):
    return {"parent_settlements": [asdict(parent) for parent in tx.parent_settlements]} if tx.parent_settlements else {}


def _release_settled_sale(db, scope, tx):
    event = tx.order_event
    if event is None or event.kind != OrderEventKind.SETTLED or any(is_sale_proceeds(p.account) for p in tx.postings):
        return tx
    attempt = _previous_attempt(db, scope, event.order_id)
    account = sale_proceeds_account(attempt.terms, event.order_id) if attempt is not None else None
    if account is None:
        return tx
    # The admitted fills remain available to a replay after the balance has already been cleared.
    credits = db.execute(
        "SELECT p.delta_quanta FROM ledger_transactions t JOIN ledger_postings p ON p.tx_seq=t.seq "
        "WHERE (t.environment,t.venue_id,t.account_id)=(?,?,?) AND json_extract(t.payload_json,'$.order_event.order_id')=? "
        "AND json_extract(t.payload_json,'$.order_event.kind')='FILL' "
        "AND (p.asset,p.account_class,p.sub_key)=(?,?,?)",
        (*scope, event.order_id, *_account_key(account)),
    )
    amount = sum(int(delta) for (delta,) in credits)
    return replace(tx, postings=tx.postings + release_sale_proceeds(account, amount))


def _check_parent(tx, parent, state, settlement, timestamp):
    try:
        if settlement is None or timestamp < settlement[1]:
            raise ValueError("parent settlement is unavailable at child admission")
        require_parent_settlement(tx.order_event, parent, state, settlement[0])
    except ValueError as error:
        raise AccountingInvariantError(str(error)) from error


def _hold_balances(db, scope, order_id):
    rows = db.execute(
        "SELECT b.asset,s.atomic_exponent,b.balance_quanta FROM ledger_balances b JOIN asset_scales s USING(asset) "
        "WHERE (b.environment,b.venue_id,b.account_id)=(?,?,?) AND b.account_class='RESERVATION_HOLD' AND b.sub_key=?",
        (*scope, order_id),
    )
    return {LedgerAccount(AssetScaleSpec(asset, exp), AccountClass.RESERVATION_HOLD, order_id): int(q)
            for asset, exp, q in rows}


def _validate_order_postings(tx, prior, tracked, attempt=None):
    event = tx.order_event
    validate_sale_proceeds(tx, prior, attempt)
    holds = [p for p in tx.postings if p.account.account_class == AccountClass.RESERVATION_HOLD
             and not capital_account(p.account)]
    if event is None:
        if any(p.account.sub_key in tracked for p in holds):
            raise AccountingInvariantError("tracked order holds require an order event")
        return
    if any(p.account.sub_key != event.order_id for p in holds):
        raise AccountingInvariantError("order effect touches a different order's reserve")
    if event.kind == OrderEventKind.FILL:
        if not holds or any(p.delta_quanta > 0 for p in holds):
            raise AccountingInvariantError("fill requires spend from existing reservation")
        _validate_spot_fill(tx, attempt)
    elif event.kind in (OrderEventKind.ADMIT, OrderEventKind.SETTLED, OrderEventKind.VOID_UNSENT):
        _validate_reserve_effect(tx, prior, holds)
    elif tx.postings or tx.lot_events:
        raise AccountingInvariantError("lifecycle evidence alone cannot move money or lots")


def _validate_spot_fill(tx, previous):
    if previous is None:
        raise AccountingInvariantError("fill requires an admitted spot attempt")
    terms = previous.terms
    buy = terms.side == "BUY"
    clearing = [p for p in tx.postings if p.account.account_class == AccountClass.CLEARING_EXCHANGE_SWAP]
    by_scale = {p.account.scale: p.delta_quanta for p in clearing}
    if len(clearing) != 2 or set(by_scale) != {terms.base, terms.quote}:
        raise AccountingInvariantError("spot fill must clear exactly the admitted base and quote")
    base_delta, quote_delta = by_scale[terms.base], by_scale[terms.quote]
    if base_delta != tx.order_event.quantity_quanta * (-1 if buy else 1) or quote_delta * (-1 if buy else 1) >= 0:
        raise AccountingInvariantError("spot fill economics disagree with side or fill quantity")
    if terms.limit_price is not None:
        quote_bound = (Fraction(terms.base.amount(abs(base_delta))) * Fraction(terms.limit_price)
                       * 10**terms.quote.atomic_exponent)
        if (buy and quote_delta > ceil_fraction(quote_bound)) or (not buy and -quote_delta < floor_fraction(quote_bound)):
            raise AccountingInvariantError("observed spot fill crossed the admitted limit")


def _validate_reserve_effect(tx, prior, holds):
    event = tx.order_event
    if tx.lot_events or any(not is_sale_proceeds(p.account) and p.account.account_class not in (
        AccountClass.RESERVATION_HOLD, AccountClass.ASSET_AVAILABLE,
    ) for p in tx.postings):
        raise AccountingInvariantError("reservation admits and releases require available and hold accounts only")
    if event.kind == OrderEventKind.ADMIT:
        if event.order_id.startswith(LEASE_PREFIX) or not holds or any(p.delta_quanta <= 0 for p in holds):
            raise AccountingInvariantError("admission requires a positive reservation")
    else:
        release = {p.account: -p.delta_quanta for p in holds}
        original = {a: q for a, q in prior.items()
                    if a.account_class == AccountClass.RESERVATION_HOLD and a.sub_key == event.order_id and q}
        if len(release) != len(holds) or release != original:
            raise AccountingInvariantError("settlement must release exactly the residual reservations")


def _checked_order(previous, event):
    try:
        return apply_order_event(previous, event)
    except ValueError as error:
        raise AccountingInvariantError(str(error)) from error


def _audit_portfolio_revisions(body, tx, risk, command, observation):
    if "portfolio_scope_revisions" not in body:
        return ()
    revisions = _read_portfolio_revisions(body["portfolio_scope_revisions"])
    if command != "PROPOSAL_ADMISSION" or observation is not None:
        raise ValueError("portfolio revision vector requires proposal admission")
    ProposalAdmissionCommand(tx, dict(revisions).get(tx.scope), risk, revisions)
    return revisions


def _audit_transaction(db, row, expected_seq, previous_hash):
    (seq, env, venue, owner, key, decision, frame, command, kind, committed_at, payload,
     payload_hash, previous, tx_hash) = row
    if (seq != expected_seq or previous != previous_hash or _digest(payload) != payload_hash
            or tx_hash != _digest(_encode([seq, committed_at, payload_hash, previous]))):
        raise ValueError("financial transaction hash chain mismatch")
    body = json.loads(payload)
    postings = list(db.execute(
        "SELECT p.asset,p.account_class,p.sub_key,s.atomic_exponent,p.delta_quanta "
        "FROM ledger_postings p JOIN asset_scales s ON s.asset=p.asset WHERE p.tx_seq=? ORDER BY p.idx",
        (seq,),
    ))
    observation = body["observation"]
    order = _read_order(body["order_event"]) if "order_event" in body else None
    risk = SpotAdmissionRisk.from_body(body["spot_risk"]) if "spot_risk" in body else None
    lease = read_lease_event(body.get("lease_event"))
    stop = StrategyStop(**body["strategy_stop"]) if "strategy_stop" in body else None
    trigger = BarrierTrigger.from_body(body["barrier_trigger"]) if "barrier_trigger" in body else None
    contingent_buy = ContingentBuyPlan.from_body(body["contingent_buy"]) if "contingent_buy" in body else None
    if any(item is not None for item in (stop, trigger, contingent_buy)) and (command != "OBSERVED_FACT" or observation is not None):
        raise ValueError("strategy stops, barrier triggers and buy plans require local administrative commands")
    events = []
    for idx, lot_id, raw in db.execute(
        "SELECT lot_event_idx,lot_id,event_json FROM ledger_lot_events WHERE tx_seq=? ORDER BY lot_event_idx", (seq,),
    ):
        event = _lot_from_body(json.loads(raw), LotEvent)
        if idx != len(events) or lot_id != event.identity.lot_id or raw != _encode(_lot_body(event)):
            raise ValueError("financial lot event identity or sequence mismatch")
        events.append(event)
    if observation is not None:
        event_id, observed_hash = observation
        if db.execute(
            "SELECT payload_sha256 FROM observed_venue_events WHERE "
            "(environment,venue_id,account_id,obs_event_id,idempotency_key)=(?,?,?,?,?)",
            (env, venue, owner, event_id, key),
        ).fetchone() != (observed_hash,):
            raise ValueError("financial transaction references missing observation")
    tx = AccountingTransaction(
        LedgerScope(FinancialEnvironment(env), venue, owner), key, kind,
        tuple(JournalPosting(LedgerAccount(AssetScaleSpec(asset, exponent), AccountClass(cls), sub), int(delta))
              for asset, cls, sub, exponent, delta in postings),
        decision, frame, tuple(events), order, lease, body.get("capital_lease_id"),
        tuple(ParentSettlement(**receipt) for receipt in body.get("parent_settlements", ())),
        stop, trigger, contingent_buy,
        CashFXEvent.from_body(body["fx_event"]) if "fx_event" in body else None,
        IncomeEvent.from_body(body["income_event"]) if "income_event" in body else None,
    )
    validate_fx_command(tx, command, observation)
    validate_fx_history(db, tx, committed_at, seq)
    validate_income_command(tx, command, observation)
    validate_income_history(db, tx, committed_at, seq)
    revisions = _audit_portfolio_revisions(body, tx, risk, command, observation)
    registration = MandateRegistration.from_body(body["portfolio_mandate"]) if "portfolio_mandate" in body else None
    validate_registration_command(tx, registration, command, observation)
    validate_registration_history(db, registration, committed_at, seq)
    validate_mandated_admission(db, tx, risk, revisions, committed_at, seq)
    resolution = _audit_reconciliation_resolution(db, tx, body, committed_at, seq, command, observation)
    if kind == EXTERNAL_ACCOUNT_CHANGE and db.execute(
        "SELECT 1 FROM reconciliation_breaks WHERE (environment,venue_id,account_id,obs_event_id,payload_sha256)=(?,?,?,?,?) "
        "AND reason_code=?",
        (env, venue, owner, observation[0], observation[1], EXTERNAL_ACCOUNT_CHANGE),
    ).fetchone() is None:
        raise ValueError("financial external change is missing its reconciliation break")
    expected = _encode({
        "schema": "simulated-transaction/1", "scope": [env, venue, owner], "idempotency_key": key,
        "decision_id": decision, "origin_frame_id": frame, "command_class": command, "event_kind": kind,
        "observation": observation, "postings": postings,
        **({"lot_events": [_lot_body(event) for event in events]} if events else {}),
        **({"order_event": _order_body(order)} if order is not None else {}),
        **lease_payload(tx),
        **_parent_payload(tx),
        **strategy_stop_payload(tx),
        **trigger_payload(tx),
        **contingent_payload(tx),
        **({"fx_event": tx.fx_event.body()} if tx.fx_event is not None else {}),
        **({"income_event": tx.income_event.body()} if tx.income_event is not None else {}),
        **({"portfolio_mandate": registration.body()} if registration is not None else {}),
        **resolution,
        **({"spot_risk": risk.body()} if risk is not None else {}),
        **({"portfolio_scope_revisions": _portfolio_revision_body(revisions)} if revisions else {}),
    })
    if expected != payload:
        raise ValueError("financial transaction rows disagree with committed payload")
    return tx, risk, revisions


def _audit_reconciliation_resolution(db, tx, body, timestamp, seq, classification, observation):
    if tx.event_kind != RECONCILIATION_RESOLUTION:
        if classification not in ("PROPOSAL_ADMISSION", "OBSERVED_FACT"):
            raise ValueError("unsupported command class for a financial transaction")
        validate_external_account_change(tx, observation[0] if observation else None)
        return {}
    if classification != RECONCILIATION_RESOLUTION or observation is not None:
        raise ValueError("signed reconciliation requires a local administrative transaction")
    envelope = body.get("reconciliation_resolution")
    expected = resolution_transaction(db, tx.scope, _scope(tx.scope), envelope, timestamp, before_seq=seq)
    if expected != tx:
        raise ValueError("recorded reconciliation postings differ from the signed resolution")
    return {"reconciliation_resolution": envelope}


def _arbitrage_launch_group(db, environment, keys, before_seq=2**63 - 1):
    rows = db.execute(
        "SELECT venue_id,account_id,payload_json,decision_id,ts_committed FROM ledger_transactions "
        "WHERE environment=? AND idempotency_key IN (?,?,?,?,?,?) AND seq<? ORDER BY seq", (environment.value, *keys, before_seq),
    )
    group = []
    for venue, account, raw, decision, timestamp in rows:
        body = json.loads(raw)
        raw_event = body.get("order_event")
        if raw_event is None or raw_event["kind"] != "ADMIT":
            continue
        event = _read_order(raw_event)
        if event.terms.arbitrage is not None:
            group.append((LedgerScope(environment, venue, account), event, decision, timestamp))
    if not 2 <= len(group) <= 6 or any(
        row[2] != group[0][2] or row[1].terms.arbitrage.leg_index != i for i, row in enumerate(group)
    ):
        raise ValueError("arbitrage launch requires a single admitted route")
    return group
