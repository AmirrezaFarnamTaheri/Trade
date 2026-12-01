import pandas as pd
import numpy as np
from candle_study import OUT

files=list(OUT.glob('residual*paths.csv'))
rows=[]
for f in files:
    d=pd.read_csv(f,parse_dates=['date'])
    for (capital,fee),g in d.groupby(['capital','fee']):
        n=g.pivot(index='date',columns='arm',values='nav').sort_index()
        daily=np.log(n/n.shift()).fillna(np.log(n.iloc[0]/capital))
        w=daily.groupby(n.index.tz_localize(None).to_period('W')).sum()
        split=dict(zip(np.random.default_rng(427).permutation(w.index),np.resize(['train','train','validation','test'],len(w))))
        for arm in ['six_hourly','all_hours']:
            for key in ['all','train','validation','test']:
                p=w[arm]-w.open
                if key!='all':p=p[p.index.map(split)==key]
                ci=np.quantile(np.random.default_rng(735).choice(p,(5000,len(p))).mean(axis=1),[.025,.975])
                rows.append(dict(source=f.name,capital=capital,fee=fee,arm=arm,split=key,weekly_bp=10000*p.mean(),drop2_bp=10000*p.sort_values().iloc[:-2].mean(),lo=10000*ci[0],hi=10000*ci[1]))
pd.DataFrame(rows).to_csv(OUT/'residual_weekly.csv',index=False)
r=pd.read_csv(OUT/'native_capacity_resets.csv').pivot(index=['window','fee'],columns='capital',values='ret')
print(r.groupby('fee').apply(lambda g:(g[1000]>g[100000]).sum()))
print(pd.DataFrame(rows).query("capital==100000 and fee==40 and arm=='six_hourly'").round(1))
