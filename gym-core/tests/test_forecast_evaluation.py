from datetime import timedelta
from decimal import Decimal

import pytest

from gym.domain.artifact_evaluation import evaluate_artifact
from gym.domain.forecast_evaluation import forecast_calibration
from tests.support import START


def row(key="one"):
    return {"forecast_id": key, "issued_at": START.isoformat(), "target_at": (START + timedelta(hours=1)).isoformat(),
            "resolved_at": (START + timedelta(hours=2)).isoformat(), "prediction": "110", "reference": "100",
            "actual": "120", "lower": "105", "upper": "115", "up_probability": "0.8"}


def evaluate(rows, at=START + timedelta(hours=3)):
    return evaluate_artifact({"model": "forecast-calibration", "parameters": {"as_of": at.isoformat(), "observations": rows}})["result"]


def test_real_resolved_arithmetic_and_future_outcomes_are_excluded():
    future = {**row("future"), "resolved_at": (START + timedelta(days=1)).isoformat(), "actual": "999999"}
    out = evaluate([row(), future])
    assert out["resolved_forecasts"] == out["pending_forecasts"] == 1
    assert out["mean_absolute_error"] == out["root_mean_squared_error"] == 10
    assert out["interval_coverage_fraction"] == 0 and out["brier_score"] == Decimal("0.04")
    assert not out["independent_evaluation_verified"]
    assert evaluate([row()], START)["status"] == "UNAVAILABLE"


def test_absent_interval_probability_and_outcome_stay_unavailable():
    item = {**row(), "lower": None, "upper": None, "up_probability": None}
    out = evaluate([item])
    assert out["interval_coverage_fraction"] is out["brier_score"] is None
    item.update(actual=None, resolved_at=None)
    out = evaluate([item])
    assert out["resolved_forecasts"] == 0 and out["mean_absolute_error"] is None


@pytest.mark.parametrize("change", [{"prediction": "NaN"}, {"resolved_at": START.isoformat()},
    {"up_probability": "1.1"}, {"lower": None}, {"actual": None}, {"target_at": START.isoformat()}])
def test_malformed_forecasts_do_not_receive_scores(change):
    with pytest.raises(ValueError):
        evaluate([{**row(), **change}])


def test_forecasts_not_yet_issued_do_not_change_historical_calibration():
    cutoff = (START + timedelta(hours=3)).isoformat()
    future = row("future") | {"issued_at": (START + timedelta(hours=4)).isoformat(),
                              "target_at": (START + timedelta(hours=5)).isoformat(),
                              "resolved_at": (START + timedelta(hours=6)).isoformat()}
    assert forecast_calibration(cutoff, [row(), future]) == forecast_calibration(cutoff, [row()])
    unseen = forecast_calibration(cutoff, [future])
    assert unseen["status"] == "UNAVAILABLE"
    assert unseen["pending_forecasts"] == unseen["resolved_forecasts"] == 0


@pytest.mark.parametrize("clock, stamp", [
    ("as_of", "2026-10-29T11:00:00.0000001Z"),
    ("issued_at", "2026-10-29T09:00:00.0000001Z"),
    ("target_at", "2026-10-29T11:00:00+00:60"),
    ("resolved_at", "2026-10-29T11:00:00.0000001Z"),
    ("resolved_at", "2026-10-29T12:00:00+00:60"),
    ("as_of", "9999-12-31T23:59:59-00:01"),
])
def test_forecast_clock_must_be_exactly_representable_in_utc(clock, stamp):
    cutoff = stamp if clock == "as_of" else (START + timedelta(hours=2)).isoformat()
    item = row() if clock == "as_of" else row() | {clock: stamp}
    with pytest.raises(ValueError, match="observation time"):
        forecast_calibration(cutoff, [item])


def test_forecast_outcome_on_exact_offset_boundary_is_eligible():
    cutoff = "2026-10-29T11:00:00.123456Z"
    item = row() | {"resolved_at": "2026-10-29T14:30:00.123456+03:30"}
    assert forecast_calibration(cutoff, [item])["resolved_forecasts"] == 1
    item["resolved_at"] = "2026-10-29T14:30:00.123457+03:30"
    report = forecast_calibration(cutoff, [item])
    assert report["resolved_forecasts"] == 0 and report["pending_forecasts"] == 1
    assert report["mean_absolute_error"] is None


def test_forecast_future_issued_row_still_requires_a_valid_resolution_clock():
    item = row() | {"issued_at": "2026-10-29T13:00:00Z", "target_at": "2026-10-29T14:00:00Z",
                    "resolved_at": "2026-10-29T15:00:00.0000001Z"}
    with pytest.raises(ValueError, match="observation time"):
        forecast_calibration("2026-10-29T12:00:00Z", [item])
