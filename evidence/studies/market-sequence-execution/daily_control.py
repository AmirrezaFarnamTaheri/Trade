"""Reproduce the fixed 30-day, daily-rebalance spot control."""

import argparse
import json
from pathlib import Path

import numpy as np
from binance_bars import STEP, SYMBOLS, epoch
from long_window import COSTS, load_symbol
from receipts import check_manifest, digest, frozen_manifest

DAY = 86400
STARTING_SLEEVE = 100
LOOKBACK = 30


def daily_tape(work, symbol, first, last, opening, manifest):
    time, raw = load_symbol(work, symbol, epoch(first), epoch(last), manifest)
    indices = np.flatnonzero((time % DAY == STEP) & (time >= epoch(opening)))
    price = np.where(raw[indices, 5] > 0, raw[indices, 0], np.nan)
    previous_close = indices - 2
    reference_close = previous_close - LOOKBACK * DAY // STEP
    known = (raw[previous_close, 5] > 0) & (raw[reference_close, 5] > 0)
    recent = raw[previous_close, 3]
    signal = np.where(known, (recent > raw[reference_close, 3]).astype(float), np.nan)
    valid = np.isfinite(raw[:, 3]) & (raw[:, 5] > 0)
    last_observed = np.maximum.accumulate(np.where(valid, np.arange(len(raw)), -1))
    marks = raw[last_observed[indices + DAY // STEP - 2], 3]
    return time[indices], price, signal, marks


def account(price, allocation, closing, fee, slippage):
    cash, units = float(STARTING_SLEEVE), 0.0
    target, trades = 0.0, 0
    wealth, gross = np.empty(len(price)), np.empty(len(price))
    for i, (quote, desired) in enumerate(zip(price, allocation, strict=True)):
        if np.isfinite(quote) and np.isfinite(desired) and desired != target:
            # The trend targets are binary. Static targets are set once and held.
            if desired < target:
                cash += units * quote * (1 - slippage) * (1 - fee)
                units = 0.0
            else:
                paid = cash * desired
                units += paid / (quote * (1 + slippage)) * (1 - fee)
                cash -= paid
            target = desired
            trades += 1
        book_value = units * closing[i] if units else 0.0
        wealth[i] = cash + book_value
        gross[i] = book_value
    terminal = cash + units * closing[-1] * (1 - slippage) * (1 - fee)
    return wealth, gross, terminal, trades + int(units > 0)


def freeze(work):
    root = Path(__file__).parent
    dev = work / "bars-development.json"
    manifest = json.loads(dev.read_bytes())
    allocations = {}
    for symbol in SYMBOLS:
        _, price, signal, closing = daily_tape(
            work, symbol, "2022-01-01", "2024-01-01", "2023-01-01", manifest
        )
        wealth, invested, _, _ = account(price, signal, closing, *COSTS["primary"])
        allocations[symbol] = float((invested / wealth).mean())
    frozen_manifest(
        work,
        "daily",
        [dev],
        [
            root / name
            for name in (
                "daily-control-protocol.md",
                "daily_control.py",
                "long_window.py",
                "binance_bars.py",
            )
        ],
        {"static_allocation_2023": allocations, "lookback_days": LOOKBACK},
    )
    print("daily policy frozen", allocations, flush=True)


def evaluate(work, output):
    locked = check_manifest(work, "daily", Path(__file__).parent)
    combined = json.loads((work / "bars-development.json").read_bytes())
    combined.update(json.loads((work / "bars-test.json").read_bytes()))
    tapes = {
        symbol: daily_tape(
            work, symbol, "2023-01-01", "2026-01-01", "2024-01-01", combined
        )
        for symbol in SYMBOLS
    }
    cases = {}
    for name in ("primary", "stress"):
        cases[name] = {}
        fee, slippage = COSTS[name]
        for policy in (
            "cash",
            "daily_trend",
            "static_validation_exposure",
            "buy_and_hold",
        ):
            timelines, exposures, terminals = [], [], []
            fills = 0
            for symbol, (time, prices, signal, closing) in tapes.items():
                target = {
                    "cash": np.zeros_like(signal),
                    "daily_trend": signal,
                    "static_validation_exposure": np.full_like(
                        signal, locked["static_allocation_2023"][symbol]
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
            daily = np.sum(timelines, axis=0)
            balance = np.r_[len(SYMBOLS) * STARTING_SLEEVE, daily, sum(terminals)]
            boundary = np.searchsorted(time, epoch("2025-01-01"), side="left")
            cases[name][policy] = {
                "pnl_usdt": float(balance[-1] - balance[0]),
                "return_pct": float((balance[-1] / balance[0] - 1) * 100),
                "pnl_2024_usdt": float(daily[boundary - 1] - balance[0]),
                "pnl_2025_usdt": float(balance[-1] - daily[boundary - 1]),
                "maximum_daily_drawdown_pct": float(
                    (1 - balance / np.maximum.accumulate(balance)).max() * 100
                ),
                "mean_invested_fraction": float(
                    (np.sum(exposures, axis=0) / daily).mean()
                ),
                "fills_including_close": fills,
            }
    output.write_text(
        json.dumps(
            {
                "frozen_sha256": digest(work / "daily-frozen.json"),
                "test_manifest_sha256": digest(work / "bars-test.json"),
                "evidence": "BINANCE_HISTORICAL_BAR_HOLDOUT_COST_SCENARIOS",
                "test_days": len(time),
                "results": cases,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "evaluate"))
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.stage == "freeze":
        freeze(args.work)
    else:
        evaluate(args.work, args.out)


if __name__ == "__main__":
    main()
