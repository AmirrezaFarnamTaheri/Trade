from fractions import Fraction
from itertools import product

import pytest

from gym.domain.risk_envelope import (
    STRESS_SCENARIOS,
    LinearForm,
    RiskLimit,
    StressScenario,
    verify_risk_envelope,
)


def suite(**shocks):
    return tuple(StressScenario(name, shocks.get(name, {"cash": Fraction(1)})) for name in sorted(STRESS_SCENARIOS))


def test_ratio_cap_bound_matches_vertex_enumeration_and_rejects_bad_denominator():
    ratio = RiskLimit("venue fraction", LinearForm({"venue": 1}), Fraction(1, 2), LinearForm({"total": 1}))
    state = {"venue": 9, "total": 20}
    working = ({"venue": 3, "total": 5}, {"venue": -3, "total": -10})
    next_fills = ({"venue": 5, "total": 1},)
    report = verify_risk_envelope(state, working, next_fills, (ratio,), suite(), disposition="BUY")
    vertices = [
        ratio.margin({key: qty + sum(effect.get(key, 0) * filled
                                     for effect, filled in zip(working + next_fills, masks, strict=True))
                      for key, qty in state.items()})
        for masks in product((0, 1), repeat=3)
    ]
    assert report.bounds[0].worst == max(vertices) and not report.allowed
    with pytest.raises(ValueError, match="nonpositive"):
        ratio.margin(state, ({"total": -21},))


def test_reduce_only_may_reduce_all_breaches_with_no_worse_partial_fill():
    volume = RiskLimit("position", LinearForm({"asset": 1}), 10)
    cash = RiskLimit("cash draw", LinearForm({"cash": -1}), 0)
    state = {"asset": 12, "cash": 2}
    proposals = ({"asset": -3, "cash": 1},)
    allowed = verify_risk_envelope(state, (), proposals, (volume, cash), suite(), disposition="SELL")
    assert allowed.allowed and allowed.reason == "MONOTONE_BREACH_REDUCTION"
    stressed = suite(WITHDRAWAL_FREEZE={"cash": Fraction(-2)})
    denied = verify_risk_envelope(state, (), proposals, (volume, cash), stressed, disposition="SELL")
    assert not denied.allowed
    custody = RiskLimit("custody", volume.numerator, volume.cap, custody=True)
    assert not verify_risk_envelope(state, (), proposals, (custody,), suite(), disposition="SELL").allowed
    mixed = ({"asset": 2}, {"asset": -5})
    assert not verify_risk_envelope(state, (), mixed, (volume,), suite(), disposition="REDUCE_ONLY").allowed


def test_lower_numerator_is_not_reduction_when_ratio_increases():
    ratio = RiskLimit("concentration", LinearForm({"asset": 1}), Fraction(1, 2), LinearForm({"total": 1}))
    state = {"asset": 60, "total": 100}
    # The excess in numerator units falls from 10 to 9, but 34/50 is worse.
    proposed = ({"asset": -26, "total": -50},)
    report = verify_risk_envelope(state, (), proposed, (ratio,), suite(), disposition="SELL")
    assert not report.allowed
    assert report.bounds[0].completed > report.bounds[0].previous
