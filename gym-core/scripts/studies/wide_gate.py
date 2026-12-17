from lift_gate import METRICS, OUT, read
from online_gate import records


def limits():
    g = records()
    a = read("online-results")
    for k in METRICS:
        i = g.index[g.metric == k][0]
        low = k == "brier"
        w = a.loc[a[k].idxmin() if low else a[k].idxmax()]
        if w[k] < g.at[i, "record"] if low else w[k] > g.at[i, "record"]:
            g.loc[i, ["record", "target", "holder"]] = [
                w[k],
                w[k] * (0.5 if low else 1.5),
                "online_" + w.schedule + "_" + w.policy,
            ]
    return g


if __name__ == "__main__":
    g = limits()
    g.to_csv(OUT / "wide-gate.csv", index=False)
    print(g.to_string(index=False))
