"""Schema definitions, ledger command/snapshot types, and contract builders."""

import json
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from ...domain.accounting.arbitrage_exposure import ArbitrageExposure
from ...domain.accounting.capital import (
    CapitalLease,
    LeaseEventKind,
    StrategyStop,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    AccountingTransaction,
    LedgerAccount,
    LedgerScope,
)
from ...domain.accounting.lot_projection import ThesisLot
from ...domain.accounting.order_attempt import (
    OrderAttempt,
    OrderEventKind,
    maker_order_ids,
)
from ...domain.accounting.settlement_buy import ContingentBuyPlan
from ...domain.execution.workflows import (
    BarrierTrigger,
    epoch_ns,
)
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import parse_ts
from ...domain.spot_risk import SpotAdmissionRisk
from .reconciliation_resolutions import (
    PendingReconciliation,
)
from .settlement_buys import FundedSale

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
