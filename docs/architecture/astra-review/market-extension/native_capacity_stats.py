"""Calendar horizon returns and paired week attribution for native capacity."""
import numpy as np
import pandas as pd
from candle_study import OUT
paths=pd.read_csv(OUT/'native_capacity_paths.csv',parse_dates=['date'])
rows=[]
for (fee,capital),g in paths.groupby(['fee','capital']):
    nav=g.pivot(index='date',columns='capped',values='nav').sort_index()
    for name,offset in [('week',pd.DateOffset(days=7)),('month',pd.DateOffset(months=1)),('quarter',pd.DateOffset(months=3)),('year',pd.DateOffset(years=1))]:
        a=nav[True]
        v=[100*(a[t+offset]/x-1) for t,x in a.items() if t+offset in a.index]
        rows.append(dict(fee=fee,capital=capital,horizon=name,n=len(v),median=np.median(v),p10=np.quantile(v,.1),p90=np.quantile(v,.9)))
pd.DataFrame(rows).to_csv(OUT/'native_capacity_horizons.csv',index=False)
daily=paths.set_index(['date','fee','capital','capped']).nav.unstack(['fee','capital','capped']).sort_index()
d=np.log(daily).diff().dropna()
w=d.groupby(d.index.to_period('W-SUN')).sum()
labels=dict(zip(np.random.default_rng(427).permutation(w.index),np.resize(['train','train','validation','test'],len(w))))
rows=[]
for fee in (16,40):
    # Difference of differences controls for the fixed minimum order size.
    penalty=(w[fee,100000,True]-w[fee,100000,False])-(w[fee,1000,True]-w[fee,1000,False])
    for split in ['all','train','validation','test']:
        x=penalty if split=='all' else penalty[penalty.index.map(labels)==split]
        ci=np.quantile(np.random.default_rng(824).choice(x,(5000,len(x))).mean(axis=1),[.025,.975])
        rows.append(dict(fee=fee,split=split,weeks=len(x),weekly_log_bp=x.mean()*10000,
                         drop_two_worst=x.sort_values().iloc[2:].mean()*10000,lo=ci[0]*10000,hi=ci[1]*10000))
pd.DataFrame(rows).to_csv(OUT/'native_capacity_clusters.csv',index=False)
print(pd.DataFrame(rows).round(2))
