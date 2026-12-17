"""Show the historical record, observed maximum and required score."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from lift_gate import OUT, read


def plot():
    gate = read("frontier-benchmarks").set_index("metric")
    full = read("frontier-results").query("schedule=='full'")
    oracle = read("frontier-bounds").iloc[-1]
    fig, ax = plt.subplots(figsize=(11, 5.2))
    fig.subplots_adjust(left=0.19, right=0.94, bottom=0.18, top=0.75)
    for i, k in enumerate(["accuracy", "precision", "recall", "f1", "ap"]):
        y = 4 - i
        prev = gate.loc[k, "record"] * 100
        value = full[k].max() * 100
        goal = gate.loc[k, "target"] * 100
        ax.plot([value, goal], [y, y], lw=3, color="#d8e2eb")
        ax.scatter(
            prev,
            y,
            s=120,
            marker="|",
            color="#354458",
            linewidth=2,
            zorder=4,
            label="Previous record" if not i else None,
        )
        ax.scatter(
            value,
            y,
            s=65,
            color="#03766b",
            zorder=3,
            label="Best measured" if not i else None,
        )
        ax.scatter(
            goal,
            y,
            marker="D",
            s=48,
            color="#bc4d13",
            label="Required" if not i else None,
        )
        ax.text(value - 1.6, y - 0.19, f"{value:.2f}%", ha="right", color="#04544d")
        ax.text(goal + 1.6, y - 0.055, f"{goal:.2f}%", color="#a23c06")
    ax.set_yticks(
        range(5), ["Average precision", "F1", "Recall", "Precision", "Accuracy"]
    )
    ax.set_xticks(range(20, 101, 20), [f"{i}%" for i in range(20, 101, 20)])
    ax.set(xlim=(18, 105), ylim=(-0.6, 4.55))
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#eef1f4")
    ax.tick_params(length=0, pad=8)
    ax.spines[:].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.02), ncol=3, frameon=False)
    fig.text(0.04, 0.92, "How far did each metric get?", fontsize=19, weight="bold")
    fig.text(
        0.04,
        0.04,
        f"Even choosing a model and threshold per cell with hindsight reached only {oracle.oracle_accuracy:.2%} accuracy. Each row may have a different winner.",
        fontsize=10,
    )
    fig.savefig(OUT / "frontier-results.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    plot()
