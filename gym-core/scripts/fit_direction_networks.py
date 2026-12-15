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
from decimal import Decimal
from pathlib import Path

from gym.domain.artifact_evaluation import evaluate_artifact
from gym.domain.forecast_evaluation import network_direction_training_data
from gym.domain.market_models import fields
from gym.domain.strategy import digest

SEED = 17
MAX_ITER = 1000


def _coefficient(value):
    return format(Decimal(str(float(value))), "f")


def _layer(weights, bias):
    return {"weights": [[_coefficient(value) for value in row] for row in weights],
            "bias": [_coefficient(value) for value in bias]}


def fit_network_artifact(source, bars, train_end, *, require_prefix=False):
    # Optional fitting dependencies belong to this research script only.
    import numpy
    import scipy
    import sklearn
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from threadpoolctl import threadpool_limits

    metadata, rows = network_direction_training_data(source, bars, train_end)
    if require_prefix and metadata["training_samples"] + 6 != len(bars):
        raise ValueError("fit-only input must end exactly at the training cutoff")
    features = [[float(value) for value in row] for row, _ in rows]
    targets = [target for _, target in rows]
    if len(set(targets)) != 2:
        raise ValueError("both direction classes must occur in the training prefix")
    linear = LogisticRegression(C=1.0, solver="lbfgs", max_iter=MAX_ITER, random_state=SEED)
    deep = MLPClassifier(hidden_layer_sizes=(8, 4), activation="relu", solver="lbfgs", alpha=0.1,
                         max_iter=MAX_ITER, random_state=SEED, early_stopping=False)
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        linear.fit(features, targets)
        deep.fit(features, targets)
    model = {"schema": "historical-direction-networks/1", "training": metadata,
             "linear": [_layer(linear.coef_, linear.intercept_)],
             "deep": [_layer(weights.T, bias) for weights, bias in zip(deep.coefs_, deep.intercepts_, strict=True)]}
    fit = {"implementation": "scikit-learn", "sklearn_version": sklearn.__version__, "numpy_version": numpy.__version__,
           "scipy_version": scipy.__version__, "seed": SEED, "max_iter": MAX_ITER, "linear_c": 1.0,
           "deep_alpha": 0.1, "solver": "lbfgs", "hidden_layers": [8, 4], "activation": "relu",
           "linear_iterations": int(linear.n_iter_[0]), "deep_iterations": int(deep.n_iter_),
           "test_selection_performed": False, "independent_training_attested": False}
    return model, fit


def run_study(parameters):
    fields(parameters, "source bars train_end")
    model, fit = fit_network_artifact(**parameters)
    artifact = {"model": "historical-network-calibration", "parameters": {**parameters, "model": model}}
    return {"artifact": artifact, "evaluation": evaluate_artifact(artifact), "fit": fit}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fit-only", action="store_true", help="Freeze weights without requiring future outcomes")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("study output already exists; preserve historical evidence")
    parameters = json.loads(args.input.read_text(encoding="utf-8"))
    if args.fit_only:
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
