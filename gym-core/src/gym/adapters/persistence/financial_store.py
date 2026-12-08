"""Transactional, idempotent SQLite journal for simulated financial state."""

import json
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from ...domain.accounting.arbitrage_exposure import ARBITRAGE_HEDGE_BREACH
from ...domain.accounting.capital import (
    LEASE_PREFIX,
    validate_lease_id,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    DoubleEntryLedger,
    LedgerAccount,
    LedgerScope,
)
from ...domain.accounting.lot_projection import ThesisLot
from ...domain.accounting.order_attempt import (
    MAKER_REFRESH_TRIGGERED,
    OrderEventKind,
    OrderLifecycle,
    ParentSettlement,
)
from ...domain.accounting.reconciliation import (
    EXTERNAL_ACCOUNT_CHANGE,
    RECONCILIATION_RESOLUTION,
    external_account_postings,
    reconciliation_key,
)
from ...domain.accounting.settlement_buy import (
    CONTINGENT_BUY_PLAN,
    ContingentBuyPlan,
)
from ...domain.execution.workflows import epoch_ns
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import (
    iso,
    now_utc,
    parse_ts,
)
from ..sqlite_migrations import (
    enable_wal,
    execute_schema,
)
from .barrier_triggers import load_trigger
from .capital_leases import (
    funding_lease,
    load_lease,
)
from .reconciliation_resolutions import (
    pending_reconciliations,
    resolution_transaction,
    validate_reconciliation_postings,
)
from .settlement_buys import (
    funded_sales,
    load_contingent_buy,
    pending_buy_keys,
)
from .store_contracts import (
    _GENESIS,
    _IMMUTABLE,  # noqa: F401
    _LOT_SCHEMA,  # noqa: F401
    _ORDER_INDEX,  # noqa: F401
    _SCHEMA,  # noqa: F401
    MAX_ARBITRAGE_UNWIND_ATTEMPTS,
    AdmissionsFrozenError,
    ArbitrageRecoverySlot,
    ArbitrageRecoverySnapshot,
    ArbitrageRiskProgress,
    BarrierSchedule,
    BarrierState,
    ContingentBuyState,
    IdempotencyConflictError,
    LedgerReceipt,
    MakerCancellationProgress,
    ObservedFactCommand,
    ProposalAdmissionCommand,
    StaleAdmissionError,
    VerifiedScope,
    _account_key,
    _encode,
    _known_ns,
    _scales_and_balances,
    _scope,
    _scope_seq,
)
from .store_lifecycle_audits import (
    _audit_arbitrage_launch,
    _audit_maker_lifecycle,
    _audit_transaction,
    _check_parent,
    _checked_order,
    _hold_balances,
    _lock_evidence_rows,  # noqa: F401
    _migrate_transaction_class,
    _settlement_record,
    _validate_order_postings,
)
from .store_order_audits import (
    _apply_lots,
    _enforce_spot_risk,
    _lot_body,
    _lot_from_body,
    _owned_quantities,
    _ownership,
    _previous_attempt,
    _protective_orders,
    _record_break,
    _record_observation,
    _scope_lots,
    _scope_risk_inputs,
    _write_lots,  # noqa: F401
)
from .store_replay import _FinancialReplayMixin
from .store_workflows import _FinancialWorkflowsMixin
from .strategy_stops import strategy_stop_for

__all__ = [
    "AdmissionsFrozenError",
    "ArbitrageRecoverySlot",
    "ArbitrageRecoverySnapshot",
    "ArbitrageRiskProgress",
    "BarrierSchedule",
    "BarrierState",
    "ContingentBuyState",
    "FinancialStore",
    "IdempotencyConflictError",
    "LedgerReceipt",
    "MAX_ARBITRAGE_UNWIND_ATTEMPTS",
    "MakerCancellationProgress",
    "ObservedFactCommand",
    "ProposalAdmissionCommand",
    "StaleAdmissionError",
    "VerifiedScope",
]


_WORKFLOW_READER = ContextVar("workflow_reader", default=None)


class FinancialStore(_FinancialWorkflowsMixin, _FinancialReplayMixin):
    """Commit durable events in a process-safe transaction."""

    @staticmethod
    def _persist_lots(db, scope, seq, events, changed):
        """Retain the public fault-injection seam as an explicit replay dependency."""
        return _write_lots(db, scope, seq, events, changed)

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

    @contextmanager
    def workflow_reader(self):
        """Reuse a read-only handle while giving every poll query a fresh transaction."""
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            token = _WORKFLOW_READER.set((self, db))
            try:
                yield
            finally:
                _WORKFLOW_READER.reset(token)

    @contextmanager
    def _workflow_read(self):
        reader = _WORKFLOW_READER.get()
        if reader is not None and reader[0] is self:
            with reader[1] as db:
                yield db
        else:
            with self.workflow_reader():
                with _WORKFLOW_READER.get()[1] as db:
                    yield db

    def scope_sequence(self, scope: LedgerScope) -> int:
        with self._workflow_read() as db:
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
        with self._workflow_read() as db:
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
        with self._workflow_read() as db:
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

    def quarantine_observation(self, observation: ObservedFactCommand) -> str:
        """Retain untranslated evidence and freeze admission without inventing postings.

        This is deliberately separate from a financial transaction: an unknown
        order or impossible fee cannot be safely projected into valid balances.
        Its immutable evidence and unresolved break survive restart and replay.
        """
        if type(observation) is not ObservedFactCommand:
            raise ValueError("typed observed fact required for quarantine")
        scope = _scope(observation.transaction.scope)
        with self._write() as db:
            matched = _record_observation(db, scope, observation)
            reason = "OBSERVATION_TRANSLATION_FAILED" if matched else "OBSERVATION_ID_CONFLICT"
            _record_break(db, scope, iso(observation.ts_recv), reason, observation.obs_event_id, observation.payload)
        if not matched:
            raise IdempotencyConflictError("observation ID already bound to different evidence")
        return sha256(observation.payload).hexdigest()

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
