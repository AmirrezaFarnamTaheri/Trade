import sqlite3
import pandas as pd
from candle_study import OUT,ROOT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
rows=[]
for name in ['USDC','DAI','FDUSD','USDE','TUSD','USDP']:
    x=pd.read_sql("select t,o,c from venue_candles where instrument_id=? and resolution='1h' order by t",db,params=('wallex:'+name+'USDT',))
    if x.empty: continue
    x.index=pd.to_datetime(x.t,utc=True)
    for h in [1,2,4,6,12,24]:
        groups=x.resample(f'{h}h')
        y=groups.agg({'o':'first','c':'last'}).astype(float).where(groups.c.count()==h)
        for threshold in [.003,.01]:
            trigger=(y.c<1-threshold)&(y.c.shift()>=1-threshold)
            ret=y.o.shift(-5)/y.o.shift(-2)-1
            for period,cond in [('early',y.index+pd.Timedelta(hours=5*h)<pd.Timestamp('2025-07-01',tz='UTC')),('late',y.index>=pd.Timestamp('2025-07-01',tz='UTC'))]:
                g=ret[trigger&cond]
                w=(g.fillna(-.10)-.008).groupby(g.index.strftime('%G-%V')).mean()
                rows.append((name,h,threshold,period,len(g),len(w),10000*w.mean(),10000*w.sort_values().iloc[:-2].mean()))
db.close()
d=pd.DataFrame(rows,columns='name hours discount period events weeks net_bp drop2_bp'.split())
d.to_csv(OUT/'conditional_peg.csv',index=False)
print(d.groupby('name').weeks.max())
print(d.query('weeks>=12').sort_values('drop2_bp').tail(3).to_string(index=False))
