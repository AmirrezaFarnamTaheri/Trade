"""Transactional, idempotent SQLite journal for simulated financial state."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from ...domain.accounting.arbitrage_exposure import (
    ARBITRAGE_HEDGE_BREACH,
    ArbitrageExposure,
    ArbitrageFillDelta,
    measure_arbitrage_exposure,
)
from ...domain.accounting.capital import (
    LEASE_PREFIX,
    STRATEGY_STOP,
    CapitalLease,
    LeaseEventKind,
    LeaseState,
    StrategyStop,
    validate_lease_id,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    AccountingTransaction,
    DoubleEntryLedger,
    FinancialEnvironment,
    JournalPosting,
    LedgerAccount,
    LedgerScope,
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
    OrderAttempt,
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
    ParentSettlement,
    SpotOrderTerms,
    apply_order_event,
    maker_order_ids,
    require_parent_settlement,
)
from ...domain.accounting.reconciliation import (
    EXTERNAL_ACCOUNT_CHANGE,
    RECONCILIATION_RESOLUTION,
    external_account_postings,
    reconciliation_key,
    validate_external_account_change,
)
from ...domain.accounting.sale_proceeds import (
    is_sale_proceeds,
    release_sale_proceeds,
    sale_proceeds_account,
    validate_sale_proceeds,
)
from ...domain.accounting.settlement_buy import CONTINGENT_BUY_PLAN, ContingentBuyPlan
from ...domain.execution.workflows import (
    PROTECTIVE_BARRIER_TRIGGER,
    BarrierSpec,
    BarrierTrigger,
    epoch_ns,
)
from ...domain.instruments.lot_math import ceil_fraction, floor_fraction
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import iso, now_utc, parse_ts
from ...domain.spot_risk import SpotAdmissionRisk, SpotRiskDenied
from ..sqlite_migrations import enable_wal, execute_schema
from .barrier_triggers import (
    load_trigger,
    trigger_payload,
    verify_no_protective_transfer,
    verify_trigger,
    verify_triggered_exit,
)
from .capital_leases import (
    capital_account,
    check_lease_effect,
    check_lease_send,
    funding_lease,
    lease_payload,
    linked_orders,
    load_lease,
    read_lease_event,
    return_order_residual,
)
from .protective_exits import (
    other_lot_reductions,
    protective_fill_lot_event,
    verify_lot_has_no_unsettled_exit,
    verify_protective_admission,
    verify_protective_fill,
)
from .reconciliation_resolutions import (
    PendingReconciliation,
    has_open_break,
    pending_reconciliations,
    resolution_transaction,
    validate_reconciliation_postings,
)
from .settlement_buys import (
    FundedSale,
    contingent_payload,
    funded_sales,
    load_contingent_buy,
    pending_buy_keys,
    validate_contingent_admission,
    validate_queued_buy,
)
from .strategy_stops import (
    check_entry_grant,
    close_retired_entry,
    entry_grant,
    entry_leases,
    retired_entry_action,
    revoke_entry_lease,
    strategy_stop_for,
    strategy_stop_payload,
)

_GENESIS = "0" * 64
_TRANSACTION_TABLE = """
CREATE TABLE {name} (
    seq INTEGER PRIMARY KEY, environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL, decision_id TEXT, origin_frame_id TEXT,
    command_class TEXT NOT NULL CHECK (command_class IN ('PROPOSAL_ADMISSION', 'OBSERVED_FACT', 'RECONCILIATION_RESOLUTION')),
    event_kind TEXT NOT NULL, ts_committed TEXT NOT NULL, payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL, prev_tx_sha256 TEXT NOT NULL, tx_sha256 TEXT NOT NULL UNIQUE,
    UNIQUE (environment, venue_id, account_id, idempotency_key)
);
"""
_TX_DECISION_INDEX = "CREATE INDEX idx_ledger_tx_decision ON ledger_transactions(decision_id);"
_SCHEMA = """
CREATE TABLE asset_scales (
    asset TEXT PRIMARY KEY,
    atomic_exponent INTEGER NOT NULL CHECK (atomic_exponent >= 0)
);
CREATE TABLE observed_venue_events (
    environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    obs_event_id TEXT NOT NULL, idempotency_key TEXT NOT NULL, event_kind TEXT NOT NULL, origin_frame_id TEXT,
    ts_recv TEXT NOT NULL, payload BLOB NOT NULL, payload_sha256 TEXT NOT NULL,
    PRIMARY KEY (environment, venue_id, account_id, obs_event_id)
);
""" + _TRANSACTION_TABLE.format(name="ledger_transactions") + _TX_DECISION_INDEX + """
CREATE TABLE ledger_postings (
    tx_seq INTEGER NOT NULL REFERENCES ledger_transactions(seq),
    idx INTEGER NOT NULL, asset TEXT NOT NULL REFERENCES asset_scales(asset),
    account_class TEXT NOT NULL, sub_key TEXT NOT NULL, delta_quanta TEXT NOT NULL,
    PRIMARY KEY (tx_seq, idx)
);
CREATE TABLE ledger_balances (
    environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    asset TEXT NOT NULL REFERENCES asset_scales(asset), account_class TEXT NOT NULL,
    sub_key TEXT NOT NULL, balance_quanta TEXT NOT NULL,
    PRIMARY KEY (environment, venue_id, account_id, asset, account_class, sub_key)
);
CREATE TABLE reconciliation_breaks (
    seq INTEGER PRIMARY KEY, environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    detected_at TEXT NOT NULL, reason_code TEXT NOT NULL, obs_event_id TEXT,
    payload_sha256 TEXT NOT NULL, evidence BLOB NOT NULL
);
CREATE UNIQUE INDEX idx_reconciliation_event ON reconciliation_breaks(
    environment, venue_id, account_id, reason_code, coalesce(obs_event_id, ''), payload_sha256
);
PRAGMA user_version=1;
"""
_IMMUTABLE = ("asset_scales", "observed_venue_events", "ledger_transactions", "ledger_postings", "reconciliation_breaks")
_LOT_SCHEMA = """
CREATE TABLE ledger_lot_events (
    tx_seq INTEGER NOT NULL REFERENCES ledger_transactions(seq),
    lot_event_idx INTEGER NOT NULL, lot_id TEXT NOT NULL, event_json TEXT NOT NULL,
    PRIMARY KEY (tx_seq, lot_event_idx)
);
CREATE TRIGGER immutable_lot_event_update BEFORE UPDATE ON ledger_lot_events
    BEGIN SELECT RAISE(ABORT, 'immutable lot event'); END;
CREATE TRIGGER immutable_lot_event_delete BEFORE DELETE ON ledger_lot_events
    BEGIN SELECT RAISE(ABORT, 'immutable lot event'); END;
CREATE TABLE thesis_lots_projection (
    environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    lot_id TEXT NOT NULL, holding_asset TEXT NOT NULL, lot_json TEXT NOT NULL,
    PRIMARY KEY (environment, venue_id, account_id, lot_id)
);
CREATE INDEX idx_thesis_lots_asset ON thesis_lots_projection(environment, venue_id, account_id, holding_asset);
PRAGMA user_version=2;
"""
_OWNED = {
    AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD, AccountClass.CLEARING_UNSETTLED,
}
_ORDER_INDEX = """
CREATE INDEX idx_ledger_order_history ON ledger_transactions(
    environment,venue_id,account_id,json_extract(payload_json,'$.order_event.order_id'),seq
);
"""


class IdempotencyConflictError(ValueError):
    """The same economic event key was reused with different contents."""


class AdmissionsFrozenError(ValueError):
    """An unresolved reconciliation break blocks financial admissions."""


class StaleAdmissionError(ValueError):
    """A scoped account changed since the originating decision."""


@dataclass(frozen=True, slots=True)
class ProposalAdmissionCommand:
    transaction: AccountingTransaction
    expected_ledger_seq: int
    spot_risk: SpotAdmissionRisk | None = None

    def __post_init__(self):
        if (type(self.transaction) is not AccountingTransaction or not self.transaction.origin_frame_id
                or type(self.expected_ledger_seq) is not int or self.expected_ledger_seq < 0):
            raise ValueError("a proposal requires an originating frame and scoped ledger sequence")
        if self.spot_risk is not None and (type(self.spot_risk) is not SpotAdmissionRisk
                or self.transaction.order_event is None or self.transaction.order_event.kind != OrderEventKind.ADMIT):
            raise ValueError("only order admissions accept spot risk parameters")


def _arbitrage_admission_contract(commands):
    if type(commands) is not tuple or not commands or len(commands) > 18:
        raise ValueError("arbitrage admission requires a bounded atomic route")
    scope_sequences, leases, orders = {}, {}, []
    frame, decision, environment = None, None, None
    for command in commands:
        if type(command) is not ProposalAdmissionCommand:
            raise ValueError("arbitrage admission uses proposal commands")
        tx = command.transaction
        scope = _scope(tx.scope)
        if frame is None:
            frame, decision, environment = tx.origin_frame_id, tx.decision_id, scope[0]
        if (tx.origin_frame_id, tx.decision_id, scope[0]) != (frame, decision, environment) or decision is None:
            raise ValueError("arbitrage commands must share their decision and environment")
        if scope_sequences.setdefault(scope, command.expected_ledger_seq) != command.expected_ledger_seq:
            raise ValueError("arbitrage commands must share one sequence per scope")
        if tx.lease_event is not None and tx.lease_event.kind == LeaseEventKind.GRANT:
            event = tx.lease_event
            if (scope, event.lease_id) in leases or orders:
                raise ValueError("arbitrage leases must be unique and precede the orders")
            leases[scope, event.lease_id] = event.grant
        elif tx.order_event is not None and tx.order_event.kind == OrderEventKind.ADMIT:
            orders.append((scope, tx))
        else:
            raise ValueError("arbitrage admission requires lease grants and primary orders")
    return scope_sequences, _arbitrage_lease_links(leases, orders)


def _arbitrage_lease_links(leases, orders):
    if not 2 <= len(orders) <= 6:
        raise ValueError("arbitrage needs two to six primary orders")
    first = orders[0][1].order_event.terms.arbitrage
    if first is None:
        raise ValueError("arbitrage order requires durable route terms")
    used = set()
    for index, (scope, tx) in enumerate(orders):
        event = tx.order_event
        terms = event.terms.arbitrage
        if terms is None or terms.leg_index != index or terms.attempt_id != first.attempt_id:
            raise ValueError("arbitrage orders require ordered immutable route identities")
        if (terms.route_id, terms.observed_through, terms.max_leg_skew_ms, terms.max_unhedged_seconds,
                terms.max_unhedged_notional_quote, terms.unwind_policy, terms.reporting_asset, terms.reporting_marks) != (
                first.route_id, first.observed_through, first.max_leg_skew_ms, first.max_unhedged_seconds,
                first.max_unhedged_notional_quote, first.unwind_policy, first.reporting_asset, first.reporting_marks):
            raise ValueError("arbitrage limits must agree across the route")
        if event.order_id != f"arb:{terms.attempt_id}:{index}":
            raise ValueError("arbitrage primary order has a noncanonical identity")
        primary_key, recovery_key = (scope, tx.capital_lease_id), (scope, terms.recovery_lease_id)
        primary, recovery = leases.get(primary_key), leases.get(recovery_key)
        if primary is None or recovery is None or primary.pool_id != "arb-primary" or recovery.pool_id != "arb-recovery":
            raise ValueError("each arbitrage leg needs distinct primary and recovery leases in its account")
        if (primary.engine_id, primary.owner_strategy, primary.rank) != (recovery.engine_id, recovery.owner_strategy, recovery.rank):
            raise ValueError("arbitrage primary and recovery leases must share the same owner")
        used.update((primary_key, recovery_key))
    if used != set(leases):
        raise ValueError("unreferenced arbitrage capital lease")
    return first.observed_through


def _maker_ladder_contract(commands):
    if type(commands) is not tuple or not 1 <= len(commands) <= 6:
        raise ValueError("maker admission requires one to six orders")
    group = None
    prices = {"BUY": set(), "SELL": set()}
    for index, command in enumerate(commands):
        if type(command) is not ProposalAdmissionCommand:
            raise ValueError("maker ladder requires proposal admissions")
        tx = command.transaction
        event = tx.order_event
        if event is None or event.kind != OrderEventKind.ADMIT or event.terms.maker is None:
            raise ValueError("maker ladder requires post-only order terms")
        key = _scope(tx.scope), tx.capital_lease_id, event.terms.maker, tx.origin_frame_id, tx.decision_id, command.expected_ledger_seq
        if tx.capital_lease_id is None or tx.decision_id is None or (group is not None and key != group):
            raise ValueError("maker orders must share a scope, lease and decision")
        if event.order_id != maker_order_ids(event.terms.maker.ladder_id)[index] or tx.idempotency_key != "admit:" + event.order_id:
            raise ValueError("maker order identities must be unique and canonical")
        side_prices = prices[event.terms.side]
        if event.terms.limit_price in side_prices:
            raise ValueError("maker ladder requires distinct prices on each side")
        side_prices.add(event.terms.limit_price)
        group = key
    if prices["BUY"] and prices["SELL"] and max(prices["BUY"]) >= min(prices["SELL"]):
        raise ValueError("maker ladder prices cross")
    return group[:3]


@dataclass(frozen=True, slots=True)
class ObservedFactCommand:
    transaction: AccountingTransaction
    obs_event_id: str
    payload: bytes
    ts_recv: datetime

    def __post_init__(self):
        if (type(self.transaction) is not AccountingTransaction or not isinstance(self.obs_event_id, str)
                or not self.obs_event_id or type(self.payload) is not bytes or not self.payload
                or not isinstance(self.ts_recv, datetime) or self.ts_recv.utcoffset() is None):
            raise ValueError("observed facts require event identity, raw evidence and aware receipt time")


@dataclass(frozen=True, slots=True)
class LedgerReceipt:
    seq: int
    tx_sha256: str


@dataclass(frozen=True, slots=True)
class ArbitrageRiskProgress:
    exposure: ArbitrageExposure
    breach_receipt: LedgerReceipt | None
    cancellations: tuple[LedgerReceipt, ...]
    pending_order_ids: tuple[str, ...]


MAX_ARBITRAGE_UNWIND_ATTEMPTS = 2


@dataclass(frozen=True, slots=True)
class ArbitrageRecoverySlot:
    scope: LedgerScope
    primary: OrderAttempt
    scope_seq: int
    next_order_id: str | None
    remaining_base_quanta: int
    reserves: tuple[tuple[AssetScaleSpec, int], ...]
    status: str


@dataclass(frozen=True, slots=True)
class ArbitrageRecoverySnapshot:
    frame_id: str
    decision_id: str
    exposure: ArbitrageExposure
    slots: tuple[ArbitrageRecoverySlot, ...]
    status: str


@dataclass(frozen=True, slots=True)
class MakerCancellationProgress:
    receipts: tuple[LedgerReceipt, ...]
    pending_order_ids: tuple[str, ...]

    @property
    def ready_to_replace(self):
        return not self.pending_order_ids


@dataclass(frozen=True, slots=True)
class VerifiedScope:
    head: LedgerReceipt
    scope_seq: int
    balances: tuple[tuple[LedgerAccount, int], ...]
    lots: tuple[ThesisLot, ...]
    orders: tuple[OrderAttempt, ...]
    leases: tuple[CapitalLease, ...]
    reconciliation_breaks: int
    through: datetime | None
    strategy_stops: tuple[StrategyStop, ...] = ()
    barrier_triggers: tuple[BarrierTrigger, ...] = ()
    pending_reconciliations: tuple[PendingReconciliation, ...] = ()

    @property
    def protective_lots(self):
        stops = {stop.strategy_id: stop for stop in self.strategy_stops}
        return tuple((lot, stops[lot.identity.strategy_id]) for lot in self.lots
                     if lot.open_quanta and lot.identity.strategy_id in stops)


@dataclass(frozen=True, slots=True)
class BarrierState:
    scope_seq: int
    lot: ThesisLot | None
    stop: StrategyStop | None
    trigger: BarrierTrigger | None


@dataclass(frozen=True, slots=True)
class BarrierSchedule:
    scope_seq: int
    through: datetime | None
    positions: tuple[BarrierState, ...]


@dataclass(frozen=True, slots=True)
class ContingentBuyState:
    plan: ContingentBuyPlan
    seq: int
    known_ns: int
    created_ns: int
    sales: tuple[FundedSale | None, ...]
    available: tuple[tuple[AssetScaleSpec, int], ...]
    admitted: LedgerReceipt | None


def _encode(value) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _digest(value: str) -> str:
    return sha256(value.encode("ascii")).hexdigest()


def _scope(scope: LedgerScope) -> tuple[str, str, str]:
    if type(scope) is not LedgerScope:
        raise ValueError("financial store requires simulated account scope")
    return scope.environment.value, scope.venue_id, scope.account_id


def _scope_seq(db, scope):
    return db.execute(
        "SELECT coalesce(max(seq),0) FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?)",
        scope,
    ).fetchone()[0]


def _known_ns(db, scope):
    timestamp, = db.execute("SELECT max(ts_committed) FROM ledger_transactions "
                            "WHERE (environment,venue_id,account_id)=(?,?,?)", scope).fetchone()
    return epoch_ns(parse_ts(timestamp)) if timestamp is not None else 0


def _account_key(account: LedgerAccount):
    return account.scale.asset, account.account_class.value, account.sub_key


def _scales_and_balances(db, scope, accounts):
    previous = {}
    for account in accounts:
        asset, account_class, sub_key = _account_key(account)
        exponent = db.execute("SELECT atomic_exponent FROM asset_scales WHERE asset=?", (asset,)).fetchone()
        if exponent and exponent[0] != account.scale.atomic_exponent:
            raise AccountingInvariantError("registered asset scale changed")
        row = db.execute(
            "SELECT balance_quanta FROM ledger_balances WHERE (environment,venue_id,account_id,asset,account_class,sub_key)"
            "=(?,?,?,?,?,?)",
            (*scope, asset, account_class, sub_key),
        ).fetchone()
        previous[account] = int(row[0]) if row is not None else 0
    return previous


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


def _scope_risk_inputs(db, scope):
    balances = tuple(
        (LedgerAccount(AssetScaleSpec(asset, exponent), AccountClass(cls), sub), int(qty))
        for asset, exponent, cls, sub, qty in db.execute(
            "SELECT b.asset,s.atomic_exponent,b.account_class,b.sub_key,b.balance_quanta "
            "FROM ledger_balances b JOIN asset_scales s ON s.asset=b.asset "
            "WHERE (b.environment,b.venue_id,b.account_id)=(?,?,?) AND b.balance_quanta!='0'", scope,
        )
    )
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


def _enforce_spot_risk(risk, tx, balances, attempts):
    order = tx.order_event
    if order is None or order.kind != OrderEventKind.ADMIT:
        raise ValueError("spot risk assessment requires order admission")
    quote = order.terms.quote
    quote_reserve = sum(
        posting.delta_quanta for posting in tx.postings
        if posting.account.account_class == AccountClass.RESERVATION_HOLD
        and posting.account.sub_key == order.order_id and posting.account.scale == quote
    )
    if risk.minimum_quote_proceeds:
        limit = order.terms.limit_price
        if limit is None or risk.minimum_quote_proceeds > floor_fraction(
            Fraction(order.terms.base.amount(order.quantity_quanta)) * Fraction(limit) * 10**quote.atomic_exponent
        ):
            raise ValueError("risk proceeds exceed the admitted price and quantity")
    report = risk.assess(balances, tuple(attempts), order.terms, order.quantity_quanta, quote_reserve)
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
    group = FinancialStore._arbitrage_launch_group(db, FinancialEnvironment(environment), _arbitrage_keys(terms.attempt_id))
    if iso(at) < _route_latest_fact(db, group):
        return True
    if any(_previous_attempt(db, scope, order_id).lifecycle != OrderLifecycle.CLOSED
           for scope, order_id in _route_order_ids(db, group, 2**63 - 1)):
        return True
    return bool(_route_exposure(db, group, at, 2**63 - 1).notional_quote)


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
    )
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
        **resolution,
        **({"spot_risk": risk.body()} if risk is not None else {}),
    })
    if expected != payload:
        raise ValueError("financial transaction rows disagree with committed payload")
    return tx, risk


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


def _lock_evidence_rows(db, table):
    for operation in ("UPDATE", "DELETE"):
        db.execute(f"CREATE TRIGGER {table}_{operation.lower()} BEFORE {operation} ON {table} "
                   "BEGIN SELECT RAISE(ABORT, 'immutable financial evidence'); END")


def _migrate_transaction_class(db):
    # The journal tables referencing this table retain the same parent name after the swap.
    # Connection-level FK enforcement resumes for every regular write.
    db.execute(_TRANSACTION_TABLE.format(name="ledger_transactions_upgrade"))
    db.execute("INSERT INTO ledger_transactions_upgrade SELECT * FROM ledger_transactions")
    db.execute("DROP TABLE ledger_transactions")
    db.execute("ALTER TABLE ledger_transactions_upgrade RENAME TO ledger_transactions")
    db.execute(_TX_DECISION_INDEX)
    _lock_evidence_rows(db, "ledger_transactions")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("financial journal migration found inconsistent transaction references")


class FinancialStore:
    """Commit durable events in a process-safe transaction."""

    def __init__(self, path: Path):
        self.path = Path(path)
        if self.path.is_symlink() or (self.path.exists() and not self.path.is_file()):
            raise ValueError("financial journal must be a regular unsymlinked file")
        with self._write(initialize=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 4:
                return
            if version not in (0, 1, 2, 3) or (version == 0 and db.execute(
                "SELECT 1 FROM sqlite_schema WHERE type='table'"
            ).fetchone()):
                raise ValueError("unsupported financial journal schema")
            if not version:
                execute_schema(db, _SCHEMA)
                for table in _IMMUTABLE:
                    _lock_evidence_rows(db, table)
            if version < 2:
                execute_schema(db, _LOT_SCHEMA)
            if version:
                _migrate_transaction_class(db)
            db.execute(_ORDER_INDEX)
            db.execute("PRAGMA user_version=4")

    @contextmanager
    def _write(self, *, initialize=False):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.execute("PRAGMA foreign_keys=OFF" if initialize else "PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            if initialize:
                enable_wal(db)
            db.execute("BEGIN IMMEDIATE")
            yield db

    def scope_sequence(self, scope: LedgerScope) -> int:
        with closing(sqlite3.connect(self.path)) as db:
            return _scope_seq(db, _scope(scope))

    def available_capital_snapshot(self, accounts):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            result = {}
            for scope, scales in accounts.items():
                scope_key = _scope(scope)
                assets = tuple(LedgerAccount(scale, AccountClass.ASSET_AVAILABLE) for scale in scales)
                balances = _scales_and_balances(db, scope_key, assets)
                result[scope] = _scope_seq(db, scope_key), {row.scale: qty for row, qty in balances.items()}
            return result

    def assess_spot_risk(self, scope, expected_seq, risk, terms, quantity, quote_reserve):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            scope = _scope(scope)
            if _scope_seq(db, scope) != expected_seq:
                raise StaleAdmissionError("scoped ledger changed since decision")
            balances, attempts = _scope_risk_inputs(db, scope)
        return risk.assess(balances, attempts, terms, quantity, quote_reserve)

    def balance(self, scope: LedgerScope, account: LedgerAccount) -> int:
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            return _scales_and_balances(db, _scope(scope), (account,))[account]

    def lots(self, scope: LedgerScope) -> tuple[ThesisLot, ...]:
        with closing(sqlite3.connect(self.path)) as db:
            return tuple(_scope_lots(db, _scope(scope)).values())

    def attempt(self, scope: LedgerScope, order_id: str):
        with closing(sqlite3.connect(self.path)) as db:
            return _previous_attempt(db, _scope(scope), order_id)

    def reservations(self, scope: LedgerScope, order_id: str):
        with closing(sqlite3.connect(self.path)) as db:
            return {account.scale: qty for account, qty in _hold_balances(db, _scope(scope), order_id).items() if qty}

    def capital_lease(self, scope: LedgerScope, lease_id: str):
        validate_lease_id(lease_id)
        with closing(sqlite3.connect(self.path)) as db:
            return load_lease(db, _scope(scope), lease_id)

    def capital_lease_snapshot(self, scope: LedgerScope, lease_id: str):
        validate_lease_id(lease_id)
        scope_key = _scope(scope)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            sequence = _scope_seq(db, scope_key)
            lease = load_lease(db, scope_key, lease_id)
            amounts = _hold_balances(db, scope_key, LEASE_PREFIX + lease_id) if lease is not None else {}
            return sequence, lease, {account.scale: qty for account, qty in amounts.items() if qty}

    def order_funding_lease(self, scope: LedgerScope, order_id: str):
        with closing(sqlite3.connect(self.path)) as db:
            return funding_lease(db, _scope(scope), order_id)

    def barrier_state(self, scope: LedgerScope, lot_id: str) -> BarrierState:
        scope_key = _scope(scope)
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            row = db.execute(
                "SELECT lot_json FROM thesis_lots_projection WHERE "
                "(environment,venue_id,account_id,lot_id)=(?,?,?,?)", (*scope_key, lot_id),
            ).fetchone()
            lot = _lot_from_body(json.loads(row[0]), ThesisLot) if row else None
            stop = strategy_stop_for(db, scope_key, lot.identity.strategy_id) if lot is not None else None
            return BarrierState(_scope_seq(db, scope_key), lot, stop, load_trigger(db, scope_key, lot_id))

    def barrier_schedule(self, scope: LedgerScope) -> BarrierSchedule:
        scope_key = _scope(scope)
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            seq = _scope_seq(db, scope_key)
            through, = db.execute("SELECT max(ts_committed) FROM ledger_transactions "
                                  "WHERE (environment,venue_id,account_id)=(?,?,?)", scope_key).fetchone()
            rows = db.execute(
                "SELECT lot_json FROM thesis_lots_projection WHERE (environment,venue_id,account_id)=(?,?,?) "
                "AND json_extract(lot_json,'$.identity.barrier') IS NOT NULL "
                "AND json_extract(lot_json,'$.open_quanta')<>'0' ORDER BY lot_id", scope_key,
            )
            positions = []
            stops = {}
            for (body,) in rows:
                lot = _lot_from_body(json.loads(body), ThesisLot)
                strategy = lot.identity.strategy_id
                if strategy not in stops:
                    stops[strategy] = strategy_stop_for(db, scope_key, strategy)
                stop = stops[strategy]
                if stop is not None:
                    positions.append(BarrierState(seq, lot, stop, load_trigger(db, scope_key, lot.identity.lot_id)))
            return BarrierSchedule(seq, parse_ts(through) if through is not None else None, tuple(positions))

    def has_unsettled_protective_exit(self, scope: LedgerScope, lot_id: str) -> bool:
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            return any(order.lifecycle != OrderLifecycle.CLOSED for order in _protective_orders(db, _scope(scope), lot_id))

    def protective_attempt_count(self, scope, lot_id):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return sum(1 for _ in _protective_orders(db, _scope(scope), lot_id))

    def settled_parent(self, scope: LedgerScope, order_id: str):
        with closing(sqlite3.connect(self.path)) as db:
            row = _settlement_record(db, _scope(scope), order_id)
        return ParentSettlement(order_id, row[0]) if row else None

    def contingent_buy_state(self, scope, order_id):
        scope_key = _scope(scope)
        before_seq = 2**63 - 1
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            registered = load_contingent_buy(db, scope_key, order_id, before_seq)
            if registered is None:
                return None
            plan, created = registered
            rows = db.execute(
                "SELECT b.asset,s.atomic_exponent,b.balance_quanta FROM ledger_balances b JOIN asset_scales s USING(asset) "
                "WHERE (b.environment,b.venue_id,b.account_id)=(?,?,?) AND b.account_class='ASSET_AVAILABLE' ORDER BY b.asset",
                scope_key,
            )
            available = tuple((AssetScaleSpec(asset, exponent), int(qty)) for asset, exponent, qty in rows)
            admitted = db.execute(
                "SELECT seq,tx_sha256 FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
                "AND json_extract(payload_json,'$.order_event.order_id')=? "
                "AND json_extract(payload_json,'$.order_event.kind')='ADMIT'", (*scope_key, order_id),
            ).fetchone()
            return ContingentBuyState(plan, _scope_seq(db, scope_key), _known_ns(db, scope_key), created,
                                      funded_sales(db, scope_key, plan, before_seq), available,
                                      LedgerReceipt(*admitted) if admitted else None)

    def pending_contingent_buys(self, scope, instrument_id, *, at):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            rows = pending_buy_keys(db, _scope(scope), epoch_ns(at), instrument_id)
            return tuple(order_id for order_id, _ in rows)

    def contingent_buy_instruments(self, scope, *, at):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return frozenset(instrument for _, instrument in pending_buy_keys(db, _scope(scope), epoch_ns(at)))

    def queue_contingent_buy(self, scope, plan, expected_seq, *, at):
        if type(plan) is not ContingentBuyPlan or type(expected_seq) is not int or expected_seq < 0:
            raise ValueError("typed plan and scoped revision required")
        epoch_ns(at)
        scope_key = _scope(scope)
        tx = AccountingTransaction(scope, plan.key, CONTINGENT_BUY_PLAN, (), contingent_buy=plan)
        with self._write() as db:
            prior = load_contingent_buy(db, scope_key, plan.order_id, 2**63 - 1)
            if prior is None and _scope_seq(db, scope_key) != expected_seq:
                raise StaleAdmissionError("scoped ledger changed since buy planning")
            result = self._commit_command(db, tx, iso(at), allow_administrative=True)
        if isinstance(result, ValueError):
            raise result
        return result

    def record_external_account_change(self, scope, observation_id, raw, scale, delta, reserve, *, received_at):
        """Journal a simulated venue balance difference or unexplained order reserve."""
        transaction = AccountingTransaction(
            scope, reconciliation_key(observation_id), EXTERNAL_ACCOUNT_CHANGE,
            external_account_postings(observation_id, scale, delta, reserve),
        )
        observation = ObservedFactCommand(transaction, observation_id, raw, received_at)
        return self.commit_transaction(observation, committed_at=received_at)

    def resolve_reconciliation(self, scope, envelope, trusted_public_key, *, committed_at=None):
        """Resolve one explicitly signed, previously posted simulated-account break."""
        if type(trusted_public_key) is not bytes or len(trusted_public_key) != 32:
            raise ValueError("a separately trusted 32-byte Ed25519 operator key is required")
        when = now_utc() if committed_at is None else committed_at
        if not isinstance(when, datetime) or when.utcoffset() is None:
            raise ValueError("aware reconciliation commit time required")
        envelope = json.loads(_encode(envelope))
        scope_key, timestamp = _scope(scope), iso(when)
        with self._write() as db:
            tx = resolution_transaction(db, scope, scope_key, envelope, timestamp, trusted_key=trusted_public_key)
            result = self._commit_command(db, tx, timestamp, reconciliation=envelope)
        if isinstance(result, ValueError):
            raise result
        return result

    def verify(self) -> LedgerReceipt:
        return self._verify_file(self.path)

    @classmethod
    def scope_snapshot(cls, path: Path, scope: LedgerScope) -> VerifiedScope:
        """Rebuild one simulated account in a read-only SQLite snapshot."""
        return cls._verify_file(path, _scope(scope))

    @classmethod
    def _verify_file(cls, path, target_scope=None):
        """Replay a single read snapshot and compare its journal, evidence and balance projection."""
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",) or db.execute(
                "PRAGMA foreign_key_check"
            ).fetchone() is not None:
                raise ValueError("financial journal SQLite integrity check failed")
            for table, column in (("observed_venue_events", "payload"), ("reconciliation_breaks", "evidence")):
                if any(sha256(raw).hexdigest() != digest for raw, digest in db.execute(
                    f"SELECT {column},payload_sha256 FROM {table}"
                )):
                    raise ValueError("financial journal observed evidence digest mismatch")
            balances, lot_state, order_state = {}, {}, {}
            capital_state, capital_orders, settlements = {}, {}, {}
            strategy_state, barrier_state, known_through = {}, {}, {}
            seq, head = 0, _GENESIS
            rows = db.execute(
                "SELECT seq,environment,venue_id,account_id,idempotency_key,decision_id,origin_frame_id,command_class,"
                "event_kind,ts_committed,payload_json,payload_sha256,prev_tx_sha256,tx_sha256 "
                "FROM ledger_transactions ORDER BY seq"
            )
            for row in rows:
                tx, risk = _audit_transaction(db, row, seq + 1, head)
                scope = _scope(tx.scope)
                state = balances.setdefault(scope, {})
                orders = order_state.setdefault(scope, {})
                prior_order = orders.get(tx.order_event.order_id) if tx.order_event is not None else None
                if risk is not None:
                    _enforce_spot_risk(risk, tx, state.items(), orders.values())
                _validate_order_postings(tx, state, orders, prior_order)
                _audit_maker_lifecycle(db, scope, tx, row[9], row[0], prior_order)
                _audit_arbitrage_launch(tx, row[9], prior_order)
                if tx.event_kind == ARBITRAGE_HEDGE_BREACH:
                    cls._audit_arbitrage_breach(db, tx, row[9], row[0])
                cls._audit_arbitrage_unwind(db, tx, row[9], row[0], order_state)
                stops = strategy_state.setdefault(scope, {})
                leases = capital_state.setdefault(scope, {})
                lots = lot_state.setdefault(scope, {})
                cls._replay_strategy(tx, stops)
                prior_time = known_through.get(scope)
                at = parse_ts(row[9])
                cls._replay_contingent_buy(db, tx, orders, state, at, prior_time, row[0])
                cls._replay_barrier(tx, lots, stops, barrier_state.setdefault(scope, {}), at, prior_time)
                known_through[scope] = max(prior_time or at, at)
                cls._replay_protection(tx, prior_order, lots, orders, leases, stops)
                cls._replay_capital(tx, state, orders, leases, capital_orders.setdefault(scope, {}), at)
                settled = settlements.setdefault(scope, {})
                for parent in tx.parent_settlements:
                    _check_parent(tx, parent, orders.get(parent.order_id), settled.get(parent.order_id), row[9])
                if tx.order_event is not None:
                    order_id = tx.order_event.order_id
                    orders[order_id] = _checked_order(orders.get(order_id), tx.order_event)
                    if tx.order_event.kind == OrderEventKind.SETTLED:
                        settled[order_id] = row[-1], row[9]
                if tx.event_kind == RECONCILIATION_RESOLUTION:
                    validate_reconciliation_postings(tx, state, None)
                state.update(DoubleEntryLedger.apply(tx, state))
                lots.update(_apply_lots(lots, tx.lot_events, row[0]))
                _ownership(lots, _owned_quantities({_account_key(account): qty for account, qty in state.items()}))
                seq, head = row[0], row[-1]
            cls._verify_retired_leases(strategy_state, capital_state, capital_orders, order_state)
            expected = {(*scope, *_account_key(account)): str(quanta)
                        for scope, accounts in balances.items() for account, quanta in accounts.items()}
            stored = {tuple(row[:-1]): row[-1] for row in db.execute(
                "SELECT environment,venue_id,account_id,asset,account_class,sub_key,balance_quanta FROM ledger_balances"
            )}
            if stored != expected:
                raise ValueError("financial balance projection disagrees with committed postings")
            expected_lots = {(*scope, lot_id, lot.identity.holding_asset): _encode(_lot_body(lot))
                             for scope, lots in lot_state.items() for lot_id, lot in lots.items()}
            stored_lots = {tuple(row[:-1]): row[-1] for row in db.execute(
                "SELECT environment,venue_id,account_id,lot_id,holding_asset,lot_json FROM thesis_lots_projection"
            )}
            if stored_lots != expected_lots:
                raise ValueError("thesis lot projection disagrees with committed events")
            receipt = LedgerReceipt(seq, head)
            if target_scope is None:
                return receipt
            breaks = pending_reconciliations(db, target_scope)
            accounts = balances.get(target_scope, {})
            through, = db.execute(
                "SELECT max(ts_committed) FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?)",
                target_scope,
            ).fetchone()
            return VerifiedScope(
                receipt, _scope_seq(db, target_scope),
                tuple((account, accounts[account]) for account in sorted(accounts, key=_account_key) if accounts[account]),
                tuple(lot_state.get(target_scope, {}).values()), tuple(order_state.get(target_scope, {}).values()),
                tuple(capital_state.get(target_scope, {}).values()), len(breaks), parse_ts(through) if through else None,
                tuple(strategy_state.get(target_scope, {}).values()),
                tuple(barrier_state.get(target_scope, {}).values()),
                breaks,
            )

    def commit_transaction(
        self,
        command: AccountingTransaction | ProposalAdmissionCommand | ObservedFactCommand,
        *,
        committed_at: datetime | None = None,
    ) -> LedgerReceipt:
        if type(command) is ProposalAdmissionCommand:
            event = command.transaction.order_event
            if event is not None and event.terms is not None and event.terms.maker is not None:
                raise ValueError("maker orders require atomic ladder admission")
            if event is not None and event.terms is not None and event.terms.arbitrage is not None:
                raise ValueError("arbitrage primary orders require atomic route admission")
        tx = command if type(command) is AccountingTransaction else getattr(command, "transaction", None)
        if tx is not None and tx.idempotency_key.startswith(("arb-launch:", "arb-cancel:")):
            raise ValueError("arbitrage orders require a coordinated route launch")
        if tx is not None and tx.event_kind in (MAKER_REFRESH_TRIGGERED, ARBITRAGE_HEDGE_BREACH):
            raise ValueError("workflow triggers require their scoped operation")
        timestamp = iso(committed_at or now_utc())
        with self._write() as db:
            result = self._commit_command(db, command, timestamp)
            if not isinstance(result, ValueError):
                transaction = command if type(command) is AccountingTransaction else command.transaction
                self._continue_retired_entry(db, transaction, timestamp)
                if type(command) is ObservedFactCommand and result.seq > 0:
                    self._continue_arbitrage(db, transaction, timestamp)
        if isinstance(result, ValueError):
            raise result
        return result

    def commit_arbitrage_admission(self, commands: tuple[ProposalAdmissionCommand, ...], *, committed_at: datetime):
        expected, observed_through = _arbitrage_admission_contract(commands)
        timestamp = iso(committed_at)
        with self._write() as db:
            receipts = self._commit_arbitrage_orders(db, commands, timestamp, expected, observed_through)
        if isinstance(receipts, ValueError):
            raise receipts
        return receipts

    def _commit_arbitrage_orders(self, db, commands, timestamp, expected, observed_through):
        before, = db.execute("SELECT COALESCE(MAX(seq),0) FROM ledger_transactions").fetchone()
        tx = commands[-1].transaction
        attempt_id = tx.order_event.terms.arbitrage.attempt_id
        existing = db.execute(
            "SELECT decision_id FROM ledger_transactions WHERE environment=? AND event_kind='RESERVE_CREATE' "
            "AND json_extract(payload_json,'$.order_event.terms.arbitrage.attempt_id')=? LIMIT 1",
            (tx.scope.environment.value, attempt_id),
        ).fetchone()
        if existing is not None and existing[0] != tx.decision_id:
            raise IdempotencyConflictError("arbitrage attempt ID already identifies a different route")
        receipts = []
        db.execute("SAVEPOINT arbitrage_admission")
        for command in commands:
            scope = _scope(command.transaction.scope)
            result = self._commit_command(db, replace(command, expected_ledger_seq=expected[scope]), timestamp)
            if isinstance(result, ValueError):
                db.execute("ROLLBACK TO arbitrage_admission")
                db.execute("RELEASE arbitrage_admission")
                return self._commit_command(db, command, timestamp)
            inserted = result.seq > before
            if receipts and inserted != (receipts[0].seq > before):
                raise StaleAdmissionError("arbitrage route cannot mix existing and new reservations")
            if inserted and not receipts and parse_ts(timestamp) > observed_through:
                raise StaleAdmissionError("arbitrage observations expired before route admission")
            receipts.append(result)
            expected[scope] = result.seq
        db.execute("RELEASE arbitrage_admission")
        return tuple(receipts)

    def launch_arbitrage(self, environment, attempt_id, *, at):
        keys = _arbitrage_keys(attempt_id)
        timestamp = iso(at)
        with self._write() as db:
            group = self._arbitrage_launch_group(db, FinancialEnvironment(environment), keys)
            receipts = []
            for scope, event, decision, committed in group:
                key = "arb-launch:" + event.order_id
                existing = db.execute(
                    "SELECT 1 FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) AND idempotency_key=?",
                    (*_scope(scope), key),
                ).fetchone()
                if existing is None:
                    if not committed <= timestamp <= iso(event.terms.arbitrage.observed_through):
                        raise StaleAdmissionError("arbitrage launch is outside admitted quote validity")
                    if has_open_break(db, _scope(scope)):
                        raise AdmissionsFrozenError("arbitrage launch requires all scopes reconciled")
                launch = OrderEvent(event.order_id, OrderEventKind.BEGIN_SEND)
                tx = AccountingTransaction(scope, key, launch.kind.value, (), decision_id=decision, order_event=launch)
                receipt = self._commit_command(db, tx, timestamp)
                if isinstance(receipt, ValueError):
                    raise receipt
                receipts.append(receipt)
        return tuple(receipts)

    @staticmethod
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

    def scoped_arbitrage_attempts(self, scope, *, at):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT json_extract(a.payload_json,'$.order_event.terms.arbitrage.attempt_id') "
                "FROM ledger_transactions a WHERE (a.environment,a.venue_id,a.account_id)=(?,?,?) AND "
                "a.event_kind='RESERVE_CREATE' AND json_extract(a.payload_json,'$.order_event.terms.arbitrage.leg_index')=0 "
                "AND json_extract(a.payload_json,'$.order_event.terms.arbitrage.reporting_asset') IS NOT NULL "
                "AND EXISTS (SELECT 1 FROM ledger_transactions l WHERE (l.environment,l.venue_id,l.account_id)="
                "(a.environment,a.venue_id,a.account_id) AND l.ts_committed<=? "
                "AND l.idempotency_key='arb-launch:' || json_extract(a.payload_json,'$.order_event.order_id')) "
                "ORDER BY a.seq", (*_scope(scope), iso(at)),
            )
            return tuple(row[0] for row in rows)

    def arbitrage_recovery_snapshot(self, environment, attempt_id, *, at):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            group = self._arbitrage_launch_group(db, FinancialEnvironment(environment), _arbitrage_keys(attempt_id))
            return self._arbitrage_recovery_snapshot(db, group, at)

    @staticmethod
    def _arbitrage_recovery_snapshot(db, group, at):
        if iso(at) < _route_latest_fact(db, group):
            raise StaleAdmissionError("arbitrage recovery precedes recorded route history")
        scope, event, decision, _ = group[0]
        frame, = db.execute(
            "SELECT origin_frame_id FROM ledger_transactions WHERE "
            "(environment,venue_id,account_id)=(?,?,?) AND idempotency_key=?",
            (*_scope(scope), "admit:" + event.order_id),
        ).fetchone()
        exposure = _route_exposure(db, group, at, 2**63 - 1)
        primaries = [(scope, _previous_attempt(db, _scope(scope), event.order_id)) for scope, event, _, _ in group]
        if any(order.lifecycle != OrderLifecycle.CLOSED for _, order in primaries):
            return ArbitrageRecoverySnapshot(frame, decision, exposure, (), "WAITING_PRIMARY_SETTLEMENT")
        if not exposure.notional_quote:
            return ArbitrageRecoverySnapshot(frame, decision, exposure, (), "HEDGED")
        ratios = _scope_matched_fractions(primaries)
        slots = tuple(_recovery_slot(db, scope, order, ratios[scope], at) for scope, order in primaries)
        return ArbitrageRecoverySnapshot(frame, decision, exposure, slots, "OPEN_EXPOSURE")

    def escalate_arbitrage_unwind(self, environment, attempt_id, *, at):
        keys = _arbitrage_keys(attempt_id)
        with self._write() as db:
            group = self._arbitrage_launch_group(db, FinancialEnvironment(environment), keys)
            snapshot = self._arbitrage_recovery_snapshot(db, group, at)
            return _record_unresolved_unwind(db, group, snapshot, at)

    def commit_arbitrage_unwind(self, environment, attempt_id, commands, *, at, prices_valid_through):
        keys = _arbitrage_keys(attempt_id)
        if not commands or at > prices_valid_through:
            raise StaleAdmissionError("arbitrage unwind needs fresh executable quotes")
        timestamp = iso(at)
        with self._write() as db:
            group = self._arbitrage_launch_group(db, FinancialEnvironment(environment), keys)
            snapshot = self._arbitrage_recovery_snapshot(db, group, at)
            receipts = self._commit_arbitrage_unwind(db, commands, snapshot, timestamp)
        if isinstance(receipts, ValueError):
            raise receipts
        return receipts

    def _commit_arbitrage_unwind(self, db, commands, snapshot, timestamp):
        slots = {slot.next_order_id: slot for slot in snapshot.slots if slot.next_order_id}
        expected = {}
        receipts = []
        seen = set()
        for command in commands:
            tx = command.transaction
            event = tx.order_event
            slot = slots.get(event.order_id)
            if slot is None or event.order_id in seen:
                raise StaleAdmissionError("arbitrage unwind slot is no longer available")
            _validate_unwind_command(command, snapshot, slot)
            scope_key = _scope(slot.scope)
            sequence = expected.get(scope_key, slot.scope_seq)
            receipt = self._commit_command(db, replace(command, expected_ledger_seq=sequence), timestamp)
            if isinstance(receipt, ValueError):
                raise receipt
            launch = OrderEvent(event.order_id, OrderEventKind.BEGIN_SEND)
            send = AccountingTransaction(slot.scope, "arb-launch:" + event.order_id, launch.kind.value, (),
                                         decision_id=snapshot.decision_id, order_event=launch)
            sent = self._commit_command(db, send, timestamp)
            if isinstance(sent, ValueError):
                raise sent
            receipts.extend((receipt, sent))
            expected[scope_key] = sent.seq
            seen.add(event.order_id)
        return tuple(receipts)

    def advance_arbitrage(self, environment, attempt_id, *, at):
        keys = _arbitrage_keys(attempt_id)
        with self._write() as db:
            group = self._arbitrage_launch_group(db, FinancialEnvironment(environment), keys)
            if iso(at) < _route_latest_fact(db, group):
                raise StaleAdmissionError("arbitrage monitor precedes recorded route history")
            return self._advance_arbitrage(db, group, at)

    def _continue_arbitrage(self, db, tx, timestamp):
        event = tx.order_event
        if event is None or not event.order_id.startswith(("arb:", "arb-unwind:")):
            return
        attempt = _previous_attempt(db, _scope(tx.scope), event.order_id)
        if attempt is None or attempt.terms.arbitrage is None or attempt.terms.arbitrage.reporting_asset is None:
            return
        if event.kind == OrderEventKind.NOT_SENT and event.order_id.startswith("arb-unwind:") and attempt.lifecycle == OrderLifecycle.NOT_SENT:
            scope = _scope(tx.scope)
            lease_id = funding_lease(db, scope, event.order_id)
            reserves = _hold_balances(db, scope, event.order_id)
            void = close_retired_entry(tx.scope, attempt, OrderEventKind.VOID_UNSENT, lease_id, reserves)
            result = self._commit_command(db, void, timestamp)
            if isinstance(result, ValueError):
                raise result
        # A retry of an observed fact can arrive after newer route evidence.
        group = self._arbitrage_launch_group(db, tx.scope.environment, _arbitrage_keys(attempt.terms.arbitrage.attempt_id))
        self._advance_arbitrage(db, group, parse_ts(max(timestamp, _route_latest_fact(db, group))))

    def _advance_arbitrage(self, db, group, at):
        exposure = _route_exposure(db, group, at, 2**63 - 1)
        if exposure.breach is None:
            return ArbitrageRiskProgress(exposure, None, (), ())
        scope, event, decision, _ = group[0]
        attempt_id = event.terms.arbitrage.attempt_id
        key = "arb-risk:" + attempt_id
        receipt = self._record_arbitrage_breach(db, scope, key, decision, attempt_id, exposure.breach, at)
        cancellations, pending = self._cancel_arbitrage_primaries(db, group, iso(at))
        return ArbitrageRiskProgress(exposure, receipt, cancellations, pending)

    @classmethod
    def _audit_arbitrage_breach(cls, db, tx, timestamp, sequence):
        prefix, _, attempt_id = tx.idempotency_key.partition(":")
        if prefix != "arb-risk" or tx.postings or tx.order_event is not None:
            raise AccountingInvariantError("invalid arbitrage hedge breach")
        group = cls._arbitrage_launch_group(db, tx.scope.environment, _arbitrage_keys(attempt_id), sequence)
        evidence = db.execute(
            "SELECT ts_recv,payload FROM observed_venue_events WHERE (environment,venue_id,account_id)=(?,?,?) "
            "AND obs_event_id=? AND event_kind=?", (*_scope(tx.scope), tx.idempotency_key, ARBITRAGE_HEDGE_BREACH),
        ).fetchone()
        exposure = _route_exposure(db, group, parse_ts(timestamp), sequence)
        breach = exposure.breach
        if (group[0][0] != tx.scope or group[0][2] != tx.decision_id or breach is None
                or evidence != (iso(breach.due_at), _breach_payload(attempt_id, breach))):
            raise AccountingInvariantError("arbitrage hedge breach does not match confirmed fills")

    @classmethod
    def _audit_arbitrage_unwind(cls, db, tx, timestamp, sequence, orders):
        event = tx.order_event
        if event is None or event.kind != OrderEventKind.ADMIT or not event.order_id.startswith("arb-unwind:"):
            return
        terms = event.terms.arbitrage
        if terms is None:
            raise AccountingInvariantError("unwind admission requires primary route terms")
        group = cls._arbitrage_launch_group(db, tx.scope.environment, _arbitrage_keys(terms.attempt_id), sequence)
        if tx.decision_id != group[0][2] or terms.leg_index >= len(group):
            raise AccountingInvariantError("unwind does not identify an admitted route")
        primaries = [(scope, orders[_scope(scope)][row.order_id]) for scope, row, _, _ in group]
        scope, primary = primaries[terms.leg_index]
        if scope != tx.scope or any(row.lifecycle != OrderLifecycle.CLOSED for _, row in primaries):
            raise AccountingInvariantError("unwind admission precedes primary settlement")
        scope_key = _scope(scope)
        ids = _unwind_ids(terms)
        prior = [orders[scope_key][key] for key in ids if key in orders[scope_key]]
        if (len(prior) >= len(ids) or event.order_id != ids[len(prior)]
                or any(row.lifecycle != OrderLifecycle.CLOSED for row in prior)):
            raise AccountingInvariantError("unwind attempt is out of sequence")
        if not _route_exposure(db, group, parse_ts(timestamp), sequence).notional_quote:
            raise AccountingInvariantError("unwind admission requires confirmed open exposure")
        matched = _scope_matched_fractions(primaries)
        remaining = _remaining_unwind_base(db, scope_key, primary, matched[scope], prior)
        _validate_unwind_effect(tx, primary, remaining)

    def _record_arbitrage_breach(self, db, scope, key, decision, attempt_id, breach, at):
        tx = AccountingTransaction(scope, key, ARBITRAGE_HEDGE_BREACH, (), decision_id=decision)
        command = ObservedFactCommand(tx, key, _breach_payload(attempt_id, breach), breach.due_at)
        receipt = self._commit_command(db, command, iso(at))
        if isinstance(receipt, ValueError):
            raise receipt
        return receipt

    def _cancel_arbitrage_primaries(self, db, group, timestamp):
        receipts, pending = [], []
        for scope, event, _, _ in group:
            scope_key = _scope(scope)
            order_id = event.order_id
            attempt = _previous_attempt(db, scope_key, order_id)
            if attempt.lifecycle == OrderLifecycle.CLOSED:
                continue
            action = retired_entry_action(attempt)
            if action != OrderEventKind.VOID_UNSENT:
                pending.append(order_id)
            if action is None:
                continue
            lease = funding_lease(db, scope_key, order_id)
            reserves = _hold_balances(db, scope_key, order_id)
            tx = close_retired_entry(scope, attempt, action, lease, reserves)
            if action == OrderEventKind.BEGIN_CANCEL:
                tx = replace(tx, idempotency_key=f"arb-cancel:{order_id}:{attempt.cancel_attempts + 1}")
            receipt = self._commit_command(db, tx, timestamp)
            if isinstance(receipt, ValueError):
                raise receipt
            receipts.append(receipt)
        return tuple(receipts), tuple(pending)

    def maker_refresh_groups(self, scope: LedgerScope, *, at: datetime):
        scope_key = _scope(scope)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("BEGIN")
            rows = db.execute(
                "SELECT payload_json FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
                "AND event_kind='RESERVE_CREATE' AND ts_committed<=? "
                "AND json_extract(payload_json,'$.order_event.terms.maker.ladder_id') IS NOT NULL ORDER BY seq",
                (*scope_key, iso(at)),
            )
            groups, successors, leases = {}, set(), {}
            for (raw,) in rows:
                body = json.loads(raw)
                maker = body["order_event"]["terms"]["maker"]
                if "replaces_ladder_id" in maker:
                    successors.add(maker["replaces_ladder_id"])
                lease_id, ladder_id = body["capital_lease_id"], maker["ladder_id"]
                if "instrument_id" in maker and ladder_id not in groups:
                    if lease_id not in leases:
                        leases[lease_id] = load_lease(db, scope_key, lease_id)
                    if leases[lease_id].usable_at(at):
                        groups[ladder_id] = maker["instrument_id"]
            return tuple((instrument, ladder) for ladder, instrument in groups.items() if ladder not in successors)

    def trigger_maker_refresh(self, scope, ladder_id, instrument_id, mid, available_at, *, at):
        if type(mid) is not Decimal or not mid.is_finite() or mid <= 0 or available_at > at:
            raise ValueError("maker refresh requires a positive available midpoint")
        scope_key, timestamp = _scope(scope), iso(at)
        key = "maker-refresh:" + ladder_id
        with self._write() as db:
            before = _scope_seq(db, scope_key) + 1
            if _maker_has_successor(db, scope_key, ladder_id, before):
                return False
            group = _maker_group(db, scope_key, ladder_id, before)
            if not group or group[0][0].terms.maker.instrument_id != instrument_id:
                raise ValueError("maker refresh market must match the admitted ladder")
            row = db.execute(
                "SELECT ts_committed FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
                "AND idempotency_key=?", (*scope_key, key),
            ).fetchone()
            if row is not None:
                if row[0] > timestamp:
                    raise StaleAdmissionError("maker refresh precedes the recorded trigger")
                return True
            event, lease_id = group[0]
            lease = load_lease(db, scope_key, lease_id)
            admission = _order_time(db, scope_key, event.order_id, ("ADMIT",), before)
            if not lease.usable_at(at) or iso(available_at) < admission:
                return False
            maker = event.terms.maker
            if not _maker_drift_exceeds(maker, mid):
                return False
            payload = _encode({"instrument_id": instrument_id, "ladder_id": ladder_id,
                               "mid": format(mid, "f"), "available_at": iso(available_at)}).encode("ascii")
            tx = AccountingTransaction(scope, key, MAKER_REFRESH_TRIGGERED, ())
            result = self._commit_command(db, ObservedFactCommand(tx, key, payload, available_at), timestamp)
            if isinstance(result, ValueError):
                raise result
        return True

    def cancel_maker_ladder(self, scope: LedgerScope, ladder_id: str, *, at: datetime):
        scope_key = _scope(scope)
        if not isinstance(at, datetime) or at.utcoffset() is None:
            raise ValueError("aware maker cancellation time required")
        timestamp = iso(at)
        receipts, pending = [], []
        with self._write() as db:
            before_seq = _scope_seq(db, scope_key) + 1
            group = _maker_group(db, scope_key, ladder_id, before_seq)
            if not group:
                raise ValueError("maker ladder does not exist in this account")
            for order, lease_id in group:
                through, = db.execute(
                    "SELECT MAX(ts_committed) FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
                    "AND json_extract(payload_json,'$.order_event.order_id')=?",
                    (*scope_key, order.order_id),
                ).fetchone()
                if through > timestamp:
                    raise StaleAdmissionError("maker cancellation precedes recorded order history")
                attempt = _previous_attempt(db, scope_key, order.order_id)
                if attempt.lifecycle == OrderLifecycle.CLOSED:
                    continue
                action = retired_entry_action(attempt)
                if action != OrderEventKind.VOID_UNSENT:
                    pending.append(order.order_id)
                    if action != OrderEventKind.BEGIN_CANCEL or not _maker_cancel_due(
                        db, scope_key, attempt, timestamp, before_seq,
                    ):
                        continue
                reserves = _hold_balances(db, scope_key, order.order_id)
                tx = close_retired_entry(scope, attempt, action, lease_id, reserves)
                if action == OrderEventKind.BEGIN_CANCEL:
                    tx = replace(tx, idempotency_key=f"maker-cancel:{order.order_id}:{attempt.cancel_attempts + 1}")
                receipt = self._commit_command(db, tx, timestamp)
                if isinstance(receipt, ValueError):
                    raise receipt
                receipts.append(receipt)
        return MakerCancellationProgress(tuple(receipts), tuple(pending))

    def commit_maker_ladder(self, commands: tuple[ProposalAdmissionCommand, ...], *, committed_at: datetime, skip_if_replaced=False):
        scope, lease_id, maker = _maker_ladder_contract(commands)
        minimum_end = committed_at + timedelta(milliseconds=maker.min_quote_lifetime_ms)
        timestamp = iso(committed_at)
        with self._write() as db:
            if skip_if_replaced and maker.replaces_ladder_id is not None and _maker_has_successor(
                db, scope, maker.replaces_ladder_id, _scope_seq(db, scope) + 1,
            ):
                return ()
            receipts = self._commit_maker_orders(db, scope, lease_id, commands, timestamp, minimum_end)
        if isinstance(receipts, ValueError):
            raise receipts
        return receipts

    def _commit_maker_orders(self, db, scope, lease_id, commands, timestamp, minimum_end):
        before = _scope_seq(db, scope)
        expected = commands[0].expected_ledger_seq
        receipts = []
        db.execute("SAVEPOINT maker_ladder")
        for command in commands:
            result = self._commit_command(db, replace(command, expected_ledger_seq=expected), timestamp)
            if isinstance(result, ValueError):
                db.execute("ROLLBACK TO maker_ladder")
                db.execute("RELEASE maker_ladder")
                # Preserve the journal's idempotency conflict evidence without admitting any rung.
                return self._commit_command(db, command, timestamp)
            inserted = result.seq > before
            if receipts and inserted != (receipts[0].seq > before):
                raise StaleAdmissionError("maker ladder cannot mix existing and new orders")
            if inserted and not receipts:
                lease = load_lease(db, scope, lease_id)
                if minimum_end > lease.grant.expires_at:
                    raise ValueError("maker admission lease cannot cover minimum quote lifetime")
                terms = command.transaction.order_event.terms
                if terms.maker.replaces_ladder_id is not None:
                    _check_maker_replacement(db, scope, command.transaction, timestamp, result.seq)
            receipts.append(result)
            expected = result.seq
        db.execute("RELEASE maker_ladder")
        return tuple(receipts)

    def _commit_command(self, db, command, timestamp, *, allow_administrative=False, reconciliation=None):
        if type(command) not in (AccountingTransaction, ProposalAdmissionCommand, ObservedFactCommand):
            raise ValueError("unsupported financial command")
        transaction = command if type(command) is AccountingTransaction else command.transaction
        is_proposal = type(command) is ProposalAdmissionCommand
        observation = command if type(command) is ObservedFactCommand else None
        if transaction.event_kind == RECONCILIATION_RESOLUTION and reconciliation is None:
            raise ValueError("reconciliation requires the signed administrative command")
        if any(item is not None for item in (transaction.strategy_stop, transaction.barrier_trigger, transaction.contingent_buy)) and not allow_administrative:
            raise ValueError("strategy stops, barrier triggers and buy plans require the atomic administrative command")
        if transaction.order_event is not None:
            if (transaction.order_event.kind == OrderEventKind.ADMIT) != is_proposal:
                raise ValueError("order admissions require a proposal and later events require evidence")
            if transaction.order_event.kind in (OrderEventKind.FILL, OrderEventKind.SETTLED,
                                                 OrderEventKind.TERMINAL, OrderEventKind.REJECTED):
                if type(command) is not ObservedFactCommand:
                    raise ValueError("economic order effects require recorded evidence")
        if (transaction.lease_event is not None
                and (transaction.lease_event.kind == LeaseEventKind.GRANT) != is_proposal):
            raise ValueError("lease grants require a proposal and draining changes require a local fact")
        if not is_proposal and any(
            p.account.account_class == AccountClass.RESERVATION_HOLD and p.delta_quanta > 0
            and not (capital_account(p.account) and transaction.order_event is not None
                     and transaction.order_event.kind in (OrderEventKind.SETTLED, OrderEventKind.VOID_UNSENT))
            and not (observation is not None and transaction.event_kind == EXTERNAL_ACCOUNT_CHANGE)
            for p in transaction.postings
        ):
            raise ValueError("new reservations require a scoped admission command")
        classification = (RECONCILIATION_RESOLUTION if reconciliation is not None else
                          "PROPOSAL_ADMISSION" if is_proposal else "OBSERVED_FACT")
        scope = _scope(transaction.scope)
        transaction = self._resolve_protective_fill(db, scope, transaction)
        transaction = _release_settled_sale(db, scope, transaction)
        payload = _encode({
            "schema": "simulated-transaction/1", "scope": scope, "command_class": classification,
            "event_kind": transaction.event_kind, "idempotency_key": transaction.idempotency_key,
            "decision_id": transaction.decision_id, "origin_frame_id": transaction.origin_frame_id,
            "postings": [[*_account_key(p.account), p.account.scale.atomic_exponent, str(p.delta_quanta)]
                         for p in transaction.postings],
            **({"lot_events": [_lot_body(event) for event in transaction.lot_events]} if transaction.lot_events else {}),
            **({"order_event": _order_body(transaction.order_event)} if transaction.order_event is not None else {}),
            **lease_payload(transaction),
            **_parent_payload(transaction),
            **strategy_stop_payload(transaction),
            **trigger_payload(transaction),
            **contingent_payload(transaction),
            **({"reconciliation_resolution": reconciliation} if reconciliation is not None else {}),
            **({"spot_risk": command.spot_risk.body()} if is_proposal and command.spot_risk is not None else {}),
            "observation": None if observation is None else [
                observation.obs_event_id, sha256(observation.payload).hexdigest(),
            ],
        })
        return self._commit(db, transaction, scope, classification, timestamp, payload, command, observation)

    def commit_strategy_stop(self, scope, stop, expected_seq, *, committed_at):
        if type(stop) is not StrategyStop or type(expected_seq) is not int or expected_seq < 0:
            raise ValueError("typed strategy stop and expected scoped revision required")
        if not isinstance(committed_at, datetime) or committed_at.utcoffset() is None:
            raise ValueError("aware strategy stop time required")
        scope_key = _scope(scope)
        timestamp = iso(committed_at)
        tx = AccountingTransaction(scope, stop.key, STRATEGY_STOP, (), strategy_stop=stop)
        with self._write() as db:
            prior = db.execute("SELECT 1 FROM ledger_transactions WHERE (environment,venue_id,account_id,idempotency_key) "
                               "=(?,?,?,?)", (*scope_key, stop.key)).fetchone()
            if prior is None and _scope_seq(db, scope_key) != expected_seq:
                raise StaleAdmissionError("scoped ledger changed since strategy stop decision")
            result = self._commit_command(db, tx, timestamp, allow_administrative=True)
            if not isinstance(result, ValueError):
                self._retire_entry_leases(db, scope, scope_key, stop.strategy_id, timestamp)
        if isinstance(result, ValueError):
            raise result
        return result

    def commit_barrier_trigger(self, scope, trigger, expected_seq, *, committed_at):
        if type(trigger) is not BarrierTrigger or type(expected_seq) is not int or expected_seq < 0:
            raise ValueError("typed trigger and expected scoped revision required")
        if not isinstance(committed_at, datetime) or committed_at.utcoffset() is None:
            raise ValueError("aware trigger time required")
        scope_key = _scope(scope)
        tx = AccountingTransaction(scope, trigger.key, PROTECTIVE_BARRIER_TRIGGER, (), barrier_trigger=trigger)
        with self._write() as db:
            prior = load_trigger(db, scope_key, trigger.lot_id)
            if prior is not None:
                return prior
            if _scope_seq(db, scope_key) != expected_seq:
                raise StaleAdmissionError("scoped ledger changed since barrier evaluation")
            result = self._commit_command(db, tx, iso(committed_at), allow_administrative=True)
        if isinstance(result, ValueError):
            raise result
        return trigger

    def _continue_retired_entry(self, db, tx, timestamp):
        event = tx.order_event
        if event is None or event.kind not in (OrderEventKind.WORKING, OrderEventKind.DELIVERY_UNKNOWN,
                                               OrderEventKind.CANCEL_NOT_SENT, OrderEventKind.NOT_SENT):
            return
        scope = _scope(tx.scope)
        owner = funding_lease(db, scope, event.order_id)
        if owner is None:
            return
        grant = load_lease(db, scope, owner).grant
        if grant.rank == 5 and strategy_stop_for(db, scope, grant.owner_strategy) is not None:
            self._retire_entry_order(db, tx.scope, scope, owner, event.order_id, timestamp)

    def _retire_entry_leases(self, db, scope, scope_key, strategy_id, timestamp):
        for lease in entry_leases(db, scope_key, strategy_id):
            if lease.grant.pool_id == "arb-recovery":
                continue
            if lease.state == LeaseState.ACTIVE:
                result = self._commit_command(db, revoke_entry_lease(scope, lease), timestamp)
                if isinstance(result, ValueError):
                    raise result
            for order_id in linked_orders(db, scope_key, lease.lease_id):
                self._retire_entry_order(db, scope, scope_key, lease.lease_id, order_id, timestamp)

    def _retire_entry_order(self, db, scope, scope_key, lease_id, order_id, timestamp):
        attempt = _previous_attempt(db, scope_key, order_id)
        if attempt is None:
            raise AccountingInvariantError("lease references an unknown entry order")
        kind = retired_entry_action(attempt)
        if kind is not None:
            reserves = _hold_balances(db, scope_key, order_id)
            result = self._commit_command(db, close_retired_entry(scope, attempt, kind, lease_id, reserves), timestamp)
            if isinstance(result, ValueError):
                raise result

    @staticmethod
    def _replay_strategy(tx, stops):
        stop = tx.strategy_stop
        if stop is not None:
            stop.validate_transition(stops.get(stop.strategy_id))
            stops[stop.strategy_id] = stop
        grant = entry_grant(tx)
        if grant is not None:
            check_entry_grant(grant, stops.get(grant.owner_strategy))

    @staticmethod
    def _replay_barrier(tx, lots, stops, triggers, at, known_through):
        verify_no_protective_transfer(tx.lot_events, stops.get)
        trigger = tx.barrier_trigger
        if trigger is not None:
            if trigger.lot_id in triggers:
                raise AccountingInvariantError("protective barrier was already triggered")
            lot = lots.get(trigger.lot_id)
            stop = stops.get(lot.identity.strategy_id) if lot is not None else None
            verify_trigger(tx.scope, lot, stop, trigger, at, known_through)
            triggers[trigger.lot_id] = trigger
        order = tx.order_event
        if order is not None and order.barrier_trigger_sha256 is not None:
            verify_triggered_exit(order, triggers.get(order.protective_lot_id), at)

    @staticmethod
    def _check_barrier(db, scope, tx, lots, at):
        verify_no_protective_transfer(tx.lot_events, lambda strategy: strategy_stop_for(db, scope, strategy))
        trigger = tx.barrier_trigger
        if trigger is not None:
            lot = lots.get(trigger.lot_id)
            stop = strategy_stop_for(db, scope, lot.identity.strategy_id) if lot is not None else None
            through, = db.execute("SELECT max(ts_committed) FROM ledger_transactions "
                                  "WHERE (environment,venue_id,account_id)=(?,?,?)", scope).fetchone()
            verify_trigger(tx.scope, lot, stop, trigger, at, parse_ts(through) if through is not None else None)
        order = tx.order_event
        if order is not None and order.barrier_trigger_sha256 is not None:
            verify_triggered_exit(order, load_trigger(db, scope, order.protective_lot_id), at)

    @staticmethod
    def _replay_protection(tx, prior, lots, orders, leases, stops):
        reductions = other_lot_reductions(tx, prior)
        if reductions:
            verify_lot_has_no_unsettled_exit(row for row in orders.values() if row.protective_lot_id in reductions)
        order = tx.order_event
        if order is None:
            return
        if order.protective_lot_id is not None:
            lot = lots.get(order.protective_lot_id)
            stop = stops.get(lot.identity.strategy_id) if lot is not None else None
            verify_protective_admission(tx, lot, stop, leases.get(tx.capital_lease_id),
                                        (row for row in orders.values() if row.protective_lot_id == order.protective_lot_id))
        elif order.kind == OrderEventKind.FILL and prior is not None and prior.protective_lot_id is not None:
            verify_protective_fill(tx, prior, lots.get(prior.protective_lot_id))

    @staticmethod
    def _resolve_protective_fill(db, scope, tx):
        order = tx.order_event
        if order is None or order.kind != OrderEventKind.FILL or tx.lot_events:
            return tx
        attempt = _previous_attempt(db, scope, order.order_id)
        if attempt is None or attempt.protective_lot_id is None:
            return tx
        existing = db.execute(
            "SELECT payload_json FROM ledger_transactions WHERE (environment,venue_id,account_id,idempotency_key)=(?,?,?,?)",
            (*scope, tx.idempotency_key),
        ).fetchone()
        if existing is not None:
            events = tuple(_lot_from_body(body, LotEvent) for body in json.loads(existing[0]).get("lot_events", ()))
            return replace(tx, lot_events=events)
        try:
            lot = _scope_lots(db, scope).get(attempt.protective_lot_id)
            return replace(tx, lot_events=(protective_fill_lot_event(tx, attempt, lot),))
        except AccountingInvariantError:
            # The commit path retains malformed observed facts before validation can reject them.
            return tx

    @staticmethod
    def _check_protection(db, scope, tx, prior, lots):
        for lot_id in other_lot_reductions(tx, prior):
            verify_lot_has_no_unsettled_exit(_protective_orders(db, scope, lot_id))
        order = tx.order_event
        if order is None:
            return
        lot_id = order.protective_lot_id
        if lot_id is not None:
            lot = lots.get(lot_id)
            stop = strategy_stop_for(db, scope, lot.identity.strategy_id) if lot is not None else None
            lease = load_lease(db, scope, tx.capital_lease_id) if tx.capital_lease_id is not None else None
            verify_protective_admission(tx, lot, stop, lease, _protective_orders(db, scope, lot_id))
        elif order.kind == OrderEventKind.FILL and prior is not None and prior.protective_lot_id is not None:
            verify_protective_fill(tx, prior, lots.get(prior.protective_lot_id))

    @staticmethod
    def _verify_retired_leases(strategy_state, capital_state, capital_orders, order_state):
        for scope, stops in strategy_state.items():
            retired = {key for key, lease in capital_state.get(scope, {}).items()
                       if lease.grant.rank == 5 and lease.grant.owner_strategy in stops and lease.grant.pool_id != 'arb-recovery'}
            if any(capital_state[scope][key].state == LeaseState.ACTIVE for key in retired):
                raise AccountingInvariantError("strategy stop leaves active entry capital")
            for order_id, lease in capital_orders.get(scope, {}).items():
                if lease in retired and retired_entry_action(order_state[scope][order_id]) is not None:
                    raise AccountingInvariantError("strategy stop leaves an uncancelled entry order")

    def _commit(self, db, tx, scope, classification, timestamp, payload, command, observation):
        digest = _digest(payload)
        event_id = None if observation is None else observation.obs_event_id
        if observation is not None and not _record_observation(db, scope, observation):
            _record_break(db, scope, timestamp, "OBSERVATION_ID_CONFLICT", event_id, observation.payload)
            return IdempotencyConflictError("observation ID already bound to different evidence")
        existing = db.execute(
            "SELECT seq,tx_sha256,payload_sha256 FROM ledger_transactions WHERE "
            "(environment,venue_id,account_id,idempotency_key)=(?,?,?,?)", (*scope, tx.idempotency_key),
        ).fetchone()
        if existing is not None:
            if existing[2] == digest or self._same_contingent_admission(db, existing[0], tx):
                return LedgerReceipt(existing[0], existing[1])
            _record_break(db, scope, timestamp, "IDEMPOTENCY_CONFLICT", event_id, payload.encode("ascii"))
            return IdempotencyConflictError("economic event key already bound to different payload")
        stop = tx.strategy_stop
        if stop is not None:
            stop.validate_transition(strategy_stop_for(db, scope, stop.strategy_id))
        grant = entry_grant(tx)
        if grant is not None:
            check_entry_grant(grant, strategy_stop_for(db, scope, grant.owner_strategy))
        if type(command) is ProposalAdmissionCommand:
            if has_open_break(db, scope):
                raise AdmissionsFrozenError("financial admissions frozen pending reconciliation")
            if _scope_seq(db, scope) != command.expected_ledger_seq:
                raise StaleAdmissionError("scoped ledger changed since decision")
            if command.spot_risk is not None:
                _enforce_spot_risk(command.spot_risk, tx, *_scope_risk_inputs(db, scope))
        if tx.order_event is not None and tx.order_event.kind == OrderEventKind.BEGIN_SEND:
            attempt = _previous_attempt(db, scope, tx.order_event.order_id)
            _audit_arbitrage_launch(tx, timestamp, attempt)
            if attempt is not None and attempt.terms.side == "BUY" and has_open_break(db, scope):
                raise AdmissionsFrozenError("unreconciled account cannot transmit a buy")
        head = db.execute("SELECT seq,tx_sha256 FROM ledger_transactions ORDER BY seq DESC LIMIT 1").fetchone()
        seq, previous_hash = (1, _GENESIS) if head is None else (head[0] + 1, head[1])
        try:
            previous = _scales_and_balances(db, scope, {p.account for p in tx.postings})
            validate_reconciliation_postings(tx, previous, event_id)
            prior_order = self._check_order(db, scope, tx, previous)
            self._check_contingent_buy(db, scope, tx, timestamp, seq)
            self._check_capital(db, scope, tx, previous, parse_ts(timestamp))
            for parent in tx.parent_settlements:
                state = _previous_attempt(db, scope, parent.order_id)
                receipt = _settlement_record(db, scope, parent.order_id)
                _check_parent(tx, parent, state, receipt, timestamp)
            balances = DoubleEntryLedger.apply(tx, previous)
            existing_lots = _scope_lots(db, scope)
            self._check_barrier(db, scope, tx, existing_lots, parse_ts(timestamp))
            self._check_protection(db, scope, tx, prior_order, existing_lots)
            lots = _apply_lots(existing_lots, tx.lot_events, seq)
            _verify_lot_commit(db, scope, existing_lots, lots, balances)
        except AccountingInvariantError as error:
            if observation is None:
                raise
            _record_break(db, scope, timestamp, "OBSERVED_FACT_INVARIANT_FAILED", event_id, payload.encode("ascii"))
            return error
        tx_hash = _digest(_encode([seq, timestamp, digest, previous_hash]))
        db.execute(
            "INSERT INTO ledger_transactions(seq,environment,venue_id,account_id,idempotency_key,decision_id,"
            "origin_frame_id,command_class,event_kind,ts_committed,payload_json,payload_sha256,prev_tx_sha256,tx_sha256) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (seq, *scope, tx.idempotency_key, tx.decision_id, tx.origin_frame_id, classification,
             tx.event_kind, timestamp, payload, digest, previous_hash, tx_hash),
        )
        _write_postings(db, scope, seq, tx, balances)
        if tx.event_kind == EXTERNAL_ACCOUNT_CHANGE:
            _record_break(db, scope, timestamp, EXTERNAL_ACCOUNT_CHANGE, event_id, observation.payload)
        if lots:
            _write_lots(db, scope, seq, tx.lot_events, lots)
        return LedgerReceipt(seq, tx_hash)

    @staticmethod
    def _same_contingent_admission(db, seq, tx):
        event = tx.order_event
        if event is None or event.contingent_buy_sha256 is None:
            return False
        row = db.execute("SELECT json_extract(payload_json,'$.order_event.contingent_buy_sha256') "
                         "FROM ledger_transactions WHERE seq=?", (seq,)).fetchone()
        return row == (event.contingent_buy_sha256,)

    @staticmethod
    def _check_contingent_buy(db, scope, tx, timestamp, seq):
        if tx.contingent_buy is not None:
            plan = tx.contingent_buy
            cash = LedgerAccount(plan.quote, AccountClass.ASSET_AVAILABLE)
            available = _scales_and_balances(db, scope, (cash,))[cash]
            existing = _previous_attempt(db, scope, plan.order_id)
            validate_queued_buy(tx, existing is not None, available, epoch_ns(parse_ts(timestamp)), _known_ns(db, scope))
        elif tx.order_event is not None and tx.order_event.kind == OrderEventKind.ADMIT:
            validate_contingent_admission(db, scope, tx, epoch_ns(parse_ts(timestamp)), seq)

    @staticmethod
    def _replay_contingent_buy(db, tx, orders, balances, at, prior_time, seq):
        if tx.contingent_buy is not None:
            plan = tx.contingent_buy
            cash = balances.get(LedgerAccount(plan.quote, AccountClass.ASSET_AVAILABLE), 0)
            validate_queued_buy(tx, plan.order_id in orders, cash, epoch_ns(at), epoch_ns(prior_time) if prior_time else 0)
        elif tx.order_event is not None and tx.order_event.kind == OrderEventKind.ADMIT:
            validate_contingent_admission(db, _scope(tx.scope), tx, epoch_ns(at), seq)

    @staticmethod
    def _replay_capital(tx, balances, orders, leases, owners, at):
        event, order = tx.lease_event, tx.order_event
        if event is not None:
            lease_id = event.lease_id
            unsettled = any(lease_id == lease and orders[order_id].lifecycle != OrderLifecycle.CLOSED
                            for order_id, lease in owners.items()) if event.kind == LeaseEventKind.RELEASE else False
            leases[lease_id] = check_lease_effect(tx, leases.get(lease_id), balances, at, unsettled=unsettled)
        else:
            check_lease_effect(tx, leases.get(tx.capital_lease_id), balances, at)
        if tx.capital_lease_id is not None:
            owners[order.order_id] = tx.capital_lease_id
            if order.terms.arbitrage is not None and not order.order_id.startswith("arb-unwind:"):
                terms = order.terms.arbitrage
                _require_arbitrage_recovery(leases.get(tx.capital_lease_id), leases.get(terms.recovery_lease_id), terms, at)
        if order is not None:
            owner = owners.get(order.order_id)
            if owner is not None:
                check_lease_send(order, leases.get(owner), at)
                attempt = orders.get(order.order_id)
                if (order.kind == OrderEventKind.BEGIN_SEND and attempt.terms.arbitrage is not None
                        and not order.order_id.startswith("arb-unwind:")):
                    terms = attempt.terms.arbitrage
                    _require_arbitrage_recovery(leases.get(owner), leases.get(terms.recovery_lease_id), terms, at)
            return_order_residual(tx, owner, balances)

    @staticmethod
    def _check_capital(db, scope, tx, balances, at):
        event, order = tx.lease_event, tx.order_event
        lease_id = event.lease_id if event is not None else tx.capital_lease_id
        lease = load_lease(db, scope, lease_id) if lease_id is not None else None
        if (tx.capital_lease_id is not None and lease is not None and lease.grant.pool_id == "arb-recovery"
                and (order.terms.arbitrage is None or not order.order_id.startswith("arb-unwind:"))):
            raise ValueError("arbitrage recovery capital requires a confirmed unwind")
        if (event is not None and event.kind != LeaseEventKind.GRANT and lease is not None
                and lease.grant.pool_id == "arb-recovery" and _recovery_is_encumbered(db, scope[0], lease_id, at)):
            raise ValueError("arbitrage recovery capital is still bound to the unresolved route")
        if (order is not None and order.kind == OrderEventKind.ADMIT and order.terms.arbitrage is not None
                and not order.order_id.startswith("arb-unwind:")):
            terms = order.terms.arbitrage
            _require_arbitrage_recovery(lease, load_lease(db, scope, terms.recovery_lease_id), terms, at)
        unsettled = False
        if event is not None and event.kind == LeaseEventKind.RELEASE and lease is not None:
            balances = balances | _hold_balances(db, scope, LEASE_PREFIX + lease_id)
            unsettled = any(
                (attempt := _previous_attempt(db, scope, order_id)) is None or attempt.lifecycle != OrderLifecycle.CLOSED
                for order_id in linked_orders(db, scope, lease_id)
            )
        check_lease_effect(tx, lease, balances, at, unsettled=unsettled)
        if order is not None and order.kind in (OrderEventKind.BEGIN_SEND, OrderEventKind.SETTLED, OrderEventKind.VOID_UNSENT):
            owner = funding_lease(db, scope, order.order_id)
            if owner is not None:
                primary = load_lease(db, scope, owner)
                check_lease_send(order, primary, at)
                if order.kind == OrderEventKind.BEGIN_SEND:
                    terms = _previous_attempt(db, scope, order.order_id).terms.arbitrage
                    if terms is not None and not order.order_id.startswith("arb-unwind:"):
                        _require_arbitrage_recovery(primary, load_lease(db, scope, terms.recovery_lease_id), terms, at)
            if order.kind != OrderEventKind.BEGIN_SEND:
                return_order_residual(tx, owner, _hold_balances(db, scope, order.order_id))

    @staticmethod
    def _check_order(db, scope, tx, balances):
        event = tx.order_event
        if event is None:
            order_ids = {a.sub_key for a in balances if a.account_class == AccountClass.RESERVATION_HOLD}
            tracked = {key for key in order_ids if _previous_attempt(db, scope, key) is not None}
            _validate_order_postings(tx, balances, tracked)
            return None
        previous = _previous_attempt(db, scope, event.order_id)
        _checked_order(previous, event)
        prior = (balances | _hold_balances(db, scope, event.order_id)
                 if event.kind in (OrderEventKind.SETTLED, OrderEventKind.VOID_UNSENT) else balances)
        _validate_order_postings(tx, prior, {}, previous)
        return previous
