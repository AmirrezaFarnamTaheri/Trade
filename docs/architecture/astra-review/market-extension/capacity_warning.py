"""Predict empty first-hour tape using the completed preceding hour."""
import numpy as np
import pandas as pd
import sqlite3
from candle_study import OUT,ROOT

orders=pd.read_csv(OUT/'paired_order_paths.csv',parse_dates=['date'])
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
rows=[]
for name,g in orders.groupby('symbol'):
    x=pd.read_sql("select t,v from venue_candles where instrument_id=? and resolution='1h' order by t",db,params=('wallex:'+name,))
    volume=x.set_index(pd.to_datetime(x.t,utc=True)).v.astype(float)
    for o in g.itertuples():
        previous=volume.get(o.date-pd.Timedelta(hours=1))
        hist=volume.reindex(pd.date_range(end=o.date-pd.Timedelta(days=1),periods=28,freq='D'))
        if previous is None or hist.isna().any():continue
        rows.append((name,o.date,o.week,o.split,previous==0,o.open_hour_volume==0,(hist==0).mean()))
db.close()
d=pd.DataFrame(rows,columns='name date week split prior_empty empty base'.split())
d.to_csv(OUT/'capacity_warning.csv',index=False)
print(d.groupby(['split','prior_empty'])['empty'].agg(['sum','count','mean']))
print(d.groupby('prior_empty')[['empty','base']].mean())
# Resample whole calendar weeks, preserving all orders in a sampled week.
weekly=d.assign(n=1).pivot_table(index='week',columns='prior_empty',values=['empty','n'],aggfunc='sum',fill_value=0)
def difference(w):
    return w['empty',True]/w['n',True]-w['empty',False]/w['n',False]
draw=np.random.default_rng(441).integers(len(weekly),size=(10000,len(weekly)))
total=pd.DataFrame(weekly.to_numpy()[draw].sum(axis=1),columns=weekly.columns)
print('risk difference and weekly percentile interval',difference(weekly.sum()),difference(total).quantile([.025,.975]).to_list())
