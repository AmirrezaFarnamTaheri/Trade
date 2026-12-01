"""Test a level, a sign change, a persistent shift, and spread/flow interactions."""
import numpy as np
import pandas as pd
from candle_study import OUT
x=pd.read_csv(OUT/'flow/observations.csv.gz').sort_values(['h','symbol','time'])
rows=[]
for (h,sym),g in x.groupby(['h','symbol']):
    contiguous=g.time.diff().eq(60);prev=g.imbalance.shift()
    flags={'imbalance_level':g.imbalance>.90,'imbalance_flip':contiguous&(prev<-.50)&(g.imbalance>.50),
           'compress_and_flip':contiguous&(g.spread<g.spread.shift()*.6)&(g.imbalance>prev+.5),
           'sustained_flow':contiguous&contiguous.shift(fill_value=False)&g.flow.eq(1)&g.flow.shift().eq(1)&g.flow.shift(2).eq(1),
           'replenish_in_narrow_book':g.replenish.eq(1)&(g.spread<10),
           'trade_burst':contiguous&(g.trades>=8)&(g.trades>3*g.trades.shift().clip(lower=1))}
    for name,flag in flags.items():
        last=-np.inf
        for r in g[flag].itertuples():
            if r.time-last<h+12:continue
            last=r.time
            rows.append(dict(h=h,symbol=sym,rule=name,time=r.time,day=r.day,outcome=r.outcome,mid_bp=r.mid,net_bp=r.net,capacity=r.top_capacity))
events=pd.DataFrame(rows);events.to_csv(OUT/'final_micro_events.csv',index=False)
stats=[]
for key,g in events.groupby(['h','rule']):
    for period,grp in [('early',g[g.day<'2026-11-14']),('late',g[g.day>='2026-11-14'])]:
        observed=grp.dropna(subset=['net_bp'])
        stats.append(dict(h=key[0],rule=key[1],period=period,attempts=len(grp),observed=len(observed),days=observed.day.nunique(),
            mid_hit=(observed.mid_bp>0).mean(),net_hit=(observed.net_bp>0).mean(),mean_net_bp=observed.net_bp.mean(),sized100=(observed.capacity>=100).sum()))
pd.DataFrame(stats).to_csv(OUT/'final_micro_trials.csv',index=False)
