"""B3: both callers terminate at one verification, so the same inputs give the same ordered intents."""

from dataclasses import dataclass

import pytest

from gym.domain.portfolio_policy import (
    BookLimits,
    book_limits,
    reference_allocation,
    verify_combined_book,
)

CUTOFF = None  # the band does not read the clock for these fixtures


@dataclass(frozen=True)
class Policy:
    """A reference policy whose trading band is inert, so the comparison is about verification."""

    leg_fee_rate: float = 0.0
    min_no_trade_band: float = 0.0
    max_gross_weight: float = 0.95


LIMITS = BookLimits(max_weight=0.40, max_gross=0.90, cash_buffer=0.10, weight_decimals=4)


def reference(forecast, current, *, limits=LIMITS, policy=Policy()):
    """The reference caller: forecast → band → the shared verifier."""
    return reference_allocation(
        lambda _cutoff, _current: forecast, CUTOFF, current, policy, 0.0, limits=limits)


def journal(forecast, *, limits=LIMITS):
    """The journal caller: blended forecast → the same verifier."""
    return dict(verify_combined_book(forecast, limits).weights)


def test_both_callers_emit_the_same_ordered_intents():
    forecast = {"ETHUSDT": 0.20, "BTCUSDT": 0.30}

    assert reference(forecast, forecast) == journal(forecast)
    # Order is deterministic, not dict insertion order.
    assert list(journal(forecast)) == ["BTCUSDT", "ETHUSDT"]
    assert list(reference(forecast, forecast)) == list(journal(forecast))


def test_an_oversized_book_is_resized_and_the_raw_quantity_never_survives():
    forecast = {"BTCUSDT": 0.70, "ETHUSDT": 0.50}
    verified = journal(forecast)

    assert verified["BTCUSDT"] == pytest.approx(LIMITS.max_weight), "the per-asset cap is applied"
    assert verified != forecast, "the rejected quantity is not handed onwards"
    assert sum(verified.values()) <= LIMITS.max_gross + LIMITS.tolerance
    banded = reference(forecast, forecast)
    assert banded != forecast, "the reference path never returns the raw quantity either"
    assert sum(banded.values()) <= LIMITS.max_gross + LIMITS.tolerance


def test_the_only_remaining_difference_is_the_declared_cost_aware_band():
    """The reference path's band rescales before verification; where it cannot fire, the callers agree."""
    oversized = {"BTCUSDT": 0.70, "ETHUSDT": 0.50}
    assert reference(oversized, oversized) != journal(oversized), "the band rescales first"

    inside = {"BTCUSDT": 0.30, "ETHUSDT": 0.20}
    assert reference(inside, inside) == journal(inside)


def test_a_dust_position_is_dropped_by_both_callers():
    forecast = {"BTCUSDT": 0.30, "ETHUSDT": 0.0004}

    assert reference(forecast, forecast) == journal(forecast) == {"BTCUSDT": 0.30}


def test_the_policy_limits_translate_without_inventing_a_cap():
    limits = book_limits(Policy(max_gross_weight=0.80))

    assert limits.max_gross == pytest.approx(0.80)
    assert limits.cash_buffer == pytest.approx(0.20)
    assert limits.max_weight == pytest.approx(0.80), "no per-asset cap the policy never declared"
    assert limits.weight_decimals == 6, "the reference band's existing precision is preserved"


def test_a_declared_per_asset_cap_is_honoured_when_the_policy_has_one():
    @dataclass(frozen=True)
    class Capped:
        leg_fee_rate: float = 0.0
        min_no_trade_band: float = 0.0
        max_gross_weight: float = 0.95
        max_weight: float = 0.25

    limits = book_limits(Capped())
    assert limits.max_weight == pytest.approx(0.25)
