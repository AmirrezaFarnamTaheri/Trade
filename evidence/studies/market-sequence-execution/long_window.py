"""Fit and evaluate the frozen multi-year Binance spot comparison."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
from binance_bars import STEP, SYMBOLS, epoch
from forecasts import MODEL_NAMES, SEEDS, errors, fit_sequence, predict_all
from gym.services.forward.gru_engine import EnsembleGRU
from receipts import check_manifest, digest, frozen_manifest, interval
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

AMOUNT = 80
HORIZON = 12
SEQUENCE = 16
SLEEVE = 100
COSTS = {
    "gross": (0.0, 0.0),
    "fee_only": (0.001, 0.0),
    "primary": (0.001, 0.0005),
    "stress": (0.001, 0.002),
}
WINDOWS = {
    "train": ("2020-01-01", "2023-01-01", 14400),
    "validate": ("2023-01-01", "2023-07-01", 7200),
    "policy": ("2023-07-01", "2024-01-01", 3600),
    "test": ("2024-01-01", "2026-01-01", 3600),
}
MODELS = (*MODEL_NAMES, "prior_day_trend")


def load_symbol(work, symbol, start, stop, manifest):
    timeline = np.arange(start, stop, STEP)
    values = np.full((len(timeline), 7), np.nan)
    identifiers = sorted(key for key in manifest if key.startswith(symbol + "-"))
    for key in identifiers:
        day = key.rsplit("-5m-", maxsplit=1)[-1] + "-01"
        month = epoch(day)
        if not start <= month < stop:
            continue
        path = work / (key + ".npz")
        if digest(path) != manifest[key]["normalized_sha256"]:
            raise ValueError(f"Archive derivative changed: {path.name}")
        with np.load(path, allow_pickle=False) as data:
            index = (data["timestamps"] - start) // STEP
            if np.isfinite(values[index, 0]).any():
                raise ValueError(f"Duplicate loaded bars in {path.name}")
            values[index] = data["values"]
    return timeline, values


def past_total(values, start, stop):
    integral = np.r_[0.0, np.cumsum(values)]
    return integral[stop] - integral[start]


def observations(time, raw, symbol_id, spacing):
    valid = np.isfinite(raw[:, 0]) & (raw[:, 5] > 0) & (raw[:, 4] > 0)
    candidates = np.flatnonzero(
        (time % spacing == 0)
        & (time >= time[0] + 86400)
        & (time < time[-1] + STEP - 86400)
    )
    contiguous = past_total(~valid, candidates - (SEQUENCE + HORIZON), candidates) == 0
    liquidity = past_total(
        np.where(valid, raw[:, 4], 0.0), candidates - HORIZON, candidates
    )
    i = candidates[contiguous & (liquidity * 0.0001 >= AMOUNT)]
    history = i[:, None] - np.arange(SEQUENCE, 0, -1)
    log_close = np.log(raw[:, 3])
    o, h, low, c, volume, count, buy_volume = raw[history].transpose(2, 0, 1)
    returns = np.diff(log_close, prepend=np.nan)
    rolling_vol = past_total(
        np.nan_to_num(returns) ** 2, history - (HORIZON - 1), history + 1
    )
    inputs = [
        returns[history] * 1e4,
        (log_close[history] - log_close[history - 3]) * 1e4,
        (log_close[history] - log_close[history - HORIZON]) * 1e4,
        np.sqrt(np.maximum(0, rolling_vol)) * 1e4,
        np.log(h / low) * 1e4,
        np.log(c / o) * 1e4,
        np.log1p(volume),
        np.log1p(count),
        buy_volume / volume - 0.5,
    ]
    identity = np.broadcast_to(
        np.eye(len(SYMBOLS))[symbol_id], (*history.shape, len(SYMBOLS))
    )
    x = np.concatenate((np.stack(inputs, axis=-1), identity), axis=-1).astype(
        np.float32
    )
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite past-only model features")
    trend_valid = past_total(~valid, i - 288, i) == 0
    trend = np.where(trend_valid, (log_close[i - 1] - log_close[i - 288]) * 1e4 / 24, 0)
    entry, planned_exit = i + 1, i + 1 + HORIZON
    labels_available = past_total(~valid, entry, planned_exit + 1) == 0
    target = np.where(
        labels_available, (raw[planned_exit, 0] / raw[entry, 0] - 1) * 1e4, np.nan
    )
    next_trade = np.minimum.accumulate(
        np.where(valid, np.arange(len(valid)), len(valid))[::-1]
    )[::-1]
    exit_index = next_trade[planned_exit]
    filled = valid[entry]
    unresolved = filled & (exit_index == len(time))
    mark_index = int(np.flatnonzero(valid)[-1])
    close = np.where(
        unresolved, raw[mark_index, 3], raw[np.minimum(exit_index, len(time) - 1), 0]
    )
    multiple = np.ones(len(i))
    np.divide(close, raw[entry, 0], out=multiple, where=filled)
    return {
        "x": x,
        "y": target,
        "trend": trend,
        "symbol": np.full(len(i), symbol_id),
        "decision": time[i],
        "entry_filled": filled,
        "multiple": multiple,
        "release": time[0] + exit_index * STEP,
        "unresolved": unresolved,
        "exit_delayed": filled & (exit_index > planned_exit),
        "exit_goal": time[planned_exit],
        "coverage": {
            "archive_bars": len(time),
            "missing_bars": int(np.isnan(raw[:, 0]).sum()),
            "zero_trade_bars": int((~valid & np.isfinite(raw[:, 0])).sum()),
            "planned_slots": len(candidates),
            "eligible_slots": len(i),
        },
    }


def examples(work, phase):
    first, last, spacing = WINDOWS[phase]
    directory = "test" if phase == "test" else "development"
    manifest = json.loads((work / f"bars-{directory}.json").read_bytes())
    blocks, coverage, passive = [], {}, {}
    for symbol_id, symbol in enumerate(SYMBOLS):
        time, prices = load_symbol(work, symbol, epoch(first), epoch(last), manifest)
        data = observations(time, prices, symbol_id, spacing)
        coverage[symbol] = data.pop("coverage")
        if phase == "test":
            valid = np.flatnonzero(np.isfinite(prices[:, 0]) & (prices[:, 5] > 0))
            passive[symbol] = prices[valid[-1], 3] / prices[valid[0], 0]
        blocks.append(data)
    return (
        {key: np.concatenate([block[key] for block in blocks]) for key in blocks[0]},
        coverage,
        passive,
    )


def pnl(multiple, fee, slippage):
    # Received-asset fee on the purchase, quote fee on the sale.
    return AMOUNT * (multiple * ((1 - fee) ** 2) * (1 - slippage) / (1 + slippage) - 1)


def execute(sample, signal, cash_effect=None):
    positions = np.zeros(len(signal), dtype=bool)
    busy_until = np.zeros(len(SYMBOLS), dtype=np.int64)
    remaining = np.full(len(SYMBOLS), float(SLEEVE))
    pending_effect = np.zeros(len(SYMBOLS))
    for k in np.flatnonzero(signal & sample["entry_filled"]):
        symbol = sample["symbol"][k]
        if sample["decision"][k] < busy_until[symbol]:
            continue
        if cash_effect is not None:
            remaining[symbol] += pending_effect[symbol]
            pending_effect[symbol] = 0
            if remaining[symbol] < AMOUNT:
                continue
            pending_effect[symbol] = cash_effect[k]
        positions[k] = True
        busy_until[symbol] = (
            sample["release"][k]
            if not sample["unresolved"][k]
            else np.iinfo(np.int64).max
        )
    return positions


def predict(work, features):
    yield from predict_all(work, features["x"])
    yield "prior_day_trend", features["trend"]


def fit_classical(name, x, y, valid, observed, path):
    choices = (10.0, 100.0) if name == "ridge" else (7, 15)
    alternatives = []
    best = None
    for capacity in choices:
        model = (
            make_pipeline(StandardScaler(), Ridge(alpha=capacity))
            if name == "ridge"
            else HistGradientBoostingRegressor(
                max_iter=100,
                max_leaf_nodes=capacity,
                learning_rate=0.05,
                min_samples_leaf=100,
                l2_regularization=1,
                early_stopping=False,
                random_state=42,
            )
        )
        model.fit(x.reshape(len(x), -1), y)
        score = errors(observed, model.predict(valid.reshape(len(valid), -1)))
        candidate = {"capacity": capacity, "validation_mae_bps": score}
        alternatives.append(candidate)
        if best is None or score < best["validation_mae_bps"]:
            joblib.dump(model, path)
            best = candidate
    return {"selected": best, "candidates": alternatives}


def fit_original(x, y, valid, observed, path):
    best = None
    alternatives = []
    for epochs, learning_rate in ((6, 0.002), (12, 0.001)):
        model = EnsembleGRU(x.shape[-1], seeds=SEEDS)
        model.fit(x, y, epochs=epochs, batch_size=256, lr=learning_rate)
        score = errors(observed, model.predict(valid))
        candidate = {
            "epochs": epochs,
            "learning_rate": learning_rate,
            "validation_mae_bps": score,
        }
        alternatives.append(candidate)
        if best is None or score < best["validation_mae_bps"]:
            model.save_json(path, metadata=candidate)
            best = candidate
    return {"selected": best, "candidates": alternatives}


def fit(work):
    if (work / "bars-test.json").exists():
        raise ValueError("Fit in a directory with no test data")
    train, train_data, _ = examples(work, "train")
    validation, val_data, _ = examples(work, "validate")
    policy, policy_data, _ = examples(work, "policy")
    t, v = np.isfinite(train["y"]), np.isfinite(validation["y"])
    inputs = train["x"][t], train["y"][t], validation["x"][v], validation["y"][v]
    print("sample counts", int(t.sum()), int(v.sum()), len(policy["y"]), flush=True)
    selection, artifacts = {}, []
    for name in MODEL_NAMES:
        if name == "existing_gru":
            path = work / f"{name}.json"
            configuration = fit_original(*inputs, path)
        elif name in ("stacked_gru", "cnn_gru"):
            path = work / f"{name}.npz"
            _, configuration = fit_sequence(name, *inputs, path)
        else:
            path = work / f"{name}.joblib"
            configuration = fit_classical(name, *inputs, path)
        selection[name] = configuration
        artifacts.append(path)
        print(name, configuration["selected"], flush=True)
    deployable = [("cash", 0.0)]
    modeled = pnl(policy["multiple"], *COSTS["primary"])
    for name, estimate in predict(work, policy):
        threshold = float(np.quantile(estimate, 0.8))
        candidates = []
        break_even = -float(pnl(np.ones(1), *COSTS["primary"])[0] / AMOUNT) * 1e4
        # Solve the exact break-even gross return. Price and received-asset fees compound.
        break_even /= 1 - break_even / 1e4
        for buffer in (0.0, 10.0, 20.0):
            gate = break_even + buffer
            selected = execute(policy, estimate > gate)
            candidates.append(
                {
                    "gate_bps": gate,
                    "orders": int(selected.sum()),
                    "pnl_usdt": float(modeled[selected].sum()),
                }
            )
        best = max(candidates, key=lambda row: row["pnl_usdt"])
        if best["orders"] >= 20 and best["pnl_usdt"] > 0:
            deployable.append((name, best["pnl_usdt"]))
        selection.setdefault(name, {}).update(
            {
                "rank_threshold_bps": threshold,
                "cost_gate_candidates": candidates,
                "cost_gate": best,
                "validation_rank_pnl_usdt": float(
                    modeled[execute(policy, estimate >= threshold)].sum()
                ),
            }
        )
    source = Path(__file__).parent
    frozen_manifest(
        work,
        "long",
        [*artifacts, work / "bars-development.json"],
        [
            source / name
            for name in (
                "long-window-protocol.md",
                "long_window.py",
                "binance_bars.py",
                "forecasts.py",
                "sequence_models.py",
                "receipts.py",
            )
        ],
        {
            "models": selection,
            "validation_selected_policy": max(deployable, key=lambda row: row[1])[0],
            "coverage": {
                "train": train_data,
                "validate": val_data,
                "policy": policy_data,
            },
            "seeds": SEEDS,
        },
    )


def score(sample, signal):
    positions = execute(sample, signal)
    months = sample["decision"].astype("datetime64[s]").astype("datetime64[M]")
    all_months, keys = np.unique(months, return_inverse=True)
    years = all_months.astype("datetime64[Y]").astype(str)
    summary = {}
    for name, (fee, slippage) in COSTS.items():
        effects = pnl(sample["multiple"], fee, slippage)
        funded = execute(sample, signal, effects)
        cash = np.where(positions, effects, 0.0)
        grouped = np.bincount(keys, weights=cash, minlength=len(all_months))
        summary[name] = {
            "pnl": float(cash.sum()),
            "month_pnl": grouped.tolist(),
            "cash_capped_pnl": float(effects[funded].sum()),
            "cash_capped_positions": int(funded.sum()),
            "year_pnl": {
                year: float(grouped[years == year].sum()) for year in np.unique(years)
            },
            "total_by_month_ci": interval(grouped),
        }
    return {
        "signals": int(signal.sum()),
        "positions": int(positions.sum()),
        "missing_entries": int(np.count_nonzero(signal & ~sample["entry_filled"])),
        "skipped_held": int(
            np.count_nonzero(signal & sample["entry_filled"] & ~positions)
        ),
        "late_exits": int(np.count_nonzero(positions & sample["exit_delayed"])),
        "unresolved_exits": int(np.count_nonzero(positions & sample["unresolved"])),
        "pnl_scenarios": summary,
    }


def evaluate(work, output):
    locked = check_manifest(work, "long", Path(__file__).parent)
    sample, coverage, passive = examples(work, "test")
    results = {}
    for name, estimate in predict(work, sample):
        config = locked["models"][name]
        good = np.isfinite(sample["y"])
        results[name] = {
            "test_mae_bps": errors(sample["y"][good], estimate[good]),
            "rank_policy": score(sample, estimate >= config["rank_threshold_bps"]),
            "cost_aware": score(sample, estimate > config["cost_gate"]["gate_bps"]),
        }
    baseline = np.asarray(
        results["ridge"]["rank_policy"]["pnl_scenarios"]["primary"]["month_pnl"]
    )
    for data in results.values():
        totals = np.asarray(
            data["rank_policy"]["pnl_scenarios"]["primary"]["month_pnl"]
        )
        data["rank_difference_vs_ridge_95_month_bootstrap_usdt"] = interval(
            totals - baseline
        )
    output.write_text(
        json.dumps(
            {
                "evidence": "BINANCE_HISTORICAL_BAR_HOLDOUT_COST_SCENARIOS",
                "workload": {
                    "ticket_usdt": AMOUNT,
                    "sleeve_cash_usdt": SLEEVE,
                    "hold_minutes": HORIZON * STEP // 60,
                    "candle_seconds": STEP,
                },
                "test_manifest_sha256": digest(work / "bars-test.json"),
                "frozen_sha256": digest(work / "long-frozen.json"),
                "validation_selected_policy": locked["validation_selected_policy"],
                "n_eligible_test_decisions": len(sample["y"]),
                "n_complete_forecast_targets": int(good.sum()),
                "coverage": coverage,
                "modeled_fee_slippage": COSTS,
                "passive_80_usdt_per_symbol": {
                    symbol: float(pnl(multiple, *COSTS["primary"]))
                    for symbol, multiple in passive.items()
                },
                "models": results,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("long holdout scored", len(sample["y"]), flush=True)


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
