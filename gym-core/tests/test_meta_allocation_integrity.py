"""Specialist allocation rejects ambiguous observations and nonfinite accumulated risk."""

import math
from fractions import Fraction

import pytest

from gym.domain.meta_combiner import DecayedShrinkageCombiner
from gym.domain.portfolio.meta_allocator import (
    AllocationParadigm,
    MetaAllocator,
    SpecialistStreamRecord,
)


def allocate(streams, *, paradigm=AllocationParadigm.STATIC_EQUAL, qualified=None, available=None):
    return MetaAllocator(("one", "two"), max_weight=Fraction(1)).allocate(
        streams=streams, qualified_engines={"one", "two"} if qualified is None else qualified,
        available_engines={"one", "two"} if available is None else available, paradigm=paradigm)


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
def test_duplicate_streams_are_not_last_writer_wins(paradigm):
    streams = (SpecialistStreamRecord("one", (0.01, 0.02)), SpecialistStreamRecord("one", (0.2, 0.3)))
    with pytest.raises(ValueError, match="distinct"):
        allocate(streams, paradigm=paradigm)


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
@pytest.mark.parametrize(("first", "second"), [((0.01, 0.02), (0.02,)), ((), ())])
def test_active_streams_require_equal_nonempty_observation_windows(paradigm, first, second):
    streams = (SpecialistStreamRecord("one", first), SpecialistStreamRecord("two", second))
    with pytest.raises(ValueError, match="aligned nonempty"):
        allocate(streams, paradigm=paradigm)


@pytest.mark.parametrize("scope", ["qualified", "available"])
def test_unknown_engine_in_admission_scope_is_rejected(scope):
    with pytest.raises(ValueError, match="unknown specialist engine"):
        allocate((), **{scope: {"unknown"}})


def test_invalid_paradigm_does_not_fall_through_to_opportunity_allocation():
    with pytest.raises(ValueError, match="allocation paradigm"):
        allocate((), paradigm="not-a-paradigm")


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
def test_finite_input_with_overflowing_covariance_is_rejected(paradigm):
    streams = (SpecialistStreamRecord("one", (1e154, -1e154)), SpecialistStreamRecord("two", (0.01, 0.02)))
    with pytest.raises(ValueError, match="nonfinite"):
        allocate(streams, paradigm=paradigm)


@pytest.mark.parametrize(("returns", "match"), [((1e308, 1e308), "mean"), ((8e153, -8e153), "average variance")])
def test_nonfinite_mean_or_average_variance_cannot_be_floored_into_valid_risk(returns, match):
    streams = tuple(SpecialistStreamRecord(name, returns) for name in ("one", "two"))
    with pytest.raises(ValueError, match=match):
        allocate(streams)


def test_nonfinite_single_observation_view_does_not_become_a_valid_allocation():
    streams = (SpecialistStreamRecord("one", (-1e308,)), SpecialistStreamRecord("two", (0.01,)))
    with pytest.raises(ValueError, match="nonfinite specialist view"):
        allocate(streams, paradigm=AllocationParadigm.BLACK_LITTERMAN_UNCERTAINTY)


def test_inactive_stream_does_not_need_same_window_and_one_observation_prior_is_preserved():
    result = allocate((SpecialistStreamRecord("one", (0.01,)), SpecialistStreamRecord("two", ())),
                      qualified={"one"})
    assert result.active_engines == ("one",)
    assert result.weights == {"one": 1, "two": 0} and result.cash_abstention == 0
    assert result.shrunk_covariance == ((0.0001,),) and result.portfolio_vol_estimate == 0.01


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
def test_aligned_returns_keep_exact_budget_and_order_independence(paradigm):
    streams = (SpecialistStreamRecord("one", (0.01, -0.02, 0.04)),
               SpecialistStreamRecord("two", (0.02, 0.01, -0.01)))
    result = allocate(streams, paradigm=paradigm)
    assert result == allocate(tuple(reversed(streams)), paradigm=paradigm)
    assert sum(result.weights.values()) + result.cash_abstention == 1
    assert all(0 <= weight <= 1 for weight in result.weights.values())
    assert math.isfinite(result.portfolio_vol_estimate)


def combiner():
    return DecayedShrinkageCombiner(("one", "two"), half_life=20.0,
                                    min_weight=Fraction(0), max_weight=Fraction(1))


def test_accumulated_overflow_rejects_entire_observation_and_keeps_clock_retryable():
    reference, actual = combiner(), combiner()
    for instance in (reference, actual):
        instance.update(1, {"one": 0.01, "two": 1e154})
    with pytest.raises(ValueError, match="nonfinite"):
        actual.update(2, {"one": 0.5, "two": 1e154})
    # The first sleeve and the observation clock must also remain unchanged.
    for instance in (reference, actual):
        instance.update(2, {"one": 0.02, "two": 0.0})
    assert actual.weights(qualified={"one", "two"}, available={"one", "two"}) == reference.weights(
        qualified={"one", "two"}, available={"one", "two"})
