"""Test whether extreme displayed imbalance predicts a tradable next-minute move."""
from pathlib import Path
import numpy as np
import pandas as pd

out = Path(__file__).resolve().parent
books = pd.read_csv(out / "arrival_books.csv.gz", parse_dates=["time"])
keys = ["symbol", "time"]
start = books.query("latency==0 and valid").set_index(keys)
end = books.query("latency==60 and valid").set_index(keys)
g = start.join(end, how="left", rsuffix="_exit").reset_index()
ratio = g.bid_qty / g.ask_qty
rows = []
for threshold in (2, 5, 10):
    for direction in ("long", "short"):
        signals = ratio >= threshold if direction == "long" else ratio <= 1/threshold
        for size in (25, 250):
            entry, exit_side = ("ask","bid") if direction == "long" else ("bid","ask")
            scheduled = g[signals & (g[entry]*g[entry+"_qty"] >= size)].copy()
            qty = size / scheduled[entry]
            complete = scheduled[exit_side+"_qty_exit"] >= qty
            move = scheduled[exit_side+"_exit"] / scheduled[entry] - 1
            gross = 10000 * move * (1 if direction == "long" else -1)
            for fee in (16,40):
                cost = fee*(1+scheduled[exit_side+"_exit"]/scheduled[entry])
                net = (gross-cost)[complete]
                daily = net.groupby(scheduled.loc[complete,"time"].dt.date).mean()
                rows.append(dict(threshold=threshold,direction=direction,size=size,fee=fee,
                                 entries=len(scheduled),exits=len(net),days=len(daily),
                                 net_day_mean_bp=daily.mean(),win_rate=(net>0).mean(),
                                 ex_best2_bp=daily.sort_values().iloc[:-2].mean(),
                                 unresolved=len(scheduled)-len(net)))
pd.DataFrame(rows).to_csv(out / "imbalance_minute.csv",index=False)
