from lift_gate import METRICS, OUT, read


def records():
    g = read("frontier-benchmarks")
    a = read("frontier-results")
    for metric in METRICS:
        low = metric == "brier"
        w = a.loc[a[metric].idxmin() if low else a[metric].idxmax()]
        i = g.index[g.metric == metric][0]
        if w[metric] < g.at[i, "record"] if low else w[metric] > g.at[i, "record"]:
            g.loc[i, ["record", "target", "holder"]] = [
                w[metric],
                w[metric] * (0.5 if low else 1.5),
                "frontier_" + w.schedule + "_" + w.policy,
            ]
    return g


if __name__ == "__main__":
    g = records()
    g.to_csv(OUT / "online-benchmarks.csv", index=False)
    print(g.to_string(index=False))
