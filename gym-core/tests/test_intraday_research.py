"""Large offline research stays causal and separate from the bounded app scorer."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.domain import forecast_evaluation as forecasts
from gym.domain.strategy import digest
from scripts import fit_direction_networks as fitter

START = datetime(2023, 1, 1, tzinfo=UTC)


def history(count=12000, interval=3600, split=8000):
    step = timedelta(seconds=interval)
    bars = [{"start_at": (START + i * step).isoformat(), "end_at": (START + (i + 1) * step).isoformat(),
             "close": str(100 + (i % 7))} for i in range(count)]
    source = {"provider": "fixture", "instrument": "BTCUSDT", "interval_seconds": interval,
              "retrieved_at": (START + (count + 1) * step).isoformat(), "evidence_ref": "fixture:intraday",
              "sample_sha256": digest(bars)}
    return {"source": source, "bars": bars, "train_end": bars[split - 1]["end_at"]}


def zero_layers(shape):
    return [{"weights": [["0"] * left for _ in range(right)], "bias": ["0"] * right}
            for left, right in zip(shape[:-1], shape[1:], strict=True)]


def zero_model(source, bars, train_end):
    training, _ = forecasts.network_direction_training_data(source, bars, train_end, research=True)
    return {"schema": "historical-direction-networks/1", "training": training,
            "linear": zero_layers((5, 1)), "deep": zero_layers((5, 8, 4, 1))}


def test_large_training_prefix_and_old_interactive_limit():
    data = history()
    metadata, rows = forecasts.network_direction_training_data(**data, research=True)
    assert metadata["training_samples"] == len(rows) == 7994
    assert metadata["training_sample_sha256"] == digest(data["bars"][:8000])
    with pytest.raises(ValueError, match="1000"):
        forecasts.network_direction_training_data(**data)
    with pytest.raises(ValueError, match="1000"):
        forecasts.historical_network_diagnostics(**data, model=zero_model(**data))


def test_projection_uses_complete_disjoint_periods_and_binds_source():
    data = history(12000, 900, 8000)
    source, bars = forecasts.project_intraday_closes(**data, horizon_steps=4)
    assert source["interval_seconds"] == 3600 and len(bars) == 3000
    assert bars[0] == {"start_at": data["bars"][0]["start_at"], "end_at": data["bars"][3]["end_at"],
                       "close": data["bars"][3]["close"]}
    assert bars[1999]["end_at"] == data["train_end"]
    assert source["sample_sha256"] == digest(bars)
    assert data["source"]["sample_sha256"] == digest(data["bars"])


@pytest.mark.parametrize("kind", ["daily", "zero", "bool", "long", "partial", "boundary", "digest", "gap"])
def test_projection_refuses_unbound_or_misaligned_intraday_history(kind):
    data = history(100, 900, 80)
    horizon = 4
    if kind == "daily":
        data = history(100, 86400, 80)
    elif kind == "zero":
        horizon = 0
    elif kind == "bool":
        horizon = True
    elif kind == "long":
        horizon = 49
    elif kind == "partial":
        data["bars"].pop()
    elif kind == "boundary":
        data["train_end"] = data["bars"][78]["end_at"]
    elif kind == "digest":
        data["bars"][0]["close"] = "999"
    else:
        data["bars"][20]["start_at"] = data["bars"][19]["start_at"]
    if kind != "digest":
        data["source"]["sample_sha256"] = digest(data["bars"])
    with pytest.raises(ValueError):
        forecasts.project_intraday_closes(**data, horizon_steps=horizon)


def test_offline_scoring_embargo_excludes_first_outcome_and_preserves_legacy():
    data = history(96, 900, 72)
    model = zero_model(**data)
    legacy = forecasts.historical_network_diagnostics(**data, model=model)
    research = forecasts.historical_network_research(**data, model=model)
    assert legacy["test_samples"] == 24 and research["test_samples"] == 23
    assert research["evaluation_rows"] == legacy["evaluation_rows"][1:]
    assert research["embargo_target_periods"] == 1 and not research["funded_authority"]
    assert research["model_sha256"] == legacy["model_sha256"]
    assert Decimal(research["brier_losses"]["deep"]) == Decimal("0.25")


def test_large_research_gate_checks_sample_counts_and_calendar_coverage():
    small = history(1000, 3600, 800)
    with pytest.raises(ValueError, match="training pairs"):
        fitter.prepare_intraday_study(small, horizon_steps=1)
    compressed = history(12000, 60, 8000)
    with pytest.raises(ValueError, match="training calendar"):
        fitter.prepare_intraday_study(compressed, horizon_steps=1)
    short_test = history(9000, 3600, 8000)
    with pytest.raises(ValueError, match="test pairs"):
        fitter.prepare_intraday_study(short_test, horizon_steps=1)
    short_calendar = history(60000, 900, 54000)
    with pytest.raises(ValueError, match="test calendar"):
        fitter.prepare_intraday_study(short_calendar, horizon_steps=1)


def test_freeze_is_prefix_only_and_research_counts_are_preserved():
    data = history()
    projected = fitter.prepare_intraday_study(data, horizon_steps=1)
    assert projected["source"] == data["source"] and projected["bars"] == data["bars"]
    with pytest.raises(ValueError, match="fit-only"):
        fitter.prepare_intraday_study(data, horizon_steps=1, fit_only=True)
    prefix = {**data, "bars": data["bars"][:8000], "source": dict(data["source"])}
    prefix["source"]["sample_sha256"] = digest(prefix["bars"])
    projected_prefix = fitter.prepare_intraday_study(prefix, horizon_steps=1, fit_only=True)
    first, _ = forecasts.network_direction_training_data(**projected_prefix, research=True)
    second, _ = forecasts.network_direction_training_data(**projected, research=True)
    assert first == second
    changed = deepcopy(data)
    changed["bars"][-1]["close"] = "999"
    changed["source"]["sample_sha256"] = digest(changed["bars"])
    third, _ = forecasts.network_direction_training_data(**fitter.prepare_intraday_study(changed, horizon_steps=1), research=True)
    assert first == third
