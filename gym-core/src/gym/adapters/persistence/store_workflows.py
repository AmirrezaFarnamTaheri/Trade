"""Arbitrage and maker workflow mixin for FinancialStore."""

import json
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

from ...domain.accounting.arbitrage_exposure import ARBITRAGE_HEDGE_BREACH
from ...domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from ...domain.accounting.order_attempt import (
    MAKER_REFRESH_TRIGGERED,
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
    apply_order_event,
)
from ...domain.model import (
    iso,
    parse_ts,
)
from ..sqlite_access import open_readonly_sqlite
from .capital_leases import (
    funding_lease,
    load_lease,
)
from .reconciliation_resolutions import has_open_break
from .store_contracts import (
    AdmissionsFrozenError,
    ArbitrageRecoverySnapshot,
    ArbitrageRiskProgress,
    IdempotencyConflictError,
    MakerCancellationProgress,
    ObservedFactCommand,
    ProposalAdmissionCommand,
    StaleAdmissionError,
    _arbitrage_admission_contract,
    _encode,
    _maker_ladder_contract,
    _scope,
    _scope_seq,
)
from .store_lifecycle_audits import (
    _arbitrage_launch_group,
    _breach_payload,
    _hold_balances,
    _record_unresolved_unwind,
    _recovery_slot,
    _remaining_unwind_base,
    _route_exposure,
    _route_latest_fact,
    _scope_matched_fractions,
    _validate_unwind_command,
    _validate_unwind_effect,
)
from .store_order_audits import (
    _arbitrage_keys,
    _check_maker_replacement,
    _maker_cancel_due,
    _maker_drift_exceeds,
    _maker_group,
    _maker_has_successor,
    _order_time,
    _previous_attempt,
    _read_order,
    _unwind_ids,
)
from .strategy_stops import (
    close_retired_entry,
    retired_entry_action,
)


def _existing_maker_trigger(db, scope_key, ladder_id, instrument_id, key, timestamp):
    before = _scope_seq(db, scope_key) + 1
    if _maker_has_successor(db, scope_key, ladder_id, before):
        return False
    row = db.execute(
        "SELECT ts_committed, payload FROM observed_venue_events o JOIN ledger_transactions l "
        "USING(environment,venue_id,account_id,idempotency_key) "
        "WHERE (environment,venue_id,account_id)=(?,?,?) AND o.obs_event_id=?",
        (*scope_key, key),
    ).fetchone()
    if row is None:
        return None
    if json.loads(row[1])["instrument_id"] != instrument_id:
        raise ValueError("maker refresh market must match the admitted ladder")
    if row[0] > timestamp:
        raise StaleAdmissionError("maker refresh precedes the recorded trigger")
    return True


def _batch_maker_history(db, scope_key, order_ids):
    placeholders = ",".join("?" * len(order_ids))
    rows = db.execute(
        f"SELECT json_extract(payload_json,'$.order_event.order_id'), ts_committed, json_extract(payload_json,'$.order_event') "
        f"FROM ledger_transactions WHERE (environment,venue_id,account_id)=(?,?,?) "
        f"AND json_extract(payload_json,'$.order_event.order_id') IN ({placeholders}) ORDER BY seq",
        (*scope_key, *order_ids),
    )
    latest_ts, attempts = {}, {}
    for oid, ts_committed, raw_event in rows:
        latest_ts[oid] = ts_committed
        attempts[oid] = apply_order_event(attempts.get(oid), _read_order(json.loads(raw_event)))
    return latest_ts, attempts


def _maker_cancellation_actions(db, scope_key, ladder_id, timestamp):
    actions, pending = [], []
    before_seq = _scope_seq(db, scope_key) + 1
    group = _maker_group(db, scope_key, ladder_id, before_seq)
    if not group:
        raise ValueError("maker ladder does not exist in this account")
    latest_ts, attempts = _batch_maker_history(db, scope_key, [order.order_id for order, _ in group])
    for order, lease_id in group:
        if latest_ts[order.order_id] > timestamp:
            raise StaleAdmissionError("maker cancellation precedes recorded order history")
        attempt = attempts[order.order_id]
        if attempt.lifecycle == OrderLifecycle.CLOSED:
            continue
        action = retired_entry_action(attempt)
        if action != OrderEventKind.VOID_UNSENT:
            pending.append(order.order_id)
            if action != OrderEventKind.BEGIN_CANCEL or not _maker_cancel_due(
                db, scope_key, attempt, timestamp, before_seq,
            ):
                continue
        actions.append((attempt, action, lease_id))
    return actions, tuple(pending)


def _group_portfolio_revisions(commands):
    """All admissions in an atomic group must use one explicit portfolio policy and revision vector."""
    orders = [command for command in commands if command.transaction.order_event is not None]
    vectors = [command.portfolio_scope_revisions for command in orders]
    if not any(vectors):
        return {}
    initial = vectors[0]
    if not initial or any(vector != initial for vector in vectors):
        raise ValueError("atomic group requires one portfolio revision vector")
    policy = orders[0].spot_risk.policy.body()
    if any(command.spot_risk.policy.body() != policy for command in orders):
        raise ValueError("atomic group requires one portfolio risk policy")
    revisions = dict(initial)
    if any(revisions.get(command.transaction.scope) != command.expected_ledger_seq for command in commands):
        raise ValueError("atomic group portfolio vector must include every touched scope")
    return revisions


def _rebase_group_command(command, sequence, revisions):
    vector = tuple((scope, revisions[scope]) for scope, _ in command.portfolio_scope_revisions)
    return replace(command, expected_ledger_seq=sequence, portfolio_scope_revisions=vector)


class _FinancialWorkflowsMixin:
    """Arbitrage route lifecycle and maker-ladder workflows."""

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
        revisions = _group_portfolio_revisions(commands)
        db.execute("SAVEPOINT arbitrage_admission")
        for command in commands:
            scope = _scope(command.transaction.scope)
            adjusted = _rebase_group_command(command, expected[scope], revisions)
            result = self._commit_command(db, adjusted, timestamp)
            if isinstance(result, ValueError):
                db.execute("ROLLBACK TO arbitrage_admission")
                db.execute("RELEASE arbitrage_admission")
                return self._commit_command(db, adjusted, timestamp)
            inserted = result.seq > before
            if receipts and inserted != (receipts[0].seq > before):
                raise StaleAdmissionError("arbitrage route cannot mix existing and new reservations")
            if inserted and not receipts and parse_ts(timestamp) > observed_through:
                raise StaleAdmissionError("arbitrage observations expired before route admission")
            receipts.append(result)
            expected[scope] = result.seq
            if revisions:
                revisions[command.transaction.scope] = result.seq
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
        return _arbitrage_launch_group(db, environment, keys, before_seq)

    def scoped_arbitrage_attempts(self, scope, *, at):
        with self._workflow_read() as db:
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
        with closing(open_readonly_sqlite(self.path)) as db:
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
        revisions = _group_portfolio_revisions(commands)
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
            receipt = self._commit_command(db, _rebase_group_command(command, sequence, revisions), timestamp)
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
            if revisions:
                revisions[slot.scope] = sent.seq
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
        with self._workflow_read() as db:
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

    def pending_maker_refresh(self, scope, ladder_id, instrument_id, *, at):
        """Read a triggered cancellation that has no transition due at this clock."""
        scope_key, timestamp = _scope(scope), iso(at)
        with self._workflow_read() as db:
            db.execute("BEGIN")
            ready = _existing_maker_trigger(
                db, scope_key, ladder_id, instrument_id, "maker-refresh:" + ladder_id, timestamp,
            )
            if ready is not True:
                return ready
            actions, pending = _maker_cancellation_actions(db, scope_key, ladder_id, timestamp)
            if pending and not actions:
                return MakerCancellationProgress((), pending)
            return None

    def trigger_maker_refresh(self, scope, ladder_id, instrument_id, mid, available_at, *, at):
        if type(mid) is not Decimal or not mid.is_finite() or mid <= 0 or available_at > at:
            raise ValueError("maker refresh requires a positive available midpoint")
        scope_key, timestamp = _scope(scope), iso(at)
        key = "maker-refresh:" + ladder_id
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            ready = _existing_maker_trigger(db, scope_key, ladder_id, instrument_id, key, timestamp)
            if ready is not None:
                return ready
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
        with closing(open_readonly_sqlite(self.path)) as db:
            db.execute("BEGIN")
            actions, pending = _maker_cancellation_actions(db, scope_key, ladder_id, timestamp)
        if not actions:
            return MakerCancellationProgress((), pending)
        receipts = []
        with self._write() as db:
            actions, pending = _maker_cancellation_actions(db, scope_key, ladder_id, timestamp)
            for attempt, action, lease_id in actions:
                order_id = attempt.order_id
                reserves = _hold_balances(db, scope_key, order_id)
                tx = close_retired_entry(scope, attempt, action, lease_id, reserves)
                if action == OrderEventKind.BEGIN_CANCEL:
                    tx = replace(tx, idempotency_key=f"maker-cancel:{order_id}:{attempt.cancel_attempts + 1}")
                receipt = self._commit_command(db, tx, timestamp)
                if isinstance(receipt, ValueError):
                    raise receipt
                receipts.append(receipt)
        return MakerCancellationProgress(tuple(receipts), pending)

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
        revisions = _group_portfolio_revisions(commands)
        db.execute("SAVEPOINT maker_ladder")
        for command in commands:
            adjusted = _rebase_group_command(command, expected, revisions)
            result = self._commit_command(db, adjusted, timestamp)
            if isinstance(result, ValueError):
                db.execute("ROLLBACK TO maker_ladder")
                db.execute("RELEASE maker_ladder")
                # Preserve the journal's idempotency conflict evidence without admitting any rung.
                return self._commit_command(db, adjusted, timestamp)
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
            if revisions:
                revisions[command.transaction.scope] = result.seq
        db.execute("RELEASE maker_ladder")
        return tuple(receipts)
