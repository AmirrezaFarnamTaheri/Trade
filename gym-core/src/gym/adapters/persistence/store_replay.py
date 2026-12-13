"""Command admission and invariant replay mixin for FinancialStore."""

import json
from dataclasses import replace
from datetime import datetime
from hashlib import sha256

from ...domain.accounting.capital import (
    LEASE_PREFIX,
    STRATEGY_STOP,
    LeaseEventKind,
    LeaseState,
    StrategyStop,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    AccountingTransaction,
    DoubleEntryLedger,
    LedgerAccount,
)
from ...domain.accounting.lot_projection import LotEvent
from ...domain.accounting.order_attempt import (
    OrderEventKind,
    OrderLifecycle,
)
from ...domain.accounting.reconciliation import (
    EXTERNAL_ACCOUNT_CHANGE,
    RECONCILIATION_RESOLUTION,
)
from ...domain.execution.workflows import (
    PROTECTIVE_BARRIER_TRIGGER,
    BarrierTrigger,
    epoch_ns,
)
from ...domain.model import (
    iso,
    parse_ts,
)
from ...domain.spot_risk import SpotRiskDenied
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
    return_order_residual,
)
from .cash_fx import validate_fx_command, validate_fx_history, validate_fx_state
from .investment_income import (
    validate_income_command,
    validate_income_history,
    validate_income_state,
)
from .portfolio_mandates import (
    admitted_portfolio_risk,
    assess_reserved_order,
    mandated_send_policy,
    revalidate_reserved_order,
    scope_prefix,
    validate_mandated_admission,
    validate_registration_command,
    validate_registration_history,
)
from .protective_exits import (
    other_lot_reductions,
    protective_fill_lot_event,
    verify_lot_has_no_unsettled_exit,
    verify_protective_admission,
    verify_protective_fill,
)
from .reconciliation_resolutions import (
    has_open_break,
    validate_reconciliation_postings,
)
from .settlement_buys import (
    contingent_payload,
    validate_contingent_admission,
    validate_queued_buy,
)
from .store_contracts import (
    _GENESIS,
    AdmissionsFrozenError,
    IdempotencyConflictError,
    LedgerReceipt,
    ObservedFactCommand,
    ProposalAdmissionCommand,
    StaleAdmissionError,
    _account_key,
    _digest,
    _encode,
    _known_ns,
    _portfolio_revision_body,
    _scales_and_balances,
    _scope,
    _scope_seq,
)
from .store_lifecycle_audits import (
    _audit_arbitrage_launch,
    _check_parent,
    _checked_order,
    _hold_balances,
    _parent_payload,
    _recovery_is_encumbered,
    _release_settled_sale,
    _settlement_record,
    _validate_order_postings,
)
from .store_order_audits import (
    _apply_lots,
    _enforce_portfolio_risk,
    _enforce_spot_risk,
    _lot_body,
    _lot_from_body,
    _order_body,
    _previous_attempt,
    _protective_orders,
    _record_break,
    _record_observation,
    _require_arbitrage_recovery,
    _scope_balances,
    _scope_lots,
    _scope_risk_inputs,
    _verify_lot_commit,
    _write_lots,
    _write_postings,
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


def _portfolio_commit_inputs(db, revisions, timestamp):
    inputs = {}
    for selected, revision in revisions:
        key = _scope(selected)
        actual, known = scope_prefix(db, selected, 2**63 - 1)
        if actual != revision:
            raise StaleAdmissionError("portfolio scope changed since decision")
        if known is not None and parse_ts(timestamp) < parse_ts(known):
            raise StaleAdmissionError("portfolio risk decision precedes a member clock")
        if has_open_break(db, key):
            raise AdmissionsFrozenError("portfolio scope frozen pending reconciliation")
        inputs[selected] = _scope_risk_inputs(db, key)
    return inputs


def _check_proposal_risk(db, command, tx, scope, timestamp):
    validate_mandated_admission(db, tx, command.spot_risk, command.portfolio_scope_revisions,
                                 timestamp, 2**63 - 1)
    if command.spot_risk is not None:
        command.spot_risk.policy.validate_stress_coordinates()
        _enforce_spot_risk(command.spot_risk, tx, *_scope_risk_inputs(db, scope))
    if command.portfolio_scope_revisions:
        _enforce_portfolio_risk(command.spot_risk, tx, _portfolio_commit_inputs(db, command.portfolio_scope_revisions, timestamp))



def _check_new_send_risk(db, tx, timestamp, seq):
    if tx.order_event is None or tx.order_event.kind != OrderEventKind.BEGIN_SEND:
        return
    mandate = mandated_send_policy(db, tx, timestamp, seq)
    admission = admitted_portfolio_risk(db, tx, seq)
    if mandate is None and admission is None:
        return
    if mandate is not None:
        if admission is not None and not set(admission[1]) <= set(mandate.scopes):
            raise SpotRiskDenied("current portfolio mandate cannot narrow admitted membership")
        mandate.policy.validate_stress_coordinates()
        members = mandate.scopes
    else:
        risk, members = admission
        risk.policy.validate_stress_coordinates()
    revisions = tuple((member, scope_prefix(db, member, seq)[0]) for member in members)
    inputs = _portfolio_commit_inputs(db, revisions, timestamp)
    if mandate is not None:
        revalidate_reserved_order(db, tx, mandate, inputs, seq)
    else:
        assess_reserved_order(tx, risk, inputs)


class _FinancialReplayMixin:
    """Command admission, strategy stop, barrier, and replay validation mixin."""

    @staticmethod
    def _persist_lots(db, scope, seq, events, changed):
        """Explicit persistence hook; the leaf owner writes canonical lot rows."""
        return _write_lots(db, scope, seq, events, changed)

    def _commit_command(self, db, command, timestamp, *, allow_administrative=False, reconciliation=None,
                        mandate_registration=None):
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
        validate_fx_command(transaction, classification, observation)
        validate_income_command(transaction, classification, observation)
        validate_registration_command(transaction, mandate_registration, classification, observation)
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
            **({"fx_event": transaction.fx_event.body()} if transaction.fx_event is not None else {}),
            **({"income_event": transaction.income_event.body()} if transaction.income_event is not None else {}),
            **({"portfolio_mandate": mandate_registration.body()} if mandate_registration is not None else {}),
            **({"reconciliation_resolution": reconciliation} if reconciliation is not None else {}),
            **({"spot_risk": command.spot_risk.body()} if is_proposal and command.spot_risk is not None else {}),
            **({"portfolio_scope_revisions": _portfolio_revision_body(command.portfolio_scope_revisions)}
               if is_proposal and command.portfolio_scope_revisions else {}),
            "observation": None if observation is None else [
                observation.obs_event_id, sha256(observation.payload).hexdigest(),
            ],
        })
        return self._commit(db, transaction, scope, classification, timestamp, payload, command, observation,
                            mandate_registration)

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

    def _commit(self, db, tx, scope, classification, timestamp, payload, command, observation, mandate_registration):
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
            if existing[2] == digest or self._same_contingent_admission(db, existing[0], tx, command):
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
            _check_proposal_risk(db, command, tx, scope, timestamp)
        if tx.order_event is not None and tx.order_event.kind == OrderEventKind.BEGIN_SEND:
            attempt = _previous_attempt(db, scope, tx.order_event.order_id)
            _audit_arbitrage_launch(tx, timestamp, attempt)
            if attempt is not None and attempt.terms.side == "BUY" and has_open_break(db, scope):
                raise AdmissionsFrozenError("unreconciled account cannot transmit a buy")
        head = db.execute("SELECT seq,tx_sha256 FROM ledger_transactions ORDER BY seq DESC LIMIT 1").fetchone()
        seq, previous_hash = (1, _GENESIS) if head is None else (head[0] + 1, head[1])
        validate_fx_history(db, tx, timestamp, seq)
        validate_income_history(db, tx, timestamp, seq)
        validate_registration_history(db, mandate_registration, timestamp, seq, new_policy=True)
        _check_new_send_risk(db, tx, timestamp, seq)
        if tx.fx_event is not None:
            validate_fx_state(tx, _scope_balances(db, scope))
        if tx.income_event is not None:
            validate_income_state(tx, _scope_balances(db, scope))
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
            self._persist_lots(db, scope, seq, tx.lot_events, lots)
        return LedgerReceipt(seq, tx_hash)

    @staticmethod
    def _same_contingent_admission(db, seq, tx, command):
        event = tx.order_event
        if event is None or event.contingent_buy_sha256 is None:
            return False
        if type(command) is ProposalAdmissionCommand and command.portfolio_scope_revisions:
            return False
        row = db.execute("SELECT json_extract(payload_json,'$.order_event.contingent_buy_sha256'), "
                         "json_extract(payload_json,'$.portfolio_scope_revisions') "
                         "FROM ledger_transactions WHERE seq=?", (seq,)).fetchone()
        return row == (event.contingent_buy_sha256, None)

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
