from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.model import iso
from gym.domain.statistical_inference import bartlett_hac_mean
from gym.services.prospective_inference import freeze_inference_plan, governed_inference
from tests.support import START


def test_bartlett_hac_accounts_for_serial_dependence():
    # gamma_0 = 1, gamma_1 = 1/4, and the lag-one Bartlett weight is 1/2.
    sample = [1.0, 1.0, -1.0, -1.0]
    assert bartlett_hac_mean(sample, 1)["long_run_variance"] == pytest.approx(1.25)
    assert bartlett_hac_mean(sample, 0)["mean_standard_error"] == pytest.approx(0.5)


def test_governed_inference_uses_matched_trial_set_and_refuses_missing_intervals():
    plan = freeze_inference_plan({"hac_lags": 2, "mean_block_length": 4, "simulations": 199, "seed": 47})
    config = {"resolution": "1min", "inference_plan": plan}
    times = [iso(START + timedelta(minutes=i)) for i in range(41)]
    returns = {"first": [Fraction(i % 7 - 1, 1000) for i in range(40)],
               "second": [Fraction(i % 5 - 3, 1000) for i in range(40)]}
    assessment = {"assessment_sha256": "a" * 64, "attempt_ids": ["first", "second"], "effective_trials": "17/9"}
    result = governed_inference(config, times, returns, assessment)
    assert result == governed_inference(config, times, returns, assessment)
    assert result["status"] == "DIAGNOSTIC_ONLY" and result["funded_authority"] is False
    assert result["effective_trials_exact"] == "17/9" and result["dsr_rounded_up_trials"] == 2
    assert result["spa"]["periods"] == 40 and result["spa"]["candidates"] == 2
    assert result["spa"]["mean_block_length"] == 4 and result["spa"]["simulations"] == 199
    assert result["candidates"]["first"]["hac_mean_excess_return"]["lags"] == 2
    assert 0 <= result["candidates"]["first"]["dsr_iid_probability"] <= 1
    assert governed_inference(config, times[:10], returns, assessment)["status"] == "INSUFFICIENT_COVERAGE"
    shifted = [*times[:20], *(iso(START + timedelta(minutes=i)) for i in range(21, 42))]
    assert governed_inference(config, shifted, returns, assessment)["status"] == "NONCONTIGUOUS_DECISION_CLOCK"
