"""Joint maker quote selection under a simulated capital lease."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from itertools import product
from math import lcm
from operator import mul

from ..accounting.capital import CapitalLease
from ..accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from ..forecasts.proposals import MakerQuoteProposal
from ..instruments.quanta import AssetScaleSpec
from .feasibility import (
    OrderFeasibilityEnvelope,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    evaluate_order_feasibility,
)

_ASSUMPTIONS = ("OPTIMISTIC", "CENTRAL", "CONSERVATIVE")


@dataclass(frozen=True, slots=True)
class MakerEpisode:
    """One historical joint path projected onto the proposed ladder.

    Capacity is shared cumulatively across a side after external queue depletion.
    With same_price_only it is the observed replay capacity at each exact price.
    """

    weight: int
    fill_capacity_quanta: tuple[int, ...]
    markout_price: tuple[Decimal, ...]
    same_price_only: bool = False

    def __post_init__(self):
        if (
            type(self.weight) is not int
            or self.weight <= 0
            or type(self.fill_capacity_quanta) is not tuple
            or type(self.same_price_only) is not bool
        ):
            raise ValueError(
                "maker episodes require a positive weight and exact sweep quanta"
            )
        if any(type(q) is not int or q < 0 for q in self.fill_capacity_quanta):
            raise ValueError("maker sweep quanta must be nonnegative")
        if type(self.markout_price) is not tuple or any(
            type(price) is not Decimal or not price.is_finite() or price <= 0
            for price in self.markout_price
        ):
            raise ValueError("maker markout prices must be positive finite decimals")


@dataclass(frozen=True, slots=True)
class MakerQueueSensitivity:
    assumption: str
    episodes: tuple[MakerEpisode, ...]

    def __post_init__(self):
        if (
            self.assumption not in _ASSUMPTIONS
            or type(self.episodes) is not tuple
            or not self.episodes
        ):
            raise ValueError(
                "maker sensitivity requires a named assumption and joint episodes"
            )
        if any(not isinstance(episode, MakerEpisode) for episode in self.episodes):
            raise ValueError("maker sensitivity requires typed episodes")


@dataclass(frozen=True, slots=True)
class QuoteLadderWorkflow:
    frame_id: str
    instrument_id: str
    scope: LedgerScope
    lease_id: str
    orders: tuple[OrderFeasibilityEnvelope, ...]
    min_quote_lifetime_ms: int
    cancel_drift_bps: Decimal
    sensitivity: tuple[tuple[str, Fraction], ...]
    stp_mode: str = "STP_CANCEL_OLDEST"


def _validate(proposal, lease, scope, rules, at):
    if not isinstance(proposal, MakerQuoteProposal) or not isinstance(
        lease, CapitalLease
    ):
        raise ValueError("maker planning requires a typed proposal and capital lease")
    if scope.environment not in (
        FinancialEnvironment.BACKTEST,
        FinancialEnvironment.PAPER,
        FinancialEnvironment.SHADOW,
    ):
        raise ValueError("maker planning requires a simulated account")
    if (proposal.venue_id, proposal.account_id, proposal.instrument_id) != (
        scope.venue_id,
        scope.account_id,
        rules.instrument_id,
    ):
        raise ValueError("maker proposal does not match the account and market")
    if (
        rules.venue_id != scope.venue_id
        or lease.grant.engine_id != proposal.provenance.engine_id
    ):
        raise ValueError("maker rules or lease engine do not match")
    if lease.grant.owner_strategy != proposal.provenance.strategy_id:
        raise ValueError("maker lease owner does not match")
    if (
        not proposal.post_only_required
        or proposal.stp_mode != "STP_CANCEL_OLDEST"
        or type(proposal.min_quote_lifetime_ms) is not int
        or proposal.min_quote_lifetime_ms < 250
    ):
        raise ValueError(
            "maker proposals require post-only, cancel-oldest STP and a 250 ms minimum lifetime"
        )
    if (
        not lease.usable_at(at)
        or at + timedelta(milliseconds=proposal.min_quote_lifetime_ms)
        > lease.grant.expires_at
    ):
        raise ValueError("maker lease cannot cover the minimum quote lifetime")
    _nonnegative(proposal.cancel_drift_bps)


def _validate_levels_and_episodes(proposal, rules, sensitivities):
    if (
        type(proposal.assumed_inventory_quanta) is not int
        or proposal.assumed_inventory_quanta < 0
        or not 1 <= len(proposal.levels) <= 6
    ):
        raise ValueError(
            "maker planning requires nonnegative spot inventory and one to six proposal levels"
        )
    if any(
        not isinstance(level.side, OrderSide)
        or type(level.qty_quanta) is not int
        or level.qty_quanta <= 0
        or type(level.limit_price) is not Decimal
        or not level.limit_price.is_finite()
        or level.limit_price <= 0
        for level in proposal.levels
    ):
        raise ValueError(
            "maker levels require a side, positive exact size and finite price"
        )
    keys = {(level.side, level.limit_price) for level in proposal.levels}
    if len(keys) != len(proposal.levels) or rules.fee_mode not in ("received", "quote"):
        raise ValueError(
            "maker levels must be unique and fees must have a priced asset"
        )
    if {curve.assumption for curve in sensitivities} != set(_ASSUMPTIONS) or len(
        sensitivities
    ) != len(_ASSUMPTIONS):
        raise ValueError("maker planning requires the three queue sensitivities")
    if any(
        len(episode.fill_capacity_quanta) != len(proposal.levels)
        or len(episode.markout_price) != len(proposal.levels)
        for curve in sensitivities
        for episode in curve.episodes
    ):
        raise ValueError("maker episodes must align with the proposal levels")


def _nonnegative(value):
    if type(value) is not Decimal or not value.is_finite() or value < 0:
        raise ValueError(
            "maker costs and risk penalties must be nonnegative finite decimals"
        )
    return Fraction(value)


def _options(level, base, rules, book, max_age, balances, account):
    result = [None]
    for qty in (level.qty_quanta // 2, level.qty_quanta):
        if qty <= 0:
            continue
        envelope = evaluate_order_feasibility(
            OrderFeasibilityRequest(
                rules,
                account,
                level.side,
                PriceIntentMode.PASSIVE_POST_ONLY,
                level.limit_price,
                base.amount(qty),
                book,
                max_age,
                balances,
            )
        )
        if (
            envelope.feasible
            and envelope.tick_valid_price == level.limit_price
            and envelope not in result
        ):
            result.append(envelope)
    return tuple(result)


def _within_limits(candidate, balances, scope):
    reserved = {}
    bids, asks = [], []
    for order in candidate:
        if order is None:
            continue
        (bids if order.side == OrderSide.BUY else asks).append(order.tick_valid_price)
        for reservation in order.reservations:
            asset = reservation.asset
            reserved[asset] = reserved.get(asset, 0) + reservation.total_quanta
    if bids and asks and max(bids) >= min(asks):
        return False
    return all(
        qty <= balances.get((scope.venue_id, scope.account_id, asset), 0)
        for asset, qty in reserved.items()
    )


@dataclass(frozen=True, slots=True)
class _MakerScoring:
    ordered: tuple[int, ...]
    inventory_offset: int
    movements: tuple[int, ...]
    penalty: int
    operating: int
    denominator: int
    curves: dict[str, tuple[tuple[int, tuple[int, ...], tuple[int, ...], bool], ...]]


def _prepare_scoring(
    proposal, sensitivities, rules, target, penalty, operating, ordered
):
    unit = Fraction(1, 10**rules.base_exponent)
    fee = Fraction(rules.maker_fee_rate)
    # Represent net inventory in a common fraction of one base quantum.
    inv_scale = fee.denominator if rules.fee_mode == "received" else 1
    movements = tuple(
        int(inv_scale * (1 - fee if rules.fee_mode == "received" else 1))
        if level.side == OrderSide.BUY
        else -inv_scale
        for level in proposal.levels
    )
    risk = penalty * (unit / inv_scale) ** 2
    unscaled = {
        curve.assumption: [
            (
                path.weight,
                path.fill_capacity_quanta,
                _markout(proposal, path, rules, unit, fee),
                path.same_price_only,
            )
            for path in curve.episodes
        ]
        for curve in sensitivities
    }
    denominator = lcm(
        risk.denominator,
        operating.denominator,
        *(
            value.denominator
            for episodes in unscaled.values()
            for _, _, prices, _ in episodes
            for value in prices
        ),
    )
    curves = {
        name: tuple(
            (
                weight,
                capacity,
                tuple(int(value * denominator) for value in prices),
                exact_price,
            )
            for weight, capacity, prices, exact_price in episodes
        )
        for name, episodes in unscaled.items()
    }
    return _MakerScoring(
        ordered,
        (proposal.assumed_inventory_quanta - target) * inv_scale,
        movements,
        int(risk * denominator),
        int(operating * denominator),
        denominator,
        curves,
    )


def _markout(proposal, path, rules, unit, fee):
    result = []
    for level, terminal in zip(proposal.levels, path.markout_price, strict=True):
        price, mark = Fraction(level.limit_price), Fraction(terminal)
        buy = level.side == OrderSide.BUY
        fee_mark = mark if buy and rules.fee_mode == "received" else price
        result.append(unit * ((mark - price if buy else price - mark) - fee * fee_mark))
    return tuple(result)


def _episode_components(candidate, capacity, markout, exact_price, scoring):
    consumed = [0, 0]
    change = wealth = 0
    for index in scoring.ordered:
        order = candidate[index]
        if order is None:
            continue
        side = 0 if order.side == OrderSide.BUY else 1
        available = capacity[index]
        if not exact_price:
            available = max(0, available - consumed[side])
        filled = min(order.qty_quanta, available)
        consumed[side] += filled
        wealth += filled * markout[index]
        change += filled * scoring.movements[index]
    return wealth, change


def _episode_utility(wealth, change, scoring):
    return wealth - scoring.penalty * change * (2 * scoring.inventory_offset + change)


class MakerQuotePlanner:
    """Select a finite two-sided ladder with exact joint-scenario economics."""

    def plan(
        self,
        proposal,
        lease,
        scope,
        rules,
        book,
        *,
        at,
        max_book_age_ms,
        remaining_allocations,
        sensitivities,
        target_inventory_quanta,
        inventory_penalty,
        operating_cost_quote,
    ):
        _validate(proposal, lease, scope, rules, at)
        _validate_levels_and_episodes(proposal, rules, sensitivities)
        if type(target_inventory_quanta) is not int or target_inventory_quanta < 0:
            raise ValueError("maker target inventory must be nonnegative exact quanta")
        penalty, operating = (
            _nonnegative(inventory_penalty),
            _nonnegative(operating_cost_quote),
        )
        base = AssetScaleSpec(rules.base_asset, rules.base_exponent)
        quote = AssetScaleSpec(rules.quote_asset, rules.quote_exponent)
        balances = _leased_balances(lease, scope, remaining_allocations, (base, quote))
        base_key = (scope.venue_id, scope.account_id, base.asset)
        balances[base_key] = min(
            balances.get(base_key, 0), proposal.assumed_inventory_quanta
        )
        options = tuple(
            _options(
                level, base, rules, book, max_book_age_ms, balances, scope.account_id
            )
            for level in proposal.levels
        )
        ordered = tuple(
            sorted(
                range(len(proposal.levels)),
                key=lambda i: (
                    proposal.levels[i].side,
                    _priority_price(proposal.levels[i]),
                ),
            )
        )
        scoring = _prepare_scoring(
            proposal,
            sensitivities,
            rules,
            target_inventory_quanta,
            penalty,
            operating,
            ordered,
        )
        candidate = _select(proposal.levels, options, balances, scope, scoring)
        scores = tuple(
            (name, _score(candidate, scoring.curves[name], scoring))
            for name in _ASSUMPTIONS
        )
        return QuoteLadderWorkflow(
            proposal.provenance.frame_id,
            proposal.instrument_id,
            scope,
            lease.lease_id,
            tuple(order for order in candidate if order is not None),
            proposal.min_quote_lifetime_ms,
            proposal.cancel_drift_bps,
            scores,
        )


def _priority_price(level):
    value = Fraction(level.limit_price)
    return -value if level.side == OrderSide.BUY else value


def _leased_balances(lease, scope, remaining, scales):
    granted = {row.scale: row.quanta for row in lease.grant.allocations}
    if any(
        scale not in granted or type(qty) is not int or not 0 <= qty <= granted[scale]
        for scale, qty in remaining.items()
    ):
        raise ValueError("maker remaining balances exceed the capital lease")
    for scale in remaining:
        if any(
            scale.asset == expected.asset and scale != expected for expected in scales
        ):
            raise ValueError("maker lease allocation scale does not match venue rules")
    return {
        (scope.venue_id, scope.account_id, scale.asset): remaining.get(scale, 0)
        for scale in scales
    }


def _score_numerator(candidate, episodes, scoring, total_weight):
    orders = sum(order is not None for order in candidate)
    if not orders:
        return 0
    expected = sum(
        weight
        * _episode_utility(
            *_episode_components(candidate, capacity, markout, exact_price, scoring),
            scoring,
        )
        for weight, capacity, markout, exact_price in episodes
    )
    return expected - total_weight * scoring.operating * orders


def _score(candidate, episodes, scoring):
    total_weight = sum(episode[0] for episode in episodes)
    return Fraction(
        _score_numerator(candidate, episodes, scoring, total_weight),
        total_weight * scoring.denominator,
    )


def _side_scores(indices, options, balances, scope, scoring, episodes, total_weight):
    for ranks in product(*(range(len(options[index])) for index in indices)):
        candidate = [None] * len(options)
        for index, rank in zip(indices, ranks, strict=True):
            candidate[index] = options[index][rank]
        if not _within_limits(candidate, balances, scope):
            continue
        score = 0
        changes = []
        prices = [order.tick_valid_price for order in candidate if order is not None]
        for weight, capacity, markout, exact_price in episodes:
            wealth, change = _episode_components(
                candidate, capacity, markout, exact_price, scoring
            )
            score += weight * _episode_utility(wealth, change, scoring)
            changes.append(change)
        score -= len(prices) * total_weight * scoring.operating
        yield ranks, prices, score, tuple(changes)


def _select(levels, options, balances, scope, scoring):
    episodes = scoring.curves["CENTRAL"]
    weights = tuple(episode[0] for episode in episodes)
    total_weight = sum(weights)
    bids = tuple(i for i, level in enumerate(levels) if level.side == OrderSide.BUY)
    asks = tuple(i for i, level in enumerate(levels) if level.side == OrderSide.SELL)
    bid_scores = _side_scores(
        bids, options, balances, scope, scoring, episodes, total_weight
    )
    ask_scores = tuple(
        _side_scores(asks, options, balances, scope, scoring, episodes, total_weight)
    )
    best_ranks = (0,) * len(options)
    high = 0
    # Spot bids reserve only quote and spot asks only base under the supported fee modes.
    for bid_ranks, bid_prices, bid_score, bid_changes in bid_scores:
        weighted_bids = tuple(map(mul, weights, bid_changes))
        for ask_ranks, ask_prices, ask_score, ask_changes in ask_scores:
            if bid_prices and ask_prices and max(bid_prices) >= min(ask_prices):
                continue
            score = bid_score + ask_score
            if scoring.penalty:
                # The inventory square couples both sides within each joint episode.
                cross = sum(map(mul, weighted_bids, ask_changes))
                score -= 2 * scoring.penalty * cross
            if score < high:
                continue
            ranks = [0] * len(options)
            for index, rank in zip(bids + asks, bid_ranks + ask_ranks, strict=True):
                ranks[index] = rank
            ranks = tuple(ranks)
            if score > high or ranks < best_ranks:
                high, best_ranks = score, ranks
    return tuple(
        choices[rank] for choices, rank in zip(options, best_ranks, strict=True)
    )
