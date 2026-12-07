"""Compare fixed low-turnover rules through one causal spot ledger."""

import argparse
import json
from pathlib import Path

import numpy as np
from binance_bars import STEP, SYMBOLS, epoch
from daily_control import DAY
from long_window import load_symbol, past_total
from receipts import digest
from transfer_bars import SYMBOLS as TRANSFER

START = "2021-01-01"
TEST_START = "2022-01-01"
END = "2026-11-01"
INITIAL = 100.0
COSTS = {"30bp": (0.001, 0.0005), "60bp": (0.001, 0.002), "100bp": (0.001, 0.004)}
SYSTEMS = (
    "cash",
    "buy_hold",
    "half_hold",
    "daily_30d",
    "weekly_buffer",
    "weekly_consensus",
    "monthly_volatility",
)


def sources(work):
    names = ("bars-development", "bars-test", "bars-extension", "bars-transfer")
    combined, checks = {}, {}
    for name in names:
        path = work / (name + ".json")
        combined.update(json.loads(path.read_bytes()))
        checks[name] = digest(path)
    return combined, checks


def calendar_tape(timeline, raw):
    stride = DAY // STEP
    valid = np.isfinite(raw[:, 3]) & (raw[:, 5] > 0) & (raw[:, 4] > 0)
    trading = np.arange(0, len(raw), stride)
    complete_close = trading + stride - 1
    last_observed = np.maximum.accumulate(np.where(valid, np.arange(len(raw)), -1))
    marks = raw[last_observed[complete_close], 3]
    closes = np.where(valid[complete_close], raw[complete_close, 3], np.nan)
    previous_close = np.r_[np.nan, closes[:-1]]
    orders = np.where(valid[trading + 1], raw[trading + 1, 0], np.nan)
    capacity = np.zeros(len(trading))
    previous_hour = past_total(
        np.where(valid, raw[:, 4], 0.0), trading[1:] - 12, trading[1:]
    )
    complete_hour = past_total(~valid, trading[1:] - 12, trading[1:]) == 0
    capacity[1:] = np.where(complete_hour, previous_hour * 0.0001, 0)
    return {
        "time": timeline[trading],
        "mark": marks,
        "recent": previous_close,
        "price": orders,
        "capacity": capacity,
    }


def momentum(recent, lag):
    result = np.full(len(recent), np.nan)
    result[lag:] = recent[lag:] / recent[:-lag] - 1
    return result


def policies(tape):
    time, recent = tape["time"], tape["recent"]
    is_monday = (time // DAY + 3) % 7 == 0
    dates = time.astype("datetime64[s]")
    is_month_start = dates == dates.astype("datetime64[M]")
    strength = np.stack([momentum(recent, k) for k in (30, 90, 180)])
    complete = np.isfinite(strength).all(axis=0)
    consensus = np.where(complete, (strength > 0).mean(axis=0), np.nan)
    vote = strength[0]
    slow = momentum(recent, 60)
    buffer = np.full(len(time), np.nan)
    buffer[is_monday & (slow > 0.03)] = 1
    buffer[is_monday & (slow < -0.03)] = 0
    volatility = np.full(len(time), np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(np.diff(np.log(recent)), 30)
    volatility[30:] = np.std(windows, axis=1, ddof=1) * np.sqrt(365)
    risk_factor = np.minimum(1, 0.40 / np.maximum(volatility, 1e-12))
    targets = {
        "daily_30d": np.where(np.isfinite(vote), (vote > 0).astype(float), np.nan),
        "weekly_buffer": buffer,
        "weekly_consensus": np.where(is_monday, consensus, np.nan),
        "monthly_volatility": np.where(is_month_start, consensus * risk_factor, np.nan),
    }
    return targets, strength[1]


def ledger(tape, decisions, fee, slippage, band):
    cash, units, desired, pending = INITIAL, 0.0, 0.0, False
    out = {
        k: np.zeros(len(decisions))
        for k in ("equity", "invested", "traded", "fills", "blocked")
    }
    for i, decision in enumerate(decisions):
        recent, price, capacity = (tape[k][i] for k in ("recent", "price", "capacity"))
        if np.isfinite(recent):
            invested = units * recent
            exposure = invested / (cash + invested)
            if np.isfinite(decision):
                force = decision in (0.0, 1.0) and (decision != desired or pending)
                pending = abs(decision - exposure) > max(1e-8, band) or force
                desired = decision
            if pending:
                delta = desired * (cash + invested) - invested
                if not np.isfinite(price) or capacity < 1:
                    out["blocked"][i] = int(abs(delta) >= 1)
                else:
                    if delta >= 1:
                        notional = min(delta, cash, capacity)
                        cash -= notional
                        units += notional / (price * (1 + slippage)) * (1 - fee)
                        out["traded"][i] = notional
                        pending = capacity + 1 < min(delta, cash + notional)
                    elif delta <= -1:
                        bid = price * (1 - slippage)
                        wanted = min(units, -delta / recent)
                        quantity = min(wanted, capacity / bid)
                        units -= quantity
                        out["traded"][i] = quantity * bid
                        cash += out["traded"][i] * (1 - fee)
                        pending = quantity * bid + 1 < wanted * bid
                    else:
                        pending = False
                    out["fills"][i] = int(out["traded"][i] > 0)
        out["invested"][i] = units * tape["mark"][i]
        out["equity"][i] = cash + out["invested"][i]
    if units:
        terminal = units * tape["mark"][-1] * (1 - slippage)
        out["equity"][-1] = cash + terminal * (1 - fee)
        out["traded"][-1] += terminal
        out["fills"][-1] += 1
    return out


def summary(result, initial, regime, time):
    balance = np.r_[initial, result["equity"]]
    returns = np.diff(balance) / balance[:-1]
    years = time.astype("datetime64[s]").astype("datetime64[Y]").astype(str)
    drawdown = 1 - balance / np.maximum.accumulate(balance)
    late_start = np.searchsorted(time, epoch("2024-01-01"))
    late = balance[late_start:]
    return {
        "pnl_usdt": float(balance[-1] - initial),
        "net_return_pct": float((balance[-1] / balance[0] - 1) * 100),
        "maximum_drawdown_pct": float(drawdown.max() * 100),
        "return_2024_to_oct2026_pct": float((late[-1] / late[0] - 1) * 100),
        "late_maximum_drawdown_pct": float(
            (1 - late / np.maximum.accumulate(late)).max() * 100
        ),
        "mean_invested_pct": float(
            (result["invested"] / result["equity"]).mean() * 100
        ),
        "trades": int(result["fills"].sum()),
        "blocked_rebalance_days": int(result["blocked"].sum()),
        "turnover_multiple": float(result["traded"].sum() / np.mean(result["equity"])),
        "calendar_return_pct": {
            year: float((np.prod(1 + returns[years == year]) - 1) * 100)
            for year in np.unique(years)
        },
        "regime_return_pct": {
            label: float((np.prod(1 + returns[regime == label]) - 1) * 100)
            for label in np.unique(regime)
        },
    }


def compare(work, output):
    manifest, receipts = sources(work)
    panels = {"reference": SYMBOLS, "transfer": TRANSFER}
    keyed, targets = {}, {}
    for symbol in (*SYMBOLS, *TRANSFER):
        time, raw = load_symbol(work, symbol, epoch(START), epoch(END), manifest)
        keyed[symbol] = calendar_tape(time, raw)
        targets[symbol], _ = policies(keyed[symbol])
    start = np.searchsorted(keyed["BTCUSDT"]["time"], epoch(TEST_START))
    index = slice(start, None)
    time = keyed["BTCUSDT"]["time"][index]
    trend = momentum(keyed["BTCUSDT"]["recent"], 90)[index]
    regime = np.where(
        ~np.isfinite(trend),
        "unknown",
        np.where(trend > 0.10, "up", np.where(trend < -0.10, "down", "range")),
    )
    results = {}
    for name, assets in panels.items():
        results[name] = {}
        for stress, (fee, slip) in COSTS.items():
            results[name][stress] = {}
            for policy in SYSTEMS:
                subtotals = []
                for symbol in assets:
                    tape = {
                        field: array[index] for field, array in keyed[symbol].items()
                    }
                    decision = np.full(len(time), np.nan)
                    if policy in ("cash", "half_hold", "buy_hold"):
                        decision[0] = {"cash": 0.0, "half_hold": 0.5, "buy_hold": 1.0}[
                            policy
                        ]
                    else:
                        decision = targets[symbol][policy][index]
                    band = (
                        0.15
                        if policy in ("weekly_consensus", "monthly_volatility")
                        else 0
                    )
                    subtotals.append(ledger(tape, decision, fee, slip, band))
                combined = {
                    field: np.sum([row[field] for row in subtotals], axis=0)
                    for field in subtotals[0]
                }
                results[name][stress][policy] = summary(
                    combined, INITIAL * len(assets), regime, time
                )
    output.write_text(
        json.dumps(
            {
                "evidence": "BINANCE_HISTORICAL_BAR_REPLAY",
                "protocol_sha256": digest(
                    Path(__file__).with_name("low-turnover-protocol.md")
                ),
                "script_sha256": digest(Path(__file__)),
                "sources": receipts,
                "market_panels": panels,
                "costs": COSTS,
                "regime_days": {
                    label: int(np.count_nonzero(regime == label))
                    for label in np.unique(regime)
                },
                "sessions": len(time),
                "results": results,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    compare(args.work, args.out)


if __name__ == "__main__":
    main()
