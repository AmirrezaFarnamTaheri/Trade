"""Frozen linear/deep direction models share causal features and matched outcomes."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal, Inexact, Rounded, localcontext
from fractions import Fraction

import pytest

from gym.domain import forecast_evaluation
from gym.domain.artifact_evaluation import evaluate_artifact
from gym.domain.strategy import digest

START = datetime(2024, 1, 1, tzinfo=UTC)


def history():
    bars = [{"start_at": (START + timedelta(days=i)).isoformat(),
             "end_at": (START + timedelta(days=i + 1)).isoformat(),
             "close": str(100 if i % 2 == 0 else 110)} for i in range(96)]
    source = {"provider": "fixture", "instrument": "ETHUSDT", "interval_seconds": 86400,
              "retrieved_at": (START + timedelta(days=100)).isoformat(),
              "evidence_ref": "fixture:close-history", "sample_sha256": digest(bars)}
    return source, bars, (START + timedelta(days=72)).isoformat()


def zero_layers(shape):
    return [{"weights": [["0"] * left for _ in range(right)], "bias": ["0"] * right}
            for left, right in zip(shape[:-1], shape[1:], strict=True)]


def case():
    source, bars, cutoff = history()
    training, _ = forecast_evaluation.network_direction_training_data(source, bars, cutoff)
    model = {"schema": "historical-direction-networks/1", "training": training,
             "linear": zero_layers((5, 1)), "deep": zero_layers((5, 8, 4, 1))}
    return source, bars, cutoff, model


def run(source, bars, cutoff, model):
    return forecast_evaluation.historical_network_diagnostics(source, bars, cutoff, model)


def test_training_rows_use_only_preceding_returns_and_targets_within_prefix():
    source, bars, cutoff = history()
    metadata, rows = forecast_evaluation.network_direction_training_data(source, bars, cutoff)
    assert len(rows) == 66 and metadata["training_samples"] == 66
    assert metadata["training_sample_sha256"] == digest(bars[:72])
    assert rows[0] == ((Fraction(1), Fraction(-10, 11), Fraction(1), Fraction(-10, 11), Fraction(1)), 0)
    assert rows[-1][1] == 1
    changed = deepcopy(bars)
    changed[72]["close"] = "10000"
    source["sample_sha256"] = digest(changed)
    assert forecast_evaluation.network_direction_training_data(source, changed, cutoff) == (metadata, rows)


def test_zero_network_matches_probability_half_and_paired_base_rate():
    source, bars, cutoff, model = case()
    result = run(source, bars, cutoff, model)
    assert result["training_samples"] == 66 and result["test_samples"] == 24
    assert result["training_baseline_probability"] == "1/2"
    assert all(Decimal(result["brier_losses"][key]) == Decimal("0.25") for key in ("baseline", "linear", "deep"))
    assert all(Decimal(v) == 0 for v in result["brier_skill_scores"].values())
    assert result["model_sha256"] == digest(model)
    assert not result["training_verified"] and not result["prospective_performance_established"]
    assert not result["execution_modeled"] and not result["funded_authority"]
    assert result["evaluation_rows"][0]["nominal_decision_at"] == "2024-03-13T00:00:00.000000Z"


def test_two_hidden_layers_affect_predictions_with_independent_sigmoid_oracle():
    source, bars, cutoff, model = case()
    # First hidden unit uses the most recent return; second hidden unit
    # propagates that activation, then the output has an explicit bias.
    model["deep"][0]["weights"][0][-1] = "1"
    model["deep"][1]["weights"][0][0] = "2"
    model["deep"][2]["weights"][0][0] = "1"
    model["deep"][2]["bias"][0] = "-1"
    result = run(source, bars, cutoff, model)
    import math

    assert float(result["evaluation_rows"][0]["deep_probability"]) == pytest.approx(1 / (1 + math.exp(-1)))
    assert float(result["evaluation_rows"][1]["deep_probability"]) == pytest.approx(1 / (1 + math.exp(1)))
    assert result["evaluation_rows"][0]["actual_up"] is False
    assert result["evaluation_rows"][1]["actual_up"] is True


def test_holdout_changes_do_not_change_frozen_model_or_earlier_predictions():
    source, bars, cutoff, model = case()
    before = run(source, bars, cutoff, model)
    bars[-1]["close"] = "1"
    source["sample_sha256"] = digest(bars)
    after = run(source, bars, cutoff, model)
    assert before["model_sha256"] == after["model_sha256"]
    assert before["evaluation_rows"][:-1] == after["evaluation_rows"][:-1]
    assert before["evaluation_sha256"] != after["evaluation_sha256"]


@pytest.mark.parametrize("kind", ["training", "market", "interval", "boundary", "feature_spec", "extra_field", "schema",
                                  "missing_layer", "wrong_width", "wrong_bias", "nonfinite", "out_of_range", "numeric_weight"])
def test_network_artifact_must_match_exact_training_identity_and_bounded_architecture(kind):
    source, bars, cutoff, model = case()
    if kind == "training":
        bars[0]["close"] = "99"
        source["sample_sha256"] = digest(bars)
    elif kind == "market":
        source["instrument"] = "SOLUSDT"
    elif kind == "interval":
        model["training"]["interval_seconds"] = 3600
    elif kind == "boundary":
        model["training"]["train_end"] = bars[70]["end_at"]
    elif kind == "feature_spec":
        model["training"]["feature_spec"] = "unknown"
    elif kind == "extra_field":
        model["verified"] = True
    elif kind == "schema":
        model["schema"] = "unreviewed-network"
    elif kind == "missing_layer":
        model["deep"].pop()
    elif kind == "wrong_width":
        model["deep"][0]["weights"][0].append("0")
    elif kind == "wrong_bias":
        model["deep"][0]["bias"].pop()
    else:
        model["deep"][0]["weights"][0][0] = {"nonfinite": "NaN", "out_of_range": "65", "numeric_weight": 1}[kind]
    with pytest.raises(ValueError):
        run(source, bars, cutoff, model)


def test_network_rejects_insufficient_training_or_heldout_data():
    source, bars, _ = history()
    with pytest.raises(ValueError, match="training pairs"):
        forecast_evaluation.network_direction_training_data(source, bars, bars[63]["end_at"])
    late = bars[81]["end_at"]
    metadata, _ = forecast_evaluation.network_direction_training_data(source, bars, late)
    model = {"schema": "historical-direction-networks/1", "training": metadata,
             "linear": zero_layers((5, 1)), "deep": zero_layers((5, 8, 4, 1))}
    with pytest.raises(ValueError, match="test closes"):
        run(source, bars, late, model)


def test_training_and_inference_arithmetic_ignore_ambient_decimal_context():
    source, bars, cutoff, model = case()
    model["linear"][0]["weights"][0][0] = "1.234567890123"
    expected = run(source, bars, cutoff, model)
    with localcontext() as context:
        context.prec = 3
        context.Emin, context.Emax = -2, 2
        context.traps[Inexact] = context.traps[Rounded] = True
        assert run(source, bars, cutoff, model) == expected


def test_network_dispatch_reuses_paper_only_gate():
    source, bars, cutoff, model = case()
    result = evaluate_artifact({"model": "historical-network-calibration", "parameters": {
        "source": source, "bars": bars, "train_end": cutoff, "model": model}})
    assert result["mode"] == "PAPER_ONLY" and not result["funded_authority"] and not result["order_submitted"]
    assert result["result"] == run(source, bars, cutoff, model)


def test_fitting_can_freeze_prefix_without_having_any_test_outcomes():
    source, bars, cutoff = history()
    metadata, rows = forecast_evaluation.network_direction_training_data(source, bars, cutoff)
    prefix = bars[:72]
    training_source = {**source, "sample_sha256": digest(prefix)}
    assert forecast_evaluation.network_direction_training_data(training_source, prefix, cutoff) == (metadata, rows)
    model = {"schema": "historical-direction-networks/1", "training": metadata,
             "linear": zero_layers((5, 1)), "deep": zero_layers((5, 8, 4, 1))}
    with pytest.raises(ValueError, match="test closes"):
        run(training_source, prefix, cutoff, model)
    assert run(source, bars, cutoff, model)["test_samples"] == 24
