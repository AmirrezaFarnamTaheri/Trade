"""Post-selection BNB loss-reversal falsification across clocks and numeraires."""
import sqlite3
import numpy as np
import pandas as pd
from candle_study import ROOT,OUT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);db.execute('begin')
x={}
for s in ['BNBTMN','USDTTMN','BNBUSDT','BTCTMN']:
    d=pd.read_sql("select t,o,c,v from venue_candles where resolution='1d' and instrument_id=? and t<'2026-11-26' order by t",db,params=('wallex:'+s,))
    d.index=pd.to_datetime(d.pop('t'),utc=True);x[s]=d.astype(float).asfreq('D')
db.close()
b=x['BNBTMN'];close=b.c.where(b.v>0);mask=(close/close.shift(21)<.95)&close.shift(7).notna()&((b.v>0).rolling(28).sum()>=24)
r={s:(z.o.shift(-9)/z.o.shift(-1)).where((z.v.shift(-1)>0)&(z.v.shift(-9)>0)) for s,z in x.items()}
out=[]
for phase in range(14):
    choice=mask&(((b.index-pd.Timestamp('2020-01-06',tz='UTC')).days%14)==phase)
    g=pd.DataFrame({'tmn':r['BNBTMN']-1-.008,'fx_adjusted':r['BNBTMN']/r['USDTTMN']-1-.008,'same_bnb_usdt':r['BNBUSDT']-1-.008,'relative_btc':r['BNBTMN']-r['BTCTMN']},index=b.index)[choice]
    for k in g:
        values=g[k].dropna()
        out.append((phase,k,len(g),len(values),values.mean(),values.sort_values().iloc[:-2].mean()))
s=pd.DataFrame(out,columns='phase metric events observable mean drop2'.split());s.to_csv(OUT/'bnb_phase.csv',index=False)
print(s.groupby('metric').drop2.agg(['median',lambda x:(x>0).sum()]))
