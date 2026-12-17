"""Aggregate only directly paired historical cells."""

import hashlib
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[3] / "evidence/h2a-studies"


def read(k):
    return pd.read_csv(OUT / f"opportunity-{k}.csv")


def main():
    c = read("coverage")
    m = read("metrics")
    r = read("returns")
    learning = read("learning")
    sensitivity = read("thresholds")
    assert len(sensitivity) == len(m) // 2
    sensitivity["policy"] = ["half", "validation80", "validation50"] * (
        len(sensitivity) // 3
    )
    original = m[m.model == "gru"].reset_index(drop=True)
    check = sensitivity.iloc[::3].reset_index(drop=True)
    assert (check[["tp", "alerts", "n"]] == original[["tp", "alerts", "n"]]).all().all()
    sensitivity["precision"] = sensitivity.tp / sensitivity.alerts.clip(lower=1)
    sensitivity["recall"] = sensitivity.tp / sensitivity.positives.clip(lower=1)
    sensitivity["rate"] = sensitivity.alerts / sensitivity.n
    sensitivity.groupby(["venue", "policy", "fold"])[
        ["precision", "recall", "rate", "f1", "ap", "prevalence"]
    ].mean().to_csv(OUT / "opportunity-threshold-summary.csv")
    held = set(
        pd.read_csv(OUT / "eight-coverage.csv").query("status=='no_hourly'").symbol
    )
    assert len(c) == 133 * 6 * 7 * 3 and len(m) == 6 * (c.status == "tested").sum()
    assert (m.tp <= m.alerts).all() and (m.tp <= m.positives).all()
    assert (
        learning.groupby(["fold", "seed"]).tail(1).eval("epoch-best_epoch") >= 10
    ).all()
    m["cohort"] = "training_universe"
    m.loc[(m.venue == "nobitex") & m.symbol.isin(held), "cohort"] = "transfer"
    m["prevalence"] = m.positives / m.n
    m["rate"] = m.alerts / m.n
    m["quiet_accuracy"] = 1 - m.prevalence
    m["always_f1"] = 2 * m.prevalence / (1 + m.prevalence)
    m["balanced_accuracy"] = (
        m.recall + (m.n - m.positives - m.alerts + m.tp) / (m.n - m.positives)
    ) / 2
    m.loc[(m.positives == 0) | (m.positives == m.n), "balanced_accuracy"] = float("nan")
    cols = [
        "accuracy",
        "precision",
        "recall",
        "f1",
        "brier",
        "prevalence",
        "rate",
        "quiet_accuracy",
        "always_f1",
        "balanced_accuracy",
    ]
    keys = ["venue", "cohort", "clock", "horizon", "fold", "model"]
    out = m.groupby(keys)[cols].mean().join(m.groupby(keys).size().rename("cells"))
    out.to_csv(OUT / "opportunity-summary.csv")
    idx = ["venue", "symbol", "clock", "horizon", "fold", "size"]
    paired = r.pivot(index=idx, columns="policy", values="stress").dropna()
    paired.sub(paired.trend, axis=0).groupby(["venue", "fold"]).mean().to_csv(
        OUT / "opportunity-stress-deltas.csv"
    )
    print("cells", c.groupby(["venue", "status"]).size().to_dict(), len(m), len(r))
    print(
        "unique",
        c.query("status=='tested'")
        .drop_duplicates(["venue", "symbol", "clock", "horizon"])
        .groupby("venue")
        .size()
        .to_dict(),
    )
    print(m.groupby(["venue", "model"])[cols].mean().round(4).to_string())
    print(
        "eligible",
        c.query("status=='tested'").groupby("venue").symbol.nunique().to_dict(),
    )
    print("depth", r.depth_pairs.sum(), r.trades.sum(), len(paired), r.net.isna().sum())
    files = [
        *OUT.glob("opportunity-*.csv"),
        *OUT.parents[1].glob("data/research/opportunity/*.pt"),
        *Path(__file__).parent.glob("opportunity_*.py"),
    ]
    (OUT / "opportunity-sha256.txt").write_text(
        "".join(
            hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n"
            for f in sorted(files)
        )
    )


if __name__ == "__main__":
    main()
