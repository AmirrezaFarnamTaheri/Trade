"""B2: one named boundary converts a sleeve score into an expected return.

The reference mapping must be preserved exactly, and every library site that used to repeat the
score scale and the information-coefficient prior must now respond to a single declaration.
"""

import math
from datetime import timedelta

import pytest

from gym.domain.convex_optimizer import forecast_to_expected_return_bps
from gym.domain.covariance_models import s1_s5_gross_return
from gym.domain.forecasts import expected_return
from gym.domain.forecasts.expected_return import (
    IC_PRIOR,
    SCORE_SCALE,
    expected_return_bps,
    gross_horizon_return,
    horizon_vol_bps,
    score_to_gross_return,
    sleeve_score,
)
from gym.domain.strategy_sleeves import SleeveSignal
from tests.support import START

VOL = 0.6
HORIZON_DAYS = 20.0


def signal(*, s1_trend=0.4, s5_defensive_gold=0.2, yang_zhang_vol=VOL):
    return SleeveSignal(
        symbol="BTCUSDT", as_of=START + timedelta(days=1), s1_trend=s1_trend, s2_residual_mom=None,
        s5_defensive_gold=s5_defensive_gold, crypto_breadth=0.5, active_crypto_count=6,
        yang_zhang_vol=yang_zhang_vol, downside_vol_ratio=1.0, eligible_for_entry=True,
    )


def legacy_reference(s1, s5, annualised_vol, horizon_days):
    """The expression both call sites carried before B2, kept here as the recorded old output."""
    parts = [value for value in (s1, s5) if value is not None]
    raw = sum(parts) / len(parts) if parts else 0.0
    return forecast_to_expected_return_bps(
        raw * 20.0, ic_prior=0.08,
        horizon_vol_bps=annualised_vol * math.sqrt(horizon_days) * 10000.0,
    ) / 10000.0


@pytest.mark.parametrize(("s1", "s5"), [(0.4, 0.2), (-0.9, 0.0), (0.0, 1.0), (None, 0.7), (None, None)])
def test_the_boundary_reproduces_the_recorded_reference_mapping(s1, s5):
    expected = legacy_reference(s1, s5, VOL, HORIZON_DAYS)
    actual = gross_horizon_return(
        s1_trend=s1, s5_defensive_gold=s5, horizon_vol_bps=horizon_vol_bps(VOL, HORIZON_DAYS)
    )
    assert actual == expected, "the reference mapping is preserved exactly, including float order"


def test_a_sleeve_in_warmup_is_excluded_rather_than_treated_as_flat():
    assert sleeve_score(s1_trend=None, s5_defensive_gold=0.7) == 0.7
    assert sleeve_score(s1_trend=0.6, s5_defensive_gold=None) == 0.6
    assert sleeve_score(s1_trend=None, s5_defensive_gold=None) == 0.0
    assert sleeve_score(s1_trend=0.6, s5_defensive_gold=0.2) == pytest.approx(0.4)


def test_reference_helper_now_delegates_instead_of_restating_the_formula():
    one = s1_s5_gross_return(signal(), HORIZON_DAYS, s1=0.4)
    assert one == legacy_reference(0.4, 0.2, VOL, HORIZON_DAYS)
    warm = s1_s5_gross_return(signal(s1_trend=None, s5_defensive_gold=0.7), HORIZON_DAYS, s1=None)
    assert warm == legacy_reference(None, 0.7, VOL, HORIZON_DAYS)


def test_the_v2_slow_allocation_blend_uses_the_same_boundary():
    """The V2 path blends acceleration into S1 first, then converts; that is the only local part."""
    blended_s1 = max(-1.0, min(1.0, 0.80 * 0.4 + 0.20 * 0.5))
    assert gross_horizon_return(
        s1_trend=blended_s1, s5_defensive_gold=0.2, horizon_vol_bps=horizon_vol_bps(VOL, 20.0)
    ) == legacy_reference(blended_s1, 0.2, VOL, 20.0)


def test_the_score_scale_is_declared_once(monkeypatch):
    """Doubling the shared constant must move every routed site: no site keeps a private copy."""
    baseline = s1_s5_gross_return(signal(), HORIZON_DAYS, s1=0.4)
    monkeypatch.setattr(expected_return, "SCORE_SCALE", SCORE_SCALE * 2.0)
    doubled = s1_s5_gross_return(signal(), HORIZON_DAYS, s1=0.4)
    assert doubled == pytest.approx(baseline * 2.0), "the reference helper reads the shared constant"


def test_the_information_coefficient_prior_is_declared_once(monkeypatch):
    baseline = expected_return_bps(s1_trend=0.4, s5_defensive_gold=0.2, horizon_vol_bps=1000.0)
    monkeypatch.setattr(expected_return, "IC_PRIOR", IC_PRIOR * 2.0)
    doubled = expected_return_bps(s1_trend=0.4, s5_defensive_gold=0.2, horizon_vol_bps=1000.0)
    assert doubled == pytest.approx(baseline * 2.0)


def test_a_single_already_blended_score_converts_like_the_reference_mean():
    gross = score_to_gross_return(0.4, horizon_vol_bps=1000.0)
    assert gross == pytest.approx(
        expected_return_bps(s1_trend=0.4, s5_defensive_gold=0.4, horizon_vol_bps=1000.0) / 10_000.0
    )


def test_the_clamp_is_shared_with_the_optimiser_mapping():
    assert expected_return_bps(s1_trend=50.0, s5_defensive_gold=None, horizon_vol_bps=1000.0) == \
        expected_return_bps(s1_trend=1.0, s5_defensive_gold=None, horizon_vol_bps=1000.0)
    assert expected_return_bps(s1_trend=-50.0, s5_defensive_gold=None, horizon_vol_bps=1000.0) == \
        expected_return_bps(s1_trend=-1.0, s5_defensive_gold=None, horizon_vol_bps=1000.0)


def test_horizon_vol_scales_by_the_square_root_of_the_horizon():
    assert horizon_vol_bps(VOL, 1.0) == pytest.approx(VOL * 10_000.0)
    assert horizon_vol_bps(VOL, 4.0) == pytest.approx(VOL * 2.0 * 10_000.0)
