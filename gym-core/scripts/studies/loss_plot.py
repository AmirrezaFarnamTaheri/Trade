"""Paired cell averages and stress comparison."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parents[3] / "evidence/h2a-studies"


def read(k):
    with (OUT / f"loss-study-{k}.csv").open() as f:
        return list(csv.DictReader(f))


def main():
    summary = sorted(read("summary"), key=lambda row: -float(row["f1"]))
    execution = read("execution")
    labels = {
        "bce": "Binary cross-entropy",
        "weighted": "Weighted BCE",
        "rank": "Pairwise ranking",
        "combined": "Original objective",
        "dro": "Group robustness",
        "logcosh": "Log-cosh",
        "soft_f1": "Soft F1",
        "utility": "Log utility",
        "cost": "Cost-sensitive",
        "dynamic": "Adaptive weighting",
        "independent": "Independent heads",
        "shared": "Shared heads",
    }
    methods = [row["loss"] for row in summary]
    fig, axes = plt.subplots(
        1, 4, figsize=(14, 8), gridspec_kw={"width_ratios": [1, 1, 1, 2.1]}
    )
    fig.subplots_adjust(left=0.16, right=0.98, top=0.81, bottom=0.15, wspace=0.14)
    fig.text(
        0.035,
        0.925,
        "Loss functions across three test periods",
        fontsize=23,
        weight="bold",
        color="#19334a",
    )
    fig.text(
        0.035,
        0.875,
        "Higher F1 and average precision are better. Lower Brier scores are better. Each return column averages matched paths.",
        fontsize=12,
    )
    for ax, key, title in zip(
        axes, ["f1", "ap", "brier"], ["F1 (%)", "Avg precision (%)", "Brier score"]
    ):
        values = np.array([float(r[key]) for r in summary])
        ax.set_title(title, pad=12, weight="bold")
        ax.set_ylim(len(values) - 0.5, -0.5)
        ax.set_xlim(0, max(values) * 1.32)
        ax.barh(
            range(len(values)),
            values,
            height=0.63,
            color=[
                "#048477" if m == "tversky" else "#284c72" if m == "bce" else "#afc8dc"
                for m in methods
            ],
        )
        for i, v in enumerate(values):
            ax.text(
                v + 0.004,
                i,
                f"{v:.4f}" if key == "brier" else f"{100 * v:.2f}",
                va="center",
                fontsize=9,
            )
        ax.set_yticks(
            range(len(values)),
            [labels.get(m, m.title()) for m in methods] if key == "f1" else [],
        )
        ax.set_xticks([])
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
    ax = axes[-1]
    matrix = (
        np.array(
            [
                [
                    float(r["mean_stress"])
                    for r in sorted(execution, key=lambda r: (r["venue"], r["fold"]))
                    if r["loss"] == m
                ]
                for m in methods
            ]
        )
        * 100
    )
    ax.imshow(matrix, cmap="RdBu", vmin=-40, vmax=40, aspect="auto")
    ax.set_xticks(range(6), ["N1", "N2", "N3", "W1", "W2", "W3"])
    ax.set_yticks([])
    ax.set_title("Stressed P&L (% of fixed stake)", pad=12, weight="bold")
    for (i, j), val in np.ndenumerate(matrix):
        ax.text(
            j,
            i,
            f"{val:+.1f}",
            ha="center",
            va="center",
            fontsize=9,
            color="white" if abs(val) > 21 else "#152638",
        )
    fig.text(
        0.035,
        0.065,
        "N = Nobitex     W = Wallex     1–3 = chronological folds. Costs are simulated. Paths with missing prices are excluded for every model.",
        fontsize=10,
    )
    fig.savefig(OUT / "loss-study.png", dpi=125)
    fig.savefig(OUT / "loss-study.pdf")


if __name__ == "__main__":
    main()
