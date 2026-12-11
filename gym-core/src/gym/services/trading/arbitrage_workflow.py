"""Atomically fund simulated primary orders and their reverse-leg recovery."""

from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from ...adapters.persistence.capital_leases import lease_key
from ...adapters.persistence.financial_store import (
    LedgerReceipt,
    ProposalAdmissionCommand,
)
from ...domain.accounting.capital import (
    LEASE_PREFIX,
    LeaseAllocation,
    LeaseEvent,
    LeaseEventKind,
    LeaseGrant,
    validate_lease_id,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
    transfer,
)
from ...domain.accounting.order_attempt import ArbitrageOrderTerms, SpotOrderTerms
from ...domain.execution.arbitrage_route_planner import (
    ArbitrageRoutePlan,
    ArbitrageRoutePlanner,
    ConversionNode,
)
from ...domain.execution.depth_replay import DepthOrder, VenueBookDepletionTracker
from ...domain.execution.feasibility import (
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    evaluate_order_feasibility,
)
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.strategy import digest
from .workflow_oms import WorkflowOMS


@dataclass(frozen=True, slots=True)
class ArbitrageAdmissionPreview:
    plan: ArbitrageRoutePlan
    scopes: tuple[tuple[LedgerScope, int], ...]
    engine_id: str
    strategy_id: str
    planned_at: datetime
    observed_through: datetime
    max_leg_skew_ms: int
    max_unhedged_notional_quote: Decimal
    reporting_asset: str
    reporting_marks: tuple[tuple[str, Decimal], ...]


@dataclass(frozen=True, slots=True)
class ArbitrageUnwindProgress:
    status: str
    orders: tuple[str, ...]
    receipts: tuple[LedgerReceipt, ...]
    deferred: tuple[tuple[int, str], ...]
    escalated_scopes: tuple[tuple[str, str, str], ...] = ()


def _quote_through(edge, at, max_book_age_ms):
    return min(
        edge.observed_at + timedelta(milliseconds=max_book_age_ms),
        at + timedelta(milliseconds=max_book_age_ms - edge.book.age_ms),
    )


def _reverse_envelope(slot, edge, available, at, max_book_age_ms):
    primary = slot.primary.terms
    arb, leg, rules = primary.arbitrage, edge.leg, edge.rules
    side = OrderSide.BUY if primary.side == "SELL" else OrderSide.SELL
    if (leg.venue_id, leg.account_id, leg.instrument_id, leg.side) != (
        slot.scope.venue_id,
        slot.scope.account_id,
        arb.instrument_id,
        side,
    ) or (rules.venue_id, rules.instrument_id) != (leg.venue_id, leg.instrument_id):
        raise ValueError("arbitrage unwind market must reverse the admitted primary")
    if (
        AssetScaleSpec(rules.base_asset, rules.base_exponent),
        AssetScaleSpec(rules.quote_asset, rules.quote_exponent),
    ) != (primary.base, primary.quote):
        raise ValueError("arbitrage unwind market denomination changed")
    if edge.observed_at > at or _quote_through(edge, at, max_book_age_ms) < at:
        return None
    limit = (
        min(leg.limit_price, arb.recovery_limit_price)
        if side == OrderSide.BUY
        else max(leg.limit_price, arb.recovery_limit_price)
    )
    balances = {
        (leg.venue_id, leg.account_id, scale.asset): amount
        for scale, amount in available.items()
    }
    return evaluate_order_feasibility(
        OrderFeasibilityRequest(
            rules,
            slot.scope.account_id,
            side,
            PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
            limit,
            primary.base.amount(slot.remaining_base_quanta),
            edge.book,
            max_book_age_ms,
            balances,
            third_fee_quote_per_unit=edge.third_fee_quote_per_unit,
        )
    )


def _remaining_depth(states, edge):
    key = edge.leg.venue_id, edge.leg.instrument_id
    fingerprint = edge.observed_at, edge.book
    if key not in states:
        tracker = VenueBookDepletionTracker()
        tracker.update("bid", edge.book.bids, edge.observed_at, key)
        tracker.update("ask", edge.book.asks, edge.observed_at, key)
        states[key] = fingerprint, tracker
    original, tracker = states[key]
    if fingerprint != original:
        return None, None
    depth = {}
    with localcontext() as ctx:
        ctx.prec = 160
        for side in ("bid", "ask"):
            depth[side] = tuple(
                (price, available)
                for price, qty in tracker.observed[side].items()
                if (available := qty - tracker.depleted[side].get(price, Decimal(0)))
                > 0
            )
    return replace(edge.book, bids=depth["bid"], asks=depth["ask"]), tracker


def _consume_depth(tracker, edge, envelope):
    order = DepthOrder(
        "",
        envelope.side,
        edge.observed_at,
        envelope.tick_valid_price,
        envelope.executable_qty,
        None,
    )
    with localcontext() as ctx:
        ctx.prec = 160
        tracker.take(order)


def _accounts(environment, edges):
    result = defaultdict(set)
    for edge in edges:
        leg, rules = edge.leg, edge.rules
        scope = LedgerScope(environment, leg.venue_id, leg.account_id)
        result[scope].update(
            (
                AssetScaleSpec(rules.base_asset, rules.base_exponent),
                AssetScaleSpec(rules.quote_asset, rules.quote_exponent),
            )
        )
        if rules.fee_mode == "third_asset":
            result[scope].add(
                AssetScaleSpec(rules.third_fee_asset, rules.third_fee_exponent)
            )
    return result


def _group_allocations(nodes, environment):
    result = defaultdict(list)
    for node, quanta in nodes:
        scope = LedgerScope(environment, node.venue_id, node.account_id)
        result[scope].append(LeaseAllocation(node.scale, quanta))
    return result


def _lease_command(
    preview, scope, seq, pool, lease_id, allocations, decision, expires, rank
):
    primary, *additional = sorted(allocations, key=lambda row: row.scale.asset)
    grant = LeaseGrant(
        preview.engine_id,
        pool,
        rank,
        primary.scale,
        primary.quanta,
        expires,
        tuple(additional),
        preview.strategy_id,
    )
    event = LeaseEvent(lease_id, LeaseEventKind.GRANT, grant)
    postings = tuple(
        post
        for row in grant.allocations
        for post in transfer(
            row.scale,
            row.quanta,
            AccountClass.ASSET_AVAILABLE,
            AccountClass.RESERVATION_HOLD,
            destination_key=LEASE_PREFIX + lease_id,
        )
    )
    transaction = AccountingTransaction(
        scope,
        lease_key(event.kind, lease_id),
        event.kind.value,
        postings,
        decision_id=decision,
        origin_frame_id=preview.plan.frame_id,
        lease_event=event,
    )
    return ProposalAdmissionCommand(transaction, seq)


def _lease_ids(attempt_id):
    suffix = digest(attempt_id)[:40]
    return "arp-" + suffix, "arr-" + suffix


def _leg_terms(preview, attempt_id, recovery_lease_id, index, primary, recovery):
    rules = primary.edge.rules
    base = AssetScaleSpec(rules.base_asset, rules.base_exponent)
    quote = AssetScaleSpec(rules.quote_asset, rules.quote_exponent)
    metadata = ArbitrageOrderTerms(
        attempt_id,
        preview.plan.route_id,
        index,
        primary.edge.leg.instrument_id,
        recovery_lease_id,
        recovery.envelope.qty_quanta,
        recovery.envelope.tick_valid_price,
        preview.observed_through,
        preview.max_leg_skew_ms,
        preview.plan.max_unhedged_seconds,
        preview.max_unhedged_notional_quote,
        preview.plan.unwind_policy,
        preview.reporting_asset,
        preview.reporting_marks,
    )
    return SpotOrderTerms(
        base,
        quote,
        primary.envelope.side,
        primary.envelope.tick_valid_price,
        arbitrage=metadata,
    )


class MultiLegArbWorkflow:
    def __init__(self, store, environment):
        if environment not in (
            FinancialEnvironment.BACKTEST,
            FinancialEnvironment.PAPER,
            FinancialEnvironment.SHADOW,
        ):
            raise ValueError("arbitrage workflow requires a simulated environment")
        self.store, self.environment = store, environment

    def prepare(
        self,
        opportunity,
        edges,
        *,
        reporter,
        marks,
        at,
        max_book_age_ms,
        recovery_edges,
    ):
        edges, recovery_edges = tuple(edges), tuple(recovery_edges)
        snapshot = self.store.available_capital_snapshot(
            _accounts(self.environment, edges + recovery_edges)
        )
        balances = {
            ConversionNode(scope.venue_id, scope.account_id, scale): quantity
            for scope, (_, amounts) in snapshot.items()
            for scale, quantity in amounts.items()
        }
        plan = ArbitrageRoutePlanner().plan(
            opportunity,
            edges,
            reporter=reporter,
            balances=balances,
            marks=marks,
            at=at,
            max_book_age_ms=max_book_age_ms,
            recovery_edges=recovery_edges,
        )
        observed_through = min(
            min(
                edge.observed_at + timedelta(milliseconds=max_book_age_ms),
                at + timedelta(milliseconds=max_book_age_ms - edge.book.age_ms),
            )
            for edge in edges + recovery_edges
        )
        names = {node.scale.asset for leg in plan.legs for node, _ in leg.changes}
        reporting_asset = reporter.scale.asset
        exact_marks = tuple(
            (asset, Decimal(1) if asset == reporting_asset else marks[asset])
            for asset in sorted(names)
        )
        return ArbitrageAdmissionPreview(
            plan,
            tuple((scope, row[0]) for scope, row in snapshot.items()),
            opportunity.provenance.engine_id,
            opportunity.provenance.strategy_id,
            at,
            observed_through,
            opportunity.max_leg_skew_ms,
            opportunity.max_unhedged_notional_quote,
            reporting_asset,
            exact_marks,
        )

    def admit(
        self, attempt_id, preview, *, at, lease_ttl_seconds, rank=5, risk_policies=None,
        portfolio_scope_revisions=()
    ):
        validate_lease_id(attempt_id)
        if not preview.plan.admissible:
            raise ValueError(
                "arbitrage route is ineligible: " + ", ".join(preview.plan.blockers)
            )
        if at < preview.planned_at or any(
            scope.environment != self.environment for scope, _ in preview.scopes
        ):
            raise ValueError(
                "arbitrage admission must match the preview environment and clock"
            )
        if (
            type(lease_ttl_seconds) is not int
            or not preview.plan.max_unhedged_seconds <= lease_ttl_seconds <= 30 * 86_400
        ):
            raise ValueError("arbitrage lease TTL must cover the unhedged deadline")
        commands = self._commands(
            attempt_id, preview, lease_ttl_seconds, rank, risk_policies or {}, portfolio_scope_revisions
        )
        return self.store.commit_arbitrage_admission(commands, committed_at=at)

    def launch(self, attempt_id, *, at):
        return self.store.launch_arbitrage(self.environment, attempt_id, at=at)

    def monitor(self, attempt_id, *, at):
        return self.store.advance_arbitrage(self.environment, attempt_id, at=at)

    def unwind(self, attempt_id, markets, *, at, max_book_age_ms, risk_policies=None,
               portfolio_scope_revisions=()):
        if type(max_book_age_ms) is not int or max_book_age_ms < 0:
            raise ValueError("arbitrage unwind requires a nonnegative book age limit")
        snapshot = self.store.arbitrage_recovery_snapshot(
            self.environment, attempt_id, at=at
        )
        if snapshot.status != "OPEN_EXPOSURE":
            return ArbitrageUnwindProgress(snapshot.status, (), (), ())
        commands, validity, deferred = self._unwind_commands(
            snapshot, markets, at, max_book_age_ms, risk_policies or {}, portfolio_scope_revisions
        )
        if not commands:
            escalated = self.store.escalate_arbitrage_unwind(
                self.environment, attempt_id, at=at
            )
            return ArbitrageUnwindProgress(
                "UNWIND_ESCALATED" if escalated else "UNWIND_PENDING",
                (),
                (),
                deferred,
                escalated,
            )
        receipts = self.store.commit_arbitrage_unwind(
            self.environment,
            attempt_id,
            commands,
            at=at,
            prices_valid_through=validity,
        )
        return ArbitrageUnwindProgress(
            "UNWIND_LAUNCHED",
            tuple(command.transaction.order_event.order_id for command in commands),
            receipts,
            deferred,
        )

    def _unwind_commands(self, snapshot, markets, at, max_book_age_ms, risk_policies, portfolio_scope_revisions=()):
        commands, cutoff, deferred = [], [], []
        remaining, depth = {}, {}
        for slot in snapshot.slots:
            arb = slot.primary.terms.arbitrage
            index = arb.leg_index
            if slot.status != "READY":
                if slot.status != "NO_EXCESS_FILL":
                    deferred.append((index, slot.status))
                continue
            edge = markets.get(index)
            if edge is None:
                deferred.append((index, "RECOVERY_BOOK_UNAVAILABLE"))
                continue
            lease = slot.scope, arb.recovery_lease_id
            available = remaining.setdefault(lease, dict(slot.reserves))
            book, tracker = _remaining_depth(depth, edge)
            if book is None:
                deferred.append((index, "INCONSISTENT_SHARED_RECOVERY_BOOK"))
                continue
            envelope = _reverse_envelope(
                slot, replace(edge, book=book), available, at, max_book_age_ms
            )
            if envelope is None or not envelope.feasible:
                reason = (
                    "STALE_RECOVERY_BOOK"
                    if envelope is None
                    else envelope.rejection_code
                )
                deferred.append((index, reason))
                continue
            primary = slot.primary.terms
            terms = SpotOrderTerms(
                primary.base,
                primary.quote,
                envelope.side,
                envelope.tick_valid_price,
                arbitrage=arb,
            )
            scales = {scale.asset: scale for scale in available}
            oms = WorkflowOMS(self.store, slot.scope)
            commands.append(
                oms._admission_command(
                    slot.next_order_id,
                    snapshot.frame_id,
                    slot.scope_seq,
                    terms,
                    envelope,
                    scales,
                    capital_lease_id=arb.recovery_lease_id,
                    decision_id=snapshot.decision_id,
                    risk_policy=risk_policies.get(slot.scope),
                    portfolio_scope_revisions=portfolio_scope_revisions,
                )
            )
            _consume_depth(tracker, edge, envelope)
            cutoff.append(_quote_through(edge, at, max_book_age_ms))
            for reserve in envelope.reservations:
                available[scales[reserve.asset]] -= reserve.total_quanta
        return tuple(commands), min(cutoff, default=at), tuple(deferred)

    def _commands(self, attempt_id, preview, ttl, rank, risk_policies, portfolio_scope_revisions=()):
        plan = preview.plan
        sequences = dict(preview.scopes)
        primary = _group_allocations(plan.reservations, self.environment)
        recovery = _group_allocations(plan.recovery_reservations, self.environment)
        if set(primary) != set(recovery):
            raise ValueError("every arbitrage scope needs primary and recovery capital")
        decision = digest(
            (
                attempt_id,
                asdict(plan),
                preview.observed_through,
                preview.max_leg_skew_ms,
            )
        )
        expires = preview.planned_at + timedelta(seconds=ttl)
        primary_id, recovery_id = _lease_ids(attempt_id)
        commands = []
        for scope in sorted(
            primary, key=lambda scope: (scope.venue_id, scope.account_id)
        ):
            commands.append(
                _lease_command(
                    preview,
                    scope,
                    sequences[scope],
                    "arb-primary",
                    primary_id,
                    primary[scope],
                    decision,
                    expires,
                    rank,
                )
            )
            commands.append(
                _lease_command(
                    preview,
                    scope,
                    sequences[scope],
                    "arb-recovery",
                    recovery_id,
                    recovery[scope],
                    decision,
                    expires,
                    rank,
                )
            )
        for index, (leg, reverse) in enumerate(
            zip(plan.legs, plan.recovery, strict=True)
        ):
            scope = LedgerScope(
                self.environment, leg.source.venue_id, leg.source.account_id
            )
            terms = _leg_terms(preview, attempt_id, recovery_id, index, leg, reverse)
            scales = {node.scale.asset: node.scale for node, _ in leg.changes}
            oms = WorkflowOMS(self.store, scope)
            commands.append(
                oms._admission_command(
                    f"arb:{attempt_id}:{index}",
                    plan.frame_id,
                    sequences[scope],
                    terms,
                    leg.envelope,
                    scales,
                    capital_lease_id=primary_id,
                    decision_id=decision,
                    risk_policy=risk_policies.get(scope),
                    portfolio_scope_revisions=portfolio_scope_revisions,
                )
            )
        return tuple(commands)
