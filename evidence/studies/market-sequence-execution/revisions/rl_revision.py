"""Re-evaluate allocation and order timing using development inputs only."""

import argparse
import json
from copy import copy
from pathlib import Path

import numpy as np
from adaptive_allocation import (
    ACTIONS,
    CLOCKS,
    COSTS,
    INVENTORY,
    MARKET_STATES,
    START_CASH,
    learn,
    rebalance,
    replay,
    state_id,
    universe,
)
from adaptive_validation import ORIGINS, audit_cutoff
from binance_bars import SYMBOLS, epoch
from order_timing import (
    STATE_COUNT,
    STEPS,
    Parents,
    equal_slices,
    immediate,
    order_policy,
    states,
    summarize,
)
from receipts import digest
from replay import PRIMARY, STEP, STRESS

MIN_TIMESTAMPS = 12
MIN_GAIN_BPS = 1.0
BASELINE = 3


def inventory_transitions(tape, cadence):
    """Make both planner observations on the same mark clock as policy replay."""
    price = tape["arrival"]
    mark = tape["mark"]
    use = (
        (np.diff(tape["time"]) == cadence)
        & tape["ready"][:-1]
        & tape["ready"][1:]
        & np.isfinite(price[:-1])
        & (price[:-1] > 0)
        & np.isfinite(mark[:-1])
        & (mark[:-1] > 0)
        & np.isfinite(mark[1:])
        & (mark[1:] > 0)
        & (tape["capacity"][:-1] >= START_CASH)
    )
    return use, price[:-1][use] / mark[:-1][use], mark[1:][use] / price[:-1][use]


def learn_allocation(tapes, cadence, discount, support=20):
    size = MARKET_STATES * len(INVENTORY)
    transitions = np.zeros((size, len(ACTIONS), size))
    rewards = np.zeros((size, len(ACTIONS)))
    keys, usable = [], 0
    for tape in tapes:
        use, before_fill, after_fill = inventory_transitions(tape, cadence)
        usable += int(use.sum())
        now, following = tape["states"][:-1][use], tape["states"][1:][use]
        for exposure in INVENTORY:
            current_state = state_id(now, exposure)
            keys.append(np.column_stack((current_state, tape["time"][:-1][use])))
            for action, target in enumerate(ACTIONS):
                cash, asset, _ = rebalance(
                    1 - exposure,
                    exposure * before_fill,
                    target,
                    1 + before_fill,
                    *COSTS["30bp"],
                )
                asset *= after_fill
                wealth = cash + asset
                gain = np.log(wealth)
                next_state = state_id(following, asset / wealth)
                np.add.at(transitions[:, action], (current_state, next_state), 1)
                np.add.at(
                    rewards[:, action], current_state, gain - 0.5 * np.maximum(0, -gain)
                )
    unique = np.unique(np.concatenate(keys), axis=0)
    timestamp_counts = np.bincount(unique[:, 0], minlength=size)
    counts = np.maximum(1, transitions.sum(axis=-1))
    transitions /= counts[..., None]
    rewards /= counts
    known = timestamp_counts >= support
    value = np.zeros(size)
    for _ in range(120):
        scores = rewards + discount * (transitions @ value)
        value = np.where(known, scores.max(axis=1), scores[:, 0])
    actions = (rewards + discount * (transitions @ value)).argmax(axis=1)
    return np.where(known, actions, -1), {
        "usable_asset_transitions": usable,
        "covered_states": int(known.sum()),
        "distinct_timestamps_by_state": timestamp_counts.tolist(),
    }


def allocation(base):
    source = base / "bars-development.json"
    manifest = json.loads(source.read_bytes())
    report = {}
    for clock in CLOCKS:
        cadence = 7 * 86400 if clock == "weekly" else 3600
        rows = []
        for origin, stop in ORIGINS:
            fit = universe(
                base, manifest, SYMBOLS, "2021-01-01", "2021-07-01", origin, clock
            )
            score = universe(base, manifest, SYMBOLS, "2021-01-01", origin, stop, clock)
            bounds = audit_cutoff(fit, score, origin)
            cost = COSTS["30bp"]
            arms = {
                name: replay(score, name, cost)
                for name in ("cash", "weekly_consensus", "equal_blend")
            }
            original, observations = learn(fit, support=20, downside=0.5)
            arms["original_0.9"] = replay(
                score,
                "offline_rl",
                cost,
                table=np.where(observations >= 20, original, -1),
            )
            for discount in (0.0, 0.9):
                policy, coverage = learn_allocation(fit, cadence, discount)
                arms[f"aligned_{discount:g}"] = {
                    **replay(score, "offline_rl", cost, table=policy),
                    "fit_support": coverage,
                }
            rows.append(
                {"start": origin, "end": stop, "boundary_audit": bounds, "arms": arms}
            )
        report[clock] = rows
    return {"manifest_sha256": digest(source), "folds": report}


def order_policy_at(table, *, prefix=None, forced=None):
    def actions(features):
        time = int(features[0, 0])
        if forced is not None:
            cutoff, action = forced
            if time < cutoff:
                return np.full(len(features), prefix[time], dtype=np.int64)
            if time == cutoff:
                return np.full(len(features), action, dtype=np.int64)
        return table[states(features)]

    return order_policy(actions)


def paired_timestamp_gain(groups, times, improvements, completion):
    keys, mapping = np.unique(
        np.column_stack((groups, times)), axis=0, return_inverse=True
    )
    seen = np.bincount(mapping)
    mean_gain = np.bincount(mapping, weights=improvements) / seen
    mean_completion = np.bincount(mapping, weights=completion) / seen
    group = keys[:, 0]
    counts = np.bincount(group, minlength=STATE_COUNT)
    divisor = np.maximum(counts, 1)
    return (
        counts,
        np.bincount(group, weights=mean_gain, minlength=STATE_COUNT) / divisor,
        np.bincount(group, weights=mean_completion, minlength=STATE_COUNT) / divisor,
    )


def learn_timing(parents):
    # Prefix variation visits inventory states a later policy can reach.
    prefixes = ((0, 0, 0, 0), (1, 1, 1, 1), (2, 1, 0, 1), (0, 2, 1, 1))
    table = np.full(STATE_COUNT, BASELINE, dtype=np.int64)
    fit_details = []
    for step in reversed(range(STEPS - 1)):
        experiments = []
        for prefix in sorted({p[:step] for p in prefixes}):
            fallback = parents.simulate(
                order_policy_at(table, prefix=prefix, forced=(step, BASELINE)),
                trace=True,
            )
            features, _, _, active = fallback["trace"][step]
            experiments.append((prefix, fallback, states(features[active]), active))
        best = np.full(STATE_COUNT, MIN_GAIN_BPS)
        selected_counts = np.zeros(STATE_COUNT, dtype=int)
        for action in (0, 1, 2):
            groups, times, advantages, completion = [], [], [], []
            for prefix, fallback, group, active in experiments:
                attempt = parents.simulate(
                    order_policy_at(table, prefix=prefix, forced=(step, action))
                )
                groups.append(group)
                times.append(parents.t[active])
                advantages.append((fallback["cost_bps"] - attempt["cost_bps"])[active])
                completion.append(
                    (attempt["completion"] - fallback["completion"])[active]
                )
            counts, gain, completions = paired_timestamp_gain(
                np.concatenate(groups),
                np.concatenate(times),
                np.concatenate(advantages),
                np.concatenate(completion),
            )
            improve = (
                (counts >= MIN_TIMESTAMPS) & (gain > best) & (completions >= -1e-10)
            )
            table[improve], best[improve], selected_counts[improve] = (
                action,
                gain[improve],
                counts[improve],
            )
        fit_details.append(
            {
                "step": step,
                "deviating_states": int(np.count_nonzero(selected_counts)),
                "minimum_selected_timestamps": (
                    int(selected_counts[selected_counts > 0].min())
                    if np.any(selected_counts)
                    else None
                ),
            }
        )
    return table, fit_details


def parent_subset(parents, mask):
    result = copy(parents)
    for key, value in vars(parents).items():
        if isinstance(value, np.ndarray):
            setattr(result, key, value[mask])
    if not len(result.t):
        raise ValueError("Empty timing segment")
    return result


def timing(directory):
    train_path, valid_path = directory / "train.npz", directory / "validation.npz"
    original = Parents(train_path)
    early_boundary = epoch("2026-11-28")
    final_boundary = epoch("2026-11-30")
    folds = []
    for origin, score_path in (
        (early_boundary, train_path),
        (final_boundary, valid_path),
    ):
        train = parent_subset(original, original.t + STEPS * STEP < origin)
        table, details = learn_timing(train)
        arms = {}
        for scenario, friction in (("primary", PRIMARY), ("stress", STRESS)):
            parents = Parents(score_path, friction)
            score = parent_subset(parents, parents.t >= origin)
            metrics = {}
            for name, rule in (
                ("immediate", immediate),
                ("equal_slices", equal_slices),
                ("paired_policy", order_policy_at(table)),
            ):
                result = score.simulate(rule, trace=True)
                metrics[name] = summarize(result, score)
                if name == "paired_policy":
                    actions = [
                        action[active] for _, action, _, active in result["trace"][:-1]
                    ]
                    metrics[name]["changes_from_immediate"] = int(
                        np.sum(np.concatenate(actions) != BASELINE)
                    )
            arms[scenario] = metrics
        folds.append(
            {
                "score_origin_utc": origin,
                "fit_last_outcome_utc": int(train.t.max()) + STEPS * STEP,
                "fit_distinct_timestamps": len(np.unique(train.t)),
                "policy_support": details,
                "policy_overrides": {
                    str(state): int(table[state])
                    for state in np.flatnonzero(table != BASELINE)
                },
                "arms": arms,
            }
        )
    return {
        "input_sha256": {path.name: digest(path) for path in (train_path, valid_path)},
        "minimum_distinct_fit_timestamps": MIN_TIMESTAMPS,
        "minimum_fit_improvement_bps": MIN_GAIN_BPS,
        "folds": folds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("allocation", "timing"))
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = (allocation if args.study == "allocation" else timing)(args.base)
    args.out.write_text(
        json.dumps(
            {
                "scope": "retrospective development, no old test inputs",
                **result,
            },
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
