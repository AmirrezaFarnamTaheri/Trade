"""Conditional weekly event studies on frozen wide-study receipts."""
import numpy as np
import pandas as pd
from candle_study import OUT

d = pd.read_csv(OUT / "wide_events.csv.gz", parse_dates=["t"]).query("lag == 1").copy()
members = pd.read_csv(OUT / "v3_members.csv")
d["month"] = d.t.dt.strftime("%Y-%m")
d = d.merge(members, on=["symbol", "month"], validate="many_to_one")
d["week"] = d.t.dt.strftime("%G-%V")
split = pd.Timestamp("2025-07-01", tz="UTC")
d["period"] = np.where(d.t >= split, "late", "early")
d = d[(d.t >= split) | (d.t + pd.to_timedelta(5*d.clock, unit="min") < split)].copy()
d["net"] = d.ret.fillna(-.10) - .008
d["class"] = "other"
for label, names in {
    "meme": "DOGE SHIB PEPE FLOKI DOGS",
    "stable": "USDC",
    "metals": "PAXG XAUT SLVON",
    "btc_eth": "BTC ETH",
}.items():
    d.loc[d.symbol.isin([n+"USDT" for n in names.split()]), "class"] = label
d["liquidity_rank"] = np.where(d["rank"] <= 10, "top10", "outside_top10")
rows = []
for dimension in ["class", "liquidity_rank", "symbol"]:
    for limit in [None, 60, 240, 720]:
        frame = d if limit is None else d[d.clock <= limit].assign(clock=-limit)
        for keys, g in frame.groupby([dimension, "clock", "rule", "period"]):
            # Give each clock and then each week equal weight in pooled results.
            w = g.groupby(["week",d.loc[g.index,"clock"]]).net.mean().groupby(level=0).mean()
            rows.append((dimension,*keys,len(g),g.ret.isna().sum(),len(w),w.mean()*10000,
                         w.sort_values().iloc[:-2].mean()*10000,(w>0).mean()))
s = pd.DataFrame(rows, columns="dimension group clock rule period events missing weeks bp drop2 hit".split())
s.to_csv(OUT / "conditional_cells.csv",index=False)
idx = ["dimension","group","clock","rule"]
p = s.query("period=='early'").merge(s.query("period=='late'"),on=idx,suffixes=("_early","_late"))
c = p.query("weeks_early>=12 and drop2_early>50")
print("observed cells",len(s),"early candidates with later observations",len(c))
surv = c.query("weeks_late>=12 and drop2_late>50").sort_values("drop2_late",ascending=False)
print(surv[idx+["weeks_early","weeks_late","bp_late","drop2_late"]].head(12).to_string(index=False))
print(s.query("group=='stable'")[["clock","weeks","events","bp"]].describe().round(1))
