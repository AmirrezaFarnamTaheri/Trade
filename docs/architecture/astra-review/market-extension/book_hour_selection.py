import pandas as pd,numpy as np
from candle_study import OUT
d=pd.read_csv(OUT/'arrival_books.csv.gz',parse_dates=['time'])
d=d[d.latency==10].copy()
d['day']=d.time.dt.date
d['hour']=d.time.dt.hour
rows=[]
for side in ('ask','bid'):
    # Using only earlier days, choose a venue hour for the next session.
    for size in (25,250,2500):
        ok=d.valid&(d[side]*d[side+'_qty']>=size)
        mat=d.assign(ok=ok).pivot(index=['symbol','day'],columns='hour',values='ok')
        for name,g in mat.groupby(level=0):
            g=g.droplevel(0);score=g.shift().rolling(7,min_periods=7).mean()
            for date in score.dropna().index:
                rank=score.loc[date].rank(ascending=False,method='first')
                y=g.loc[date]
                top=rank.nsmallest(4).index
                rows.append(dict(symbol=name,date=date,side=side,size=size,
                                 best4=bool(y.loc[top].any()),fixed4=bool(y.loc[[0,6,12,18]].any()),
                                 # Exact probability of at least one feasible observation under uniform choice without replacement.
                                 random4=1-np.prod([(24-y.sum()-j)/(24-j) for j in range(4)]) if y.sum()<=20 else 1.0))
r=pd.DataFrame(rows);r.to_csv(OUT/'book_hour_selection.csv',index=False)
print(r.groupby(['size','side'])[['best4','fixed4','random4']].mean().round(3))
