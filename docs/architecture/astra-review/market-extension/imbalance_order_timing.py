"""Paired immediate versus delayed paper orders with a common missing-fill charge."""
from pathlib import Path
import numpy as np
import pandas as pd

out = Path(__file__).resolve().parent
books = pd.read_csv(out / "arrival_books.csv.gz", parse_dates=["time"])
keys = ["symbol", "time"]
start = books.query("latency==0 and valid").set_index(keys)
rows = []
for latency in (10, 60):
    end = books[books.latency.eq(latency) & books.valid].set_index(keys)
    grid = start.join(end, how="left", rsuffix="_later").reset_index()
    for side, sign in (("ask", 1), ("bid", -1)):
        opposite = "bid" if side == "ask" else "ask"
        ratio = grid[side+"_qty"] / grid[opposite+"_qty"]
        for threshold in (2, 5):
            for name, mask in (("thick", ratio >= threshold), ("thin", ratio <= 1/threshold)):
                for size in (25, 250):
                    g = grid[mask & (grid[side]*grid[side+"_qty"] >= size)].copy()
                    qty = size/g[side]
                    feasible = g[side+"_qty_later"] >= qty
                    savings = sign*10000*(1-g[side+"_later"]/g[side])
                    for penalty in (0, 16, 40):
                        value = savings.where(feasible, -penalty)
                        daily = value.groupby(g.time.dt.date).mean()
                        rows.append(dict(latency=latency,side=side,depth=name,threshold=threshold,
                                         size=size,miss_bp=penalty,tickets=len(g),completed=feasible.sum(),
                                         days=len(daily),saving_bp=daily.mean(),
                                         ex_top2=daily.sort_values().iloc[:-2].mean()))
result = pd.DataFrame(rows)
result.to_csv(out / "imbalance_order_timing.csv",index=False)
print(result.groupby("miss_bp").saving_bp.agg(["min","median","max"]))
print(result.query("miss_bp==40").nlargest(3,"saving_bp").to_string(index=False))
