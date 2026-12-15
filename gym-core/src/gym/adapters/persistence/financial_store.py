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
from ...domain.accounting.cash_fx import CashFXEvent, CashFXPhase
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    DoubleEntryLedger,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
    cash_fx_transaction,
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
from ...domain.spot_risk import SpotAdmissionRisk, SpotRiskInputsUnavailable
from ..sqlite_access import open_existing_writable_sqlite, open_readonly_sqlite
from ..sqlite_migrations import (
    enable_wal,
    preflight_schema,
)
from .barrier_triggers import load_trigger
from .capital_leases import (
    funding_lease,
    load_lease,
)
from .cash_fx import validate_fx_state
from .investment_income import validate_income_state
from .portfolio_mandates import (
    MandateRegistration,
    mandated_send_policy,
    registered_mandate,
    revalidate_reserved_order,
    scope_prefix,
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
    PortfolioRiskObservation,
    ProposalAdmissionCommand,
    StaleAdmissionError,
    VerifiedScope,
    _account_key,
    _encode,
    _known_ns,
    _read_portfolio_revisions,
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
    _settlement_record,
    _validate_order_postings,
)
from .store_order_audits import (
    _apply_lots,
    _enforce_portfolio_risk,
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
from .store_schema import (
    _IMMUTABLE,  # noqa: F401
    _LOT_SCHEMA,  # noqa: F401
    _ORDER_INDEX,  # noqa: F401
    _SCHEMA,  # noqa: F401
    _lock_evidence_rows,  # noqa: F401
    _migrate_transaction_class,  # noqa: F401
    financial_schema_version,
    migrate_financial_schema,
)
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


def _verified_scope(db, receipt, scope, balances, lots, orders, capital, strategies, barriers, clocks):
    breaks = pending_reconciliations(db, scope)
    accounts = balances.get(scope, {})
    return VerifiedScope(
        receipt, _scope_seq(db, scope),
        tuple((account, accounts[account]) for account in sorted(accounts, key=_account_key) if accounts[account]),
        tuple(lots.get(scope, {}).values()), tuple(orders.get(scope, {}).values()),
        tuple(capital.get(scope, {}).values()), len(breaks), clocks.get(scope),
        tuple(strategies.get(scope, {}).values()), tuple(barriers.get(scope, {}).values()), breaks,
        registered_mandate(db, LedgerScope(FinancialEnvironment(scope[0]), *scope[1:])),
    )


def _portfolio_replay_inputs(portfolio, revisions, balances, orders):
    inputs = {}
    for selected, revision in portfolio:
        key = _scope(selected)
        if revisions.get(key, 0) != revision:
            raise ValueError("portfolio revision disagrees with historical journal prefix")
        inputs[selected] = (tuple(balances.get(key, {}).items()), tuple(orders.get(key, {}).values()))
    return inputs


def _replay_admission_risk(tx, risk, portfolio, revisions, balances, orders):
    if risk is not None:
        key = _scope(tx.scope)
        _enforce_spot_risk(risk, tx, balances[key].items(), orders[key].values())
    if portfolio:
        _enforce_portfolio_risk(risk, tx, _portfolio_replay_inputs(portfolio, revisions, balances, orders))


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
            migrate_financial_schema(db)

    @contextmanager
    def _write(self, *, initialize=False):
        connection = (sqlite3.connect(self.path, timeout=5) if initialize
                      else open_existing_writable_sqlite(self.path, timeout=5))
        with closing(connection) as db, db:
            db.execute("PRAGMA foreign_keys=OFF" if initialize else "PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            if initialize:
                preflight_schema(db, financial_schema_version)
                enable_wal(db)
            db.execute("BEGIN IMMEDIATE")
            yield db

    @contextmanager
    def workflow_reader(self):
        """Reuse a read-only handle while giving every poll query a fresh transaction."""
        with closing(open_readonly_sqlite(self.path)) as db:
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
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            result = {}
            for scope, scales in accounts.items():
                scope_key = _scope(scope)
                assets = tuple(LedgerAccount(scale, AccountClass.ASSET_AVAILABLE) for scale in scales)
                balances = _scales_and_balances(db, scope_key, assets)
                result[scope] = _scope_seq(db, scope_key), {row.scale: qty for row, qty in balances.items()}
            return result

    def assess_spot_risk(self, scope, expected_seq, risk, terms, quantity, quote_reserve):
        risk.policy.validate_stress_coordinates()
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            scope = _scope(scope)
            if _scope_seq(db, scope) != expected_seq:
                raise StaleAdmissionError("scoped ledger changed since decision")
            balances, attempts = _scope_risk_inputs(db, scope)
        return risk.assess(balances, attempts, terms, quantity, quote_reserve)

    def balance(self, scope: LedgerScope, account: LedgerAccount) -> int:
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            return _scales_and_balances(db, _scope(scope), (account,))[account]

    def lots(self, scope: LedgerScope) -> tuple[ThesisLot, ...]:
        with closing(open_readonly_sqlite(self.path)) as db:
            return tuple(_scope_lots(db, _scope(scope)).values())

    def attempt(self, scope: LedgerScope, order_id: str):
        with closing(open_readonly_sqlite(self.path)) as db:
            return _previous_attempt(db, _scope(scope), order_id)

    def reservations(self, scope: LedgerScope, order_id: str):
        with closing(open_readonly_sqlite(self.path)) as db:
            return {account.scale: qty for account, qty in _hold_balances(db, _scope(scope), order_id).items() if qty}

    def capital_lease(self, scope: LedgerScope, lease_id: str):
        validate_lease_id(lease_id)
        with closing(open_readonly_sqlite(self.path)) as db:
            return load_lease(db, _scope(scope), lease_id)

    def capital_lease_snapshot(self, scope: LedgerScope, lease_id: str):
        validate_lease_id(lease_id)
        scope_key = _scope(scope)
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            sequence = _scope_seq(db, scope_key)
            lease = load_lease(db, scope_key, lease_id)
            amounts = _hold_balances(db, scope_key, LEASE_PREFIX + lease_id) if lease is not None else {}
            return sequence, lease, {account.scale: qty for account, qty in amounts.items() if qty}

    def order_funding_lease(self, scope: LedgerScope, order_id: str):
        with closing(open_readonly_sqlite(self.path)) as db:
            return funding_lease(db, _scope(scope), order_id)

    def barrier_state(self, scope: LedgerScope, lot_id: str) -> BarrierState:
        scope_key = _scope(scope)
        with closing(open_readonly_sqlite(self.path)) as db:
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
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            return any(order.lifecycle != OrderLifecycle.CLOSED for order in _protective_orders(db, _scope(scope), lot_id))

    def protective_attempt_count(self, scope, lot_id):
        with closing(open_readonly_sqlite(self.path)) as db:
            return sum(1 for _ in _protective_orders(db, _scope(scope), lot_id))

    def settled_parent(self, scope: LedgerScope, order_id: str):
        with closing(open_readonly_sqlite(self.path)) as db:
            row = _settlement_record(db, _scope(scope), order_id)
        return ParentSettlement(order_id, row[0]) if row else None

    def contingent_buy_state(self, scope, order_id):
        scope_key = _scope(scope)
        before_seq = 2**63 - 1
        with closing(open_readonly_sqlite(self.path)) as db:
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
        with closing(open_readonly_sqlite(self.path)) as db:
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

    def register_portfolio_risk(self, mandate, expected_revisions, *, committed_at):
        """Commit a fixed-membership simulated risk policy or its explicit successor."""
        if not isinstance(committed_at, datetime) or committed_at.utcoffset() is None:
            raise ValueError("aware portfolio mandate registration time required")
        registration = MandateRegistration(mandate, expected_revisions)
        with self._write() as db:
            result = self._commit_command(db, registration.transaction(), iso(committed_at),
                                          mandate_registration=registration)
        if isinstance(result, ValueError):
            raise result
        return result

    def portfolio_admission_context(self, scope, expected_seq, *, order_id=None):
        """Read the mandate and one coherent scope vector for a decision; commit rechecks both."""
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            if order_id is not None:
                prior = db.execute("SELECT payload_json FROM ledger_transactions WHERE "
                                   "(environment,venue_id,account_id,idempotency_key)=(?,?,?,?)",
                                   (*_scope(scope), "admit:" + order_id)).fetchone()
                if prior is not None:
                    body = json.loads(prior[0])
                    if "portfolio_scope_revisions" not in body:
                        return None
                    vector = _read_portfolio_revisions(body["portfolio_scope_revisions"])
                    if dict(vector).get(scope) != expected_seq:
                        raise StaleAdmissionError("retry requires its original portfolio revision")
                    return SpotAdmissionRisk.from_body(body["spot_risk"]).policy, vector
            mandate = registered_mandate(db, scope)
            if mandate is None:
                return None
            vector = tuple((member, scope_prefix(db, member, 2**63 - 1)[0]) for member in mandate.scopes)
            if dict(vector)[scope] != expected_seq:
                raise StaleAdmissionError("portfolio mandate scope changed since decision")
            return mandate.policy, vector

    def execute_cash_fx(self, scope, terms, expected_seq, *, origin_frame_id, committed_at):
        """Commit a finite simulated FX quote against a current scoped cash revision."""
        if not isinstance(committed_at, datetime) or committed_at.utcoffset() is None:
            raise ValueError("aware FX execution time required")
        event = CashFXEvent(CashFXPhase.EXECUTE, terms)
        transaction = cash_fx_transaction(scope, event, origin_frame_id)
        return self.commit_transaction(ProposalAdmissionCommand(transaction, expected_seq), committed_at=committed_at)

    def settle_cash_fx(self, scope, terms, *, committed_at):
        """Release an already recorded FX receivable after its modeled arrival."""
        if not isinstance(committed_at, datetime) or committed_at.utcoffset() is None:
            raise ValueError("aware FX settlement time required")
        transaction = cash_fx_transaction(scope, CashFXEvent(CashFXPhase.SETTLE, terms))
        return self.commit_transaction(transaction, committed_at=committed_at)

    def verify(self) -> LedgerReceipt:
        return self._verify_file(self.path)

    @classmethod
    def scope_snapshot(cls, path: Path, scope: LedgerScope) -> VerifiedScope:
        """Rebuild one simulated account in a read-only SQLite snapshot."""
        return cls.scopes_snapshot(path, (scope,))[scope]

    @classmethod
    def scopes_snapshot(cls, path: Path, scopes: tuple[LedgerScope, ...]) -> dict[LedgerScope, VerifiedScope]:
        """Verify selected scopes against one immutable read transaction and journal head."""
        if (type(scopes) is not tuple or not 1 <= len(scopes) <= 64
                or any(type(scope) is not LedgerScope for scope in scopes) or len(set(scopes)) != len(scopes)):
            raise ValueError("a bounded tuple of unique ledger scopes is required")
        if len({scope.environment for scope in scopes}) != 1:
            raise ValueError("portfolio snapshot cannot mix financial environments")
        snapshots = cls._verify_file(Path(path), tuple(map(_scope, scopes)))
        return dict(zip(scopes, snapshots, strict=True))

    @classmethod
    def assess_portfolio_spot_risk(cls, path, scope_sequences, proposal_scope, risk, terms, quantity, quote_reserve):
        """Read-only preflight; local order admission remains independently mandatory."""
        if (type(scope_sequences) is not dict or proposal_scope not in scope_sequences
                or any(type(seq) is not int or seq < 0 for seq in scope_sequences.values())
                or type(risk) is not SpotAdmissionRisk):
            raise ValueError("explicit scoped revision vector and typed risk required")
        risk.policy.validate_stress_coordinates()
        snapshots = cls.scopes_snapshot(path, tuple(scope_sequences))
        for scope, snapshot in snapshots.items():
            if snapshot.scope_seq != scope_sequences[scope]:
                raise StaleAdmissionError("portfolio scope changed since decision")
            if not snapshot.scope_seq or snapshot.reconciliation_breaks:
                raise SpotRiskInputsUnavailable("portfolio scope is empty or unreconciled")
        report = risk.assess_scopes({scope: (snapshot.balances, snapshot.orders)
                                     for scope, snapshot in snapshots.items()},
                                    proposal_scope, terms, quantity, quote_reserve)
        return PortfolioRiskObservation(next(iter(snapshots.values())).head,
                                        tuple(scope_sequences.items()), proposal_scope, report)

    @classmethod
    def _verify_file(cls, path, target_scopes=None):
        """Replay a single read snapshot and compare its journal, evidence and balance projection."""
        with closing(open_readonly_sqlite(path)) as db:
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
            revisions = {}
            seq, head = 0, _GENESIS
            rows = db.execute(
                "SELECT seq,environment,venue_id,account_id,idempotency_key,decision_id,origin_frame_id,command_class,"
                "event_kind,ts_committed,payload_json,payload_sha256,prev_tx_sha256,tx_sha256 "
                "FROM ledger_transactions ORDER BY seq"
            )
            for row in rows:
                tx, risk, portfolio = _audit_transaction(db, row, seq + 1, head)
                scope = _scope(tx.scope)
                state = balances.setdefault(scope, {})
                orders = order_state.setdefault(scope, {})
                prior_order = orders.get(tx.order_event.order_id) if tx.order_event is not None else None
                _replay_admission_risk(tx, risk, portfolio, revisions, balances, order_state)
                mandate = mandated_send_policy(db, tx, row[9], row[0])
                if mandate is not None:
                    revalidate_reserved_order(db, tx, mandate, {
                        member: (tuple(balances.get(_scope(member), {}).items()),
                                 tuple(order_state.get(_scope(member), {}).values())) for member in mandate.scopes
                    }, row[0])
                validate_fx_state(tx, state.items())
                validate_income_state(tx, state.items(), historical=True)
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
                revisions[scope] = seq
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
            if target_scopes is None:
                return receipt
            return tuple(_verified_scope(db, receipt, scope, balances, lot_state, order_state, capital_state,
                                         strategy_state, barrier_state, known_through) for scope in target_scopes)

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
