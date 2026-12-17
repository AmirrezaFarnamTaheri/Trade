"""Paired support checks, attainable accuracy at fixed alert counts, and execution evidence."""

import hashlib
import json
from pathlib import Path

import pandas as pd
from frontier_gate import freeze
from lift_gate import KEYS, METRICS, OUT, check, read

FOLDS = (180, 240, 300)


def merge(kind):
    return pd.concat(
        [read(f"frontier-{kind}-{fold}") for fold in FOLDS], ignore_index=True
    )


def audit():
    gate = read("frontier-benchmarks")
    pd.testing.assert_frame_equal(gate, freeze())
    scores = merge("scores")
    assert scores.groupby(["schedule", *KEYS]).size().eq(16).all()
    assert not scores.duplicated(["schedule", *KEYS, "policy"]).any()
    assert (
        scores.groupby(["schedule", *KEYS])[["positive", "n"]]
        .nunique()
        .eq(1)
        .all()
        .all()
    )
    assert scores[METRICS].apply(lambda a: a.between(0, 1.00000001).all()).all()
    assert (scores.tp <= scores.positive).all() and (scores.tp <= scores.alerts).all()
    scores["prevalence"] = scores.positive / scores.n
    scores["count_ceiling"] = 1 - (scores.positive - scores.alerts).abs() / scores.n
    assert (scores.accuracy <= scores.count_ceiling + 1e-10).all()
    rows = []
    for schedule, z in scores.groupby("schedule"):
        ref = read("campaign-scores" if schedule == "daily" else "opportunity-metrics")
        ref = ref[ref.model == ("trees" if schedule == "daily" else "gru")].rename(
            columns={"positives": "positive"}
        )

        def counts(x):
            return x.set_index(KEYS)[["n", "positive"]].sort_index().astype(int)

        pd.testing.assert_frame_equal(
            counts(ref), counts(z[z.policy == "compact_half"])
        )
        assert len(ref) == 14019
        print(schedule, len(ref), ref.n.sum(), flush=True)
        agg = z.groupby("policy")[
            [*METRICS, "prevalence", "rate", "count_ceiling"]
        ].mean()
        rows.append(
            agg.join(check(agg, gate).add_prefix("gain_")).assign(schedule=schedule)
        )
    result = pd.concat(rows)
    result.to_csv(OUT / "frontier-results.csv")
    print("qualified", result.gain_passed.sum(), flush=True)
    full = scores[scores.schedule == "full"]
    for fields, name in [
        (["venue", "fold"], "fold"),
        (["venue", "clock", "horizon"], "horizon"),
        (["venue", "symbol"], "market"),
    ]:
        g = full.groupby([*fields, "policy"])
        g[[*METRICS, "prevalence", "rate", "count_ceiling"]].mean().join(
            g.size().rename("cells")
        ).to_csv(OUT / f"frontier-{name}.csv")
    q = merge("quality")
    assert not q.duplicated(KEYS).any() and len(q) == 14019
    assert q.scored.sum() == 5567136
    q["unresolved"] = q.origins - q.scored
    assert (q.unresolved >= 0).all()
    assert q[q.fold < 300].micro_n.sum() == 0
    q.groupby(["venue", "fold"]).sum(numeric_only=True).drop(
        columns=["clock", "horizon"]
    ).to_csv(OUT / "frontier-coverage.csv")
    # Compare probability errors on the same cells. Hold out markets without direct training.
    excluded = set(read("eight-coverage").query("status=='no_hourly'").symbol)
    half = full[full.policy.str.endswith("_half")].copy()
    half["transfer"] = (half.venue == "nobitex") & half.symbol.isin(excluded)
    half.groupby(["venue", "transfer", "policy"])[METRICS].mean().to_csv(
        OUT / "frontier-transfer.csv"
    )
    e = merge("orders")
    k = KEYS + ["size"]
    assert e.groupby(k).size().eq(8).all() and not e.duplicated([*k, "policy"]).any()
    e["matched"] = e.groupby(k).complete.transform("min")
    assert e.complete.astype(bool).eq(e.net.notna()).all()
    e.groupby(["venue", "size", "policy"])[["complete", "matched"]].agg(
        ["size", "sum"]
    ).to_csv(OUT / "frontier-missing.csv")
    m = e[e.matched == 1]
    assert (m.stress <= m.net + 1e-10).all()
    print("matched", len(m) // 8, "of", len(e) // 8)
    for fields, name in [
        (["venue", "fold", "policy"], "execution"),
        (["venue", "size", "policy"], "sizes"),
    ]:
        g = m.groupby(fields)
        g[["net", "stress"]].mean().join(g[["trades", "depth"]].sum()).join(
            g.size().rename("scenarios")
        ).to_csv(OUT / f"frontier-{name}.csv")


def manifest():
    folder = OUT.parents[1] / "data/research/opportunity/campaign"
    root = folder / "frontier"
    scripts = Path(__file__).parent
    files = [
        *root.glob("encoder-*.pt"),
        *root.glob("cut-*.npz"),
        folder / "development.npz",
        *scripts.glob("frontier_*.py"),
        *[
            scripts / f"{k}.py"
            for k in (
                "campaign",
                "lift_predict",
                "lift_replay",
                "opportunity_study",
                "loss_replay",
                "campaign_replay",
            )
        ],
        *[
            OUT / name
            for name in (
                "frontier-benchmarks.csv",
                "frontier-protocol.md",
                "frontier-micro.csv",
                "opportunity-coverage.csv",
            )
        ],
    ]
    assert (
        len(list(root.glob("encoder-*.pt"))) == len(list(root.glob("cut-*.npz"))) == 3
    )
    files.append(root / "forward.npz")
    hashes = {}
    for path in files:
        with path.open("rb") as f:
            hashes[path.name] = hashlib.file_digest(f, "sha256").hexdigest()
    (OUT / "frontier-freeze.json").write_text(
        json.dumps(hashes, indent=2, sort_keys=True)
    )


if __name__ == "__main__":
    audit()
    manifest()
