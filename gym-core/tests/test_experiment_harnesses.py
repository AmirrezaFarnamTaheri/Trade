"""D1/D2 experiment harnesses: a dated allocation comparison and a maker fill range."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.model import BookTop
from gym.domain.passive_execution import PassiveOrderSpec
from gym.domain.venue_contracts import wallex_l1_fee_schedule
from gym.services.allocation_experiment import compare_allocation
from gym.services.maker_fill_range import fill_edge_range

START = datetime(2026, 9, 1, tzinfo=UTC)
SESSIONS = tuple(START + timedelta(days=i) for i in range(40))


def _streams(correlation: bool = True) -> dict[str, tuple[float, ...]]:
    calm = tuple(0.001 if i % 3 else -0.0005 for i in range(40))
    wild = tuple((0.02 if i % 2 else -0.019) * (0.3 if correlation else 1.0) for i in range(40))
    return {"calm": calm, "wild": wild}


def test_the_allocation_comparison_conserves_the_budget_and_needs_a_common_calendar():
    comparison = compare_allocation(sessions=SESSIONS, net_returns=_streams(), min_delta_bps=-1e9)
    assert sum(comparison.weights.values()) + comparison.cash == Fraction(1)
    assert comparison.cash >= 0
    assert comparison.fit_sessions == 20 and comparison.scored_sessions == 20
    assert set(comparison.record()["weights"]) == {"calm", "wild"}

    with pytest.raises(ValueError, match="MISALIGNED_RETURN_CALENDAR"):
        compare_allocation(sessions=SESSIONS, net_returns={"calm": (0.001,) * 40, "wild": (0.001,) * 10})
    with pytest.raises(ValueError, match="INSUFFICIENT_SESSIONS"):
        compare_allocation(sessions=SESSIONS[:5], net_returns={"calm": (0.001,) * 5, "wild": (0.001,) * 5})


def test_adoption_is_refused_unless_the_tilt_clears_the_declared_threshold():
    # The tilt rewards the calm stream, which also carries the better out-of-sample mean.
    generous = compare_allocation(sessions=SESSIONS, net_returns=_streams(), min_delta_bps=-1e9)
    assert generous.adopt is True and not generous.reasons

    strict = compare_allocation(sessions=SESSIONS, net_returns=_streams(), min_delta_bps=1e9)
    assert strict.adopt is False
    assert strict.reasons == ("TILT_DOES_NOT_CLEAR_THRESHOLD",)


def _book(ts: datetime) -> BookTop:
    return BookTop("BTCUSDT", ts, Decimal("99"), Decimal("101"), Decimal("5"), Decimal("5"), frozenset())


def test_the_maker_fill_range_reports_every_print_mode_and_fails_closed():
    ts = START
    spec = PassiveOrderSpec("m-1", "BTCUSDT", "BUY", Decimal("1"), Decimal("99"), ts, post_only=True, max_wait_s=60.0)
    result = fill_edge_range(
        specs=[spec],
        books=[_book(ts)],
        trades=[],
        fee_schedule=wallex_l1_fee_schedule("USDT"),
        mid_price=Decimal("100"),
    )
    assert set(result.per_mode_net_bps) == {"optimistic", "deduplicated", "adversarial_lower_bound"}
    assert result.per_mode_net_bps["adversarial_lower_bound"] <= result.per_mode_net_bps["optimistic"]
    assert result.adopt is False and result.reason == "CONSERVATIVE_BOUND_REMOVES_EDGE"
    assert result.record()["schema"] == "maker-fill-range/1"

    with pytest.raises(ValueError):
        fill_edge_range(specs=[], books=[_book(ts)], trades=[], fee_schedule=wallex_l1_fee_schedule("USDT"),
                        mid_price=Decimal("100"))
    with pytest.raises(ValueError):
        fill_edge_range(specs=[spec], books=[_book(ts)], trades=[], fee_schedule=wallex_l1_fee_schedule("USDT"),
                        mid_price=Decimal("0"))
