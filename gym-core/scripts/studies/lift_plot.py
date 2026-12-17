"""Visual comparison of relative gains against the strongest historical records."""

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from lift_gate import METRICS, OUT, read
from matplotlib.colors import TwoSlopeNorm


def plot():
    df = read("lift-results")
    df = df[(df.gate == "strict") & (df.schedule == "full")].set_index("policy")
    fig, ax = plt.subplots(figsize=(11, 8))
    fig.subplots_adjust(left=0.22, top=0.81, bottom=0.1, right=0.98)
    m = df[["gain_" + k for k in METRICS]].values * 100
    ax.imshow(m, cmap="RdBu", norm=TwoSlopeNorm(0, vmin=-100, vmax=60), aspect="auto")
    for (i, j), val in np.ndenumerate(m):
        ax.text(
            j,
            i,
            f"{val:+.1f}%",
            ha="center",
            va="center",
            color="white" if val < -58 or val > 35 else "#142337",
        )
    ax.set_xticks(
        range(6),
        ["Accuracy", "Precision", "Recall", "F1", "Brier reduction", "Avg. precision"],
    )
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(df)), df.index.str.replace("_", "  "))
    ax.tick_params(length=0, pad=8)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(
        0.035,
        0.937,
        "Full-frequency replay    /    Relative improvement",
        fontsize=19,
        weight="bold",
    )
    fig.text(
        0.035,
        0.886,
        "A qualifying row needs at least +50% in every column. Each column has its own historical benchmark.",
        fontsize=11,
    )
    fig.text(
        0.035,
        0.035,
        "Wallex and Nobitex     •     14,019 equally weighted cells     •     Negative values indicate deterioration",
        fontsize=10,
    )
    fig.savefig(OUT / "lift-results.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    plot()
