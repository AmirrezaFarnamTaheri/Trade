"""Reconstruct monthly membership from historical candles; run historical event funnels."""
import sqlite3,hashlib,json
from pathlib import Path
import numpy as np
import pandas as pd
from candle_study import ROOT,OUT
D0=pd.Timestamp('2024-01-01',tz='UTC');END=pd.Timestamp('2026-11-25',tz='UTC')
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
digest=hashlib.sha256()
def load(s,res):
    x=pd.read_sql("select t,o,h,l,c,v,fetched_at from venue_candles where instrument_id=? and resolution=? and t>=? and t<? order by t",db,params=('wallex:'+s,res,'2023-06-01','2026-11-25'))
    digest.update(pd.util.hash_pandas_object(x,index=False).values.tobytes())
    if x.empty:return x
    x.index=pd.to_datetime(x.t,utc=True)
    x=x.drop(columns='t');x.iloc[:,:5]=x.iloc[:,:5].astype(float)
    for k in 'ohlcv':x[k]=pd.to_numeric(x[k])
    return x
symbols=[r[0].split(':')[-1] for r in db.execute("select instrument_id from instruments where venue='wallex' and quote='USDT' order by instrument_id")]
daily={s:load(s,'1d') for s in symbols}
members={};rows=[]
for t in pd.date_range(D0,END,freq='MS'):
    rank=[]
    for s,x in daily.items():
        if x.empty:continue
        hist=x.loc[(x.index<t)&(x.index>=t-pd.Timedelta(days=128))]
        if len(hist)!=128 or hist.c.isna().any():continue
        v=hist.iloc[-60:];dv=(v.c*v.v).median()
        if (v.v>0).sum()>=54 and dv>=1000:rank.append((dv,s))
    members[t.strftime('%Y-%m')]=[s for v,s in sorted(rank,reverse=True)[:25]]
    for i,(v,s) in enumerate(sorted(rank,reverse=True)[:25]):rows.append(dict(month=t.strftime('%Y-%m'),symbol=s,rank=i+1,median_dollar_volume=v))
pd.DataFrame(rows).to_csv(OUT/'v3_members.csv',index=False)
hourly={s:load(s,'1h') for s in set.union(*map(set,members.values()),{'XAUTUSDT','PAXGUSDT','USDTTMN','BTCTMN','BTCUSDT','ETHUSDT'})}
def bars(s,h):
    x=(daily if h==24 else hourly)[s]
    if x.empty:return x
    if h==24:return x.asfreq('D')
    x=x.asfreq('h')
    if h==1:return x
    y=x.resample('4h').agg(dict(o='first',h='max',l='min',c='last',v='sum'))
    y.loc[x.c.resample('4h').count()<4]=np.nan
    return y
rng_peer=np.random.default_rng(583)
events=[];funnel=[]
for h in (1,4,24):
    data={s:bars(s,h) for s in hourly if s.endswith('USDT') and s in daily}
    close=pd.DataFrame({s:x.c for s,x in data.items() if len(x)})
    ret=close.pct_change(24//h,fill_method=None)
    z=ret/ret.rolling(30*24//h).std().shift()
    member=pd.DataFrame({s:[s in members.get(t.strftime('%Y-%m'),[]) for t in close.index] for s in close},index=close.index)
    broad=((z<-2.5)&member).sum(axis=1)/(z.notna()&member).sum(axis=1).replace(0,np.nan)
    panic=broad.shift().rolling(max(1,24//h)).max()>=.75
    for s,x in data.items():
        if x.empty:continue
        r=x.c.pct_change(fill_method=None);vol=r.rolling(14).std()
        coil=(vol/r.rolling(90).std()<.50)|(vol<vol.rolling(180).quantile(.10).shift())
        ratio=x.v/x.v.rolling(30).median().shift().replace(0,np.nan)
        valid=member[s].reindex(x.index,fill_value=False)&(x.index>=D0)
        for rule,setup,fire in [('coil',coil.shift().rolling(7).max()==1,(x.c>x.h.rolling(45).max().shift())&(ratio>=2.5)),('panic',panic.reindex(x.index,fill_value=False),(x.c>x.o)&((x.c-x.l)>(x.h-x.l)*.5)&(ratio>2)&((x.o-x.l)>(x.h-x.c)))]:
            trigger=valid&setup&fire
            funnel.append(dict(h=h,symbol=s,rule=rule,setup=int((valid&setup).sum()),triggers=int(trigger.sum())))
            for i in np.flatnonzero(trigger):
                candidates=[k for k in members.get(x.index[i].strftime('%Y-%m'),[]) if k!=s and k in data and x.index[i] in data[k].index and pd.notna(data[k].loc[x.index[i],'c'])]
                peer=rng_peer.choice(candidates) if candidates else None
                for lag in (0,1):
                    j=i+1+lag;k=j+3*24//h
                    entry=x.o.iloc[j] if j<len(x) else np.nan
                    exit=x.o.iloc[k] if k<len(x) else np.nan
                    start=x.index[i]+pd.Timedelta(hours=(1+lag)*h)
                    finish=start+pd.Timedelta(hours=72)
                    other=data[peer].o if peer is not None else pd.Series(dtype=float)
                    po=other.get(start,np.nan);pe=other.get(finish,np.nan)
                    events.append(dict(peer=peer,peer_gross=pe/po-1 if po>0 else np.nan,h=h,symbol=s,rule=rule,signal=x.index[i],lag=lag,gross=exit/entry-1 if entry>0 else np.nan))
pd.DataFrame(funnel).to_csv(OUT/'v3_sniper_funnel.csv',index=False)
ev=pd.DataFrame(events)
ev.to_csv(OUT/'v3_sniper_events.csv',index=False)
rng=np.random.default_rng(401);summary=[]
for key,g in ev.groupby(['h','rule','lag']):
    week=pd.to_datetime(g.signal,utc=True).dt.strftime('%G-%V')
    for fee in (16,40,65):
        net=(1+g.gross)*(1-fee/10000)/(1+fee/10000)-1
        v=net.groupby(week).mean().dropna().sort_values().values
        ci=np.quantile(rng.choice(v,(2000,len(v))).mean(axis=1),[.025,.975]) if len(v) else [np.nan]*2
        peer_net=(1+g.peer_gross)*(1-fee/10000)/(1+fee/10000)-1
        matched=(net-peer_net).groupby(week).mean().dropna()
        summary.append(dict(peer_lift_bp=matched.mean()*10000,paired=int((net.notna()&peer_net.notna()).sum()),h=key[0],rule=key[1],lag=key[2],fee=fee,n=len(g),unresolved=g.gross.isna().sum(),weeks=len(v),mean_bp=v.mean()*10000,delete_two_bp=v[:-2].mean()*10000 if len(v)>2 else np.nan,lo_bp=ci[0]*10000,hi_bp=ci[1]*10000))
pd.DataFrame(summary).to_csv(OUT/'v3_sniper_summary.csv',index=False)
# Clock diagnostics on exact hourly observations, including the requested event date.
cl=pd.DataFrame({s:hourly[s].c for s in ['XAUTUSDT','PAXGUSDT','USDTTMN','BTCTMN','BTCUSDT']}).asfreq('h')
r6=cl.pct_change(6,fill_method=None);fx=r6.USDTTMN
imp=[]
for s in ('XAUTUSDT','PAXGUSDT'):
    active=(r6[s]>2.5*r6[s].rolling(120).std().shift())&(r6[s]>0)&(fx>0)&((cl.index+pd.Timedelta(hours=1)).dayofweek>=5)&(cl.index>=pd.Timestamp('2025-01-01',tz='UTC'))
    for t in cl.index[active]:
        imp.append(dict(t=t,symbol=s,gold=r6[s][t],fx=fx[t],local_btc=r6.BTCTMN[t],next24_btc=cl.BTCUSDT.shift(-25)[t]/cl.BTCUSDT.shift(-1)[t]-1))
pd.DataFrame(imp,columns=['t','symbol','gold','fx','local_btc','next24_btc']).to_csv(OUT/'v3_weekend_impulses.csv',index=False)
wk=[]
for t in cl.index[(cl.index.dayofweek==3)&(cl.index.hour==12)&(cl.index>=pd.Timestamp('2025-01-01',tz='UTC'))]:
    end=t+pd.Timedelta(hours=44);v=cl.reindex([t,end])
    wk.append(dict(start=t,end=end,fx=v.USDTTMN.iloc[1]/v.USDTTMN.iloc[0]-1,local_btc=v.BTCTMN.iloc[1]/v.BTCTMN.iloc[0]-1,global_btc=v.BTCUSDT.iloc[1]/v.BTCUSDT.iloc[0]-1))
pd.DataFrame(wk).to_csv(OUT/'v3_tehran.csv',index=False)
(OUT/'v3_market_digest.json').write_text(json.dumps(dict(sha256=digest.hexdigest(),catalog_symbols=len(symbols),monthly_distinct=len(set.union(*map(set,members.values()))))))
db.close()
