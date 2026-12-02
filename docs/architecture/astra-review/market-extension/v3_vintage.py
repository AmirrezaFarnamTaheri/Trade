"""Strict observed-vintage membership and November-sized quote feasibility."""
import sqlite3
import pandas as pd
import numpy as np
from candle_study import ROOT,OUT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);db.execute('begin')
members=pd.read_csv(OUT/'v3_members.csv')
checks=[]
catalog=[r[0].split(':')[-1] for r in db.execute("select instrument_id from instruments where venue='wallex' and quote='USDT' order by instrument_id")]
for sym in catalog:
    data=pd.read_sql("select t,fetched_at from venue_candles where instrument_id=? and resolution='1d' order by t",db,params=('wallex:'+sym,))
    times=pd.to_datetime(data.t,utc=True);vintage=pd.to_datetime(data.fetched_at,utc=True,errors='coerce')
    for m in members.month.unique():
        t=pd.Timestamp(m+'-01',tz='UTC'); prior=(times<t)&(times>=t-pd.Timedelta(days=128))
        checks.append(dict(month=m,symbol=sym,selected=bool(((members.month==m)&(members.symbol==sym)).any()),prior_rows=int(prior.sum()),known_rows=int((prior&(vintage<=t)).sum())))
pd.DataFrame(checks).to_csv(OUT/'v3_vintages.csv',index=False)
ev=pd.read_csv(OUT/'v3_sniper_events.csv')
recent=ev[(ev.lag==0)&(ev.signal>='2026-11-01')]
rows=[]
def fmt(t):return t.strftime('%Y-%m-%dT%H:%M:%S.000000Z')
for r in recent.itertuples():
    t=pd.Timestamp(r.signal)+pd.Timedelta(hours=r.h)
    pair=[]
    for d in (0,3):
        when=t+pd.Timedelta(days=d,seconds=2)
        q=db.execute('select bid,ask,bid_qty,ask_qty from book_top where instrument_id=? and ts_avail between ? and ? order by ts_avail desc limit 1',('wallex:'+r.symbol,fmt(when-pd.Timedelta(seconds=10)),fmt(when))).fetchone()
        pair.append(list(map(float,q)) if q and all(q) and 0<float(q[0])<float(q[1]) else None)
    ent,ex=pair
    sized=bool(ent and ex and ent[1]*ent[3]>=100 and ex[0]*ex[2]>=100)
    rows.append(dict(symbol=r.symbol,rule=r.rule,h=r.h,at=t,entry_seen=bool(ent),exit_seen=bool(ex),sized=sized,net_bp=(ex[0]/ent[1]*.9984/1.0016-1)*10000 if sized else None))
pd.DataFrame(rows).to_csv(OUT/'v3_recent_book.csv',index=False)
db.close()
