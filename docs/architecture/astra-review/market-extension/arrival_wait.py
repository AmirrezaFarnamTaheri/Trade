"""Cost and completion of waiting once on unusually costly arrivals."""
import numpy as np
import pandas as pd
from candle_study import OUT
d=pd.read_csv(OUT/'arrival_books.csv.gz',parse_dates=['time'])
d['spread']=20000*(d.ask-d.bid)/(d.ask+d.bid)
d['mid']=(d.bid+d.ask)/2
idx=['symbol','time']
arrival=d[d.latency==0].set_index(idx)
rows=[]
for seconds in [10,60]:
    later=d[d.latency==seconds].set_index(idx)
    for side,sign in [('ask',1),('bid',-1)]:
        for size in [25,250,2500]:
            feasible=arrival.valid&(arrival[side]*arrival[side+'_qty']>=size)
            # Completed quotes at the arrival price versus an immediate-or-cancel order later.
            for threshold in [0,35,80]:
                mask=feasible&(arrival.spread>=threshold)
                fill=later.valid&(later[side]*later[side+'_qty']>=size)
                gain=sign*(arrival[side]-later[side])/arrival.mid*10000
                idx2=mask[mask].index
                for miss in [0,40,100]:
                    x=gain.where(fill,-miss)[mask]
                    if x.empty:continue
                    daily=x.groupby(idx2.get_level_values('time').date).mean()
                    ci=np.quantile(np.random.default_rng(818).choice(daily,(2000,len(daily))).mean(axis=1),[.025,.975])
                    rows.append(dict(latency=seconds,side=side,size=size,threshold=threshold,miss_bp=miss,
                                     tickets=len(x),filled=int(fill[mask].sum()),days=len(daily),bp=daily.mean(),
                                     lo=ci[0],hi=ci[1],drop2=daily.sort_values().iloc[:-2].mean()))
s=pd.DataFrame(rows);s.to_csv(OUT/'arrival_wait.csv',index=False)
print(s.query("miss_bp==40 and size==250 and threshold==35").round(2).to_string(index=False))
print(s.query("miss_bp==100 and tickets>=20 and lo>0").shape)
