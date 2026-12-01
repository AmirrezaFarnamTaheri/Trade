"""Joint leg feasibility and marginal account capacity, on frozen receipt inputs."""
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent


def joint_legs():
    books = pd.read_csv(OUT / "arrival_books.csv.gz", parse_dates=["time"])
    index = ["time", "latency"]
    rows = []
    for size in (25, 250, 2500):
        def eligible(side):
            value = books[side] * books[side + "_qty"]
            return books.assign(ok=books.valid & (value >= size)).pivot(
                index=index, columns="symbol", values="ok"
            )

        ask, bid = eligible("ask"), eligible("bid")
        for left, right in combinations(ask.columns, 2):
            for buy, sell in ((left, right), (right, left)):
                a, b = ask[buy], bid[sell]
                together = (a & b).groupby(level="time").any()
                separate = a.groupby(level="time").any() & b.groupby(level="time").any()
                orphan = a.groupby(level="time").any() ^ b.groupby(level="time").any()
                first = (a & b).xs(0, level="latency")
                daily = together.groupby(together.index.date).mean()
                rows.append(dict(size=size, buy=buy, sell=sell, hours=len(first),
                                 immediate=first.mean(), synchronous=together.mean(),
                                 separate=separate.mean(), only_one=orphan.mean(),
                                 sync_ex_best2=daily.sort_values().iloc[:-2].mean()))
    return pd.DataFrame(rows)


def marginal_capacity():
    paths = pd.read_csv(OUT / "native_capacity_paths.csv", parse_dates=["date"])
    rows = []
    for (fee, capped), g in paths.groupby(["fee", "capped"]):
        nav = g.pivot(index="date", columns="capital", values="nav").sort_index()
        for small, large in ((1000, 10000), (10000, 100000), (1000, 100000)):
            # Same outside capital in both accounts. Unallocated cash earns zero.
            marginal = nav[large] - nav[small]
            initial = large - small
            weekly = marginal.resample("W-SUN").last().diff().dropna() / initial
            rows.append(dict(fee=fee, capped=capped, small=small, large=large,
                             incremental_pnl=marginal.iloc[-1]-initial,
                             incremental_ret_pct=100*(marginal.iloc[-1]/initial-1),
                             positive_weeks=(weekly>0).sum(), weeks=len(weekly),
                             weekly_ex_best2_bp=10000*weekly.sort_values().iloc[:-2].mean()))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    legs = joint_legs()
    legs.to_csv(OUT / "joint_leg_feasibility.csv", index=False)
    print(legs.groupby("size")[["immediate","synchronous","separate","only_one"]].mean())
    capital = marginal_capacity()
    capital.to_csv(OUT / "incremental_capacity.csv", index=False)
    print(capital.to_string(index=False))
