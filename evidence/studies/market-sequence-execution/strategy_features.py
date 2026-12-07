"""Fit the same GRU with and without explicitly generated strategy scores."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
from binance_bars import STEP, SYMBOLS, epoch
from forecasts import SEEDS, errors
from gym.services.forward.gru_engine import EnsembleGRU
from long_window import (
    COSTS,
    SEQUENCE,
    execute,
    load_symbol,
    observations,
    past_total,
    pnl,
    score,
)
from low_turnover import DAY, END, calendar_tape, policies, sources
from receipts import check_manifest, digest, frozen_manifest
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from transfer_bars import SYMBOLS as TRANSFER

ARMS = {
    "raw_gru": "raw",
    "strategy_gru": "signals",
    "combined_gru": "combined",
    "combined_ridge": "combined",
}
SIGNALS = (
    "daily_30d_target",
    "weekly_buffer_target",
    "weekly_consensus_target",
    "monthly_volatility_target",
    "30min_momentum_bps",
    "2h_momentum_bps",
    "30min_mean_deviation_bps",
    "2h_breakout_bps",
    "volume_surprise",
)


def forward_scores(scheduled):
    indices = np.maximum.accumulate(
        np.where(np.isfinite(scheduled), np.arange(len(scheduled)), -1)
    )
    return np.where(indices >= 0, scheduled[np.maximum(0, indices)], 0.0)


def expert_features(timeline, raw, decisions):
    indices = (decisions - timeline[0]) // STEP
    bars = indices[:, None] - np.arange(SEQUENCE, 0, -1)
    closed_day = (bars + 1) // (DAY // STEP)
    targets, _ = policies(calendar_tape(timeline, raw))
    daily = [forward_scores(target)[closed_day] for target in targets.values()]
    close = np.log(raw[:, 3])
    volume = raw[:, 4]
    close_mean = past_total(np.nan_to_num(close), bars - 5, bars + 1) / 6
    recent_high = np.max(
        np.lib.stride_tricks.sliding_window_view(raw[:, 1], 24), axis=1
    )
    recent_low = np.min(np.lib.stride_tricks.sliding_window_view(raw[:, 2], 24), axis=1)
    breakout = np.maximum(close[bars] - np.log(recent_high[bars - 24]), 0)
    breakout += np.minimum(close[bars] - np.log(recent_low[bars - 24]), 0)
    prior_volume = past_total(np.nan_to_num(volume), bars - 24, bars) / 24
    valid = np.isfinite(raw[:, 3]) & (raw[:, 5] > 0) & (raw[:, 4] > 0)
    eligible = (past_total(~valid, bars - 24, bars + 1) == 0).all(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        signal_data = np.stack(
            [
                *daily,
                (close[bars] - close[bars - 6]) * 1e4,
                (close[bars] - close[bars - 24]) * 1e4,
                (close[bars] - close_mean) * 1e4,
                breakout * 1e4,
                np.log(volume[bars] / prior_volume),
            ],
            axis=-1,
        ).astype(np.float32)
    eligible &= np.isfinite(signal_data).all(axis=(1, 2))
    return signal_data, eligible


def dataset(work, manifest, assets, start, end, lower, upper, spacing):
    pieces = []
    for symbol_id, symbol in enumerate(assets):
        timeline, quotes = load_symbol(work, symbol, epoch(start), epoch(end), manifest)
        row = observations(timeline, quotes, 0, spacing)
        row.pop("coverage")
        # Label expiry is at least one full day inside its evaluation partition.
        use = (row["decision"] >= epoch(lower) + DAY) & (
            row["decision"] < epoch(upper) - DAY
        )
        row = {field: value[use] for field, value in row.items()}
        experts, allowed = expert_features(timeline, quotes, row["decision"])
        row["raw"] = row.pop("x")[:, :, : -len(SYMBOLS)]
        row["signals"] = experts
        row["symbol"] = np.full(len(allowed), symbol_id)
        pieces.append({field: value[allowed] for field, value in row.items()})
    return {
        field: np.concatenate([piece[field] for piece in pieces]) for field in pieces[0]
    }


def features(data, arm):
    mode = ARMS[arm]
    if mode == "combined":
        return np.concatenate((data["raw"], data["signals"]), axis=-1)
    return data[mode]


def predict(work, data, arm):
    sample = features(data, arm)
    if arm == "combined_ridge":
        model = joblib.load(work / f"{arm}.joblib")
        return model.predict(sample.reshape(len(sample), -1))
    model, _ = EnsembleGRU.load_json(work / f"{arm}.json")
    return model.predict(sample)


def fit(work, base):
    base_manifest = base / "bars-development.json"
    manifest = json.loads(base_manifest.read_bytes())
    train = dataset(
        base,
        manifest,
        SYMBOLS,
        "2021-01-01",
        "2023-01-01",
        "2021-07-01",
        "2023-01-01",
        14400,
    )
    valid = dataset(
        base,
        manifest,
        SYMBOLS,
        "2021-01-01",
        "2024-01-01",
        "2023-01-01",
        "2024-01-01",
        3600,
    )
    keep = np.isfinite(train["y"])
    models, artifacts = {}, []
    fee, spread = COSTS["primary"]
    threshold = ((1 + spread) / ((1 - fee) ** 2 * (1 - spread)) - 1) * 1e4
    validation_pnl = pnl(valid["multiple"], fee, spread)
    validation_winner = ("cash", 0.0)
    for arm, input_mode in ARMS.items():
        sample = features(train, arm)[keep]
        if arm == "combined_ridge":
            path = work / f"{arm}.joblib"
            model = make_pipeline(StandardScaler(), Ridge(alpha=100))
            model.fit(sample.reshape(len(sample), -1), train["y"][keep])
            joblib.dump(model, path)
        else:
            path = work / f"{arm}.json"
            model = EnsembleGRU(sample.shape[-1], seeds=SEEDS)
            model.fit(sample, train["y"][keep], epochs=12, batch_size=256, lr=0.001)
            model.save_json(path, metadata={"input_mode": input_mode})
        artifacts.append(path)
        forecast = predict(work, valid, arm)
        cases = []
        for buffer in (0.0, 10.0, 20.0):
            gate = threshold + buffer
            fills = execute(valid, forecast > gate)
            cases.append(
                {
                    "threshold_bps": gate,
                    "trades": int(fills.sum()),
                    "net_pnl": float(validation_pnl[fills].sum()),
                }
            )
        eligible = [case for case in cases if case["trades"] >= 20]
        best = max(eligible or cases, key=lambda case: case["net_pnl"])
        if eligible and best["net_pnl"] > validation_winner[1]:
            validation_winner = arm, best["net_pnl"]
        realized = np.isfinite(valid["y"])
        models[arm] = {
            "gate": best,
            "cases": cases,
            "rank_threshold_bps": float(np.quantile(forecast, 0.8)),
            "validation_mae_bps": errors(valid["y"][realized], forecast[realized]),
        }
        print(arm, models[arm], flush=True)
    # Preserve the exact input manifest next to the frozen artifacts.
    sample_receipt = work / base_manifest.name
    sample_receipt.write_bytes(base_manifest.read_bytes())
    source = Path(__file__).parent
    frozen_manifest(
        work,
        "strategy-features",
        [*artifacts, sample_receipt],
        [
            source / name
            for name in (
                "strategy_features.py",
                "low-turnover-protocol.md",
                "low_turnover.py",
                "long_window.py",
                "binance_bars.py",
            )
        ],
        {
            "models": models,
            "strategy_features": SIGNALS,
            "validation_winner": validation_winner[0],
            "training_examples": int(keep.sum()),
            "validation_examples": len(valid["y"]),
            "seeds": SEEDS,
        },
    )


def evaluate(work, base, output):
    lock = check_manifest(work, "strategy-features", Path(__file__).parent)
    manifest, receipts = sources(base)
    results = {}
    for panel, assets in (("reference", SYMBOLS), ("transfer", TRANSFER)):
        data = dataset(
            base, manifest, assets, "2023-01-01", END, "2024-01-01", END, 3600
        )
        labeled = np.isfinite(data["y"])
        arms = {}
        for name, metadata in lock["models"].items():
            predicted = predict(work, data, name)
            arms[name] = {
                "mae_bps": errors(data["y"][labeled], predicted[labeled]),
                "rank": score(data, predicted >= metadata["rank_threshold_bps"]),
                "gated": score(data, predicted > metadata["gate"]["threshold_bps"]),
            }
        results[panel] = {
            "decisions": len(data["y"]),
            "assets": assets,
            "results": arms,
        }
    output.write_text(
        json.dumps(
            {
                "evidence": "BINANCE_HISTORICAL_BAR_REPLAY",
                "frozen_sha256": digest(work / "strategy-features-frozen.json"),
                "source_manifests": receipts,
                "validation_winner": lock["validation_winner"],
                "panels": results,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fit", "evaluate"))
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.stage == "fit":
        args.work.mkdir(parents=True, exist_ok=True)
        fit(args.work, args.base)
    else:
        evaluate(args.work, args.base, args.out)


if __name__ == "__main__":
    main()
