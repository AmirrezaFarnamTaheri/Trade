"""Liquid quote outliers versus same-hour other eligible symbols and inverted direction."""
from pathlib import Path
import numpy as np
import pandas as pd

out = Path(__file__).resolve().parent
books = pd.read_csv(out / "arrival_books.csv.gz", parse_dates=["time"])
raw = books[books.valid].set_index(["symbol","time","latency"])
signal = raw.xs(0,level="latency").copy()
entry = raw.xs(10,level="latency")
mid = ((signal.bid+signal.ask)/2).unstack("symbol")
rows = []
for lookback in (1, 4, 12):
    past = mid.copy()
    past.index += pd.Timedelta(hours=lookback)
    moves = (mid/past-1).reindex(mid.index)
    residual = moves.sub(moves.median(axis=1),axis=0).where(moves.count(axis=1)>=5,axis=0)
    feature = residual.stack().rename("shock").reorder_levels(["symbol","time"])
    for horizon in (1, 4, 12, 24):
        future = signal.reset_index()
        future.time -= pd.Timedelta(hours=horizon)
        frame = feature.to_frame().join(entry).join(future.set_index(["symbol","time"]),rsuffix="_end")
        for direction in ("long","short"):
            first,last = ("ask","bid") if direction=="long" else ("bid","ask")
            qty = 25/frame[first]
            valid_entry = qty <= frame[first+"_qty"]
            feasible = qty <= frame[last+"_qty_end"]
            ratio = frame[last+"_end"]/frame[first]
            net = (ratio-1)*(10000 if direction=="long" else -10000)-16*(1+ratio)
            net = net.where(feasible)
            for cutoff in (.01,.025):
                for sign in (-1,1):
                    hit = valid_entry & (sign*frame.shock>=cutoff)
                    other = net[valid_entry & ~hit].groupby(level="time").median()
                    picked = net[hit].reset_index(name="net")
                    picked["matched"] = picked.net-picked.time.map(other)
                    byday = picked.groupby(picked.time.dt.date).agg({"net":"mean","matched":"mean"})
                    rows.append(dict(lookback=lookback,horizon=horizon,direction=direction,
                                     sign=sign,cutoff=cutoff,entries=len(picked),closed=picked.net.count(),
                                     paired=picked.matched.count(),days=byday.net.count(),net_bp=byday.net.mean(),
                                     peer_excess_bp=byday.matched.mean(),ex_best2_bp=byday.net.dropna().sort_values().iloc[:-2].mean()))
d = pd.DataFrame(rows)
d.to_csv(out/"quote_relative_shocks.csv",index=False)
for n in (1,10):
    g=d[(d.days>=n)&(d.closed>=n)]
    print(n,len(g),sum(g.net_bp>0),sum((g.net_bp>0)&(g.ex_best2_bp>0)&(g.peer_excess_bp>0)))
print(d[d.days>=10].nlargest(3,"net_bp").to_string(index=False))
