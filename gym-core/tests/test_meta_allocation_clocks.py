"""Timestamped OOS samples and adaptive observations must be causal and aligned."""

from fractions import Fraction

import pytest

from gym.domain.portfolio.meta_allocator import (
    AllocationParadigm,
    MetaAllocator,
    SpecialistStreamRecord,
)

FIRST = ("2026-12-10T00:00:00Z", "2026-12-11T00:00:00Z", "2026-12-11T01:00:00Z")
SECOND = ("2026-12-11T00:00:00Z", "2026-12-12T00:00:00Z", "2026-12-12T01:00:00Z")
THIRD = ("2026-12-12T00:00:00Z", "2026-12-13T00:00:00Z", "2026-12-13T01:00:00Z")
CUT = "2026-12-14T00:00:00Z"


def stream(name, windows=(FIRST, SECOND)):
    return SpecialistStreamRecord(name, (0.01, -0.02), oos_windows=windows)


def allocator():
    return MetaAllocator(("one", "two"), max_weight=Fraction(1))


def allocate(instance, streams, *, as_of=CUT, paradigm=AllocationParadigm.STATIC_EQUAL, active=None):
    engines = {"one", "two"} if active is None else active
    return instance.allocate(streams=streams, qualified_engines=engines, available_engines=engines,
                             as_of=as_of, paradigm=paradigm)


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
def test_equal_length_shifted_windows_are_rejected(paradigm):
    with pytest.raises(ValueError, match="identical return periods"):
        allocate(allocator(), (stream("one"), stream("two", (SECOND, THIRD))), paradigm=paradigm)


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
def test_future_known_return_cannot_enter_any_allocation(paradigm):
    delayed = (*SECOND[:2], "2026-12-14T00:00:00.000001Z")
    with pytest.raises(ValueError, match="available by the cutoff"):
        allocate(allocator(), (stream("one"), stream("two", (FIRST, delayed))), paradigm=paradigm)


@pytest.mark.parametrize("windows", [
    (FIRST,), [FIRST, SECOND], (FIRST, ("2026-12-11T00:00:00Z",)),
])
def test_window_cardinality_and_shape_are_required(windows):
    with pytest.raises(ValueError, match="one window|three timestamps"):
        stream("one", windows)


@pytest.mark.parametrize("windows", [
    (SECOND, FIRST), (FIRST, FIRST),
    (FIRST, ("2026-12-10T12:00:00Z", "2026-12-11T12:00:00Z", "2026-12-11T13:00:00Z")),
    (FIRST, ("2026-12-11T00:00:00Z", "2026-12-11T00:00:00Z", "2026-12-11T01:00:00Z")),
    (FIRST, (*SECOND[:2], "2026-12-11T23:59:59Z")),
])
def test_invalid_or_overlapping_periods_are_rejected(windows):
    with pytest.raises(ValueError, match="ordered nonoverlapping periods"):
        stream("one", windows)


def test_mixed_return_horizons_do_not_share_one_covariance_estimate():
    longer = (SECOND[0], THIRD[1], THIRD[2])
    with pytest.raises(ValueError, match="common return horizon"):
        stream("one", (FIRST, longer))


@pytest.mark.parametrize("stamp", ["2026-12-12T01:00:00.0000001Z", "2026-12-12T02:00:00+00:60",
                                    "9999-12-31T23:59:59-00:01", "2026-12-12T01:00:00"])
def test_ambiguous_clocks_never_enter_timestamped_streams(stamp):
    with pytest.raises(ValueError, match="observation time"):
        stream("one", (FIRST, (*SECOND[:2], stamp)))


def test_timestamped_mode_requires_all_active_windows_and_explicit_cutoff():
    untimed = SpecialistStreamRecord("two", (0.01, -0.02))
    with pytest.raises(ValueError, match="explicit OOS cutoff"):
        allocate(allocator(), (stream("one"), untimed), as_of=None)
    with pytest.raises(ValueError, match="every active stream"):
        allocate(allocator(), (stream("one"), untimed))
    result = allocate(allocator(), (stream("one"), untimed), active={"one"})
    assert result.oos_periods_checked == 2 and result.weights["two"] == 0


@pytest.mark.parametrize("paradigm", tuple(AllocationParadigm))
def test_equal_instants_with_distinct_offsets_preserve_legacy_allocation(paradigm):
    shifted = (("2026-12-10T03:30:00+03:30", "2026-12-11T03:30:00+03:30", FIRST[2]), SECOND)
    instance = allocator()
    result = allocate(instance, (stream("one"), stream("two", shifted)), paradigm=paradigm)
    legacy = allocate(instance, (SpecialistStreamRecord("one", (0.01, -0.02)),
                                 SpecialistStreamRecord("two", (0.01, -0.02))), as_of=None, paradigm=paradigm)
    assert result.weights == legacy.weights and result.shrunk_covariance == legacy.shrunk_covariance
    assert result.portfolio_vol_estimate == legacy.portfolio_vol_estimate
    assert result.oos_as_of == "2026-12-14T00:00:00.000000Z" and result.oos_periods_checked == 2
    assert legacy.oos_as_of is None and legacy.oos_periods_checked == 0


def test_empty_active_set_abstains_without_claiming_checked_observations():
    result = allocate(allocator(), (), active=set())
    assert result.cash_abstention == 1 and result.oos_periods_checked == 0
    assert result.oos_as_of == "2026-12-14T00:00:00.000000Z"
    with pytest.raises(ValueError, match="observation time"):
        allocate(allocator(), (), as_of="bad", active=set())


def test_timed_combiner_rejects_future_state_and_unpinned_allocation():
    instance = allocator()
    instance.step_combiner(1, {"one": 0.01}, known_at="2026-12-15T00:00:00Z")
    paradigm = AllocationParadigm.OPPORTUNITY_CONDITIONED
    with pytest.raises(ValueError, match="combiner observations.*cutoff"):
        allocate(instance, (stream("one"), stream("two")), paradigm=paradigm)
    with pytest.raises(ValueError, match="explicit OOS cutoff"):
        allocate(instance, (SpecialistStreamRecord("one", (0.01, -0.02)),), as_of=None, paradigm=paradigm)
    result = allocate(instance, (stream("one"), stream("two")), as_of="2026-12-15T00:00:00Z", paradigm=paradigm)
    assert result.oos_periods_checked == 2 and sum(result.weights.values()) + result.cash_abstention == 1
    assert allocate(instance, (stream("one"), stream("two"))).oos_periods_checked == 2


def test_untimed_combiner_cannot_be_promoted_to_temporal_evidence():
    instance = allocator()
    instance.step_combiner(1, {"one": 0.01})
    with pytest.raises(ValueError, match="combiner observations.*cutoff"):
        allocate(instance, (stream("one"), stream("two")), paradigm=AllocationParadigm.OPPORTUNITY_CONDITIONED)
    with pytest.raises(ValueError, match="cannot mix"):
        instance.step_combiner(2, {"one": 0.02}, known_at=CUT)


def test_failed_combiner_updates_preserve_availability_and_sequence():
    instance = allocator()
    reference = allocator()
    for value in (instance, reference):
        value.step_combiner(1, {"one": 0.01}, known_at=SECOND[2])
    with pytest.raises(ValueError, match="cannot mix"):
        instance.step_combiner(2, {"one": 0.02})
    with pytest.raises(ValueError, match="nondecreasing"):
        instance.step_combiner(2, {"one": 0.02}, known_at=FIRST[2])
    with pytest.raises(ValueError, match="invalid realized"):
        instance.step_combiner(2, {"one": float("nan")}, known_at="2026-12-15T00:00:00Z")
    streams = (stream("one"), stream("two"))
    assert allocate(instance, streams, paradigm=AllocationParadigm.OPPORTUNITY_CONDITIONED) == allocate(
        reference, streams, paradigm=AllocationParadigm.OPPORTUNITY_CONDITIONED)
    for value in (instance, reference):
        value.step_combiner(2, {"one": 0.02}, known_at=SECOND[2])
    assert allocate(instance, streams, paradigm=AllocationParadigm.OPPORTUNITY_CONDITIONED) == allocate(
        reference, streams, paradigm=AllocationParadigm.OPPORTUNITY_CONDITIONED)


def test_timestamped_returns_cannot_change_after_window_validation():
    with pytest.raises(ValueError, match="immutable return tuple"):
        SpecialistStreamRecord("one", [0.01, -0.02], oos_windows=(FIRST, SECOND))


def test_gaps_and_inclusive_availability_are_allowed_without_filling_missing_periods():
    streams = (stream("one", (FIRST, THIRD)), stream("two", (FIRST, THIRD)))
    result = allocate(allocator(), streams, as_of=THIRD[2])
    assert result.oos_periods_checked == 2 and result.oos_as_of == "2026-12-13T01:00:00.000000Z"
    with pytest.raises(ValueError, match="available by the cutoff"):
        allocate(allocator(), streams, as_of="2026-12-13T00:59:59.999999Z")
