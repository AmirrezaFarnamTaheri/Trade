"""Verify identical support and report all gates, including failed comparisons."""

import pandas as pd
from lift_gate import KEYS, METRICS, OUT, check, read, records

FOLDS = (180, 240, 300)


def audit_scores():
    gate = read("lift-benchmarks")
    pd.testing.assert_frame_equal(gate, records(), check_exact=False)
    score = pd.concat([read(f"lift-scores-{k}") for k in FOLDS], ignore_index=True)
    assert not score.duplicated(["schedule", *KEYS, "policy"]).any()
    assert score[METRICS].apply(lambda x: x.between(0, 1.00000001).all()).all()
    assert (score.tp <= score.positive).all() and (score.tp <= score.alerts).all()
    assert score.groupby(["schedule", *KEYS]).size().eq(16).all()
    assert (
        score.groupby(["schedule", *KEYS])[["n", "positive"]]
        .nunique()
        .eq(1)
        .all()
        .all()
    )
    score["oracle_accuracy"] = 1 - (score.positive - score.alerts).abs() / score.n
    score["prevalence"] = score.positive / score.n
    outputs = []
    for schedule, df in score.groupby("schedule"):
        prev = read("campaign-scores" if schedule == "daily" else "opportunity-metrics")
        ref = prev[prev.model == ("trees" if schedule == "daily" else "gru")].rename(
            columns={"positives": "positive"}
        )

        def counts(frame):
            return frame.set_index(KEYS)[["n", "positive"]].sort_index().astype(int)

        pd.testing.assert_frame_equal(counts(df[df.policy == "bce_q80"]), counts(ref))
        assert len(ref) == 14019
        print(schedule, len(ref), ref.n.sum(), flush=True)
        for group in [
            ["policy"],
            ["venue", "fold", "policy"],
            ["venue", "clock", "horizon", "policy"],
        ]:
            agg = df.groupby(group)[
                [*METRICS, "rate", "prevalence", "oracle_accuracy"]
            ].mean()
            if len(group) > 1:
                agg.to_csv(OUT / f"lift-{schedule}-{group[1]}.csv")
                continue
            for scope in (schedule, "strict"):
                gains = check(agg, gate[gate.scope == scope])
                outputs.append(
                    agg.join(gains.add_prefix("gain_")).assign(
                        schedule=schedule, gate=scope
                    )
                )
    out = pd.concat(outputs)
    out.to_csv(OUT / "lift-results.csv")
    print("qualified", out.gain_passed.sum())


def audit_costs():
    e = pd.concat([read(f"lift-orders-{k}") for k in FOLDS], ignore_index=True)
    keys = KEYS + ["size"]
    assert not e.duplicated(keys + ["policy"]).any()
    assert e.groupby(keys).size().eq(18).all()
    assert (e.complete.astype(bool) == e.net.notna()).all()
    e["matched"] = e.groupby(keys).complete.transform("min")
    e.groupby(["venue", "size", "policy"])[["complete", "matched"]].agg(
        ["size", "sum"]
    ).to_csv(OUT / "lift-missing.csv")
    m = e[e.matched == 1]
    assert (m.stress <= m.net + 1e-10).all()
    for fields, name in [
        (["venue", "fold", "policy"], "execution"),
        (["venue", "size", "policy"], "sizes"),
    ]:
        g = m.groupby(fields)
        g[["net", "stress"]].mean().join(g[["trades", "depth"]].sum()).join(
            g.size().rename("scenarios")
        ).to_csv(OUT / f"lift-{name}.csv")
    print("matched scenarios", len(m) // 18, "of", len(e) // 18)


if __name__ == "__main__":
    audit_scores()
    audit_costs()
