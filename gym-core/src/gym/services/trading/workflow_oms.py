"""Simulated spot execution through the durable financial journal."""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Decimal, localcontext

from ...adapters.persistence.barrier_triggers import barrier_instrument
from ...adapters.persistence.financial_store import (
    FinancialStore,
    ObservedFactCommand,
    ProposalAdmissionCommand,
)
from ...domain.accounting.capital import LEASE_PREFIX, StrategyStop
from ...domain.accounting.double_entry_ledger import AccountClass as C
from ...domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    LedgerScope,
    transfer,
)
from ...domain.accounting.order_attempt import (
    MakerOrderTerms,
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
    maker_order_ids,
)
from ...domain.accounting.sale_proceeds import sale_proceeds_account
from ...domain.accounting.templates import TradeFillTerms, spot_fill_postings
from ...domain.bars import qualified
from ...domain.execution.feasibility import OrderFeasibilityEnvelope
from ...domain.execution.maker_quote_planner import (
    MakerQuotePlanner,
    QuoteLadderWorkflow,
)
from ...domain.execution.workflows import (
    BarrierQuote,
    PositionBarrierWorkflow,
    epoch_ns,
)
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import BookTop
from ...domain.spot_risk import SpotAdmissionRisk, SpotGrossRiskPolicy
from ...domain.strategy import digest
from .maker_queue_archive import MakerScenarioArchive


@dataclass(frozen=True, slots=True)
class MakerLadderPreview:
    scope_sequence: int
    workflow: QuoteLadderWorkflow
    scenario_sources: tuple[tuple[str, str], ...]
    base: AssetScaleSpec
    quote: AssetScaleSpec
    planned_at: datetime
    reference_mid: Decimal


@dataclass(frozen=True, slots=True)
class SpotFill:
    fill_id: str
    base_quanta: int
    quote_quanta: int
    fee_asset: AssetScaleSpec
    fee_quanta: int = 0
    unsettled: bool = False

    def __post_init__(self):
        if not isinstance(self.fill_id, str) or not self.fill_id or len(self.fill_id) > 128:
            raise ValueError("stable spot fill ID required")
        if any(type(value) is not int or value <= 0 for value in (self.base_quanta, self.quote_quanta)):
            raise ValueError("positive integer fill quanta required")
        if type(self.fee_asset) is not AssetScaleSpec or type(self.fee_quanta) is not int:
            raise ValueError("exact signed fee quanta required")
        if type(self.unsettled) is not bool:
            raise ValueError("unsettled must be a boolean")


def _spot_fill_postings(order_id, terms, fill):
    gated = sale_proceeds_account(terms, order_id)
    return spot_fill_postings(TradeFillTerms(
        order_id, fill.fill_id, terms.side, terms.base, terms.quote,
        fill.base_quanta, fill.quote_quanta, fill.fee_asset, fill.fee_quanta,
        fill.unsettled, gated.sub_key if gated is not None else None,
    ))


def maker_midpoint(bid, ask):
    with localcontext() as ctx:
        ctx.prec = 160
        return (bid + ask) / 2


class WorkflowOMS:
    def __init__(self, store: FinancialStore, scope: LedgerScope):
        self.store = store
        self.scope = scope

    def plan_maker_ladder(self, proposal, lease_id, rules, book, *, at, max_book_age_ms, archive: MakerScenarioArchive,
                          target_inventory_quanta, inventory_penalty, operating_cost_quote):
        if archive.known_at > at or not archive.matches(proposal, rules, book):
            raise ValueError("maker archive must match the decision and its knowledge cutoff")
        sequence, lease, balances = self.store.capital_lease_snapshot(self.scope, lease_id)
        if lease is None:
            raise ValueError("maker ladder requires a lease in this account")
        workflow = MakerQuotePlanner().plan(
            proposal, lease, self.scope, rules, book, at=at, max_book_age_ms=max_book_age_ms,
            remaining_allocations=balances, sensitivities=archive.sensitivities, target_inventory_quanta=target_inventory_quanta,
            inventory_penalty=inventory_penalty, operating_cost_quote=operating_cost_quote,
        )
        return MakerLadderPreview(
            sequence, workflow, archive.sources, AssetScaleSpec(rules.base_asset, rules.base_exponent),
            AssetScaleSpec(rules.quote_asset, rules.quote_exponent), at,
            maker_midpoint(max(price for price, _ in book.bids), min(price for price, _ in book.asks)),
        )

    def admit_maker_ladder(self, ladder_id, preview: MakerLadderPreview, *, at, risk_policy=None,
                           replaces=None, skip_if_replaced=False, portfolio_scope_revisions=()):
        workflow = preview.workflow
        if workflow.scope != self.scope or at < preview.planned_at:
            raise ValueError("maker admission must match the preview account and time")
        if not workflow.orders:
            return ()
        maker = MakerOrderTerms(ladder_id, workflow.min_quote_lifetime_ms, workflow.cancel_drift_bps,
                                workflow.stp_mode, replaces_ladder_id=replaces,
                                instrument_id=workflow.instrument_id, reference_mid=preview.reference_mid)
        order_ids = maker_order_ids(ladder_id)[:len(workflow.orders)]
        if not portfolio_scope_revisions:
            mandated = self.store.portfolio_admission_context(self.scope, preview.scope_sequence, order_id=order_ids[0])
            if mandated is not None:
                policy, portfolio_scope_revisions = mandated
                if risk_policy is None:
                    risk_policy = policy
        decision = digest((ladder_id, workflow.frame_id, workflow.instrument_id, workflow.lease_id,
                           asdict(maker), tuple(asdict(order) for order in workflow.orders),
                           preview.scenario_sources))
        scales = {scale.asset: scale for scale in (preview.base, preview.quote)}
        commands = []
        for order_id, order in zip(order_ids, workflow.orders, strict=True):
            if order.liquidity_assumption != "GUARANTEED_MAKER_POST_ONLY":
                raise ValueError("maker ladder requires post-only feasibility")
            terms = SpotOrderTerms(preview.base, preview.quote, order.side, order.tick_valid_price, maker=maker)
            commands.append(self._admission_command(
                order_id, workflow.frame_id, preview.scope_sequence, terms, order, scales,
                capital_lease_id=workflow.lease_id, risk_policy=risk_policy, decision_id=decision,
                portfolio_scope_revisions=portfolio_scope_revisions,
            ))
        return self.store.commit_maker_ladder(tuple(commands), committed_at=at, skip_if_replaced=skip_if_replaced)

    def cancel_maker_ladder(self, ladder_id, *, at):
        return self.store.cancel_maker_ladder(self.scope, ladder_id, at=at)

    def stop_strategy(self, stop: StrategyStop, expected_seq: int, *, at: datetime):
        return self.store.commit_strategy_stop(self.scope, stop, expected_seq, committed_at=at)

    def protective_lots(self):
        return self.store.scope_snapshot(self.store.path, self.scope).protective_lots

    def evaluate_protective_barrier(self, lot_id, *, at, instrument_id=None, book=None):
        """Latch the first qualified exit trigger independently of order feasibility."""
        state = self.store.barrier_state(self.scope, lot_id)
        lot = state.lot
        if state.stop is None or lot is None or not lot.open_quanta or lot.identity.barrier is None:
            return None
        at_ns = epoch_ns(at)
        prior = state.trigger
        if prior is not None:
            return prior if prior.triggered_at_ns <= at_ns else None
        instrument = barrier_instrument(self.scope, lot.identity)
        quote = None
        if (instrument_id == instrument and type(book) is BookTop
                and book.symbol == instrument.partition(":")[2] and qualified(book)):
            quote = BarrierQuote(instrument, epoch_ns(book.ts_avail), book.bid, book.ask)
        trigger = PositionBarrierWorkflow.evaluate(lot.identity, instrument, quote, at_ns)
        if trigger is None:
            return None
        return self.store.commit_barrier_trigger(self.scope, trigger, state.scope_seq, committed_at=at)

    def admit_barrier_exit(self, order_id, lot_id, frame_id, terms, envelope, scales, *,
                           capital_lease_id, at, risk_policy=None, portfolio_scope_revisions=()):
        state = self.store.barrier_state(self.scope, lot_id)
        trigger = state.trigger
        if trigger is None:
            raise ValueError("protective exit requires a recorded barrier trigger")
        return self.admit(order_id, frame_id, state.scope_seq, terms, envelope, scales, at=at,
                          capital_lease_id=capital_lease_id, protective_lot_id=lot_id,
                          barrier_trigger_sha256=digest(trigger.body()), risk_policy=risk_policy,
                          portfolio_scope_revisions=portfolio_scope_revisions)

    def assess_risk(self, expected_seq, terms, envelope, policy: SpotGrossRiskPolicy):
        risk = self._risk_parameters(terms, envelope, policy)
        quote_reserve = sum(row.total_quanta for row in envelope.reservations if row.asset == terms.quote.asset)
        return self.store.assess_spot_risk(self.scope, expected_seq, risk, terms, envelope.qty_quanta, quote_reserve)

    @staticmethod
    def _risk_parameters(terms, envelope, policy):
        return SpotAdmissionRisk(policy, envelope.min_net_received_quanta if terms.side == "SELL" else 0)

    def admit(self, order_id, frame_id, expected_seq, terms: SpotOrderTerms, envelope: OrderFeasibilityEnvelope,
              scales: Mapping[str, AssetScaleSpec], *, at: datetime, capital_lease_id=None, parent_settlements=(),
              risk_policy: SpotGrossRiskPolicy | None = None, protective_lot_id=None, barrier_trigger_sha256=None,
              contingent_buy_sha256=None, quote_available_at_ns=None, portfolio_scope_revisions=()):
        command = self._admission_command(
            order_id, frame_id, expected_seq, terms, envelope, scales, capital_lease_id=capital_lease_id,
            parent_settlements=parent_settlements, risk_policy=risk_policy, protective_lot_id=protective_lot_id,
            barrier_trigger_sha256=barrier_trigger_sha256, contingent_buy_sha256=contingent_buy_sha256,
            quote_available_at_ns=quote_available_at_ns, portfolio_scope_revisions=portfolio_scope_revisions,
        )
        return self.store.commit_transaction(command, committed_at=at)

    def _admission_command(self, order_id, frame_id, expected_seq, terms, envelope, scales, *, capital_lease_id=None,
                           parent_settlements=(), risk_policy=None, protective_lot_id=None, barrier_trigger_sha256=None,
                           contingent_buy_sha256=None, quote_available_at_ns=None, decision_id=None,
                           portfolio_scope_revisions=()):
        if not envelope.feasible or terms.side != envelope.side:
            raise ValueError("feasible spot envelope with the admitted side required")
        if terms.base.quanta(envelope.executable_qty) != envelope.qty_quanta:
            raise ValueError("admission quantity disagrees with base denomination")
        if terms.limit_price is not None and terms.limit_price != envelope.tick_valid_price:
            raise ValueError("admitted price limit disagrees with feasibility")
        terms = replace(terms, limit_price=envelope.tick_valid_price, proceeds_on_settlement=terms.side == "SELL")
        postings = []
        for reserve in envelope.reservations:
            if (reserve.venue_id, reserve.account_id) != (self.scope.venue_id, self.scope.account_id):
                raise ValueError("reservation cannot cross a simulated account boundary")
            scale = scales[reserve.asset]
            if scale.asset != reserve.asset or any(
                scale.asset == contract.asset and scale != contract for contract in (terms.base, terms.quote)
            ):
                raise ValueError("reserve scale disagrees with instrument contract")
            source = C.RESERVATION_HOLD if capital_lease_id is not None else C.ASSET_AVAILABLE
            source_key = LEASE_PREFIX + capital_lease_id if capital_lease_id is not None else ""
            postings.extend(transfer(scale, reserve.total_quanta, source, C.RESERVATION_HOLD,
                                     source_key=source_key, destination_key=order_id))
        event = OrderEvent(order_id, OrderEventKind.ADMIT, envelope.qty_quanta, terms=terms,
                           protective_lot_id=protective_lot_id, barrier_trigger_sha256=barrier_trigger_sha256,
                           contingent_buy_sha256=contingent_buy_sha256, quote_available_at_ns=quote_available_at_ns)
        transaction = AccountingTransaction(self.scope, "admit:" + order_id, "RESERVE_CREATE", tuple(postings),
                                            decision_id=decision_id, origin_frame_id=frame_id, order_event=event,
                                            capital_lease_id=capital_lease_id,
                                            parent_settlements=parent_settlements)
        if not portfolio_scope_revisions:
            mandated = self.store.portfolio_admission_context(self.scope, expected_seq, order_id=order_id)
            if mandated is not None:
                policy, portfolio_scope_revisions = mandated
                if risk_policy is None:
                    risk_policy = policy
        risk = self._risk_parameters(terms, envelope, risk_policy) if risk_policy is not None else None
        return ProposalAdmissionCommand(transaction, expected_seq, risk, portfolio_scope_revisions)

    def observe(self, evidence_id: str, event: OrderEvent, *, at: datetime):
        if event.kind in (OrderEventKind.ADMIT, OrderEventKind.FILL, OrderEventKind.SETTLED, OrderEventKind.VOID_UNSENT):
            raise ValueError("economic order effect requires its typed operation")
        return self._record(evidence_id, event, (), at)

    def fill(self, order_id: str, fill: SpotFill, *, at: datetime, lot_events=()):
        if type(fill) is not SpotFill:
            raise ValueError("typed spot fill required")
        event = OrderEvent(order_id, OrderEventKind.FILL, fill.base_quanta)
        attempt = self.store.attempt(self.scope, order_id)
        try:
            if attempt is None:
                raise ValueError("fill references an unadmitted order")
            postings = _spot_fill_postings(order_id, attempt.terms, fill)
        except ValueError:
            # A syntactically valid observed fill can violate our pinned contract.
            # Preserve it and freeze admission even when no valid posting exists.
            self.store.quarantine_observation(self._observation(
                "fill:" + fill.fill_id, event, (), at, evidence=asdict(fill),
            ))
            raise
        return self._record("fill:" + fill.fill_id, event, postings, at, evidence=asdict(fill), lot_events=lot_events)

    def settle(self, evidence_id, event: OrderEvent, residual: Mapping[AssetScaleSpec, int], *, at: datetime):
        if event.kind != OrderEventKind.SETTLED:
            raise ValueError("terminal settlement evidence required")
        return self._record(evidence_id, event, self._residual_postings(event.order_id, residual), at)

    def void_unsent(self, order_id, residual: Mapping[AssetScaleSpec, int], *, at: datetime):
        event = OrderEvent(order_id, OrderEventKind.VOID_UNSENT)
        tx = AccountingTransaction(self.scope, "void-unsent:" + order_id, event.kind.value,
                                   self._residual_postings(order_id, residual), order_event=event)
        return self.store.commit_transaction(tx, committed_at=at)

    def _residual_postings(self, order_id, residual):
        owner = self.store.order_funding_lease(self.scope, order_id)
        target = C.RESERVATION_HOLD if owner else C.ASSET_AVAILABLE
        target_key = LEASE_PREFIX + owner if owner else ""
        return tuple(posting for scale, qty in sorted(residual.items(), key=lambda row: row[0].asset)
                     for posting in transfer(scale, qty, C.RESERVATION_HOLD, target,
                                             source_key=order_id, destination_key=target_key))

    def _record(self, evidence_id, event, postings, at, *, evidence=None, lot_events=()):
        command = self._observation(evidence_id, event, postings, at, evidence=evidence, lot_events=lot_events)
        return self.store.commit_transaction(command, committed_at=at)

    def _observation(self, evidence_id, event, postings, at, *, evidence=None, lot_events=()):
        transaction = AccountingTransaction(self.scope, "evidence:" + evidence_id, event.kind.value,
                                            postings, lot_events=lot_events, order_event=event)
        body = asdict(event)
        del body["contingent_buy_sha256"], body["quote_available_at_ns"]
        if event.barrier_trigger_sha256 is None:
            del body["barrier_trigger_sha256"]
        payload = json.dumps({"simulation": True, "effect": evidence, **body}, default=str,
                             sort_keys=True, separators=(",", ":")).encode("ascii")
        return ObservedFactCommand(transaction, evidence_id, payload, at)
