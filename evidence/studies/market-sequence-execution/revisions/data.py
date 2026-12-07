"""Development bar loading, temporal boundaries, and shared features."""

import json

import numpy as np
from binance_bars import STEP, SYMBOLS, epoch
from strategy_features import dataset

FOLDS = (
    ("2021-12-01", "2022-01-01", "2022-02-01", "2022-07-01"),
    ("2022-05-01", "2022-06-01", "2022-07-01", "2023-01-01"),
    ("2022-11-01", "2022-12-01", "2023-01-01", "2023-07-01"),
    ("2023-05-01", "2023-06-01", "2023-07-01", "2024-01-01"),
)


def split(data, start, end, *, require_label):
    decision = data["decision"]
    # The opening prices used in the label live in completed archived bars.
    mature = data["exit_goal"] + STEP
    own = (decision >= epoch(start)) & (decision < epoch(end))
    use = own & (mature < epoch(end))
    if require_label:
        use &= np.isfinite(data["y"])
    row = {key: values[use] for key, values in data.items()}
    if not len(row["decision"]):
        raise ValueError(f"No usable rows from {start} through {end}")
    return row, {
        "decisions": len(row["decision"]),
        "purged_at_end": int((own & (mature >= epoch(end))).sum()),
        "missing_labels": int((own & ~np.isfinite(data["y"])).sum()),
        "last_label_available_utc": int(mature[use].max()),
        "first_decision_utc": int(row["decision"].min()),
    }


def scale_from_fit(sample, axes):
    lower, mid, upper = np.quantile(sample, [0.25, 0.50, 0.75], axis=axes)
    span = (upper - lower) / 1.349
    return mid, np.maximum(np.where(span > 1e-6, span, sample.std(axis=axes)), 1e-6)


FIT_START = "2021-07-01"


def load_development(base, spacing):
    source = base / "bars-development.json"
    manifest = json.loads(source.read_bytes())
    return source, dataset(
        base,
        manifest,
        SYMBOLS,
        "2021-01-01",
        "2024-01-01",
        FIT_START,
        "2024-01-01",
        spacing,
    )


def development_parts(data, dates):
    stop, gate, start, end = dates
    partitions = (
        (FIT_START, stop, True),
        (stop, gate, True),
        (gate, start, False),
        (start, end, False),
    )
    parts, audits = zip(
        *(split(data, a, b, require_label=c) for a, b, c in partitions), strict=True
    )
    if any(
        left["last_label_available_utc"] >= right["first_decision_utc"]
        for left, right in zip(audits[:-1], audits[1:], strict=True)
    ):
        raise ValueError("A label is unavailable at the next partition boundary")
    return parts, audits


def summaries(values):
    """Keep the latest value, trailing level, and within-window change."""
    meta = np.stack(
        (values[:, -1], values.mean(axis=1), values[:, -1] - values[:, 0]), axis=1
    )
    return meta.reshape(len(values), -1)
