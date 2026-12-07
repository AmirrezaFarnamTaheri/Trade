"""Paired development tests of training order, scaling and economic targets."""

import argparse
import json
from pathlib import Path

import numpy as np
from binance_bars import epoch
from long_window import COSTS
from receipts import digest
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from .data import FOLDS, development_parts, load_development, scale_from_fit, summaries
from .temporal_conv import CausalTCN
from .training_revision import (
    evaluate_forecast,
    fit_network,
    trade,
)

NEURAL_ARM = ("combined", "single", 16, "AdamW")
TRIALS = {
    "robust_random": {},
    "chronological_batches": {"batch_mode": "chronological"},
    "shuffled_week_batches": {"batch_mode": "week_shuffle"},
    "standard_scaling": {"scaling": "standard"},
    "volatility_scaling": {"scaling": "volatility"},
    "cosine_adamw": {"cosine": True},
    "feature_dropout": {"feature_dropout": 0.1},
    "recent_180d_fit": {"recent_days": 180},
}


def joined_features(row, scaling):
    raw, signals = row["raw"], row["signals"]
    if scaling == "volatility":
        raw, signals = raw.copy(), signals.copy()
        # Normalize return-like channels with contemporaneous completed-bar vol.
        vol = np.maximum(raw[:, :, 3:4], 5)
        raw[:, :, [0, 1, 2, 4, 5]] /= vol
        signals[:, :, 4:8] /= vol
    return np.concatenate((raw, signals), axis=-1)


def neural_inputs(parts, scaling):
    xfit, *rest = [joined_features(row, scaling) for row in parts]
    if scaling == "standard":
        center = xfit.mean(axis=(0, 1))
        scale = np.maximum(xfit.std(axis=(0, 1)), 1e-6)
    else:
        center, scale = scale_from_fit(xfit, (0, 1))
    return [np.clip((x - center) / scale, -8, 8) for x in (xfit, *rest)]


def logits(fit, y):
    return LogisticRegression(C=0.1, max_iter=500).fit(fit, y)


def hist_options():
    return {
        "max_iter": 70,
        "max_leaf_nodes": 8,
        "min_samples_leaf": 96,
        "l2_regularization": 3,
        "early_stopping": False,
        "random_state": 42,
    }


def standard(columns):
    xfit = columns[0]
    center = xfit.mean(axis=0)
    scale = np.maximum(xfit.std(axis=0), 1e-6)
    return [np.clip((x - center) / scale, -8, 8) for x in columns]


def probability_candidates(parts):
    fit, checkpoint, _, _ = parts
    raw = [summaries(row["raw"]) for row in parts]
    signals = [summaries(row["signals"]) for row in parts]
    combined = [np.column_stack(group) for group in zip(raw, signals, strict=True)]
    factor = roundtrip_factor()
    gross = fit["y"]
    net = ((1 + gross / 1e4) * factor - 1) * 1e4
    profitable = net > 0
    y = profitable
    prevalence = float(y.mean())
    payoffs = (float(net[~y].mean()), float(net[y].mean()))

    combined = standard(combined)
    logistic = logits(combined[0], y)
    boosted = HistGradientBoostingClassifier(**hist_options()).fit(combined[0], y)
    shuffled = y.copy()
    for symbol in np.unique(fit["symbol"]):
        ind = np.flatnonzero(fit["symbol"] == symbol)
        shuffled[ind] = np.roll(y[ind], len(ind) // 3)
    placebo = logits(combined[0], shuffled)

    # Earlier base learners produce scores on a separate checkpoint month.
    # The 2-score stack has no exposure to calibration or scoring labels.
    bases = []
    for columns in (raw, signals):
        columns = standard(columns)
        model = logits(columns[0], y)
        bases.append([model.decision_function(x) for x in columns[1:]])
    stacked = [np.column_stack(group) for group in zip(*bases, strict=True)]
    fusion = logits(stacked[0], net_value(checkpoint["y"]) > 0)
    return (
        {
            "frequency": [np.full(len(row["y"]), prevalence) for row in parts[2:]],
            "logistic": [logistic.predict_proba(x)[:, 1] for x in combined[2:]],
            "boosted": [boosted.predict_proba(x)[:, 1] for x in combined[2:]],
            "late_fusion": [fusion.predict_proba(x)[:, 1] for x in stacked[1:]],
            "shifted_label_placebo": [
                placebo.predict_proba(x)[:, 1] for x in combined[2:]
            ],
        },
        prevalence,
        payoffs,
    )


def roundtrip_factor():
    fee, spread = COSTS["primary"]
    return (1 - fee) ** 2 * (1 - spread) / (1 + spread)


def net_value(gross):
    return ((1 + gross / 1e4) * roundtrip_factor() - 1) * 1e4


def probability_metrics(row, probability, prevalence):
    use = np.isfinite(row["y"])
    p = probability[use]
    y = net_value(row["y"][use]) > 0
    brier = float(brier_score_loss(y, p))
    reference = float(np.mean((y - prevalence) ** 2))
    edges = np.linspace(0, 1, 11)
    bins = np.clip(np.digitize(p, edges) - 1, 0, 9)
    reliability = [
        {
            "bin": k,
            "count": int(use_bin.sum()),
            "predicted": float(p[use_bin].mean()),
            "actual": float(y[use_bin].mean()),
        }
        for k in range(10)
        if (use_bin := bins == k).any()
    ]
    return {
        "brier": brier,
        "brier_skill_pct": 100 * (1 - brier / reference),
        "auc": float(roc_auc_score(y, p)),
        "average_precision": float(average_precision_score(y, p)),
        "profitable_rate": float(y.mean()),
        "reliability": reliability,
    }


def score_expected_net(parts, gate, estimate, start, end):
    calibration, score = parts[2:]
    thresholds = [
        {
            "minimum_expected_net_bps": cut,
            **trade(calibration, gate, cut, start, COSTS["primary"]),
        }
        for cut in (0, 5, 10)
    ]
    qualified = [
        trial
        for trial in thresholds
        if trial["trades"] >= 20 and trial.get("net_usdt", 0) > 0
    ]
    selected = max(qualified, key=lambda row: row["net_usdt"]) if qualified else None
    threshold = selected["minimum_expected_net_bps"] if selected else np.inf
    return {
        "gate_trials": thresholds,
        "selected_bps": None if selected is None else threshold,
        "fixed_zero_expected_net_gate": trade(
            score, estimate, 0, end, COSTS["primary"]
        ),
        "scored_replay": {
            case: trade(score, estimate, threshold, end, COSTS[case])
            for case in ("primary", "stress")
        },
    }


def settle_probability(parts, forecasts, prevalence, payoffs, start, end):
    loss, gain = payoffs
    gate, estimate = [loss + p * (gain - loss) for p in forecasts]
    return {
        **probability_metrics(parts[3], forecasts[1], prevalence),
        **score_expected_net(parts, gate, estimate, start, end),
    }


def payoff_fold(data, dates):
    """Compare probability times constant payoff to conditional-payoff models."""
    _, _, start, end = dates
    parts, audits = development_parts(data, dates)
    inputs = standard(
        [
            np.column_stack((summaries(row["raw"]), summaries(row["signals"])))
            for row in parts
        ]
    )
    net = net_value(parts[0]["y"])
    positive = net > 0
    classifier = HistGradientBoostingClassifier(**hist_options()).fit(
        inputs[0], positive
    )
    # Winsorize the fit objective only. The replay always scores the actual outcome.
    low, high = np.quantile(net, [0.01, 0.99])
    capped = np.clip(net, low, high)
    direct = HistGradientBoostingRegressor(**hist_options()).fit(inputs[0], capped)
    win = HistGradientBoostingRegressor(**hist_options()).fit(
        inputs[0][positive], capped[positive]
    )
    lose = HistGradientBoostingRegressor(**hist_options()).fit(
        inputs[0][~positive], capped[~positive]
    )
    predictions = {
        "constant_magnitudes": [],
        "conditional_magnitudes": [],
        "direct_net_return": [],
    }
    mean_gain, mean_loss = net[positive].mean(), net[~positive].mean()
    for features in inputs[2:]:
        p = classifier.predict_proba(features)[:, 1]
        predictions["constant_magnitudes"].append(mean_gain * p + mean_loss * (1 - p))
        predictions["conditional_magnitudes"].append(
            np.maximum(win.predict(features), 0) * p
            + np.minimum(lose.predict(features), 0) * (1 - p)
        )
        predictions["direct_net_return"].append(direct.predict(features))
    return {
        "score_start": start,
        "score_end": end,
        "partitions": audits,
        "fit_net_cap_bps": [float(low), float(high)],
        "forecasts": {
            name: score_expected_net(parts, *forecasts, start, end)
            for name, forecasts in predictions.items()
        },
    }


def run_fold(data, dates):
    stop, _, start, end = dates
    full, audits = development_parts(data, dates)
    forecasters = {}
    cached = {}
    for name, options in TRIALS.items():
        settings = options.copy()
        scaling = settings.pop("scaling", "robust")
        days = settings.pop("recent_days", None)
        cutoff = epoch(stop) - days * 86400 if days else None
        fit = full[0]
        if cutoff is not None:
            mask = fit["decision"] >= cutoff
            fit = {key: values[mask] for key, values in fit.items()}
        parts = (fit, *full[1:])
        if (scaling, days) not in cached:
            cached[(scaling, days)] = neural_inputs(parts, scaling)
        gate, forecasts, curves = fit_network(
            NEURAL_ARM, cached[(scaling, days)], parts, **settings
        )
        forecasters[name] = {
            **evaluate_forecast(
                *parts[2:],
                gate.mean(axis=0),
                forecasts.mean(axis=0),
                float(np.median(fit["y"])),
                start,
                end,
            ),
            "fit_rows": len(fit["y"]),
            "training": curves,
        }
        print(start, name, forecasters[name]["mae_bps"], flush=True)
    predictions, prevalence, payoffs = probability_candidates(full)
    return {
        "score_start": start,
        "score_end": end,
        "partitions": audits,
        "forecast": forecasters,
        "probability": {
            name: settle_probability(full, p, prevalence, payoffs, start, end)
            for name, p in predictions.items()
        },
        "fit_profitable_rate": prevalence,
        "fit_mean_loss_bps": payoffs[0],
        "fit_mean_gain_bps": payoffs[1],
    }


def tcn_fold(data, dates):
    _, _, start, end = dates
    parts, audits = development_parts(data, dates)
    sample = neural_inputs(parts, "robust")
    gate, score, training = fit_network(
        ("combined", "tcn", 13, "AdamW"), sample, parts, model_class=CausalTCN
    )
    return {
        "score_start": start,
        "score_end": end,
        "partitions": audits,
        "causal_tcn": {
            **evaluate_forecast(
                *parts[2:],
                gate.mean(axis=0),
                score.mean(axis=0),
                float(np.median(parts[0]["y"])),
                start,
                end,
            ),
            "training": training,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--payoff-only", action="store_true")
    modes.add_argument("--tcn-only", action="store_true")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source, data = load_development(args.base, 7200)
    result = {
        "scope": "retrospective development on the previously studied calendar",
        "source_manifest_sha256": digest(source),
    }
    if not args.payoff_only and not args.tcn_only:
        result["neural_training_variants"] = TRIALS
    result["folds"] = []
    study = tcn_fold if args.tcn_only else payoff_fold if args.payoff_only else run_fold
    for dates in FOLDS:
        result["folds"].append(study(data, dates))
        args.out.write_text(
            json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
