"""Publish every screened pair, supported clock and comparable score."""

import pandas as pd
from lift_gate import KEYS, METRICS, OUT, check, read
from wide_gate import limits


def run():
    gate = read("wide-gate")
    pd.testing.assert_frame_equal(gate, limits())
    index = ["venue", "symbol"]
    grid = read("signal-grid").set_index(index)
    old = read("opportunity-coverage").query("status=='tested'")
    q = read("wide-coverage")
    assert not q.duplicated(KEYS).any() and q.groupby(index).size().eq(126).all()
    pairs = q[index].drop_duplicates().set_index(index)
    assert grid.index.difference(pairs.index).empty and len(pairs) == 921
    pairs["grid859"] = pairs.index.isin(grid.index)
    pairs["prior133"] = pairs.index.isin(old.set_index(index).index)
    z = q[q.status == "tested"]

    def listing(a):
        return " ".join(str(i) for i in sorted(set(a)))

    pairs = pairs.join(z.groupby(index).size().rename("tested_cells")).fillna(0)
    pairs["tested_cells"] = pairs.tested_cells.astype(int)
    for c in [1, 2, 4, 6, 12, 24]:
        pairs = pairs.join(
            z[z.clock == c].groupby(index).horizon.agg(listing).rename(f"{c}h_horizons")
        )
    pairs.to_csv(OUT / "wide-markets.csv")
    print(
        pairs.groupby(["venue", "grid859"]).tested_cells.agg(
            ["size", lambda s: (s > 0).sum(), "sum"]
        )
    )
    a = read("wide-scores")
    assert not a.duplicated(["schedule", *KEYS, "policy"]).any()
    assert a.groupby(["schedule", *KEYS]).size().eq(5).all()
    assert a[METRICS].apply(lambda x: x.between(0, 1.000001).all()).all()
    a = a.join(pairs[["grid859", "prior133"]], on=index)
    results = []
    for schedule, m in a.groupby("schedule"):
        prior = m[m.prior133]
        ref = read("campaign-scores" if schedule == "daily" else "opportunity-metrics")
        ref = ref[ref.model == ("trees" if schedule == "daily" else "gru")].rename(
            columns={"positives": "positive"}
        )

        def counts(x):
            return x.set_index(KEYS)[["n", "positive"]].sort_index().astype(int)

        pd.testing.assert_frame_equal(
            counts(ref), counts(prior[prior.policy == "joint"])
        )
        for scope, b in [("prior133", prior), ("grid859", m[m.grid859]), ("union", m)]:
            if schedule == "daily" and scope != "prior133":
                continue
            g = b.groupby("policy")
            stats = (
                g[[*METRICS, "rate"]]
                .mean()
                .join(g.size().rename("cells"))
                .join(g.n.sum().rename("observations"))
            )
            results.append(
                stats.join(check(stats, gate).add_prefix("gain_")).assign(
                    scope=scope, schedule=schedule
                )
            )
    result = pd.concat(results)
    result.to_csv(OUT / "wide-results.csv")
    print("gate passes", result.gain_passed.sum())
    orders = read("wide-orders")
    k = KEYS + ["size"]
    assert orders.groupby(k).size().eq(5).all()
    matched = orders[orders.groupby(k).complete.transform("min") == 1]
    assert (matched.stress <= matched.net + 1e-10).all()
    g = matched.groupby(["venue", "fold", "policy"])
    g[["net", "stress"]].mean().join(g[["trades", "depth"]].sum()).join(
        g.size().rename("cases")
    ).to_csv(OUT / "wide-execution.csv")
    print("matched", len(matched) // 5, "of", len(orders) // 5)


if __name__ == "__main__":
    run()
