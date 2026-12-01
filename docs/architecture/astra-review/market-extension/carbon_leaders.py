"""Test low-breadth leadership as a forward ranking signal, before changing risk limits."""
import pandas as pd
from candle_study import OUT
d=pd.read_csv(OUT/'decision_trace.csv')
x=d[(d.symbol!='XAUTUSDT')&d.s1.notna()].copy()
periods=[]
for date,g in x.groupby('date'):
    if len(g)<10 or g.breadth.iloc[0]>=.5:continue
    leader=g.loc[g.s1.idxmax()]
    if g.next_7d_pct.isna().any():continue
    periods.append(dict(date=date,leader=leader.symbol,dispersion=leader.s1-g.s1.median(),
                        forward=leader.next_7d_pct,peer=g.next_7d_pct.median()))
p=pd.DataFrame(periods).sort_values('date')
p['past_cutoff']=p.dispersion.shift().rolling(40,min_periods=20).quantile(.75)
p['high']=p.dispersion>p.past_cutoff;p['lift']=p.forward-p.peer
p.to_csv(OUT/'carbon_leaders.csv',index=False)
print(p.dropna().groupby('high')[['forward','lift']].agg(['count','mean','median']))
