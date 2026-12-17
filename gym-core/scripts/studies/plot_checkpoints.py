"""Plot recorded learning curves and frozen checkpoint scores."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.ticker import PercentFormatter

OUT = Path(__file__).resolve().parents[3] / "evidence/h2a-studies"


def read(name):
    with (OUT / f"opportunity-{name}.csv").open() as f:
        return list(csv.DictReader(f))


colors = ["#2162A6", "#CA6314", "#008574"]
ink = "#172E42"
folds = ["Fold 1", "Fold 2", "Fold 3"]
plt.rcParams.update(
    {
        "text.color": ink,
        "axes.labelcolor": ink,
        "xtick.color": ink,
        "ytick.color": ink,
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#ccd6df",
    }
)


def layout(n, m, title, note, h=8):
    fig, axes = plt.subplots(n, m, figsize=(13, h), squeeze=False)
    fig.subplots_adjust(
        left=0.065, right=0.975, bottom=0.17 if n==1 else 0.115, top=0.76, wspace=0.27, hspace=0.49
    )
    fig.text(0.055, 0.923, title, weight="bold", fontsize=21)
    fig.text(0.055, 0.87, note, fontsize=11)
    for ax in axes.flat:
        ax.grid(axis="y", color="#e1e9ee")
        ax.set_axisbelow(True)
        ax.tick_params(length=0, pad=6)
    return fig, axes.flat


def save(fig, key, foot, legend):
    fig.text(0.055, 0.034, foot, fontsize=9.5)
    for j, (name, col) in enumerate(legend):
        fig.text(0.055 + j * 0.175, 0.82, "●  " + name, color=col, weight="bold")
    fig.savefig(OUT / f"gru-{key}.png", dpi=125)
    pdf.savefig(fig)
    plt.close(fig)


with PdfPages(OUT / "gru-diagnostics.pdf") as pdf:
    fig, axes = layout(
        1,
        3,
        "Training and validation loss",
        "Each line represents one seed. Dots mark the validation checkpoints used in the five-model ensemble.",
        5.6,
    )
    logs = read("learning")
    for j, ax in enumerate(axes):
        for seed in sorted(set(r["seed"] for r in logs)):
            rows = [
                r for r in logs if r["seed"] == seed and int(r["fold"]) == 180 + 60 * j
            ]
            for k, name in enumerate(["train", "validation"]):
                ax.plot(
                    [int(r["epoch"]) for r in rows],
                    [float(r[name]) for r in rows],
                    color=colors[k],
                    lw=1.6,
                    alpha=0.72,
                )
            best = int(rows[-1]["best_epoch"])
            ax.scatter(
                best,
                float(rows[best - 1]["validation"]),
                s=38,
                color=colors[1],
                edgecolor="white",
                zorder=4,
            )
        ax.set(
            xlabel="Epoch",
            xticks=[1, 5, 10, 15, 20],
            ylim=(0.645, 0.91),
            xlim=(0.5, 21.5),
        )
        ax.text(0.95, 0.90, folds[j], transform=ax.transAxes, ha="right", weight="bold")
    save(
        fig,
        "learning",
        "Combined objective  /  Binary cross-entropy + 0.25 × return loss + 0.15 × downside loss. Test data were excluded from checkpoint selection.",
        list(zip(["Train", "Validation"], colors)),
    )

    for venue in ["Both", "wallex", "nobitex"]:
        fig, axes = layout(
            3,
            3,
            "GRU checkpoint metrics   /   "
            + ("Both exchanges" if venue == "Both" else venue.title()),
            "Each group compares the frozen ensemble on three chronological splits. Positive means a gain above 1% in the quote currency.",
            10.5,
        )
        names = ["Train", "Validation", "Test"]
        for ax, (key, title) in zip(
            axes,
            [
                ("loss", "Combined loss"),
                ("logloss", "Classification log loss"),
                ("brier", "Brier score"),
                ("accuracy", "Accuracy"),
                ("precision", "Precision"),
                ("recall", "Recall"),
                ("f1", "F1 score"),
                ("auc", "ROC AUC"),
                ("alert_rate", "Alert frequency"),
            ],
        ):
            ax.set_title(title, loc="left", weight="bold", fontsize=12, pad=5)
            percent = key in ("accuracy", "precision", "recall", "f1", "alert_rate")
            for k, split in enumerate(names):
                values = [
                    float(r[key])
                    for r in read("checkpoints")
                    if r["venue"] == venue and r["split"] == split
                ]
                bars = ax.bar(
                    np.arange(3) + (k - 1) * 0.27, values, 0.24, color=colors[k]
                )
                ax.bar_label(
                    bars,
                    labels=[
                        f"{v * 100:.1f}" if percent else f"{v:.3f}" for v in values
                    ],
                    fontsize=7,
                    padding=3,
                )
            ax.set_xticks(range(3), folds)
            ax.set_ylim(0, ax.get_ylim()[1] * 1.18)
            if percent:
                ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
            if key == "auc":
                ax.axhline(0.5, ls="--", color=ink, lw=0.8, alpha=0.45, zorder=0)
        save(
            fig,
            venue.lower(),
            "Cutoff 0.50  /  Rows pooled within each split. Test uses daily sampling on the training universe. Dashed line marks chance AUC.",
            list(zip(names, colors)),
        )

    fig, axes = layout(
        1,
        3,
        "How common were positive outcomes?",
        "The target is a gain above 1% in native quote currency. Changes in this rate affect accuracy and precision.",
        5.8,
    )
    for ax, venue in zip(axes, ["Both", "wallex", "nobitex"]):
        ax.set_title(venue.title(), weight="bold")
        for k, split in enumerate(names):
            values = [
                float(r["prevalence"])
                for r in read("checkpoints")
                if r["venue"] == venue and r["split"] == split
            ]
            bars = ax.bar(np.arange(3) + (k - 1) * 0.27, values, 0.24, color=colors[k])
            ax.bar_label(
                bars, labels=[f"{v * 100:.1f}" for v in values], fontsize=8, padding=3
            )
        ax.set_xticks(range(3), folds)
        ax.set_ylim(0, 0.70)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    save(
        fig,
        "prevalence",
        "Percent of positive outcomes in each evaluation sample. The test period changes every fold.",
        list(zip(names, colors)),
    )

    if all((OUT / f"opportunity-loss-{n}.csv").exists() for n in (180, 240, 300)):
        loss_rows = [
            r
            for n in (180, 240, 300)
            for r in read(f"loss-{n}")
            if r["venue"] == "Both"
        ]
        keys = ["combined", "bce", "weighted", "focal"]
        fig, axes = layout(
            2,
            3,
            "Which loss transfers across time?",
            "Each bar shows one test period. All four models use the same three seeds and the same historical rows.",
            8,
        )
        for ax, (key, title, policy) in zip(
            axes,
            [
                ("f1", "F1 at 0.50", "fixed"),
                ("recall", "Recall at 0.50", "fixed"),
                ("rate", "Alert rate at 0.50", "fixed"),
                ("ap", "Average precision", "fixed"),
                ("auc", "ROC AUC", "fixed"),
                ("precision", "Precision at top 20%*", "test_top20_diagnostic"),
            ],
        ):
            ax.set_title(title, weight="bold", loc="left", fontsize=11)
            for k, n in enumerate([180, 240, 300]):
                values = [
                    float(
                        next(
                            r[key]
                            for r in loss_rows
                            if r["loss"] == loss
                            and r["threshold"] == policy
                            and int(r["fold"]) == n
                        )
                    )
                    for loss in keys
                ]
                ax.bar(np.arange(4) + (k - 1) * 0.26, values, 0.24, color=colors[k])
            ax.set_xticks(
                range(4), ["Combined", "BCE", "Weighted", "Focal"], fontsize=8
            )
            ax.set_ylim(0, 1)
            ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        save(
            fig,
            "loss-comparison",
            "* Retrospective ranking diagnostic using each test period’s highest scores. This cutoff is unavailable at prediction time.",
            list(zip(folds, colors)),
        )
