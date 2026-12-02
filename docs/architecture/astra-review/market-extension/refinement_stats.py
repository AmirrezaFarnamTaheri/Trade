"""Paired window, downside, and random-week falsification of conditional sizing."""
import numpy as np
import pandas as pd
from candle_study import OUT

d=pd.read_csv(OUT/'refinement_resets.csv')
p=d.pivot(index='window',columns='arm',values='ret')
dd=d.pivot(index='window',columns='arm',values='dd')
rows=[]
for arm in p.columns.drop('six_hourly'):
    difference=p[arm]-p.six_hourly
    for name,mask in [('all',p.six_hourly.notna()),('negative',p.six_hourly<0),('positive',p.six_hourly>0)]:
        x=difference[mask]
        rows.append(dict(arm=arm,group=name,n=len(x),wins=sum(x>0),mean=x.mean(),median=x.median(),
                         dd_reduced=sum(dd[arm][mask]<dd.six_hourly[mask]),worst=x.min(),best=x.max()))
pd.DataFrame(rows).to_csv(OUT/'refinement_window_effects.csv',index=False)
d=pd.read_csv(OUT/'refinement_continuous_nav.csv',parse_dates=['date'])
rows=[]
for (capital,fee),g in d.groupby(['capital','fee']):
    n=g.pivot(index='date',columns='arm',values='nav').sort_index()
    daily=np.log(n/n.shift()).fillna(np.log(n.iloc[0]/capital))
    w=daily.groupby(n.index.to_period('W')).sum()
    split=dict(zip(np.random.default_rng(427).permutation(w.index),np.resize(['train','train','validation','test'],len(w))))
    for arm in w.columns.drop('six_hourly'):
        for sample in ['all','train','validation','test']:
            x=w[arm]-w.six_hourly
            if sample!='all':x=x[x.index.map(split)==sample]
            ci=np.quantile(np.random.default_rng(824).choice(x,(5000,len(x))).mean(axis=1),[.025,.975])*10000
            rows.append(dict(capital=capital,fee=fee,arm=arm,sample=sample,weekly_bp=x.mean()*10000,
                             drop_two_best=x.sort_values().iloc[:-2].mean()*10000,lo=ci[0],hi=ci[1]))
pd.DataFrame(rows).to_csv(OUT/'refinement_weekly.csv',index=False)
