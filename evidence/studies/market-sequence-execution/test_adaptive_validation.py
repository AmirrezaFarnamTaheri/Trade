import numpy as np
import pytest
from adaptive_validation import audit_cutoff, paired_growth_interval
from binance_bars import STEP, epoch


def test_training_transition_must_finish_before_validation_opens():
    time = epoch("2023-01-01")
    validation = [{"time": np.array([time])}]
    train = [{"time": np.array([time - STEP - 1])}]
    assert audit_cutoff(train, validation, "2023-01-01")["gap_seconds"] == 1
    with pytest.raises(ValueError, match="reaches across"):
        audit_cutoff([{"time": np.array([time - STEP])}], validation, "2023-01-01")


def test_paired_resampling_keeps_identical_strategies_identical():
    series = np.array([0.03, -0.02, 0.1, -0.08])
    assert paired_growth_interval(series, series, 4) == {
        "relative_terminal_wealth_pct": 0.0,
        "paired_95pct_interval": [0.0, 0.0],
    }
