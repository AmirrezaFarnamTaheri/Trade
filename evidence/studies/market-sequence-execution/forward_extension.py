"""Verify an additional untouched 2026 block using the already frozen rules."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from binance_bars import SYMBOLS, epoch, obtain
from daily_control import STARTING_SLEEVE, account, daily_tape
from long_window import COSTS, load_symbol, observations, predict, score
from receipts import check_manifest, digest

START = "2026-01-01"
END = "2026-11-01"
RATIONALE = "Ten complete published calendar months. Existing models, thresholds, daily rule and costs are frozen."


def acquire(work):
    identifiers = [
        (symbol, 2026, month) for month in range(1, 11) for symbol in SYMBOLS
    ]
    with ThreadPoolExecutor(max_workers=10) as pool:
        rows = list(pool.map(lambda item: obtain(work, *item), identifiers))
    path = work / "bars-extension.json"
    source = dict(rows)
    path.write_text(
        json.dumps(source, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return source, path


def fast_comparison(work, source, selection):
    blocks, coverage = [], {}
    for symbol_id, symbol in enumerate(SYMBOLS):
        time, raw = load_symbol(work, symbol, epoch(START), epoch(END), source)
        block = observations(time, raw, symbol_id, 3600)
        coverage[symbol] = block.pop("coverage")
        blocks.append(block)
    data = {
        field: np.concatenate([block[field] for block in blocks]) for field in blocks[0]
    }
    results = {}
    for name, estimate in predict(work, data):
        config = selection["models"][name]
        results[name] = {
            "rank_policy": score(data, estimate >= config["rank_threshold_bps"]),
            "cost_aware": score(data, estimate > config["cost_gate"]["gate_bps"]),
        }
    return {"eligible": len(data["y"]), "coverage": coverage, "policies": results}


def daily_comparison(work, source, selection):
    combined = json.loads((work / "bars-test.json").read_bytes())
    combined.update(source)
    tapes = {
        symbol: daily_tape(work, symbol, "2025-01-01", END, START, combined)
        for symbol in SYMBOLS
    }
    scenarios = {}
    for name in ("primary", "stress"):
        scenarios[name] = {}
        fee, slippage = COSTS[name]
        for policy in (
            "cash",
            "daily_trend",
            "static_validation_exposure",
            "buy_and_hold",
        ):
            timelines, exposures, terminals = [], [], []
            fills = 0
            for symbol, (_, prices, signal, closing) in tapes.items():
                target = {
                    "cash": np.zeros_like(signal),
                    "daily_trend": signal,
                    "static_validation_exposure": np.full_like(
                        signal, selection["static_allocation_2023"][symbol]
                    ),
                    "buy_and_hold": np.ones_like(signal),
                }[policy]
                equity, gross, terminal, count = account(
                    prices, target, closing, fee, slippage
                )
                timelines.append(equity)
                exposures.append(gross)
                terminals.append(terminal)
                fills += count
            initial = len(SYMBOLS) * STARTING_SLEEVE
            balance = np.r_[initial, np.sum(timelines, axis=0), sum(terminals)]
            scenarios[name][policy] = {
                "pnl_usdt": float(balance[-1] - initial),
                "return_pct": float((balance[-1] / initial - 1) * 100),
                "maximum_daily_drawdown_pct": float(
                    (1 - balance / np.maximum.accumulate(balance)).max() * 100
                ),
                "mean_invested_fraction": float(
                    (np.sum(exposures, axis=0) / balance[1:-1]).mean()
                ),
                "fills_including_close": fills,
            }
    return scenarios


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).parent
    lock = {
        "first": START,
        "ends_exclusively": END,
        "rationale": RATIONALE,
        "hourly_lock": digest(args.work / "long-frozen.json"),
        "daily_lock": digest(args.work / "daily-frozen.json"),
        "extension_source": digest(Path(__file__)),
    }
    fast = check_manifest(args.work, "long", root)
    daily = check_manifest(args.work, "daily", root)
    print("extension locked", lock, flush=True)
    source, manifest = acquire(args.work)
    result = {
        **lock,
        "source_manifest_sha256": digest(manifest),
        "records": sum(row["rows"] for row in source.values()),
        "hourly": fast_comparison(args.work, source, fast),
        "daily": daily_comparison(args.work, source, daily),
    }
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("extension evaluated", result["records"], "bars", flush=True)


if __name__ == "__main__":
    main()
