"""Select on older weeks, evaluate later weeks, and stress missing outcomes."""
import numpy as np
import pandas as pd
from candle_study import OUT
s=pd.read_csv(OUT/'wide_summary.csv')
c=s.query("period=='early' and lag==1 and rule!='vol_only' and weeks>=12")
events=pd.read_csv(OUT/'wide_events.csv.gz',parse_dates=['t'])
cut=pd.Timestamp('2025-07-01',tz='UTC')
for i,row in c.copy().iterrows():
    sample=events[(events.clock==row.minutes)&(events.rule==row.rule)&(events.lag==1)&(events.t+pd.Timedelta(minutes=5*row.minutes)<cut)]
    weeks=(sample.ret-.008).groupby(sample.t.dt.strftime('%G-%V')).mean().dropna().sort_values()
    c.loc[i,'drop2']=weeks.iloc[:-2].mean()*10000
winners=c.sort_values('drop2',ascending=False).groupby('rule').head(1)
late=winners.merge(s.query("period=='late'"),on=['minutes','lag','rule'],suffixes=('_early','_late'))
d=events;d=d[d.t>=pd.Timestamp('2025-07-01',tz='UTC')]
for i,row in late.iterrows():
    g=d[(d.clock==row.minutes)&(d.lag==1)&(d.rule==row.rule)].copy()
    g['week']=g.t.dt.strftime('%G-%V');g['stress']=g.ret.fillna(-.10)-.013
    weeks=g.groupby('week').stress.mean()
    rng=np.random.default_rng(101);ci=np.quantile(rng.choice(weeks,(2000,len(weeks))).mean(axis=1),[.025,.975])*10000
    late.loc[i,'stress_lo_bp'],late.loc[i,'stress_hi_bp']=ci
    late.loc[i,'stress_worst_ex_market_bp']=min(g[g.symbol!=k].groupby('week').stress.mean().mean()*10000 for k in g.symbol.unique())
late.to_csv(OUT/'wide_selected.csv',index=False)
print(late[['minutes','rule','weeks_late','net_bp_late','matched_bp_late','drop2_late','stress_lo_bp','stress_hi_bp']].round(1).to_string(index=False))
