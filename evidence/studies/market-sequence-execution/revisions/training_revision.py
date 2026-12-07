"""Chronological development comparison for strategy-feature forecasts."""

import argparse
import json
from pathlib import Path

import numpy as np
from binance_bars import SYMBOLS, epoch
from gym.services.forward.gru_engine import CompactGRU
from long_window import AMOUNT, COSTS, SLEEVE, STEP, execute, pnl
from receipts import digest
from scipy.stats import spearmanr
from sequence_models import Adam, SequenceRegressor
from sklearn.linear_model import Ridge
from strategy_features import SIGNALS

from .data import FOLDS, development_parts, load_development, scale_from_fit

SEEDS = (42, 101)
ARMS = {
    "raw_gru": ("raw", "single", 16, "AdamW"),
    "strategy_gru": ("signals", "single", 16, "AdamW"),
    "combined_gru": ("combined", "single", 16, "AdamW"),
    "combined_gru_adam": ("combined", "single", 16, "Adam"),
    "combined_stacked": ("combined", "stacked_gru", 11, "AdamW"),
    "combined_cnn_gru": ("combined", "cnn_gru", 13, "AdamW"),
    "relative_activity_gru": ("relative", "single", 16, "AdamW"),
}
RAW_FIELDS = (
    "return_5m",
    "return_15m",
    "return_60m",
    "realized_volatility_60m",
    "bar_range",
    "bar_body",
    "log_quote_volume",
    "log_trade_count",
    "buy_flow_share",
)


def normalizer(train, name):
    sample = train[name]
    center, scale = scale_from_fit(sample, (0, 1))
    return lambda x: np.clip((x[name] - center) / scale, -8, 8)


def relative_activity(raw):
    """Replace absolute log activity with the change since the first completed bar."""
    relative = raw.copy()
    relative[:, :, 6:8] -= raw[:, :1, 6:8]
    return relative


class SingleGRU(SequenceRegressor):
    def __init__(self, channels, width, seed):
        layer = CompactGRU(channels, width, seed=seed)
        self.conv = False
        self.layers = [layer]
        self.parameters = {
            f"gru0_{key}": value
            for key, value in layer.params.items()
            if key not in {"Wo", "bo"}
        }
        self.parameters.update(
            output_weight=layer.params["Wo"], output_bias=layer.params["bo"]
        )


def batch_order(timestamps, rng, mode):
    if mode == "random":
        return rng.permutation(len(timestamps))
    chronological = np.argsort(timestamps, kind="stable")
    if mode == "chronological":
        return chronological
    if mode == "week_shuffle":
        week = timestamps[chronological] // (7 * 86400)
        blocks = np.split(chronological, np.flatnonzero(np.diff(week)) + 1)
        return np.concatenate([blocks[i] for i in rng.permutation(len(blocks))])
    raise ValueError(f"Unknown batch order {mode}")


def fit_network(
    arm,
    tensors,
    parts,
    *,
    batch_mode="random",
    cosine=False,
    feature_dropout=0.0,
    model_class=None,
):
    _, kind, width, optimizer = arm
    xfit, xstop, xgate, xscore = tensors
    yfit, ystop = parts[0]["y"], parts[1]["y"]
    center, scale = scale_from_fit(yfit, 0)
    scaled = (yfit - center) / scale
    predictions, cards = [], []
    for seed in SEEDS:
        rng = np.random.default_rng(seed)
        if model_class is not None:
            model = model_class(xfit.shape[-1], width, seed)
        elif kind == "single":
            model = SingleGRU(xfit.shape[-1], width, seed)
        else:
            model = SequenceRegressor(kind, xfit.shape[-1], seed, width=width)
        params = model.parameters
        predict = model.predict
        update = Adam(params, learning_rate=0.001, optimizer=optimizer)
        best_error, best_epoch, best_weights = np.inf, 0, {}
        history = []
        dropout_rng = np.random.default_rng(seed + 500)
        for iteration in range(1, 10):
            if cosine:
                update.rate = 0.001 * (
                    0.1 + 0.9 * (1 + np.cos(np.pi * (iteration - 1) / 8)) / 2
                )
            order = batch_order(parts[0]["decision"], rng, batch_mode)
            fit_loss = []
            for first in range(0, len(order), 256):
                use = order[first : first + 256]
                sample = xfit[use]
                if feature_dropout:
                    mask = (
                        dropout_rng.random((len(use), 1, sample.shape[-1]))
                        >= feature_dropout
                    )
                    sample = sample * mask / (1 - feature_dropout)
                objective, gradient = model.loss_and_gradients(sample, scaled[use])
                if not np.isfinite(objective):
                    raise ValueError("Nonfinite training loss")
                update.update(params, gradient)
                fit_loss.append(float(objective))
            error = float(np.mean(np.abs(predict(xstop) * scale + center - ystop)))
            history.append(
                {"fit_huber": float(np.mean(fit_loss)), "checkpoint_mae": error}
            )
            if error < best_error:
                best_error, best_epoch = error, iteration
                best_weights = {key: value.copy() for key, value in params.items()}
            if iteration - best_epoch >= 3:
                break
        for key, value in best_weights.items():
            params[key][...] = value
        predictions.append([predict(x) * scale + center for x in (xgate, xscore)])
        cards.append(
            {
                "seed": seed,
                "selected_epoch": best_epoch,
                "parameter_count": sum(value.size for value in params.values()),
                "curve": history,
                "fit_mae_bps_at_checkpoint": float(
                    np.mean(np.abs(predict(xfit) * scale + center - yfit))
                ),
            }
        )
    gate, score = zip(*predictions, strict=True)
    return np.stack(gate), np.stack(score), cards


def trade(row, prediction, threshold, end, costs):
    fee, spread = costs
    signal = prediction > threshold
    net = pnl(row["multiple"], fee, spread)
    chosen = execute(row, signal, net)
    pending = int(
        np.sum(chosen & (row["unresolved"] | (row["release"] + STEP >= epoch(end))))
    )
    if pending:
        # A late exit is visible as unsupported evidence for this score window.
        return {"trades": int(chosen.sum()), "pending_at_cutoff": pending}
    gross = AMOUNT * (row["multiple"] - 1)
    spread_only = pnl(row["multiple"], 0, spread)
    out = {
        "signals": int(signal.sum()),
        "trades": int(chosen.sum()),
        "missing_entries": int(np.sum(signal & ~row["entry_filled"])),
        "delayed_exits": int(np.sum(chosen & row["exit_delayed"])),
        "pending_at_cutoff": 0,
        "gross_usdt": float(gross[chosen].sum()),
        "spread_usdt": float((gross - spread_only)[chosen].sum()),
        "fees_usdt": float((spread_only - net)[chosen].sum()),
        "net_usdt": float(net[chosen].sum()),
    }
    out["return_pct"] = 100 * out["net_usdt"] / (SLEEVE * len(SYMBOLS))
    return out


def forecast_metrics(row, estimate, reference):
    keep = np.isfinite(row["y"])
    actual, forecast = row["y"][keep], estimate[keep]
    scale_error = np.abs(actual - reference).mean()
    error = np.abs(actual - forecast).mean()
    rank = spearmanr(actual, forecast).statistic if np.ptp(forecast) > 0 else None
    return {
        "mae_bps": float(error),
        "mae_skill_vs_fit_median_pct": float(100 * (1 - error / scale_error)),
        "rank_correlation": None if rank is None else float(rank),
        "prediction_sd_bps": float(np.std(forecast)),
    }


def evaluate_forecast(row_gate, row_score, gate, score, median, start, end):
    candidates = []
    fee, spread = COSTS["primary"]
    breakeven = ((1 + spread) / ((1 - spread) * (1 - fee) ** 2) - 1) * 1e4
    for threshold in (breakeven, breakeven + 10, breakeven + 20):
        candidates.append(
            {
                "threshold_bps": threshold,
                **trade(row_gate, gate, threshold, start, COSTS["primary"]),
            }
        )
    eligible = [
        case
        for case in candidates
        if case["trades"] >= 20 and case.get("net_usdt", 0) > 0
    ]
    selected = max(eligible, key=lambda case: case["net_usdt"]) if eligible else None
    threshold = selected["threshold_bps"] if selected else np.inf
    return {
        **forecast_metrics(row_score, score, median),
        "gate_trials": candidates,
        "selected_threshold_bps": None if selected is None else threshold,
        "fixed_cost_gate": trade(row_score, score, breakeven, end, COSTS["primary"]),
        "replay": {
            name: trade(row_score, score, threshold, end, costs)
            for name, costs in COSTS.items()
        },
    }


def run_fold(data, dates):
    _, _, start, end = dates
    parts, audits = development_parts(data, dates)
    samples = {}
    for name in ("raw", "signals"):
        normalize = normalizer(parts[0], name)
        samples[name] = [normalize(row) for row in parts]
    samples["combined"] = [
        np.concatenate((raw, signals), axis=-1)
        for raw, signals in zip(samples["raw"], samples["signals"], strict=True)
    ]
    fit, _, calibration, score = parts
    for row in parts:
        row["relative_raw"] = relative_activity(row["raw"])
    normalize_relative = normalizer(fit, "relative_raw")
    samples["relative"] = [
        np.concatenate((normalize_relative(row), signals), axis=-1)
        for row, signals in zip(parts, samples["signals"], strict=True)
    ]
    median = float(np.median(fit["y"]))

    def report(gate_prediction, score_prediction):
        return evaluate_forecast(
            calibration, score, gate_prediction, score_prediction, median, start, end
        )

    output = {"partitions": audits, "score_start": start, "score_end": end, "arms": {}}
    arms = output["arms"]
    for name, source in (
        ("cash", None),
        ("fit_median", "median"),
        ("prior_day_trend", "trend"),
        ("ridge", "ridge"),
    ):
        if source is None or source == "median":
            level = 0 if source is None else median
            forecast = [np.full(len(row["y"]), level) for row in (calibration, score)]
        elif source == "trend":
            forecast = [row["trend"] for row in (calibration, score)]
        else:
            flattened = [x.reshape(len(x), -1) for x in samples["combined"]]
            ridge = Ridge(alpha=100).fit(flattened[0], fit["y"])
            forecast = [ridge.predict(x) for x in flattened[2:]]
        arms[name] = report(*forecast)
    for name, configuration in ARMS.items():
        gate_predictions, score_predictions, cards = fit_network(
            configuration, samples[configuration[0]], parts
        )
        arms[name] = {
            **report(gate_predictions.mean(axis=0), score_predictions.mean(axis=0)),
            "training": cards,
            "seed_score_mae_bps": [
                forecast_metrics(score, pred, median)["mae_bps"]
                for pred in score_predictions
            ],
        }
        print(start, name, arms[name]["mae_bps"], flush=True)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest_path, data = load_development(args.base, 7200)
    folds = []
    for dates in FOLDS:
        folds.append(run_fold(data, dates))
        args.out.write_text(
            json.dumps(
                {
                    "scope": "retrospective development, previously viewed calendar, no old test inputs",
                    "manifests": {manifest_path.name: digest(manifest_path)},
                    "feature_fields": {"raw": RAW_FIELDS, "strategies": SIGNALS},
                    "relative_activity": "replace both log activity channels with change from first completed bar",
                    "clock_seconds": 7200,
                    "folds": folds,
                },
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
