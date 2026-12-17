"""Compare to historical per-metric records. Keep earlier schedules identifiable."""

from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[3] / "evidence/h2a-studies"
METRICS = ["accuracy", "precision", "recall", "f1", "brier", "ap"]
KEYS = ["venue", "symbol", "clock", "horizon", "fold"]


def read(name):
    return pd.read_csv(OUT / f"{name}.csv")


def records():
    daily = (
        read("campaign-summary")
        .set_index("model")
        .drop(["barrier_target", "dynamic_target"])
    )
    earlier = read("loss-study-summary").set_index("loss")
    op = read("opportunity-metrics")
    primary = op[op.model == "gru"].set_index(KEYS)
    assert primary.index.is_unique and len(primary) == 14019
    q = read("opportunity-thresholds")
    q["policy"] = q.groupby(KEYS).cumcount()
    assert q.groupby(KEYS).size().eq(3).all() and (q[q.policy == 0].cut == 0.5).all()
    q["precision"] = q.tp / q.alerts.clip(lower=1)
    q["accuracy"] = 1 - (q.positives + q.alerts - 2 * q.tp) / q.n
    q["recall"] = q.tp / q.positives.clip(lower=1)
    full = pd.concat(
        [
            earlier[METRICS].add_prefix("loss_", axis=0),
            op.groupby("model")[METRICS[:-1]].mean().add_prefix("opportunity_", axis=0),
            q.groupby("policy")[METRICS]
            .mean()
            .rename(index={0: "half", 1: "q80", 2: "median"}),
        ]
    )
    full.loc["quiet", "accuracy"] = 1 - (primary.positives / primary.n).mean()
    all_scores = pd.concat(
        [full.add_prefix("full_", axis=0), daily[METRICS].add_prefix("daily_", axis=0)]
    )
    rows = []
    for scope, frame in [("daily", daily), ("full", full), ("strict", all_scores)]:
        for metric in METRICS:
            best = (
                frame[metric].idxmin() if metric == "brier" else frame[metric].idxmax()
            )
            value = frame.loc[best, metric]
            rows.append(
                [
                    scope,
                    metric,
                    best,
                    value,
                    value * (0.5 if metric == "brier" else 1.5),
                ]
            )
    return pd.DataFrame(rows, columns=["scope", "metric", "holder", "record", "target"])


def check(summary, gate):
    base = gate.set_index("metric").record[METRICS]
    gains = summary[METRICS].div(base) - 1
    gains["brier"] *= -1
    return gains.assign(worst=gains.min(axis=1), passed=gains.ge(0.5).all(axis=1))


if __name__ == "__main__":
    table = records()
    table.to_csv(OUT / "lift-benchmarks.csv", index=False)
    print(table[table.scope == "strict"].to_string(index=False))
