"""Large offline research stays causal and separate from the bounded app scorer."""
import json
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


@pytest.fixture(scope="module")
def frozen_study():
    data = history(16000, 3600, 11000)
    prefix = {**data, "bars": data["bars"][:11000], "source": dict(data["source"])}
    prefix["source"].update(sample_sha256=digest(prefix["bars"]), retrieved_at=prefix["train_end"])
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(fitter, "fit_network_artifact", lambda **kwargs: (
            zero_model(kwargs["source"], kwargs["bars"], kwargs["train_end"]), {"fixture": True}))
        frozen = fitter.run_intraday_study(prefix, horizon_steps=2, fit_only=True)
    return data, frozen


def test_score_frozen_cli_uses_saved_weights_and_provenance(frozen_study, monkeypatch, tmp_path):
    data, frozen = frozen_study
    monkeypatch.setattr(fitter, "fit_network_artifact", lambda **kwargs: pytest.fail("must not refit"))
    source, saved, output = (tmp_path / name for name in ("full.json", "frozen.json", "scored.json"))
    source.write_text(json.dumps(data), encoding="utf-8")
    saved.write_text(json.dumps(frozen), encoding="utf-8")
    assert fitter.main([str(source), str(output), "--intraday-research", "--score-frozen", str(saved)]) == 0
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["model_sha256"] == frozen["model_sha256"] == result["evaluation"]["model_sha256"]
    assert result["frozen_artifact_sha256"] == digest(frozen)
    assert result["frozen_original_source"] == frozen["original_source"]
    assert result["original_source"] == data["source"]
    assert result["evaluation"]["test_samples"] == 2499
    assert not result["independent_freeze_verified"] and not result["funded_authority"]
    assert json.loads(saved.read_text(encoding="utf-8")) == frozen


def test_frozen_scoring_rejects_revised_discarded_base_candle(frozen_study):
    data, frozen = deepcopy(frozen_study)
    data["bars"][0]["close"] = "999"  # Not an endpoint of a two-hour projected close.
    data["source"]["sample_sha256"] = digest(data["bars"])
    _, projected = forecasts.project_intraday_closes(**data, horizon_steps=2)
    assert digest(projected[:5500]) == frozen["source"]["sample_sha256"]
    with pytest.raises(ValueError, match="base training prefix"):
        fitter.score_frozen_intraday_study(data, frozen)


@pytest.mark.parametrize(("kind", "message"), [
    ("cutoff", "training cutoff"), ("model", "model digest"), ("market", "base source"),
    ("projection", "projected training source"), ("completed", "expected exactly"),
    ("authority", "research-only"), ("retrieval", "retrieval"),
])
def test_frozen_scoring_rejects_inconsistent_artifact(frozen_study, kind, message):
    data, frozen = deepcopy(frozen_study)
    if kind == "cutoff":
        frozen["train_end"] = data["bars"][10997]["end_at"]
    elif kind == "model":
        frozen["model"]["linear"][0]["bias"] = ["1"]
    elif kind == "market":
        frozen["original_source"]["instrument"] = "ETHUSDT"
    elif kind == "projection":
        frozen["source"]["sample_sha256"] = "0" * 64
    elif kind == "completed":
        frozen["evaluation"] = {}
    elif kind == "authority":
        frozen["funded_authority"] = True
    else:
        frozen["original_source"]["retrieved_at"] = data["bars"][0]["end_at"]
    with pytest.raises(ValueError, match=message):
        fitter.score_frozen_intraday_study(data, frozen)


@pytest.mark.parametrize("options", [["--fit-only", "--intraday-research"], [],
                                     ["--intraday-research", "--horizon-steps", "2"]])
def test_score_frozen_cli_refuses_conflicting_options(tmp_path, options):
    with pytest.raises(SystemExit) as exc:
        fitter.main([str(tmp_path / "input.json"), str(tmp_path / "out.json"),
                     "--score-frozen", str(tmp_path / "frozen.json"), *options])
    assert exc.value.code == 2


def test_walk_forward_refits_only_prefix_and_embargoes_each_fold(monkeypatch):
    data = history(count=9501, split=5006)
    sizes = []

    def fit(source, bars, train_end, *, require_prefix, research, max_iter):
        assert max_iter == 5000
        assert require_prefix and research and train_end == bars[-1]["end_at"]
        assert source["sample_sha256"] == digest(bars)
        sizes.append(len(bars))
        return zero_model(source, bars, train_end), {}

    monkeypatch.setattr(fitter, "fit_network_artifact", fit)
    result = fitter.walk_forward(data, horizon_steps=1, folds=2)
    assert sizes == [5006, 7253]
    assert result["funded_authority"] is False
    for fold, start, end in zip(result["folds"], sizes, [7253, 9501], strict=True):
        assert fold["base_prefix_sha256"] == digest(data["bars"][:start])
        rows = fold["evaluation"]["evaluation_rows"]
        assert len(rows) == end - start - 1
        assert datetime.fromisoformat(rows[0]["target_at"]) == START + timedelta(hours=start + 2)
        assert datetime.fromisoformat(rows[-1]["target_at"]) == START + timedelta(hours=end)


@pytest.mark.parametrize("folds", [True, 1, 2, 100000])
def test_walk_forward_rejects_short_or_invalid_folds(folds):
    with pytest.raises(ValueError, match="fold"):
        fitter.walk_forward(history(count=9327, split=5006), horizon_steps=1, folds=folds)


def test_walk_forward_requires_offline_research(tmp_path):
    with pytest.raises(SystemExit):
        fitter.main(["missing.json", str(tmp_path / "out.json"), "--walk-forward", "2"])


def test_cost_study_uses_training_payoffs_delayed_entry_and_both_costs():
    # Two fitted directions, an embargo, then a loss despite a positive signal.
    base = [{"close": str(x)} for x in [100] * 12 + [100, 110, 100, 90, 1, 200, 150, 120]]
    rows = [{"linear_probability": "0.51", "deep_probability": "0.9"}]
    result = fitter._cost_study(base, 2, 8, rows, 100)
    assert Decimal(result["training_gross_up"]) == Decimal("1.1")
    assert Decimal(result["training_gross_non_up"]) == Decimal("0.9")
    linear = result["models"]["linear"]
    assert linear["selective"] == {"trades": 0, "abstentions": 1, "mean_net_bps_per_trade": None,
                                   "mean_net_bps_per_opportunity": "0"}
    deep = result["models"]["deep"]
    assert deep["selective"] == linear["direction"] == deep["direction"]
    observed = float(deep["selective"]["mean_net_bps_per_trade"])
    assert observed == pytest.approx((120 / 150 * 99 / 101 - 1) * 10000)
    base[-1]["close"] = "900"
    changed = fitter._cost_study(base, 2, 8, rows, 100)
    assert changed["models"]["linear"]["selective"] == linear["selective"]
    assert changed["models"]["deep"]["selective"]["trades"] == 1
    assert fitter._cost_study(base, 2, 8, rows, 0)["models"]["linear"]["selective"]["trades"] == 1


@pytest.mark.parametrize("cost", [-1, 10000, True, 0.5])
def test_walk_forward_rejects_bad_cost(cost):
    with pytest.raises(ValueError, match="cost per side"):
        fitter.walk_forward(history(), horizon_steps=1, folds=2, cost_bps=cost)


def test_delayed_entry_requires_time_before_exit():
    with pytest.raises(ValueError, match="two base steps"):
        fitter.walk_forward(history(), horizon_steps=1, folds=2, cost_bps=0)


def test_cost_option_requires_walk_forward():
    with pytest.raises(SystemExit):
        fitter.main(["missing", "out", "--cost-bps", "1"])


def test_delayed_payoffs_and_fractional_half_spread():
    prices = [100] * 18 + [1, 100, 110, 1, 100, 90, 1, 1, 1, 1, 150, 120]
    rows = [{"linear_probability": "0.99", "deep_probability": "0.4"}]
    study = fitter._cost_study([{"close": str(x)} for x in prices], 3, 8, rows, 10,
                               delay=2, spread=3, slippage=2)
    assert study["entry_delay_base_steps"] == 2
    assert study["full_spread_bps"] == 3 and study["slippage_bps_per_side"] == 2
    assert Decimal(study["training_gross_up"]) == Decimal("1.1")
    assert Decimal(study["training_gross_non_up"]) == Decimal("0.9")
    expected = 120 / 150 * 9990 / 10010 * 9996.5 / 10003.5
    net = study["models"]["linear"]["selective"]["mean_net_bps_per_trade"]
    assert float(net) == pytest.approx((expected - 1) * 10000)


@pytest.mark.parametrize("options", [{"delay": True}, {"delay": 0}, {"delay": 2}, {"slippage": -1},
                                     {"spread": 1.5}, {"spread": 19998, "slippage": 1}])
def test_invalid_execution_assumptions(options):
    with pytest.raises(ValueError, match="delay|spread"):
        fitter.walk_forward(history(count=20000, interval=1800, split=11000),
                            horizon_steps=2, folds=2, cost_bps=0, **options)


def test_execution_options_cannot_be_silently_ignored():
    with pytest.raises(SystemExit) as exc:
        fitter.main(["missing", "out", "--spread-bps", "3"])
    assert exc.value.code == 2
