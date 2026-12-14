import json
from datetime import timedelta
from decimal import Decimal, localcontext

import pytest

from gym.cli import main
from gym.domain.forecasts.safe_model_weights import SafeModel
from gym.domain.model import iso

from .support import START


def manifest(family="RIDGE", weights=None):
    return {"schema": "safe-model-weights/1", "family": family, "features": ["momentum"],
            "fit_cutoff_ts": iso(START), "fit_input_sha256": "a" * 64,
            "preprocessor": {"fit_cutoff_ts": iso(START - timedelta(seconds=1)), "fit_input_sha256": "b" * 64,
                             "means": [1], "scales": [2]},
            "weights": weights if weights is not None else {"coefficients": [-2.5], "intercept": 1.25}}


def observation(seconds=1):
    at = iso(START + timedelta(seconds=seconds))
    return {"event_at": at, "available_at": at, "values": {"momentum": "3"}}


def test_offline_cli_scores_exact_data_only_ridge(tmp_path, capsys):
    row = observation()
    here = row["available_at"]
    source = json.dumps(manifest())
    payload = {"manifest_json": source, "as_of": here, "observations": [row]}
    path = tmp_path / "score.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert main(["--data", str(tmp_path), "research", "safe-model-score", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "safe-model-score/1" and not result["funded_authority"]
    assert result["score"] == "-1.25"
    assert result == SafeModel.load(source).evaluate(here, [row])


def test_preprocessor_and_model_clock_bounds_reject_unavailable_information():
    body = manifest()
    row = observation()
    model = SafeModel.load(json.dumps(body))
    with pytest.raises(ValueError, match="not fitted before"):
        model.evaluate(iso(START), [row])
    with pytest.raises(ValueError, match="available by the decision"):
        model.evaluate(row["available_at"], [observation(2)])
    with pytest.raises(ValueError, match="exact registered feature set"):
        model.evaluate(row["available_at"], [{**row, "values": {}}])
    body["preprocessor"]["fit_cutoff_ts"] = observation(2)["available_at"]
    with pytest.raises(ValueError, match="cutoff follows"):
        SafeModel.load(json.dumps(body))


def test_shallow_gbdt_evaluates_thresholds_and_rejects_broken_trees():
    weights = {"bias": "0.5", "learning_rate": 0.25, "trees": [
        [{"feature": 0, "threshold": 1, "left": 1, "right": 2}, {"value": 2}, {"value": 7}],
    ]}
    body = manifest("GBDT", weights)
    row = observation()
    assert Decimal(SafeModel.load(json.dumps(body)).evaluate(row["available_at"], [row])["score"]) == Decimal(1)
    weights["trees"][0][0]["left"] = 0
    with pytest.raises(ValueError, match="forward child indices"):
        SafeModel.load(json.dumps(body))


def test_compact_gru_preserves_history_order_and_has_no_external_runtime():
    zero = {"input_matrix": [[0]], "hidden_matrix": [[0]], "bias": [0]}
    weights = {"hidden_size": 1, "lookback": 2, "update": zero, "reset": zero,
               "candidate": {**zero, "bias": [1]}, "output_weights": [1], "output_bias": 0}
    model = SafeModel.load(json.dumps(manifest("GRU", weights)))
    a, b = observation(), observation(2)
    with localcontext() as ctx:
        ctx.prec = 47
        exp = Decimal(2).exp()
        expected = Decimal("0.75") * ((exp - 1) / (exp + 1))
        got = Decimal(model.evaluate(b["available_at"], [a, b])["score"])
        assert abs(got - expected) < Decimal("1e-46")
    with pytest.raises(ValueError, match="chronological"):
        model.evaluate(b["available_at"], [b, a])


@pytest.mark.parametrize("change", ["code", "duplicate", "nonfinite", "bool"])
def test_manifest_rejects_non_data_and_non_exact_inputs(change):
    body = manifest()
    if change == "code":
        body["weights"]["execute"] = "print(8)"
    elif change == "nonfinite":
        body["weights"]["intercept"] = float("inf")
    elif change == "bool":
        body["weights"]["intercept"] = True
    source = json.dumps(body)
    if change == "duplicate":
        source = source.replace('"intercept":', '"intercept": 3, "intercept":')
    with pytest.raises(ValueError):
        SafeModel.load(source)


@pytest.mark.parametrize("clock", ["model_fit", "preprocessor_fit"])
def test_model_fit_clocks_cannot_silently_truncate_fractional_seconds(clock):
    body = manifest()
    target = body if clock == "model_fit" else body["preprocessor"]
    target["fit_cutoff_ts"] = "2026-10-29T09:00:00.0000001Z"
    with pytest.raises(ValueError, match="observation time"):
        SafeModel.load(json.dumps(body))


@pytest.mark.parametrize("clock, stamp", [
    ("as_of", "2026-10-29T09:00:01.0000001Z"),
    ("available_at", "2026-10-29T09:00:01.0000001Z"),
    ("event_at", "2026-10-29T10:00:01+00:60"),
    ("as_of", "9999-12-31T23:59:59-00:01"),
])
def test_model_inference_refuses_unrepresentable_availability_clocks(clock, stamp):
    model = SafeModel.load(json.dumps(manifest()))
    row = observation()
    cutoff = stamp if clock == "as_of" else row["available_at"]
    if clock != "as_of":
        row[clock] = stamp
    with pytest.raises(ValueError, match="observation time"):
        model.evaluate(cutoff, [row])


def test_model_accepts_equivalent_exact_offset_and_rejects_later_microsecond():
    model = SafeModel.load(json.dumps(manifest()))
    row = observation()
    cutoff = row["available_at"]
    expected = model.evaluate(cutoff, [row])
    row["available_at"] = "2026-10-29T12:30:01.000000+03:30"
    assert model.evaluate(cutoff, [row]) == expected
    row["available_at"] = "2026-10-29T12:30:01.000001+03:30"
    with pytest.raises(ValueError, match="available by the decision"):
        model.evaluate(cutoff, [row])
