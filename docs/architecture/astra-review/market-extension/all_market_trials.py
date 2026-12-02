"""All archived daily Wallex markets, with date-block splits and adverse margin paths."""
import hashlib
import sqlite3
import numpy as np
import pandas as pd
from candle_study import OUT, ROOT

db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
raw=pd.read_sql("select instrument_id,t,o,h,l,c,v from venue_candles where resolution='1d' and instrument_id like 'wallex:%' and t<'2026-11-26' order by instrument_id,t",db)
db.close()
raw.t=pd.to_datetime(raw.t,utc=True)
anchor=pd.Timestamp('2020-01-06',tz='UTC')
rng=np.random.default_rng(8417)
blocks=np.unique((raw.t.dt.normalize()-anchor).dt.days//14)
splits=dict(zip(rng.permutation(blocks),np.resize(['train','train','validation','test'],len(blocks))))
rows=[];coverage=[]
for name,g in raw.groupby('instrument_id'):
    symbol=name.split(':')[-1]
    quote='USDT' if symbol.endswith('USDT') else 'TMN' if symbol.endswith('TMN') else 'other'
    x=g.set_index('t')[['o','h','l','c','v']].astype(float).asfreq('D')
    x=x.reindex(pd.date_range(x.index.min(),raw.t.max(),freq='D'))
    close=x.c.where((x.v>0)&(x.c>0))
    momentum=close/close.shift(21)-1
    weekly=close/close.shift(7)-1
    wick=(close-x.l)/(x.h-x.l).where(x.h>x.l)
    active=(x.v>0).rolling(28).sum()>=24
    valid=active&momentum.notna()&weekly.notna()&close.notna()
    high=x.h.shift().rolling(14).max();low=x.l.shift().rolling(14).min()
    masks={'baseline':valid,'uptrend':momentum>.05,'downtrend':momentum<-.05,
           'dip_in_uptrend':(momentum>0)&(weekly<-.03),'bounce_in_downtrend':(momentum<0)&(weekly>.03),
           'range_break_up':close>high,'range_break_down':close<low,
           'flush_recovery':(weekly<-.07)&(wick>.7),'rally_rejection':(weekly>.07)&(wick<.3)}
    block=((x.index-anchor).days//14).to_numpy()
    # One fixed decision date per fortnight leaves room for all outcomes in the same block.
    gate=((x.index-anchor).days%14==3)&valid
    coverage.append((symbol,quote,len(g),int(gate.sum())))
    for i in np.flatnonzero(gate):
        for horizon in (2,5,8):
            if i+9>=len(x):continue
            path=x.iloc[i+1:i+1+horizon];end=x.iloc[i+1+horizon]
            entry=path.o.iloc[0]
            if not (entry>0 and path.v.iloc[0]>0):continue
            resolved=bool((path.v>0).all() and end.v>0 and end.o>0 and path[['l','h']].gt(0).all().all())
            for rule,m in masks.items():
                if not m.iloc[i]:continue
                rows.append((symbol,quote,block[i],splits[block[i]],horizon,rule,resolved,
                             end.o/entry-1 if resolved else np.nan,path.l.min()/entry-1,path.h.max()/entry-1))
d=pd.DataFrame(rows,columns='symbol quote block split hold rule resolved ret low high'.split())
d.to_csv(OUT/'all_market_events.csv.gz',index=False)
pd.DataFrame(coverage,columns='symbol quote bars decision_dates'.split()).to_csv(OUT/'all_market_coverage.csv',index=False)
rows=[]
for direction in (1,-1):
    for leverage in (1,2,3):
        # Isolated-margin scenario with 10% maintenance on initial notional; margin availability is unverified.
        margin=direction<0 or leverage>1
        adverse=np.minimum(d.low,d.ret) if direction==1 else -np.maximum(d.high,d.ret)
        stopped=margin&(leverage*adverse<=-(1-.1*leverage))
        borrowing=leverage if direction<0 else leverage-1
        payoff=direction*leverage*d.ret- .008*leverage - .001*borrowing*d.hold
        payoff=np.where(stopped,-1,payoff)
        d['net']=np.where(d.resolved,payoff,-min(1,.10*leverage+.008*leverage))
        d['liq']=stopped&d.resolved
        for keys,g in d.groupby(['quote','hold','rule','split']):
            w=g.groupby('block').net.mean()
            rows.append((*keys,direction,leverage,len(g),len(w),g.symbol.nunique(),sum(~g.resolved),g.liq.sum(),w.mean(),w.sort_values().iloc[:-2].mean()))
s=pd.DataFrame(rows,columns='quote hold rule split direction leverage events blocks names censored liquidations mean drop2'.split())
s.to_csv(OUT/'all_market_trials.csv',index=False)
