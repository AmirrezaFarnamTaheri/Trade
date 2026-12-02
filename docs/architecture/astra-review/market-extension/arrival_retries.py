"""Conditional retry of an unfilled ticket. Accept once only when full size is displayed."""
import numpy as np
import pandas as pd
from candle_study import OUT
d=pd.read_csv(OUT/'arrival_books.csv.gz',parse_dates=['time'])
rows=[]
for side in ['ask','bid']:
    for size in (25,250,2500,25000):
        eligible=d.valid & ((d[side]*d[side+'_qty'])>=size)
        p=d.assign(ok=eligible).pivot(index=['symbol','time'],columns='latency',values='ok')
        immediate=p[0]
        late=p.any(axis=1)&~immediate
        groups=p.index.get_level_values('time').date
        for subset in ['all','BTCUSDT','ETHUSDT','XAUTUSDT','other']:
            symbols=p.index.get_level_values('symbol')
            keep=np.ones(len(p),dtype=bool) if subset=='all' else (~symbols.isin(['BTCUSDT','ETHUSDT','XAUTUSDT']) if subset=='other' else symbols==subset)
            daily=late[keep].groupby(groups[keep]).mean()
            ci=np.quantile(np.random.default_rng(925).choice(daily,(5000,len(daily))).mean(axis=1),[.025,.975])
            rows.append(dict(side=side,size=size,subset=subset,tickets=int(keep.sum()),immediate=immediate[keep].mean(),by60=p.any(axis=1)[keep].mean(),extra=late[keep].sum(),
                             day_boot_lo=ci[0],day_boot_hi=ci[1],gain_ex_top2=daily.sort_values().iloc[:-2].mean()))
s=pd.DataFrame(rows);s.to_csv(OUT/'arrival_retries.csv',index=False)
print(s.query("subset=='all'").round(3).to_string(index=False))
