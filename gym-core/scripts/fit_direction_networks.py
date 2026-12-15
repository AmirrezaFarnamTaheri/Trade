"""Fit fixed linear and two-hidden-layer direction models using the research group.

Input: JSON object with source, bars and train_end, as in the artifact contract.
Run from gym-core after syncing the optional research group:
    uv run --no-sync python scripts/fit_direction_networks.py input.json output.json
    uv run --no-sync python scripts/fit_direction_networks.py prefix.json frozen.json --fit-only

No test-set fitting or selection. The application evaluates the frozen weights
without importing sklearn. A retrospective diagnostic is not qualification.
"""
from __future__ import annotations

import argparse
import json
import warnings
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from gym.domain.artifact_evaluation import evaluate_artifact
from gym.domain.forecast_evaluation import (
    historical_network_research,
    network_direction_training_data,
    project_intraday_closes,
)
from gym.domain.market_models import fields
from gym.domain.model import parse_observation_time
from gym.domain.model_provenance import text
from gym.domain.strategy import digest

SEED = 17
MAX_ITER = 1000
WALK_FORWARD_MAX_ITER = 5000


def _coefficient(value):
    return format(Decimal(str(float(value))), "f")


def _layer(weights, bias):
    return {"weights": [[_coefficient(value) for value in row] for row in weights],
            "bias": [_coefficient(value) for value in bias]}


def fit_network_artifact(source, bars, train_end, *, require_prefix=False, research=False, max_iter=MAX_ITER):
    # Optional fitting dependencies belong to this research script only.
    import numpy
    import scipy
    import sklearn
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from threadpoolctl import threadpool_limits

    metadata, rows = network_direction_training_data(source, bars, train_end, research=research)
    if require_prefix and metadata["training_samples"] + 6 != len(bars):
        raise ValueError("fit-only input must end exactly at the training cutoff")
    features = [[float(value) for value in row] for row, _ in rows]
    targets = [target for _, target in rows]
    del rows
    if len(set(targets)) != 2:
        raise ValueError("both direction classes must occur in the training prefix")
    linear = LogisticRegression(C=1.0, solver="lbfgs", max_iter=max_iter, random_state=SEED)
    deep = MLPClassifier(hidden_layer_sizes=(8, 4), activation="relu", solver="lbfgs", alpha=0.1,
                         max_iter=max_iter, random_state=SEED, early_stopping=False)
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        linear.fit(features, targets)
        deep.fit(features, targets)
    model = {"schema": "historical-direction-networks/1", "training": metadata,
             "linear": [_layer(linear.coef_, linear.intercept_)],
             "deep": [_layer(weights.T, bias) for weights, bias in zip(deep.coefs_, deep.intercepts_, strict=True)]}
    fit = {"implementation": "scikit-learn", "sklearn_version": sklearn.__version__, "numpy_version": numpy.__version__,
           "scipy_version": scipy.__version__, "seed": SEED, "max_iter": max_iter, "linear_c": 1.0,
           "deep_alpha": 0.1, "solver": "lbfgs", "hidden_layers": [8, 4], "activation": "relu",
           "linear_iterations": int(linear.n_iter_[0]), "deep_iterations": int(deep.n_iter_),
           "test_selection_performed": False, "independent_training_attested": False}
    return model, fit


def run_study(parameters):
    fields(parameters, "source bars train_end")
    model, fit = fit_network_artifact(**parameters)
    artifact = {"model": "historical-network-calibration", "parameters": {**parameters, "model": model}}
    return {"artifact": artifact, "evaluation": evaluate_artifact(artifact), "fit": fit}


def prepare_intraday_study(parameters, *, horizon_steps, fit_only=False):
    """Apply explicit research screening floors, not statistical qualification."""
    fields(parameters, "source bars train_end")
    source, bars = project_intraday_closes(**parameters, horizon_steps=horizon_steps)
    boundary = parse_observation_time(parameters["train_end"])
    start = parse_observation_time(bars[0]["start_at"])
    end = parse_observation_time(bars[-1]["end_at"])
    step = timedelta(seconds=source["interval_seconds"])
    split = (boundary - start) // step
    if split - 6 < 5000:
        raise ValueError("intraday research requires at least 5000 training pairs per horizon")
    if boundary - start < timedelta(days=180):
        raise ValueError("intraday research requires at least 180 days of training calendar coverage")
    if fit_only and boundary != end:
        raise ValueError("fit-only input must end exactly at the training cutoff")
    if not fit_only:
        if len(bars) - split - 1 < 2000:
            raise ValueError("intraday research requires at least 2000 test pairs after embargo per horizon")
        if end - boundary - step < timedelta(days=90):
            raise ValueError("intraday research requires at least 90 days of test calendar coverage after embargo")
    return {"source": source, "bars": bars, "train_end": parameters["train_end"]}


def run_intraday_study(parameters, *, horizon_steps, fit_only=False):
    projected = prepare_intraday_study(parameters, horizon_steps=horizon_steps, fit_only=fit_only)
    model, fit = fit_network_artifact(**projected, require_prefix=fit_only, research=True)
    result = {"mode": "PAPER_ONLY", "funded_authority": False, "order_submitted": False,
              "research_only": True, "original_source": parameters["source"], "source": projected["source"],
              "horizon_steps": horizon_steps, "train_end": projected["train_end"], "model": model,
              "model_sha256": digest(model), "fit": fit, "independent_freeze_verified": False}
    if not fit_only:
        result["evaluation"] = historical_network_research(**projected, model=model)
    return result


def score_frozen_intraday_study(parameters, frozen):
    """Score the saved weights against an extension of the exact frozen base history."""
    fields(parameters, "source bars train_end")
    fields(frozen, "mode funded_authority order_submitted research_only original_source source "
           "horizon_steps train_end model model_sha256 fit independent_freeze_verified")
    if (frozen["mode"] != "PAPER_ONLY" or frozen["research_only"] is not True
            or any(frozen[key] is not False for key in ("funded_authority", "order_submitted", "independent_freeze_verified"))):
        raise ValueError("a research-only frozen artifact is required")
    boundary = parse_observation_time(parameters["train_end"])
    if parse_observation_time(frozen["train_end"]) != boundary:
        raise ValueError("frozen training cutoff must match the study")
    if digest(frozen["model"]) != frozen["model_sha256"]:
        raise ValueError("frozen model digest mismatch")
    projected = prepare_intraday_study(parameters, horizon_steps=frozen["horizon_steps"])
    original = frozen["original_source"]
    fields(original, "provider instrument interval_seconds retrieved_at evidence_ref sample_sha256")
    if any(original[key] != parameters["source"][key] for key in ("provider", "instrument", "interval_seconds")):
        raise ValueError("frozen base source must match the study market and clock")
    text(original["evidence_ref"], "evidence_ref")
    if parse_observation_time(original["retrieved_at"]) < boundary:
        raise ValueError("frozen retrieval must include the complete training prefix")
    start = parse_observation_time(projected["bars"][0]["start_at"])
    split = (boundary - start) // timedelta(seconds=projected["source"]["interval_seconds"])
    if digest(parameters["bars"][:split * frozen["horizon_steps"]]) != original["sample_sha256"]:
        raise ValueError("frozen base training prefix digest mismatch")
    expected = {**original, "interval_seconds": projected["source"]["interval_seconds"],
                "sample_sha256": digest(projected["bars"][:split])}
    if frozen["source"] != expected:
        raise ValueError("frozen projected training source mismatch")
    evaluation = historical_network_research(**projected, model=frozen["model"])
    return {**frozen, "original_source": parameters["source"], "source": projected["source"],
            "frozen_original_source": original, "frozen_source": frozen["source"],
            "frozen_artifact_sha256": digest(frozen), "evaluation": evaluation}


def walk_forward(parameters, *, horizon_steps, folds):
    """Expand the training prefix and embargo one target at each refit."""
    if type(folds) is not int or folds < 2:
        raise ValueError("walk-forward requires at least two folds")
    projected = prepare_intraday_study(parameters, horizon_steps=horizon_steps)
    bars = projected["bars"]
    step = timedelta(seconds=projected["source"]["interval_seconds"])
    split = (parse_observation_time(parameters["train_end"]) - parse_observation_time(bars[0]["start_at"])) // step
    remaining = len(bars) - split
    shortest = remaining // folds - 1
    if shortest < 2000 or shortest * step < timedelta(days=90):
        raise ValueError("each fold requires 2000 outcomes and 90 days after embargo")

    def window(stop, boundary):
        prefix = bars[:stop]
        source = {**projected["source"], "sample_sha256": digest(prefix)}
        return {"source": source, "bars": prefix, "train_end": boundary}

    results = []
    for index in range(folds):
        start = split + remaining * index // folds
        end = split + remaining * (index + 1) // folds
        boundary = bars[start - 1]["end_at"]
        model, fit = fit_network_artifact(
            **window(start, boundary), require_prefix=True, research=True, max_iter=WALK_FORWARD_MAX_ITER)
        evaluation = historical_network_research(**window(end, boundary), model=model)
        results.append({"train_end": boundary, "test_end": bars[end - 1]["end_at"],
                        "base_prefix_sha256": digest(parameters["bars"][:start * horizon_steps]),
                        "model": model, "fit": fit, "evaluation": evaluation})
    return {"mode": "PAPER_ONLY", "research_only": True, "funded_authority": False,
            "order_submitted": False, "independent_freeze_verified": False,
            "original_source": parameters["source"], "horizon_steps": horizon_steps, "folds": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--walk-forward", type=int, metavar="FOLDS", help="Expanding training with disjoint test folds")
    mode.add_argument("--fit-only", action="store_true", help="Freeze weights without requiring future outcomes")
    mode.add_argument("--score-frozen", type=Path, help="Score a saved intraday freeze without refitting")
    parser.add_argument("--intraday-research", action="store_true", help="Use the larger offline-only intraday study")
    parser.add_argument("--horizon-steps", type=int, help="Nonoverlapping prediction periods in base clocks (default 1)")
    args = parser.parse_args(argv)
    if args.horizon_steps not in (None, 1) and not args.intraday_research:
        parser.error("--horizon-steps requires --intraday-research")
    if args.score_frozen is not None and (not args.intraday_research or args.horizon_steps is not None):
        parser.error("--score-frozen requires --intraday-research and uses the frozen horizon")
    if args.walk_forward is not None and not args.intraday_research:
        parser.error("--walk-forward requires --intraday-research")
    if args.output.exists():
        parser.error("study output already exists; preserve historical evidence")
    parameters = json.loads(args.input.read_text(encoding="utf-8"))
    if args.score_frozen is not None:
        frozen = json.loads(args.score_frozen.read_text(encoding="utf-8"))
        result = score_frozen_intraday_study(parameters, frozen)
    elif args.intraday_research:
        horizon = 1 if args.horizon_steps is None else args.horizon_steps
        if args.walk_forward is not None:
            result = walk_forward(parameters, horizon_steps=horizon, folds=args.walk_forward)
        else:
            result = run_intraday_study(parameters, horizon_steps=horizon, fit_only=args.fit_only)
    elif args.fit_only:
        fields(parameters, "source bars train_end")
        model, fit = fit_network_artifact(**parameters, require_prefix=True)
        result = {"model": model, "model_sha256": digest(model), "source": parameters["source"], "fit": fit,
                  "independent_freeze_verified": False}
    else:
        result = run_study(parameters)
    with args.output.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
