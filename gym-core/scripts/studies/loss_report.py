"""Audit matched cells and aggregate results without counting missing paths as cash."""

from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[3] / "evidence/h2a-studies"


def run():
    def read(name):
        return pd.read_csv(OUT / f"loss-study-{name}.csv")

    cells = read("cells")
    econ = read("economic")
    key = ["fold", "venue", "symbol", "clock", "horizon"]
    assert cells.groupby(key).size().eq(17).all()
    assert not cells.duplicated(key + ["loss"]).any()
    assert cells.groupby(key).n.nunique().eq(1).all()
    assert (cells.tp <= cells.alerts).all() and (cells.tp <= cells.positives).all()
    prior = pd.read_csv(OUT / "opportunity-coverage.csv").query("status=='tested'")
    assert len(cells) == 17 * len(prior)
    assert len(cells.merge(prior, on=key)) == len(cells)
    idx = key + ["sample"]
    base = cells.query("loss=='bce'").set_index(idx)
    for k in ("brier", "f1", "ap", "top20_precision"):
        cells = cells.join(base[k].rename("base"), on=idx)
        cells[k + "_difference"] = cells[k] - cells.pop("base")
    cols = [
        "accuracy",
        "precision",
        "recall",
        "f1",
        "rate",
        "brier",
        "ap",
        "fixed_f1",
        "top20_precision",
        "q10",
        "q50",
        "q90",
        "pinball",
        "crossing",
        "brier_difference",
        "f1_difference",
        "ap_difference",
        "top20_precision_difference",
    ]
    for fields, suffix in [
        (["loss"], "summary"),
        (["venue", "sample", "fold", "loss"], "cohorts"),
        (["venue", "fold", "clock", "horizon", "loss"], "horizons"),
    ]:
        g = cells.groupby(fields)
        g[cols].mean().join(g.size().rename("cells")).to_csv(
            OUT / f"loss-study-{suffix}.csv"
        )
    assert (
        econ.groupby(["venue", "fold", "sample", "clock", "horizon", "size"])
        .paths.nunique()
        .eq(1)
        .all()
    )
    s = econ.groupby(["venue", "fold", "loss"])[
        ["net", "stress", "trades", "depth_pairs", "paths", "unknown"]
    ].sum()
    s["mean_stress"] = s.stress / s.paths
    s["mean_net"] = s.net / s.paths
    s.to_csv(OUT / "loss-study-execution.csv")
    print(len(cells), len(econ))


if __name__ == "__main__":
    run()
