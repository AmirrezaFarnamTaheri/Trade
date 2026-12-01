import numpy as np
import pandas as pd
from candle_study import OUT
d=pd.read_csv(OUT/'child_orders.csv.gz',parse_dates=['date'])
d['week']=d.date.dt.strftime('%G-%V')
rows=[]
for scale,g in d.groupby('scale'):
    g=g[g.arm.isin(['liquid4','open','six_hourly','random4'])]
    k=['date','symbol','side','week','notional']
    a=g.pivot(index=k,columns='arm',values='zero_penalty_bp').reset_index()
    for control in ['open','random4']:
        a['gain']=a[control]-a.liquid4
        def weekly(z):
            return (z.gain*z.notional).groupby(z.week).sum()/z.notional.groupby(z.week).sum()
        for label,sub in [('all',a),('buy',a[a.side=='BUY']),('sell',a[a.side=='SELL'])]+[('ex_'+s,a[a.symbol!=s]) for s in sorted(a.symbol.unique())]:
            w=weekly(sub)
            rows.append(dict(scale=scale,control=control,sample=label,orders=len(sub),weeks=len(w),mean_bp=w.mean(),drop2=w.sort_values().iloc[:-2].mean()))
s=pd.DataFrame(rows);s.to_csv(OUT/'child_market_deletions.csv',index=False)
print(s.query("scale==1 and control=='open'").sort_values('mean_bp').head(5).round(1).to_string(index=False))
