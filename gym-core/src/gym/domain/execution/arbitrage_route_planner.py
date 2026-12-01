"""Exact, pre-funded spot conversion cycles and failed-leg recovery envelopes."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import combinations

from ..forecasts.proposals import ArbitrageOpportunity, RouteLegSpec
from ..instruments.quanta import AssetScaleSpec
from .depth_replay import DepthOrder, VenueBookDepletionTracker
from .feasibility import (
    FeasibilityBook,
    OrderFeasibilityEnvelope,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)


@dataclass(frozen=True, slots=True)
class ConversionNode:
    venue_id: str
    account_id: str
    scale: AssetScaleSpec


@dataclass(frozen=True, slots=True)
class ArbitrageMarketEdge:
    leg: RouteLegSpec
    rules: VenueInstrumentRules
    book: FeasibilityBook
    observed_at: datetime
    settlement_delay_ms: int
    leg_failure_probability: Decimal
    inventory_replenishment_cost_quote: Decimal
    third_fee_quote_per_unit: Decimal | None = None


@dataclass(frozen=True, slots=True)
class DirectedConversionLeg:
    edge: ArbitrageMarketEdge
    source: ConversionNode
    target: ConversionNode
    envelope: OrderFeasibilityEnvelope
    changes: tuple[tuple[ConversionNode, int], ...]
    displayed_fills: tuple[tuple[Decimal, Decimal], ...] = ()

    @property
    def displayed_gross_trade_notional_quote(self):
        return sum(
            (Fraction(price) * Fraction(qty) for price, qty in self.displayed_fills),
            Fraction(),
        )


@dataclass(frozen=True, slots=True)
class ArbitrageRoutePlan:
    route_id: str
    frame_id: str
    classification: str
    legs: tuple[DirectedConversionLeg, ...]
    recovery: tuple[DirectedConversionLeg, ...]
    scoped_changes: tuple[tuple[ConversionNode, int], ...]
    reservations: tuple[tuple[ConversionNode, int], ...]
    recovery_reservations: tuple[tuple[ConversionNode, int], ...]
    net_reporting_quote: Fraction
    replenishment_cost_quote: Fraction
    unhedged_notional_quote: Fraction
    failure_probability_upper_bound: Fraction
    observation_skew_ms: Fraction
    modeled_settlement_delay_ms: int
    max_unhedged_seconds: int
    unwind_policy: str
    blockers: tuple[str, ...]

    @property
    def admissible(self):
        return not self.blockers


class ArbitragePlanningUnavailable(ValueError):
    """The supplied legs have no executable bounded route at the decision clock."""


def _exact(value, field):
    if type(value) is not Decimal or not value.is_finite() or value < 0:
        raise ValueError(f"{field} must be a nonnegative finite Decimal")
    return Fraction(value)


def _node(leg, scale):
    return ConversionNode(leg.venue_id, leg.account_id, scale)


def _reserves(legs):
    total = Counter()
    for leg in legs:
        for node, change in leg.changes:
            if change < 0:
                total[node] += -change
    return total


def _assets(edge):
    rules = edge.rules
    result = {
        rules.base_asset: AssetScaleSpec(rules.base_asset, rules.base_exponent),
        rules.quote_asset: AssetScaleSpec(rules.quote_asset, rules.quote_exponent),
    }
    if rules.fee_mode == "third_asset":
        result[rules.third_fee_asset] = AssetScaleSpec(
            rules.third_fee_asset, rules.third_fee_exponent
        )
    return result


def _scales_for_route(edges, reporter):
    scales = {reporter.scale.asset: reporter.scale}
    for edge in edges:
        for asset, scale in _assets(edge).items():
            if asset in scales and scales[asset] != scale:
                raise ValueError(
                    "arbitrage route uses inconsistent asset denominations"
                )
            scales[asset] = scale
    return scales


def _directed_leg(edge, at, max_book_age_ms, balances):
    leg, rules = edge.leg, edge.rules
    if (rules.venue_id, rules.instrument_id) != (leg.venue_id, leg.instrument_id):
        raise ValueError("arbitrage market rules must match the leg")
    if type(leg.qty_quanta) is not int or leg.qty_quanta <= 0:
        raise ValueError("arbitrage legs require positive exact lot quantities")
    if edge.observed_at.utcoffset() is None or not timedelta(
        0
    ) <= at - edge.observed_at <= timedelta(milliseconds=max_book_age_ms):
        raise ArbitragePlanningUnavailable("STALE_OR_FUTURE_ARBITRAGE_OBSERVATION")
    _edge_economics(edge)
    assets = _assets(edge)
    base, quote = assets[rules.base_asset], assets[rules.quote_asset]
    source, target = (
        (_node(leg, quote), _node(leg, base))
        if leg.side == OrderSide.BUY
        else (
            _node(leg, base),
            _node(leg, quote),
        )
    )
    available = {
        (leg.venue_id, leg.account_id, asset): balances.get(_node(leg, scale), 0)
        for asset, scale in assets.items()
    }
    envelope = evaluate_order_feasibility(
        OrderFeasibilityRequest(
            rules,
            leg.account_id,
            leg.side,
            PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
            leg.limit_price,
            base.amount(leg.qty_quanta),
            edge.book,
            max_book_age_ms,
            available,
            third_fee_quote_per_unit=edge.third_fee_quote_per_unit,
        )
    )
    if not envelope.feasible or envelope.qty_quanta != leg.qty_quanta:
        raise ArbitragePlanningUnavailable(
            envelope.rejection_code or "FULL_ARBITRAGE_LEG_SIZE_UNAVAILABLE"
        )
    changes = [
        (_node(leg, assets[row.asset]), -row.total_quanta)
        for row in envelope.reservations
    ]
    changes.append((target, envelope.min_net_received_quanta))
    return DirectedConversionLeg(edge, source, target, envelope, tuple(changes))


def _price_shared_depth(legs):
    feeds, markets = {}, defaultdict(list)
    for index, leg in enumerate(legs):
        edge = leg.edge
        market = edge.leg.venue_id, edge.leg.instrument_id
        snapshot = edge.observed_at, edge.book
        if feeds.setdefault(market, snapshot) != snapshot:
            raise ArbitragePlanningUnavailable("INCONSISTENT_SHARED_DEPTH_SNAPSHOT")
        markets[(*market, edge.leg.side)].append(index)
    result = list(legs)
    with localcontext() as ctx:
        ctx.prec = 160
        for (_, _, side), indices in markets.items():
            first = legs[indices[0]].edge
            tracker = VenueBookDepletionTracker()
            book_side, levels = (
                ("ask", first.book.asks)
                if side == OrderSide.BUY
                else ("bid", first.book.bids)
            )
            tracker.update(
                book_side, levels, first.observed_at, first.leg.instrument_id
            )
            indices.sort(
                key=lambda i: legs[i].envelope.tick_valid_price,
                reverse=side == OrderSide.SELL,
            )
            for index in indices:
                leg = legs[index]
                envelope = leg.envelope
                order = DepthOrder(
                    str(index),
                    side,
                    first.observed_at,
                    envelope.tick_valid_price,
                    envelope.executable_qty,
                    None,
                )
                fills = tuple(tracker.take(order))
                if sum((Fraction(qty) for _, qty in fills), Fraction()) != Fraction(
                    envelope.executable_qty
                ):
                    raise ArbitragePlanningUnavailable("SHARED_DEPTH_INSUFFICIENT")
                result[index] = replace(leg, displayed_fills=fills)
    return tuple(result)


def _edge_economics(edge):
    if type(edge.settlement_delay_ms) is not int or edge.settlement_delay_ms < 0:
        raise ValueError(
            "arbitrage settlement delay must be nonnegative integer milliseconds"
        )
    failure = _exact(edge.leg_failure_probability, "leg failure probability")
    if failure > 1:
        raise ValueError("leg failure probability cannot exceed one")
    cost = _exact(edge.inventory_replenishment_cost_quote, "leg replenishment cost")
    return failure, cost


def _inventory(legs):
    result = Counter()
    for leg in legs:
        for node, amount in leg.changes:
            result[node] += amount
    return result


def _nodes_reachable(reporter, pairs):
    reached = {reporter}
    while True:
        additions = {end for start, end in pairs if start in reached} - reached
        if not additions:
            return reached
        reached.update(additions)


def _forms_cycle(reporter, legs):
    pairs = tuple((leg.source, leg.target) for leg in legs)
    remaining = {node for pair in pairs for node in pair}
    if reporter not in remaining:
        return False
    # A coordinated package may contain separate complete venue-local cycles.
    # A missing transfer cannot close an open path between accounts.
    reverse = tuple((target, source) for source, target in pairs)
    while remaining:
        node = next(iter(remaining))
        forward = _nodes_reachable(node, pairs)
        if forward != _nodes_reachable(node, reverse):
            return False
        remaining.difference_update(forward)
    return True


def _label(inventory, reporter, net, legs):
    if any(amount < 0 for node, amount in inventory.items() if node != reporter):
        return "INVENTORY_DEPLETION"
    if inventory[reporter] < 0 and any(
        amount > 0 for node, amount in inventory.items() if node != reporter
    ):
        return "INVENTORY_DEPLETION"
    if not _forms_cycle(reporter, legs):
        return "OPEN_CONVERSION_ROUTE"
    if net <= 0:
        return "NON_POSITIVE_ROUND_TRIP"
    return "SUSTAINABLE_CYCLE"


def _report_values(nodes, reporter, marks):
    result = {}
    for node in nodes:
        mark = (
            Fraction(1)
            if node.scale.asset == reporter.scale.asset
            else _exact(
                marks.get(node.scale.asset),
                f"{node.scale.asset} reporting mark",
            )
        )
        if not mark:
            raise ValueError("arbitrage exposure requires a positive mark")
        result[node] = mark / 10**node.scale.atomic_exponent
    return result


def _worst_unhedged(legs, values):
    worst = Fraction()
    # Independent partial fills span a box. A convex gross exposure reaches its
    # maximum at full/no-fill vertices. The complete planned route is the target.
    for count in range(1, len(legs)):
        for subset in combinations(legs, count):
            marked = [
                amount * values[node] for node, amount in _inventory(subset).items()
            ]
            worst = max(
                worst,
                sum(value for value in marked if value > 0),
                -sum(value for value in marked if value < 0),
            )
    return worst


def _recovery_blockers(legs, recovery, funding, declared):
    if len(legs) != len(recovery):
        return ("MISSING_REVERSE_RECOVERY",)
    result = []
    for leg, unwind in zip(legs, recovery, strict=True):
        if unwind.edge.leg.instrument_id != leg.edge.leg.instrument_id or (
            unwind.source,
            unwind.target,
        ) != (leg.target, leg.source):
            result.append("RECOVERY_DOES_NOT_REVERSE_LEG")
            continue
        restored = (
            unwind.envelope.qty_quanta
            if leg.envelope.side == OrderSide.BUY
            else unwind.envelope.min_net_received_quanta
        )
        if restored < leg.envelope.qty_quanta:
            result.append("RECOVERY_SIZE_BELOW_FILLED_LEG")
    if any(amount > declared[node] for node, amount in funding.items()):
        result.append("RECOVERY_RESERVATION_INSUFFICIENT")
    return tuple(dict.fromkeys(result))


def _validate_opportunity(opportunity, edges, at, age, balances):
    if (
        type(opportunity) is not ArbitrageOpportunity
        or not 2 <= len(opportunity.legs) <= 6
    ):
        raise ValueError("arbitrage requires two to six typed conversion legs")
    if tuple(edge.leg for edge in edges) != opportunity.legs:
        raise ValueError("conversion graph must cover the proposed legs in order")
    if (
        not opportunity.route_id
        or not opportunity.unwind_policy
        or at.utcoffset() is None
    ):
        raise ValueError(
            "arbitrage route identity, unwind policy and aware decision time required"
        )
    if any(
        type(value) is not int or value < 0
        for value in (age, opportunity.max_leg_skew_ms)
    ):
        raise ValueError(
            "arbitrage observation age and skew must be nonnegative milliseconds"
        )
    if (
        type(opportunity.max_unhedged_seconds) is not int
        or opportunity.max_unhedged_seconds <= 0
    ):
        raise ValueError("positive unhedged time limit required")
    if any(
        type(node) is not ConversionNode or type(qty) is not int or qty < 0
        for node, qty in balances.items()
    ):
        raise ValueError("exact, nonnegative scoped capital balances required")


def _reserved_recovery(rows, scales):
    result = Counter()
    for row in rows:
        if row.asset not in scales:
            raise ValueError("recovery reservation does not match the conversion graph")
        result[ConversionNode(row.venue_id, row.account_id, scales[row.asset])] += (
            row.total_quanta
        )
    return result


def _ordered_changes(amounts):
    return tuple(
        sorted(
            ((node, qty) for node, qty in amounts.items() if qty),
            key=lambda row: (row[0].venue_id, row[0].account_id, row[0].scale.asset),
        )
    )


class ArbitrageRoutePlanner:
    """Reprice a proposal at executable bounds without borrowing unsettled proceeds.

    Displayed fills describe one allocation of current depth. Cashflows, funding
    and economic eligibility use the canonical limit-price and fee bounds.
    """

    def plan(
        self,
        opportunity,
        edges,
        *,
        reporter,
        balances,
        marks,
        at,
        max_book_age_ms,
        recovery_edges=(),
    ):
        edges, recovery_edges = tuple(edges), tuple(recovery_edges)
        if type(reporter) is not ConversionNode or len(recovery_edges) > len(edges):
            raise ValueError(
                "arbitrage needs a reporting node and at most one recovery edge per leg"
            )
        _validate_opportunity(opportunity, edges, at, max_book_age_ms, balances)
        scales = _scales_for_route(edges + recovery_edges, reporter)
        legs = tuple(
            _directed_leg(edge, at, max_book_age_ms, balances) for edge in edges
        )
        recovery = tuple(
            _directed_leg(edge, at, max_book_age_ms, balances)
            for edge in recovery_edges
        )
        legs, recovery = _price_shared_depth(legs), _price_shared_depth(recovery)
        inventory = _inventory(legs)
        if reporter not in inventory:
            raise ValueError(
                "reporting account and currency must participate in the route"
            )
        estimates = tuple(_edge_economics(edge) for edge in edges)
        replenishment = max(
            _exact(opportunity.replenishment_cost_quote, "proposal replenishment cost"),
            sum(cost for _, cost in estimates),
        )
        net = (
            Fraction(inventory[reporter], 10**reporter.scale.atomic_exponent)
            - replenishment
        )
        classification = _label(inventory, reporter, net, legs)
        values = _report_values(inventory, reporter, marks)
        unhedged = _worst_unhedged(legs, values)
        observed = [edge.observed_at for edge in edges]
        interval = max(observed) - min(observed)
        skew = Fraction(interval // timedelta(microseconds=1), 1000)
        delay = max(edge.settlement_delay_ms for edge in edges) + max(
            (edge.settlement_delay_ms for edge in recovery_edges),
            default=0,
        )
        primary_reserves = _reserves(legs)
        declared = _reserved_recovery(opportunity.recovery_reservation, scales)
        blockers = list(
            _recovery_blockers(legs, recovery, _reserves(recovery), declared)
        )
        if classification != "SUSTAINABLE_CYCLE":
            blockers.append(classification)
        if any(
            qty > balances.get(node, 0)
            for node, qty in (primary_reserves + declared).items()
        ):
            blockers.append("UNFUNDED_JOINT_RESERVATIONS")
        if skew > opportunity.max_leg_skew_ms:
            blockers.append("OBSERVATION_SKEW_LIMIT")
        if unhedged > _exact(
            opportunity.max_unhedged_notional_quote, "unhedged notional limit"
        ):
            blockers.append("UNHEDGED_NOTIONAL_LIMIT")
        if delay > opportunity.max_unhedged_seconds * 1000:
            blockers.append("UNHEDGED_TIME_LIMIT")
        return ArbitrageRoutePlan(
            opportunity.route_id,
            opportunity.provenance.frame_id,
            classification,
            legs,
            recovery,
            _ordered_changes(inventory),
            _ordered_changes(primary_reserves),
            _ordered_changes(declared),
            net,
            replenishment,
            unhedged,
            min(Fraction(1), sum(probability for probability, _ in estimates)),
            skew,
            delay,
            opportunity.max_unhedged_seconds,
            opportunity.unwind_policy,
            tuple(blockers),
        )
