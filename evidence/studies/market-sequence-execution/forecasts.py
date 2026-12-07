"""Fit the registered forecast comparisons and score a frozen historical holdout."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
from gym.services.forward.gru_engine import EnsembleGRU
from receipts import check_manifest, digest, frozen_manifest, interval
from replay import PRIMARY, STRESS, Tape, available_entries
from sequence_models import Adam, SequenceRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEEDS = (42, 101, 202)
AMOUNT = 80
COMPOSED_MODELS = ("stacked_gru", "cnn_gru")
MODEL_NAMES = ("ridge", "existing_gru", *COMPOSED_MODELS, "boosted_tree")


def errors(expected, predicted):
    return float(np.mean(np.abs(expected - predicted)))


def scaling(x):
    return x.mean(axis=(0, 1)), np.maximum(x.std(axis=(0, 1)), 1e-5)


def normalized(x, mean, scale):
    return np.clip((x - mean) / scale, -10, 10).astype(np.float64)


def fit_sequence(kind, train, target, valid, observed, out):
    mean, scale = scaling(train)
    target_mean = float(target.mean())
    target_scale = max(float(target.std()), 1e-6)
    xtrain = normalized(train, mean, scale)
    xvalid = normalized(valid, mean, scale)
    y = (target - target_mean) / target_scale
    best_config = None
    alternatives = []
    for optimizer, rate in (("AdamW", 0.001), ("AdamW", 0.0003), ("Adam", 0.001)):
        states, predictions, epochs = [], [], []
        for seed in SEEDS:
            rng = np.random.default_rng(seed)
            model = SequenceRegressor(kind, train.shape[-1], seed)
            learner = Adam(model.parameters, rate, optimizer)
            best_score, best_epoch, patience = np.inf, 0, 4
            for epoch in range(1, 19):
                order = rng.permutation(len(y))
                for start in range(0, len(y), 256):
                    indices = order[start : start + 256]
                    loss, gradients = model.loss_and_gradients(
                        xtrain[indices], y[indices]
                    )
                    if not np.isfinite(loss):
                        raise ValueError(f"{kind} learning became nonfinite")
                    learner.update(model.parameters, gradients)
                prediction = model.predict(xvalid) * target_scale + target_mean
                score = errors(observed, prediction)
                if score < best_score - 1e-5:
                    best_score, best_epoch = score, epoch
                    best_state = {
                        key: value.copy() for key, value in model.parameters.items()
                    }
                    best_prediction = prediction
                if epoch - best_epoch >= patience:
                    break
            states.append(best_state)
            predictions.append(best_prediction)
            epochs.append(best_epoch)
        prediction = np.mean(predictions, axis=0)
        score = errors(observed, prediction)
        used = {
            "optimizer": optimizer,
            "learning_rate": rate,
            "epochs": epochs,
            "mae_bps": score,
        }
        alternatives.append(used)
        print(kind, used, flush=True)
        if best_config is None or score < best_config["mae_bps"]:
            best_config, best_predictions, best_states = used, prediction, states
    weights = {
        f"{i}_{key}": val
        for i, state in enumerate(best_states)
        for key, val in state.items()
    }
    np.savez_compressed(
        out,
        mean=mean,
        scale=scale,
        target_mean=target_mean,
        target_scale=target_scale,
        **weights,
    )
    return best_predictions, {"selected": best_config, "candidates": alternatives}


def get_examples(path, spacing):
    tape = Tape(path)
    markets, indices, features = tape.examples(spacing)
    trade = tape.trade(markets, indices, AMOUNT)
    return tape, markets, indices, features, trade["pnl"] * (1e4 / AMOUNT)


def fit(work):
    if (work / "test.npz").exists():
        raise ValueError(
            "Fit the experiment in a development directory before opening the test tape"
        )
    _, _, _, x, y = get_examples(work / "train.npz", 300)
    validation_tape, valid_markets, valid_indices, valid, observed = get_examples(
        work / "validation.npz", 1800
    )
    validation_trades = validation_tape.trade(valid_markets, valid_indices, AMOUNT)
    print("forecast examples", len(x), len(valid), flush=True)
    fingerprints, info = [], {}
    for name in MODEL_NAMES:
        if name == "existing_gru":
            path = work / "existing_gru.json"
            candidates = []
            best = None
            for epochs, learning_rate in ((6, 0.002), (12, 0.001)):
                model = EnsembleGRU(x.shape[-1], seeds=SEEDS)
                model.fit(x, y, epochs=epochs, batch_size=256, lr=learning_rate)
                prediction = model.predict(valid)
                score = errors(observed, prediction)
                info_row = {
                    "epochs": epochs,
                    "learning_rate": learning_rate,
                    "mae_bps": score,
                }
                candidates.append(info_row)
                print(name, info_row, flush=True)
                if best is None or score < best["mae_bps"]:
                    best, best_pred = info_row, prediction
                    model.save_json(path, metadata=best)
            metrics = {"selected": best, "candidates": candidates}
        elif name in COMPOSED_MODELS:
            path = work / f"{name}.npz"
            best_pred, metrics = fit_sequence(name, x, y, valid, observed, path)
        else:
            path = work / f"{name}.joblib"
            candidates = []
            best = None
            for complexity in (10.0, 100.0) if name == "ridge" else (7, 15):
                model = (
                    make_pipeline(StandardScaler(), Ridge(alpha=complexity))
                    if name == "ridge"
                    else HistGradientBoostingRegressor(
                        max_iter=100,
                        max_leaf_nodes=complexity,
                        learning_rate=0.05,
                        min_samples_leaf=80,
                        l2_regularization=1,
                        early_stopping=False,
                        random_state=42,
                    )
                )
                model.fit(x.reshape(len(x), -1), y)
                prediction = model.predict(valid.reshape(len(valid), -1))
                score = errors(observed, prediction)
                candidate = {"complexity": complexity, "mae_bps": score}
                candidates.append(candidate)
                if best is None or score < best["mae_bps"]:
                    best, best_pred = candidate, prediction
                    joblib.dump(model, path)
            metrics = {"selected": best, "candidates": candidates}
        fingerprints.append(path)
        threshold = float(np.quantile(best_pred, 0.8))
        chosen = available_entries(
            valid_markets, valid_indices, best_pred >= threshold, validation_trades
        )
        info[name] = {
            **metrics,
            "threshold_bps": threshold,
            "validation_trades": int(chosen.sum()),
            "validation_pnl": float(observed[chosen].sum() * AMOUNT / 1e4),
        }
        print(name, info[name], flush=True)
    source = Path(__file__).parent
    frozen_manifest(
        work,
        "forecast",
        fingerprints + [work / "train.npz", work / "validation.npz"],
        [
            source / name
            for name in (
                "protocol.md",
                "forecasts.py",
                "market_tape.py",
                "replay.py",
                "receipts.py",
                "sequence_models.py",
            )
        ],
        {
            "models": info,
            "n_train": len(x),
            "n_validation": len(valid),
            "numpy": np.__version__,
            "seeds": SEEDS,
        },
    )


def predict_all(work, features):
    for name in MODEL_NAMES:
        if name == "existing_gru":
            model, _ = EnsembleGRU.load_json(work / "existing_gru.json")
            prediction = model.predict(features)
        elif name in COMPOSED_MODELS:
            with np.load(work / f"{name}.npz", allow_pickle=False) as artifact:
                tensor = normalized(features, artifact["mean"], artifact["scale"])
                model = SequenceRegressor(name, features.shape[-1], SEEDS[0])
                predictions = []
                for i in range(len(SEEDS)):
                    for key, value in model.parameters.items():
                        value[:] = artifact[f"{i}_{key}"]
                    predictions.append(model.predict(tensor))
                prediction = (
                    np.mean(predictions, axis=0) * artifact["target_scale"]
                    + artifact["target_mean"]
                )
        else:
            model = joblib.load(work / f"{name}.joblib")
            prediction = model.predict(features.reshape(len(features), -1))
        if not np.isfinite(prediction).all():
            raise ValueError(f"{name} produced nonfinite forecasts")
        yield name, prediction


def measures(tape, markets, indices, trade, selected):
    signal_count = int(selected.sum())
    selected = available_entries(markets, indices, selected, trade)
    pnl = np.where(selected, trade["pnl"], 0)
    time = tape.time[indices]
    blocks, block_ids = np.unique(time // 86400, return_inverse=True)
    all_times, slot_ids = np.unique(tape.time[trade["release"]], return_inverse=True)
    equity = np.r_[
        0, np.bincount(slot_ids, weights=pnl, minlength=len(all_times)).cumsum()
    ]
    active = selected & (trade["entry_cost"] > 0)
    return {
        "pnl_usdt": float(pnl.sum()),
        "cash_pnl_usdt": float(trade["cash_pnl"][selected].sum()),
        "signals": signal_count,
        "skipped_held_inventory": signal_count - int(selected.sum()),
        "attempted": int(selected.sum()),
        "entered": int(active.sum()),
        "closed": int(np.count_nonzero(selected & trade["closed"])),
        "entry_partial": int(np.count_nonzero(selected & trade["entry_partial"])),
        "unresolved": int(np.count_nonzero(selected & trade["unresolved"])),
        "unresolved_mark_usdt": float(
            trade["residual_mark"][selected & trade["unresolved"]].sum()
        ),
        "unresolved_stale_marks": int(
            np.count_nonzero(
                selected & trade["unresolved"] & (trade["mark_age_seconds"] > 60)
            )
        ),
        "fees_usdt": float(trade["fees"][selected].sum()),
        "spread_and_depth_usdt": float(trade["spread_and_depth"][selected].sum()),
        "entry_cost_usdt": float(trade["entry_cost"][selected].sum()),
        "max_slot_drawdown_usdt": float(np.max(np.maximum.accumulate(equity) - equity)),
        "winning_trades": int(np.count_nonzero(active & (pnl > 0))),
        "day_blocks_unix": blocks.tolist(),
        "pnl_by_day": np.bincount(block_ids, weights=pnl).tolist(),
    }


def evaluate(work, output):
    receipt = check_manifest(work, "forecast", Path(__file__).parent)
    tape, markets, indices, x, observed = get_examples(work / "test.npz", 1800)
    trades = {
        "primary_80": tape.trade(markets, indices, AMOUNT, PRIMARY),
        "stress_80": tape.trade(markets, indices, AMOUNT, STRESS),
        "primary_40": tape.trade(markets, indices, 40, PRIMARY),
        "primary_160": tape.trade(markets, indices, 160, PRIMARY),
    }
    results = {}
    for name, predicted in predict_all(work, x):
        threshold = receipt["models"][name]["threshold_bps"]
        selected = predicted >= threshold
        results[name] = {
            "mae_bps": errors(observed, predicted),
            "profit_auc": float(roc_auc_score(observed > 0, predicted))
            if len(np.unique(observed > 0)) == 2
            else None,
            "cases": {
                key: measures(tape, markets, indices, trade, selected)
                for key, trade in trades.items()
            },
        }
    baseline = np.asarray(results["ridge"]["cases"]["primary_80"]["pnl_by_day"])
    for result in results.values():
        differences = np.asarray(result["cases"]["primary_80"]["pnl_by_day"]) - baseline
        result["difference_vs_ridge_95_day_bootstrap_usdt"] = interval(differences)
    output.write_text(
        json.dumps(
            {
                "evidence": "PAPER_HISTORICAL_HOLDOUT",
                "frozen_sha256": digest(work / "forecast-frozen.json"),
                "test_tape_sha256": digest(work / "test.npz"),
                "n_test": len(x),
                "cash_pnl_usdt": 0,
                "models": results,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("forecast holdout scored", len(x), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fit", "evaluate"))
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.stage == "fit":
        fit(args.work)
    else:
        evaluate(args.work, args.out)


if __name__ == "__main__":
    main()
