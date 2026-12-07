"""Finite-horizon Q-learning and closed-loop decision-tree distillation."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
from receipts import check_manifest, digest, frozen_manifest, interval
from replay import PRIMARY, STRESS, Tape, marketable, round_down
from sklearn.tree import DecisionTreeClassifier, export_text

AMOUNT = 80
STEPS = 5
FRACTIONS = np.asarray([0, 0.25, 0.5, 1])
OUTSTANDING_BPS = 100
STATE_COUNT = STEPS * 5 * 4 * 3 * 3 * 2
FEATURES = [
    "time_step",
    "remaining_bucket",
    "relative_price_bucket",
    "spread_bucket",
    "depth_bucket",
    "buy_side",
]


class Parents:
    def __init__(self, path, friction=PRIMARY):
        tape = Tape(path)
        markets, indices = tape.slots(1800)
        markets, indices = np.tile(markets, 2), np.tile(indices, 2)
        self.buy = np.repeat([True, False], len(indices) // 2)
        side = self.buy.astype(int)
        self.t = tape.time[indices]
        self.markets = markets
        self.rules = tape.rules[markets, indices]
        self.ref = tape.mid[markets, indices]
        self.quantity = round_down(AMOUNT / self.ref, self.rules[:, 0])
        self.notional = self.quantity * self.ref
        self.friction = friction
        periods = indices[:, None] + np.arange(STEPS)
        self.mids = tape.mid[markets[:, None], periods]
        self.observed = tape.observed[markets[:, None], periods]
        self.arrival = tape.levels[
            markets[:, None], periods, friction.arrival, side[:, None]
        ]
        observed_indices = np.where(self.mids > 0, np.arange(STEPS), 0).max(axis=1)
        self.deadline_mid = self.mids[np.arange(len(indices)), observed_indices]

    def features(self, time, remaining):
        book = self.observed[:, time]
        mid = self.mids[:, time]
        sign = np.where(self.buy, 1, -1)
        change = sign * (mid / self.ref - 1) * 1e4
        price = np.where(mid > 0, np.digitize(change, [-5, 5]), 3)
        spread = (book[:, 1, 0, 0] - book[:, 0, 0, 0]) / np.where(mid > 0, mid, 1) * 1e4
        depth = book[np.arange(len(mid)), self.buy.astype(int), :, 1].sum(axis=1)
        depth_ratio = depth * self.friction.depth / self.quantity
        return np.column_stack(
            (
                np.full(len(mid), time),
                np.clip(np.ceil(remaining / self.quantity * 4 - 1e-8), 0, 4).astype(
                    int
                ),
                price,
                np.digitize(spread, [8, 24]),
                np.digitize(depth_ratio, [0.25, 1]),
                self.buy.astype(int),
            )
        )

    def simulate(self, policy, *, trace=False):
        remaining = self.quantity.copy()
        gross_cost = np.zeros_like(remaining)
        fees = np.zeros_like(remaining)
        last_consumed = np.zeros_like(self.arrival[:, 0])
        step_records = []
        sign = np.where(self.buy, 1, -1)
        for time in range(STEPS):
            features = self.features(time, remaining)
            active = remaining >= self.rules[:, 0] * 0.99
            action, wanted = policy(features, self.quantity, remaining)
            if time == STEPS - 1:
                action, wanted = np.full(len(remaining), 3), remaining
            book = self.arrival[:, time]
            changed = np.any(book != last_consumed, axis=(1, 2))
            quantity, gross = marketable(
                book,
                np.where(changed & active, wanted, 0),
                self.rules,
                self.friction.depth,
            )
            last_consumed[quantity > 0] = book[quantity > 0]
            remaining = np.maximum(remaining - quantity, 0)
            step_fee = self.friction.fee * gross
            delta = sign * (gross - quantity * self.ref) + step_fee
            if time == STEPS - 1:
                adverse_move = np.maximum(0, sign * (self.deadline_mid - self.ref))
                delta += remaining * (adverse_move + OUTSTANDING_BPS / 1e4 * self.ref)
            gross_cost += delta
            fees += step_fee
            if trace:
                step_records.append(
                    (features, action, -delta / self.notional * 1e4, active)
                )
        return {
            "cost_bps": gross_cost / self.notional * 1e4,
            "cost_usdt": gross_cost,
            "completion": 1 - remaining / self.quantity,
            "complete_within_lot": remaining < self.rules[:, 0] * 0.99,
            "fees_usdt": fees,
            "trace": step_records,
        }


def states(features):
    return np.ravel_multi_index(features.T, (STEPS, 5, 4, 3, 3, 2))


def order_policy(actions):
    def place(features, initial, remaining):
        selected = actions(features)
        wanted = np.minimum(FRACTIONS[selected] * initial, remaining)
        return selected, np.where(selected == 3, remaining, wanted)

    return place


def immediate(features, initial, remaining):
    return np.full(len(initial), 3), remaining


def equal_slices(features, initial, remaining):
    return np.full(len(initial), 1), remaining / (STEPS - features[:, 0])


def train_q(train, validation):
    rng = np.random.default_rng(20261207)
    q = np.zeros((STATE_COUNT, len(FRACTIONS)))
    visits = np.zeros_like(q)
    best_cost = np.inf
    records = []
    for epoch in range(1, 73):
        epsilon = max(0.10, 0.9 * (1 - epoch / 72))

        def experiment(features, exploration=epsilon):
            exploit = q[states(features)].argmax(axis=1)
            return np.where(
                rng.random(len(features)) < exploration,
                rng.integers(0, 4, len(features)),
                exploit,
            )

        trace = train.simulate(order_policy(experiment), trace=True)["trace"]
        for time in range(STEPS - 1, -1, -1):
            features, action, reward, active = trace[time]
            target = reward.copy()
            if time < STEPS - 1:
                following, _, _, continues = trace[time + 1]
                future = q[states(following)]
                target += continues * (
                    future[:, 3] if time == STEPS - 2 else future.max(axis=1)
                )
            keys = states(features[active]) * len(FRACTIONS) + action[active]
            count = np.bincount(keys, minlength=q.size).reshape(q.shape)
            weighted = np.bincount(
                keys, weights=target[active], minlength=q.size
            ).reshape(q.shape)
            visits += count
            valid = count > 0
            q[valid] += 0.25 * (weighted[valid] / count[valid] - q[valid])
        if epoch in (24, 48, 72):
            result = validation.simulate(q_policy(q, visits))
            cost = float(result["cost_bps"].mean())
            records.append({"epoch": epoch, "validation_cost_bps": cost})
            if cost < best_cost:
                best_cost, best_values, best_visits = cost, q.copy(), visits.copy()
    return best_values, best_visits, records


def q_policy(values, visits):
    def actions(features):
        indices = states(features)
        estimate = np.where(visits[indices] > 0, values[indices], -np.inf)
        fallback = np.where(features[:, 0] < 3, 1, 3)
        return np.where(
            np.isfinite(estimate).any(axis=1), estimate.argmax(axis=1), fallback
        )

    return order_policy(actions)


def fit(work):
    if (work / "test.npz").exists():
        raise ValueError("Fit execution policies before opening the historical holdout")
    train = Parents(work / "train.npz")
    val = Parents(work / "validation.npz")
    values, visits, checkpoints = train_q(train, val)
    teacher = q_policy(values, visits)
    transitions = train.simulate(teacher, trace=True)["trace"][:-1]
    x = np.concatenate([features[active] for features, _, _, active in transitions])
    y = np.concatenate([actions[active] for _, actions, _, active in transitions])
    best_cost = np.inf
    candidates = []
    teacher_path = work / "timing-teacher.npz"
    student_path = work / "timing-student.joblib"
    np.savez_compressed(teacher_path, values=values, visits=visits)
    for depth in (2, 3, 4):
        student = DecisionTreeClassifier(
            max_depth=depth, min_samples_leaf=40, random_state=42
        ).fit(x, y)
        cost = float(val.simulate(order_policy(student.predict))["cost_bps"].mean())
        candidates.append({"depth": depth, "validation_cost_bps": cost})
        if cost < best_cost:
            best_cost, best_depth = cost, depth
            joblib.dump(student, student_path)
    source = Path(__file__).parent
    frozen_manifest(
        work,
        "timing",
        [teacher_path, student_path, work / "train.npz", work / "validation.npz"],
        [
            source / name
            for name in (
                "protocol.md",
                "replay.py",
                "market_tape.py",
                "order_timing.py",
                "receipts.py",
            )
        ],
        {
            "teacher_checkpoints": checkpoints,
            "student_candidates": candidates,
            "selected_tree_depth": best_depth,
            "n_train_parents": len(train.quantity),
            "n_validation_parents": len(val.quantity),
            "validation_benchmarks_bps": {
                "immediate": float(val.simulate(immediate)["cost_bps"].mean()),
                "equal_slices": float(val.simulate(equal_slices)["cost_bps"].mean()),
            },
        },
    )
    print("order timing frozen", checkpoints, candidates, flush=True)


def summarize(result, parents):
    cost = result["cost_bps"]
    _, day = np.unique(parents.t // 86400, return_inverse=True)
    return {
        "parent_orders": len(cost),
        "mean_cost_bps": float(cost.mean()),
        "cost_usdt": float(result["cost_usdt"].sum()),
        "p95_cost_bps": float(np.quantile(cost, 0.95)),
        "mean_completion": float(result["completion"].mean()),
        "incomplete_parents": int(np.count_nonzero(~result["complete_within_lot"])),
        "fees_usdt": float(result["fees_usdt"].sum()),
        "cost_bps_by_day": (np.bincount(day, weights=cost) / np.bincount(day)).tolist(),
    }


def evaluate(work, output):
    receipt = check_manifest(work, "timing", Path(__file__).parent)
    with np.load(work / "timing-teacher.npz", allow_pickle=False) as artifact:
        teacher = q_policy(artifact["values"], artifact["visits"])
    student = joblib.load(work / "timing-student.joblib")
    rules = {
        "immediate": immediate,
        "equal_slices": equal_slices,
        "rl": teacher,
        "distilled_tree": order_policy(student.predict),
    }
    cases = {}
    for label, friction in (("primary", PRIMARY), ("stress", STRESS)):
        parents = Parents(work / "test.npz", friction)
        results = {
            name: parents.simulate(rule, trace=name == "rl")
            for name, rule in rules.items()
        }
        blocks = np.unique(parents.t // 86400, return_inverse=True)[1]
        reference = results["immediate"]["cost_usdt"]
        summary = {name: summarize(result, parents) for name, result in results.items()}
        for name, result in results.items():
            difference = result["cost_usdt"] - reference
            paired = np.bincount(blocks, weights=difference)
            summary[name]["extra_cost_vs_immediate_day_bootstrap_usdt"] = interval(
                paired
            )
        matches = [
            student.predict(features[active]) == actions[active]
            for features, actions, _, active in results["rl"]["trace"][:-1]
        ]
        cases[label] = {
            "policies": summary,
            "student_agreement_on_teacher_states": float(
                np.concatenate(matches).mean()
            ),
        }
    output.write_text(
        json.dumps(
            {
                "evidence": "PAPER_HISTORICAL_HOLDOUT",
                "frozen_sha256": digest(work / "timing-frozen.json"),
                "test_tape_sha256": digest(work / "test.npz"),
                "outstanding_penalty_bps": OUTSTANDING_BPS,
                "cases": cases,
                "selected_tree_depth": receipt["selected_tree_depth"],
                "tree": export_text(student, feature_names=FEATURES),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("order timing holdout scored", flush=True)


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
