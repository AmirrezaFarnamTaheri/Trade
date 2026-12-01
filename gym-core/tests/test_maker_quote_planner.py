from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from itertools import product

import pytest

from gym.domain.accounting.capital import (
    CapitalLease,
    LeaseAllocation,
    LeaseGrant,
    LeaseState,
)
from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.domain.execution import maker_quote_planner
from gym.domain.execution.feasibility import (
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from gym.domain.execution.maker_quote_planner import (
    MakerEpisode,
    MakerQueueSensitivity,
    MakerQuotePlanner,
)
from gym.domain.forecasts.proposals import (
    MakerQuoteProposal,
    QuoteLevelSpec,
    SignalProvenance,
)
from gym.domain.instruments.quanta import AssetScaleSpec

from .support import START


def _scenario(levels, central):
    def curve(name, paths):
        return MakerQueueSensitivity(
            name,
            tuple(
                MakerEpisode(1, path, (Decimal(100),) * len(levels)) for path in paths
            ),
        )

    return (
        curve("CENTRAL", central),
        curve("OPTIMISTIC", central),
        curve("CONSERVATIVE", ((0,) * len(levels),)),
    )


def _plan(
    levels,
    central,
    *,
    quote_quanta=1000,
    base_quanta=5,
    minimum_ms=250,
    penalty=5,
    received_fee=Decimal(0),
    lease_quote_exponent=0,
):
    base, quote = AssetScaleSpec("BTC", 0), AssetScaleSpec("USDT", lease_quote_exponent)
    scope = LedgerScope(FinancialEnvironment.PAPER, "wallex", "maker-account")
    provenance = SignalProvenance("family1", "maker-btc", "v1", *(("a" * 64,) * 4))
    proposal = MakerQuoteProposal(
        provenance,
        scope.venue_id,
        scope.account_id,
        "wallex:BTCUSDT",
        levels,
        True,
        minimum_ms,
        Decimal(25),
        "STP_CANCEL_OLDEST",
        5,
        Decimal(10),
    )
    grant = LeaseGrant(
        "family1",
        "base",
        5,
        base,
        5,
        START + timedelta(seconds=2),
        (LeaseAllocation(quote, 1000),),
        strategy_id="maker-btc",
    )
    lease = CapitalLease("maker-lease", grant, LeaseState.ACTIVE, START)
    rules = VenueInstrumentRules(
        "wallex",
        "wallex:BTCUSDT",
        "BTC",
        "USDT",
        0,
        0,
        1,
        Decimal(1),
        1,
        None,
        Decimal(1),
        None,
        None,
        None,
        "received",
        None,
        None,
        received_fee,
        Decimal(".01"),
        True,
        max_expected_partial_fills=1,
    )
    book = FeasibilityBook(
        ((Decimal(99), Decimal(5)),), ((Decimal(101), Decimal(5)),), 0
    )
    return MakerQuotePlanner().plan(
        proposal,
        lease,
        scope,
        rules,
        book,
        at=START,
        max_book_age_ms=100,
        remaining_allocations={base: base_quanta, quote: quote_quanta},
        sensitivities=_scenario(levels, central),
        target_inventory_quanta=5,
        inventory_penalty=Decimal(penalty),
        operating_cost_quote=Decimal(0),
    )


def test_joint_fill_paths_drive_maker_selection():
    levels = (
        QuoteLevelSpec(OrderSide.BUY, Decimal(99), 1),
        QuoteLevelSpec(OrderSide.SELL, Decimal(101), 1),
    )
    joint = _plan(levels, ((1, 1), (0, 0)))
    alternate = _plan(levels, ((1, 0), (0, 1)))
    assert {order.side for order in joint.orders} == {OrderSide.BUY, OrderSide.SELL}
    assert alternate.orders == ()
    assert dict(joint.sensitivity) == {
        "OPTIMISTIC": Fraction(1),
        "CENTRAL": Fraction(1),
        "CONSERVATIVE": Fraction(0),
    }
    assert joint.lease_id == "maker-lease" and joint.stp_mode == "STP_CANCEL_OLDEST"
    assert joint.min_quote_lifetime_ms == 250
    assert _plan(levels, ((1, 1),), quote_quanta=98).orders == ()


def test_ladder_exhausts_cumulative_sweep_once_and_uses_lease_residual():
    levels = tuple(
        QuoteLevelSpec(side, Decimal(price), 1)
        for side, price in (
            (OrderSide.BUY, 99),
            (OrderSide.BUY, 98),
            (OrderSide.SELL, 101),
            (OrderSide.SELL, 102),
        )
    )
    filled = _plan(levels, ((1, 2, 1, 2),), quote_quanta=197, base_quanta=2)
    assert len(filled.orders) == 4 and dict(filled.sensitivity)["CENTRAL"] == 6
    shared = _plan(levels, ((1, 1, 1, 1),), quote_quanta=197, base_quanta=2)
    assert {order.tick_valid_price for order in shared.orders} == {
        Decimal(98),
        Decimal(102),
    }
    assert dict(shared.sensitivity)["CENTRAL"] == 4
    limited = _plan(levels, ((1, 2, 1, 2),), quote_quanta=99, base_quanta=1)
    assert (
        sum(
            res.total_quanta
            for order in limited.orders
            for res in order.reservations
            if res.asset == "USDT"
        )
        <= 99
    )
    assert len(limited.orders) == 2


def test_maker_rejects_lifetime_and_invalid_lease_residual():
    level = QuoteLevelSpec(OrderSide.BUY, Decimal(99), 1)
    with pytest.raises(ValueError, match="minimum lifetime"):
        _plan((level,), ((1,),), minimum_ms=249)
    with pytest.raises(ValueError, match="minimum quote lifetime"):
        _plan((level,), ((1,),), minimum_ms=2001)
    with pytest.raises(ValueError, match="exceed the capital lease"):
        _plan((level,), ((1,),), quote_quanta=1001)


def test_maker_considers_half_size_and_exact_received_fee():
    level = QuoteLevelSpec(OrderSide.BUY, Decimal(90), 4)
    plan = _plan(
        (level,), ((4,),), quote_quanta=180, penalty=0, received_fee=Decimal(".025")
    )
    assert [order.qty_quanta for order in plan.orders] == [2]
    assert dict(plan.sensitivity)["CENTRAL"] == 15


def test_maker_never_interprets_lease_quanta_at_a_different_scale():
    level = QuoteLevelSpec(OrderSide.BUY, Decimal(99), 1)
    with pytest.raises(ValueError, match="scale does not match"):
        _plan((level,), ((1,),), lease_quote_exponent=2)


def test_maker_side_scoring_matches_exhaustive_joint_scoring(monkeypatch):
    levels = tuple(
        QuoteLevelSpec(side, Decimal(price), 2)
        for side, price in (
            (OrderSide.SELL, 102),
            (OrderSide.BUY, 97),
            (OrderSide.SELL, 101),
            (OrderSide.BUY, 98),
        )
    )
    paths = ((2, 4, 1, 0), (0, 3, 0, 2), (3, 1, 3, 0), (0, 0, 0, 1))
    choices = {
        "quote_quanta": 292,
        "base_quanta": 3,
        "penalty": 2,
        "received_fee": Decimal(".01"),
    }
    optimized = _plan(levels, paths, **choices)

    def exhaustive(levels, options, balances, scope, scoring):
        return max(
            (
                candidate
                for candidate in product(*options)
                if maker_quote_planner._within_limits(candidate, balances, scope)
            ),
            key=lambda candidate: maker_quote_planner._score(
                candidate, scoring.curves["CENTRAL"], scoring
            ),
        )

    monkeypatch.setattr(maker_quote_planner, "_select", exhaustive)
    assert optimized.orders
    assert optimized == _plan(levels, paths, **choices)
