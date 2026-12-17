"""Visualize training trajectories and test metrics at frozen checkpoints."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parents[3] / "evidence/h2a-studies"


def read(key):
    with (OUT / f"campaign-{key}.csv").open() as f:
        return list(csv.DictReader(f))


def main():
    rows = read("training")
    fig, ax = plt.subplots(2, 3, figsize=(14, 7), layout="constrained")
    fig.suptitle(
        "GRU 32  /  seed 13                                 Historical walk-forward evaluation",
        fontsize=16,
    )
    for i, fold in enumerate(("180", "240", "300")):
        a = ax[0, i]
        r = [
            x
            for x in rows
            if x["stage"] == fold
            and x["model"] == "gru32"
            and x["seed"] == "13"
            and x["loss"] == "bce"
        ]
        for key, color in zip(
            ("train", "validation"), ("#007775", "#ce5818"), strict=True
        ):
            a.plot(
                [int(x["epoch"]) for x in r],
                [float(x[key]) for x in r],
                "o-",
                color=color,
                label=key,
            )
        a.axvline(int(r[-1]["best"]), ls=":", color="#48546a", label="selected")
        a.set(title=f"Fold {i + 1}   ·   binary cross-entropy", xlabel="Epoch")
        a.legend(frameon=False)
    names = ["prior", "linear", "trees", "gru32_bce", "gru32_focal", "tcn_bce", "blend"]
    summary = {x["model"]: x for x in read("summary")}
    for a, key, title in zip(
        ax[1],
        ["brier", "ap", "f1"],
        ["Brier score   ↓", "Average precision   ↑", "F1   ↑"],
        strict=True,
    ):
        vals = [float(summary[n][key]) for n in names]
        bars = a.barh(names, vals, color=["#66738a"] * 3 + ["#007775"] * 4)
        a.bar_label(bars, fmt="%.3f", padding=3)
        a.invert_yaxis()
        a.set(
            xlim=(0, max(vals) * 1.24),
            title=title,
            xlabel="Test mean across market, clock, horizon and fold",
        )
    for a in ax.flat:
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "campaign-results.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
