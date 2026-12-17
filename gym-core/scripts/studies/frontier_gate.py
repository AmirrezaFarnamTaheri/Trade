from lift_gate import METRICS, OUT, read


def freeze():
    gate = read("lift-benchmarks").query("scope=='strict'").copy()
    new = read("lift-results").query("gate=='strict'")
    for name in METRICS:
        i = gate.index[gate.metric == name][0]
        low = name == "brier"
        winner = new.loc[new[name].idxmin() if low else new[name].idxmax()]
        if (
            winner[name] < gate.at[i, "record"]
            if low
            else winner[name] > gate.at[i, "record"]
        ):
            gate.loc[i, ["record", "target", "holder"]] = [
                winner[name],
                winner[name] * (0.5 if low else 1.5),
                "lift_" + winner.schedule + "_" + winner.policy,
            ]
    return gate.reset_index(drop=True)


if __name__ == "__main__":
    table = freeze()
    table.to_csv(OUT / "frontier-benchmarks.csv", index=False)
    print(table.to_string(index=False))
