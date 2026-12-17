"""Audit timing, common support and the higher historical record."""

import pandas as pd
from lift_gate import KEYS, METRICS, OUT, check, read
from online_gate import records


def run():
    gate = read("online-benchmarks")
    pd.testing.assert_frame_equal(gate, records())
    t = read("online-updates")
    assert t.day.tolist() == list(range(180, 360, 15))
    assert (t.latest_outcome_hour < 24 * t.day).all()
    scores = read("online-scores")
    assert set(scores.schedule) == {"full", "daily"}
    assert not scores.duplicated(["schedule", *KEYS, "policy"]).any()
    assert scores.groupby(["schedule", *KEYS]).size().eq(12).all()
    assert (
        scores.groupby(["schedule", *KEYS])[["n", "positive"]]
        .nunique()
        .eq(1)
        .all()
        .all()
    )
    assert scores[METRICS].apply(lambda x: x.between(0, 1.00000001).all()).all()
    rows = []
    for schedule, z in scores.groupby("schedule"):
        baseline = read(
            "campaign-scores" if schedule == "daily" else "opportunity-metrics"
        )
        ref = baseline[
            baseline.model == ("trees" if schedule == "daily" else "gru")
        ].rename(columns={"positives": "positive"})

        def counts(x):
            return x.set_index(KEYS)[["n", "positive"]].sort_index().astype(int)

        pd.testing.assert_frame_equal(counts(ref), counts(z[z.policy == "blend_35"]))
        assert len(ref) == 14019
        print(schedule, len(ref), ref.n.sum())
        agg = z.groupby("policy")[[*METRICS, "rate"]].mean()
        rows.append(
            agg.join(check(agg, gate).add_prefix("gain_")).assign(schedule=schedule)
        )
    result = pd.concat(rows)
    result.to_csv(OUT / "online-results.csv")
    print("qualified", result.gain_passed.sum())
    full = scores[scores.schedule == "full"]
    for fields, name in [
        (["venue", "fold"], "fold"),
        (["venue", "clock", "horizon"], "horizon"),
        (["venue", "symbol"], "market"),
    ]:
        g = full.groupby([*fields, "policy"])
        g[[*METRICS, "rate"]].mean().join(g.size().rename("cells")).to_csv(
            OUT / f"online-{name}.csv"
        )
    e = read("online-orders")
    k = KEYS + ["size"]
    assert e.groupby(k).size().eq(6).all() and not e.duplicated([*k, "policy"]).any()
    e["matched"] = e.groupby(k).complete.transform("min")
    assert e.complete.astype(bool).eq(e.net.notna()).all()
    m = e[e.matched == 1]
    assert (m.stress <= m.net + 1e-10).all()
    print("matched", len(m) // 6, "of", len(e) // 6)
    for fields, name in [
        (["venue", "fold", "policy"], "execution"),
        (["venue", "size", "policy"], "sizes"),
    ]:
        g = m.groupby(fields)
        g[["net", "stress"]].mean().join(g[["trades", "depth"]].sum()).join(
            g.size().rename("scenarios")
        ).to_csv(OUT / f"online-{name}.csv")


if __name__ == "__main__":
    run()
