"""Use expert targets in a causal adaptive blend and a fee-aware offline allocator."""

import argparse
import json
from pathlib import Path

import numpy as np
from adaptive_assets import ASSETS
from binance_bars import STEP, SYMBOLS, epoch
from long_window import load_symbol, past_total
from low_turnover import COSTS, DAY, END, calendar_tape, policies, sources
from receipts import check_manifest, digest, frozen_manifest
from strategy_features import forward_scores
from transfer_bars import SYMBOLS as TRANSFER

START_CASH = 100.0
HOLD = -1.0
ACTIONS = np.array([HOLD, 0.0, 0.5, 1.0])
INVENTORY = np.linspace(0, 1, 5)
MARKET_STATES = 9
CLOCKS = ("weekly", "hourly")
CONTROLS = (
    "cash",
    "buy_hold",
    "weekly_consensus",
    "equal_blend",
    "adaptive_blend",
    "offline_rl",
)
PANELS = {"reference": SYMBOLS, "prior_transfer": TRANSFER, "new_transfer": ASSETS}


def build_tape(time, raw, clock):
    indices = np.flatnonzero(
        (time % (DAY if clock == "weekly" else 3600) == 0)
        & (time >= time[0] + DAY)
        & (time < time[-1] + STEP - DAY)
    )
    if clock == "weekly":
        indices = indices[(time[indices] // DAY + 3) % 7 == 0]
    days = indices // (DAY // STEP)
    daily = calendar_tape(time, raw)
    targets, _ = policies(daily)
    proposals = np.column_stack(
        [np.zeros(len(indices))]
        + [
            forward_scores(targets[name])[days]
            for name in ("weekly_buffer", "weekly_consensus", "monthly_volatility")
        ]
    )
    valid = np.isfinite(raw[:, 3]) & (raw[:, 5] > 0) & (raw[:, 4] > 0)
    history = np.maximum.accumulate(np.where(valid, np.arange(len(raw)), -1))
    mark_index = history[indices - 1]
    marks = raw[mark_index, 3]
    lag = (24 if clock == "weekly" else 4) * 3600 // STEP
    with np.errstate(invalid="ignore", divide="ignore"):
        momentum = raw[indices - 1, 3] / raw[indices - 1 - lag, 3] - 1
    signal_valid = valid[indices - 1] & valid[indices - 1 - lag] & np.isfinite(momentum)
    strength = np.digitize(proposals[:, 1:].mean(axis=1), [1 / 3, 2 / 3])
    cutoff = 0.01 if clock == "weekly" else 0.005
    direction = np.digitize(np.where(signal_valid, momentum, 0), [-cutoff, cutoff])
    volume = past_total(np.where(valid, raw[:, 4], 0), indices - 12, indices)
    complete = past_total(~valid, indices - 12, indices) == 0
    capacity = np.where(complete, volume * 0.0001, 0)
    arrival = np.where(valid[indices + 1], raw[indices + 1, 0], np.nan)
    return {
        "time": time[indices],
        "mark": marks,
        "arrival": arrival,
        "capacity": capacity,
        "experts": proposals,
        "states": (strength * 3 + direction).astype(np.int64),
        "ready": signal_valid & (mark_index >= 0),
        "tail_close": raw[history[-1], 3],
    }


def universe(work, manifest, firms, start, lower, upper, clock):
    tapes = []
    for symbol in firms:
        time, raw = load_symbol(work, symbol, epoch(start), epoch(upper), manifest)
        tape = build_tape(time, raw, clock)
        mask = (tape["time"] >= epoch(lower)) & (tape["time"] < epoch(upper))
        tapes.append(
            {
                key: value[mask] if isinstance(value, np.ndarray) else value
                for key, value in tape.items()
            }
        )
    return tapes


def rebalance(cash, value, target, capacity, fee, slippage):
    """Value is the existing asset quantity times the current execution reference price."""
    assets = cash + value
    buy_factor = (1 - fee) / (1 + slippage)
    sell_factor = (1 - fee) * (1 - slippage)
    active = target >= 0
    delta = np.where(active, target * assets - value, 0)
    buy = np.clip(
        delta / (buy_factor + np.maximum(0, target) * (1 - buy_factor)),
        0,
        np.minimum(cash, capacity),
    )
    sell = np.clip(
        -delta / (1 - np.maximum(0, target) * (1 - sell_factor)),
        0,
        np.minimum(value, capacity),
    )
    return cash - buy + sell * sell_factor, value + buy * buy_factor - sell, buy + sell


def state_id(market, exposure):
    position = np.clip(np.floor(exposure * 4 + 0.5).astype(np.int64), 0, 4)
    return market * len(INVENTORY) + position


def learn(tapes, support, downside):
    size = MARKET_STATES * len(INVENTORY)
    transitions = np.zeros((size, len(ACTIONS), size))
    reward_total = np.zeros((size, len(ACTIONS)))
    for tape in tapes:
        price = tape["arrival"]
        supported = (
            tape["ready"][:-1]
            & tape["ready"][1:]
            & np.isfinite(price[:-1])
            & np.isfinite(price[1:])
            & (tape["capacity"][:-1] >= START_CASH)
        )
        movement = price[1:][supported] / price[:-1][supported]
        now = tape["states"][:-1][supported]
        after = tape["states"][1:][supported]
        for allocation in INVENTORY:
            current_state = state_id(now, allocation)
            for a, action in enumerate(ACTIONS):
                cash, asset, _ = rebalance(
                    1 - allocation, allocation, action, 1.0, *COSTS["30bp"]
                )
                closing = cash + asset * movement
                result = np.log(closing)
                result -= downside * np.maximum(0, -result)
                following_state = state_id(after, asset * movement / closing)
                np.add.at(transitions[:, a], (current_state, following_state), 1)
                np.add.at(reward_total[:, a], current_state, result)
    counts = transitions.sum(axis=-1)
    denominator = np.maximum(1, counts)
    transition_probability = transitions / denominator[..., None]
    reward = reward_total / denominator
    known = counts[:, 0] >= support
    value = np.zeros(size)
    for _ in range(120):
        score = reward + 0.9 * (transition_probability @ value)
        value = np.where(known, score.max(axis=1), score[:, 0])
    chosen = np.where(
        known, (reward + 0.9 * (transition_probability @ value)).argmax(axis=1), 0
    )
    return chosen, counts[:, 0].astype(int)


class ExpertBlend:
    def __init__(self, rate):
        self.rate = rate
        self.log_score = np.zeros(4)
        self.cash = np.full(4, START_CASH)
        self.units = np.zeros(4)
        self.previous_value = None

    def propose(self, mark, proposals):
        value = self.cash + self.units * mark
        if self.previous_value is not None:
            self.log_score = (0.5**0.1) * self.log_score + np.log(
                value / self.previous_value
            )
        self.previous_value = value
        log_weight = self.rate * self.log_score
        weights = np.exp(log_weight - log_weight.max())
        return float(np.dot(weights, proposals) / weights.sum())

    def execute(self, price, proposals, capacity, fee, slippage):
        marked = self.units * price
        weight = marked / (self.cash + marked)
        desired = np.where(np.abs(proposals - weight) < 0.15, HOLD, proposals)
        self.cash, assets, _ = rebalance(
            self.cash,
            marked,
            desired,
            capacity,
            fee,
            slippage,
        )
        self.units = assets / price


def simulate(tape, policy, costs, *, rate=1.0, table=None):
    cash, units, trades, turnover, unsupported = START_CASH, 0.0, 0, 0.0, 0
    fee, slippage = costs
    blend = ExpertBlend(rate) if policy == "adaptive_blend" else None
    trace = np.full(len(tape["time"]), HOLD)
    equity, exposure = np.zeros(len(trace)), np.zeros(len(trace))
    initiated = False
    for i, (state, mark, price, capacity, proposals, ready) in enumerate(
        zip(
            tape["states"],
            tape["mark"],
            tape["arrival"],
            tape["capacity"],
            tape["experts"],
            tape["ready"],
            strict=True,
        )
    ):
        invested = units * mark
        allocation = invested / (cash + invested)
        target = HOLD
        if policy == "buy_hold" and not initiated:
            target = 1.0
        elif policy == "weekly_consensus":
            target = proposals[2]
        elif policy == "equal_blend":
            target = float(np.mean(proposals))
        elif blend is not None:
            target = blend.propose(mark, proposals)
        elif policy == "offline_rl" and ready:
            action = int(table[state_id(state, allocation)])
            target = ACTIONS[action] if action >= 0 else HOLD
            unsupported += int(action < 0)
        if (
            policy in ("weekly_consensus", "equal_blend", "adaptive_blend")
            and abs(target - allocation) < 0.15
        ):
            target = HOLD
        trace[i] = target
        valuation = mark
        if ready and np.isfinite(price) and capacity >= 1:
            if blend is not None:
                blend.execute(price, proposals, capacity, fee, slippage)
            cash, position, change = rebalance(
                cash, units * price, target, capacity, fee, slippage
            )
            units = position / price
            trades += int(change > 1e-8)
            turnover += change
            initiated |= change > 1e-8
            valuation = price
        equity[i] = cash + units * valuation
        exposure[i] = units * valuation / equity[i]
    # Value the residual portfolio at the final observed close less modeled sale costs.
    equity[-1] = cash + units * tape["tail_close"] * (1 - fee) * (1 - slippage)
    turnover += units * tape["tail_close"]
    trades += int(units > 0)
    return equity, exposure, trades, turnover, unsupported, trace


def summarize(tapes, results):
    equity = np.sum([row[0] for row in results], axis=0)
    initial = START_CASH * len(tapes)
    balance = np.r_[initial, equity]
    return_pct = (balance[-1] / balance[0] - 1) * 100
    drawdown_pct = (1 - balance / np.maximum.accumulate(balance)).max() * 100
    calendar = (
        tapes[0]["time"].astype("datetime64[s]").astype("datetime64[Y]").astype(str)
    )
    changes = np.diff(balance) / balance[:-1]
    return {
        "return_pct": float(return_pct),
        "drawdown_pct": float(drawdown_pct),
        "pnl_usdt": float(balance[-1] - initial),
        "validation_objective": float(return_pct - drawdown_pct / 2),
        "trades": int(sum(row[2] for row in results)),
        "turnover_over_average_equity": float(
            sum(row[3] for row in results) / np.mean(equity)
        ),
        "mean_exposure_pct": float(np.mean([row[1] for row in results]) * 100),
        "unsupported_decisions": int(sum(row[4] for row in results)),
        "returns_by_year": {
            year: float((np.prod(1 + changes[calendar == year]) - 1) * 100)
            for year in np.unique(calendar)
        },
    }


def replay(tapes, policy, cost, **configuration):
    return summarize(
        tapes, [simulate(tape, policy, cost, **configuration) for tape in tapes]
    )


def fit(base, work):
    work.mkdir(parents=True, exist_ok=True)
    dev = base / "bars-development.json"
    dev_copy = work / dev.name
    dev_copy.write_bytes(dev.read_bytes())
    manifest = json.loads(dev_copy.read_bytes())
    config, artifacts = {}, [dev_copy]
    for clock in CLOCKS:
        train = universe(
            base, manifest, SYMBOLS, "2021-01-01", "2021-07-01", "2023-01-01", clock
        )
        validation = universe(
            base, manifest, SYMBOLS, "2022-01-01", "2023-01-01", "2024-01-01", clock
        )
        candidates = {"blend": [], "rl": []}
        best_blend = None
        for rate in (1.0, 4.0):
            trial = {
                "rate": rate,
                **replay(validation, "adaptive_blend", COSTS["30bp"], rate=rate),
            }
            candidates["blend"].append(trial)
            if (
                best_blend is None
                or trial["validation_objective"] > best_blend["validation_objective"]
            ):
                best_blend = trial
        best_rl = None
        path = work / f"{clock}-offline-rl.npz"
        for support in (20, 50):
            for downside in (0.0, 0.5):
                chosen, counts = learn(train, support, downside)
                table = np.where(counts >= support, chosen, -1)
                trial = {
                    "support": support,
                    "downside": downside,
                    **replay(validation, "offline_rl", COSTS["30bp"], table=table),
                }
                candidates["rl"].append(trial)
                if (
                    best_rl is None
                    or trial["validation_objective"] > best_rl["validation_objective"]
                ):
                    best_rl = trial
                    np.savez_compressed(path, action=table, counts=counts)
        artifacts.append(path)
        benchmark = {
            rule: replay(validation, rule, COSTS["30bp"]) for rule in CONTROLS[:4]
        }
        config[clock] = {
            "blend": best_blend,
            "rl": best_rl,
            "benchmarks": benchmark,
            "trials": candidates,
        }
        objectives = {
            name: metrics["validation_objective"] for name, metrics in benchmark.items()
        }
        objectives.update(
            adaptive_blend=best_blend["validation_objective"],
            offline_rl=best_rl["validation_objective"],
        )
        config[clock]["validation_winner"] = max(objectives, key=objectives.get)
        print(
            clock,
            "selected",
            config[clock]["validation_winner"],
            "objectives",
            objectives,
            flush=True,
        )
    root = Path(__file__).parent
    frozen_manifest(
        work,
        "adaptive",
        artifacts,
        [
            root / name
            for name in (
                "adaptive-allocation-protocol.md",
                "adaptive_allocation.py",
                "adaptive_assets.py",
                "low_turnover.py",
                "long_window.py",
                "strategy_features.py",
                "binance_bars.py",
                "receipts.py",
            )
        ],
        {"configuration": config},
    )


def evaluate(base, work, output, panels):
    lock = check_manifest(work, "adaptive", Path(__file__).parent)
    manifest, receipts = sources(base)
    if "new_transfer" in panels:
        extra = base / "bars-adaptive-assets.json"
        manifest.update(json.loads(extra.read_bytes()))
        receipts[extra.stem] = digest(extra)
    results = {}
    for clock in CLOCKS:
        config = lock["configuration"][clock]
        with np.load(work / f"{clock}-offline-rl.npz", allow_pickle=False) as artifact:
            actions = artifact["action"]
        results[clock] = {}
        for panel in panels:
            assets = PANELS[panel]
            tapes = universe(
                base, manifest, assets, "2023-01-01", "2024-01-01", END, clock
            )
            results[clock][panel] = {
                "assets": assets,
                "slots_per_asset": len(tapes[0]["time"]),
                "cost_cases": {
                    cost: {
                        policy: replay(
                            tapes,
                            policy,
                            values,
                            rate=config["blend"]["rate"],
                            table=actions,
                        )
                        for policy in CONTROLS
                    }
                    for cost, values in COSTS.items()
                },
            }
    output.write_text(
        json.dumps(
            {
                "evidence": "BINANCE_HISTORICAL_BAR_REPLAY",
                "frozen_sha256": digest(work / "adaptive-frozen.json"),
                "source_manifests": receipts,
                "results": results,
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
    parser.add_argument("--panel", choices=PANELS, action="append")
    args = parser.parse_args()
    if args.stage == "fit":
        fit(args.base, args.work)
    else:
        evaluate(args.base, args.work, args.out, args.panel or tuple(PANELS))


if __name__ == "__main__":
    main()
