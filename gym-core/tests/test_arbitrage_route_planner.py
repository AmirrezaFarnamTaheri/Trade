from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.execution.arbitrage_route_planner import (
    ArbitrageMarketEdge,
    ArbitragePlanningUnavailable,
    ArbitrageRoutePlanner,
    ConversionNode,
)
from gym.domain.execution.feasibility import (
    AssetReservation,
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from gym.domain.forecasts.proposals import (
    ArbitrageOpportunity,
    RouteLegSpec,
    SignalProvenance,
)
from gym.domain.instruments.quanta import AssetScaleSpec

from .support import START

D = Decimal
ACCOUNT = "paper-arb"
VENUE = "wallex"


def _edge(
    symbol,
    base,
    quote,
    side,
    bid,
    ask,
    qty,
    *,
    venue=VENUE,
    depth=100,
    age_ms=0,
    failure="0.1",
):
    market = f"{venue}:{symbol}"
    bid, ask = D(bid), D(ask)
    rules = VenueInstrumentRules(
        venue,
        market,
        base,
        quote,
        0,
        0,
        1,
        D(1),
        1,
        None,
        D(1),
        None,
        None,
        None,
        "quote",
        None,
        None,
        D(0),
        D(0),
        True,
    )
    limit = ask if side == OrderSide.BUY else bid
    return ArbitrageMarketEdge(
        RouteLegSpec(venue, ACCOUNT, market, side, limit, qty),
        rules,
        FeasibilityBook(((bid, D(depth)),), ((ask, D(depth)),), age_ms),
        START - timedelta(milliseconds=age_ms),
        400,
        D(failure),
        D(".5"),
    )


def _reverse(edge):
    original = edge.leg
    side = OrderSide.SELL if original.side == OrderSide.BUY else OrderSide.BUY
    limit = edge.book.asks[0][0] if side == OrderSide.BUY else edge.book.bids[0][0]
    return replace(edge, leg=replace(original, side=side, limit_price=limit))


def _node(asset, venue=VENUE):
    return ConversionNode(venue, ACCOUNT, AssetScaleSpec(asset, 0))


def _inputs():
    edges = (
        _edge("BTCUSDT", "BTC", "USDT", OrderSide.BUY, 9, 10, 2, depth=2),
        _edge("BTCTMN", "BTC", "TMN", OrderSide.SELL, 24, 25, 2, failure=".2"),
        _edge("USDTTMN", "USDT", "TMN", OrderSide.BUY, 1, 2, 24, failure=".3"),
    )
    opportunity = ArbitrageOpportunity(
        SignalProvenance("family2", "tmn-arb", "v1", *(("a" * 64,) * 4)),
        "paper-tmn-round-trip",
        tuple(edge.leg for edge in edges),
        30,
        D(999),
        D(".25"),
        D(24),
        1,
        tuple(
            AssetReservation(VENUE, ACCOUNT, asset, qty, 0)
            for asset, qty in (("BTC", 2), ("TMN", 50), ("USDT", 24))
        ),
        "REVERSE_CONFIRMED_FILL",
    )
    balances = {_node("BTC"): 4, _node("TMN"): 98, _node("USDT"): 44}
    return opportunity, edges, tuple(map(_reverse, edges)), balances


def _plan(opportunity, edges, recovery, balances, *, book_age=100):
    return ArbitrageRoutePlanner().plan(
        opportunity,
        edges,
        reporter=_node("USDT"),
        balances=balances,
        marks={"BTC": D(10), "TMN": D(".5")},
        at=START,
        max_book_age_ms=book_age,
        recovery_edges=recovery,
    )


def test_triangle_prices_full_round_trip_and_separate_reverse_recovery():
    opportunity, edges, recovery, balances = _inputs()
    plan = _plan(opportunity, edges, recovery, balances)
    assert plan.admissible and plan.classification == "SUSTAINABLE_CYCLE"
    assert dict(plan.scoped_changes) == {_node("USDT"): 4}
    assert dict(plan.reservations) == {
        _node("BTC"): 2,
        _node("TMN"): 48,
        _node("USDT"): 20,
    }
    assert dict(plan.recovery_reservations) == {
        _node("BTC"): 2,
        _node("TMN"): 50,
        _node("USDT"): 24,
    }
    assert plan.net_reporting_quote == Fraction(5, 2)
    assert plan.unhedged_notional_quote == 24
    assert plan.modeled_settlement_delay_ms == 800
    assert plan.failure_probability_upper_bound == Fraction(3, 5)
    assert plan.recovery[0].source == plan.legs[0].target


def test_pooled_asset_balances_cannot_hide_cross_venue_inventory_depletion():
    opportunity, edges, _, balances = _inputs()
    other = _edge("BTCTMN", "BTC", "TMN", OrderSide.SELL, 24, 25, 2, venue="nobitex")
    edges = edges[0], other, edges[2]
    balances[_node("BTC", "nobitex")] = 2
    opportunity = replace(opportunity, legs=tuple(edge.leg for edge in edges))
    plan = _plan(opportunity, edges, (), balances)
    assert plan.net_reporting_quote == Fraction(5, 2)
    assert plan.classification == "INVENTORY_DEPLETION"
    assert dict(plan.scoped_changes)[_node("BTC", "nobitex")] == -2
    assert not plan.admissible


def test_fees_replenishment_and_funding_are_recomputed():
    opportunity, edges, recovery, balances = _inputs()
    assert _plan(
        replace(opportunity, replenishment_cost_quote=D(5)), edges, recovery, balances
    ).classification == ("NON_POSITIVE_ROUND_TRIP")
    balances[_node("TMN")] = 97
    assert (
        "UNFUNDED_JOINT_RESERVATIONS"
        in _plan(opportunity, edges, recovery, balances).blockers
    )
    low = replace(
        opportunity, recovery_reservation=opportunity.recovery_reservation[:-1]
    )
    assert (
        "RECOVERY_RESERVATION_INSUFFICIENT"
        in _plan(low, edges, recovery, balances).blockers
    )
    undersized = (
        replace(recovery[0], leg=replace(recovery[0].leg, qty_quanta=1)),
        *recovery[1:],
    )
    assert (
        "RECOVERY_SIZE_BELOW_FILLED_LEG"
        in _plan(opportunity, edges, undersized, balances).blockers
    )
    fee_edge = replace(
        edges[0],
        rules=replace(
            edges[0].rules, taker_fee_rate=D(".05"), max_expected_partial_fills=1
        ),
    )
    funded = {**balances, _node("USDT"): 50, _node("TMN"): 100}
    fee_plan = _plan(opportunity, (fee_edge, *edges[1:]), recovery, funded)
    assert dict(fee_plan.reservations)[_node("USDT")] == 21
    assert fee_plan.net_reporting_quote == Fraction(3, 2)


def test_quote_skew_deadline_notional_and_joint_depth_bounds():
    opportunity, edges, recovery, balances = _inputs()
    shifted = replace(
        edges[1],
        observed_at=START - timedelta(milliseconds=31),
        settlement_delay_ms=1001,
    )
    limited = replace(opportunity, max_unhedged_notional_quote=D(23))
    plan = _plan(limited, (edges[0], shifted, edges[2]), recovery, balances)
    assert set(plan.blockers) == {
        "OBSERVATION_SKEW_LIMIT",
        "UNHEDGED_NOTIONAL_LIMIT",
        "UNHEDGED_TIME_LIMIT",
    }
    with pytest.raises(ArbitragePlanningUnavailable, match="STALE_OR_FUTURE"):
        _plan(
            opportunity, (edges[0], shifted, edges[2]), recovery, balances, book_age=30
        )
    repeated = *edges, edges[0]
    with pytest.raises(ArbitragePlanningUnavailable, match="SHARED_DEPTH_INSUFFICIENT"):
        _plan(
            replace(opportunity, legs=tuple(edge.leg for edge in repeated)),
            repeated,
            (),
            balances,
        )


def test_incoherent_snapshots_of_the_same_market_fail_before_cycle_scoring():
    opportunity, edges, recovery, balances = _inputs()
    reverse = replace(recovery[0], observed_at=START - timedelta(milliseconds=1))
    changed = (*edges, reverse)
    with pytest.raises(
        ArbitragePlanningUnavailable, match="INCONSISTENT_SHARED_DEPTH_SNAPSHOT"
    ):
        _plan(
            replace(opportunity, legs=tuple(edge.leg for edge in changed)),
            changed,
            (),
            balances,
        )


def test_displayed_curve_keeps_improvement_separate_from_funding_bound():
    opportunity, edges, recovery, balances = _inputs()
    original = edges[0]
    depth = ((D(10), D(1)), (D(11), D(1)))
    updated = replace(
        original,
        book=replace(original.book, asks=depth),
        leg=replace(original.leg, limit_price=D(11)),
    )
    legs = (updated, *edges[1:])
    plan = _plan(
        replace(opportunity, legs=tuple(edge.leg for edge in legs)),
        legs,
        recovery,
        {**balances, _node("USDT"): 46},
    )
    assert plan.admissible
    assert plan.legs[0].displayed_fills == depth
    assert plan.legs[0].displayed_gross_trade_notional_quote == 21
    assert dict(plan.reservations)[_node("USDT")] == 22
    assert plan.net_reporting_quote == Fraction(1, 2)
