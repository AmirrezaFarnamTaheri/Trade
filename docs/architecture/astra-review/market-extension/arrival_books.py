"""Prospective-style top-of-book audit on a fixed hourly grid with two-sided coverage."""
import hashlib
import sqlite3
import numpy as np
import pandas as pd
from candle_study import OUT,ROOT
from gym.domain.multi_asset_research import BASE_13_SYMBOLS

db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
observed=[]
digest=hashlib.sha256()
for symbol in BASE_13_SYMBOLS:
    for t in pd.date_range('2026-11-05','2026-11-26',inclusive='left',freq='h',tz='UTC'):
        for latency in [0,10,60]:
            at=t+pd.Timedelta(seconds=latency)
            stamp=at.isoformat(timespec='microseconds').replace('+00:00','Z')
            r=db.execute("select ts_event,ts_avail,bid,ask,bid_qty,ask_qty,flags from book_top where instrument_id=? and ts_avail<=? order by ts_avail desc limit 1",('wallex:'+symbol,stamp)).fetchone()
            digest.update(repr((symbol,stamp,r)).encode())
            valid=False;bid=ask=bq=aq=np.nan
            if r and all(v is not None for v in r[:6]) and not r[6]:
                ages=[(at-pd.Timestamp(v)).total_seconds() for v in r[:2]]
                bid,ask,bq,aq=map(float,r[2:6])
                valid=min(ages)>=0 and max(ages)<=30 and 0<bid<ask and min(bq,aq)>0 and np.isfinite([bid,ask,bq,aq]).all()
            observed.append((symbol,t,latency,valid,bid,ask,bq,aq))
db.close()
(OUT/'arrival_book_input.sha256').write_text(digest.hexdigest())
d=pd.DataFrame(observed,columns='symbol time latency valid bid ask bid_qty ask_qty'.split())
d.to_csv(OUT/'arrival_books.csv.gz',index=False)
rows=[]
for latency,g in d.groupby('latency'):
    for label,h in [('midnight',g[g.time.dt.hour==0]),('all_hours',g)]:
        for size in (25,250,2500,25000):
            for side in ('bid','ask'):
                fraction=(h[side]*h[side+'_qty']/size).clip(upper=1).where(h.valid,0)
                rows.append(dict(latency=latency,session=label,size=size,side=side,scheduled=len(h),fresh=h.valid.sum(),
                                 complete=(fraction>=1).mean(),mean_fill=fraction.mean(),
                                 fresh_complete=(fraction[h.valid]>=1).mean()))
s=pd.DataFrame(rows);s.to_csv(OUT/'arrival_capacity.csv',index=False)
print(s.query("latency==10 and session=='all_hours'").round(3).to_string(index=False))
