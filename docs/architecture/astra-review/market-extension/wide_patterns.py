"""Cross-market volatility vs direction, with a volatility-matched placebo."""
import sqlite3
import numpy as np
import pandas as pd
from candle_study import OUT,ROOT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);db.execute('begin')
members=pd.read_csv(OUT/'v3_members.csv').groupby('month').symbol.apply(set).to_dict()
symbols=sorted(set.union(*members.values()));rows=[];summary=[]
rng=np.random.default_rng(16271)
for s in symbols:
    for res,minutes in [('1h',[60,120,180,240,360,480,720,1440]),('1min',[5,15,30])]:
        x=pd.read_sql("select t,o,h,l,c,v from venue_candles where instrument_id=? and resolution=? and t>=? and t<'2026-11-25' order by t",db,params=('wallex:'+s,res,'2023-12' if res=='1h' else '2026-11-01'))
        if x.empty:continue
        x.index=pd.to_datetime(x.pop('t'),utc=True);x=x.astype(float)
        for m in minutes:
            k=x.resample(f'{m}min');y=k.agg(dict(o='first',h='max',l='min',c='last',v='sum'))
            y.loc[k.c.count()!=m//(60 if res=='1h' else 1)]=np.nan
            r=np.log(y.c/y.c.shift());vol=r.rolling(12).std()
            past=vol.rolling(60).quantile(.8).shift()
            wick=(y.c-y.l)/(y.h-y.l).replace(0,np.nan)
            pressure=(wick-.5)*np.log1p(y.v/y.v.rolling(24).median().shift().replace(0,np.nan))
            valid=vol.notna()&past.notna()&(y.v>0)&pd.Series([s in members.get(t.strftime('%Y-%m'),set()) for t in y.index],index=y.index)
            high=vol>past
            for rule,mask in [('vol_only',high),('shock_recovery',high&(r.shift()<-2*vol.shift(2))&(pressure>0)&(r>0)),('pressure_break',high&(pressure>pressure.rolling(48).quantile(.9).shift())&(y.c>y.h.rolling(8).max().shift())),('quiet_ignition',(vol.shift()<vol.rolling(60).quantile(.2).shift(2))&(r>2*vol.shift())&(pressure>0))]:
                for lag in (0,1):
                    ret=y.o.shift(-4-lag)/y.o.shift(-1-lag)-1
                    z=pd.DataFrame(dict(ret=ret,vol=vol))[valid&mask].copy()
                    if z.empty:continue
                    z['symbol']=s;z['clock']=m;z['lag']=lag;z['rule']=rule;z['t']=z.index;rows.append(z.reset_index(drop=True))
db.close()
d=pd.concat(rows,ignore_index=True);d.to_csv(OUT/'wide_events.csv.gz',index=False,compression='gzip')
d['period']=np.where(d.t<pd.Timestamp('2025-07-01',tz='UTC'),'early','late');d['week']=d.t.dt.strftime('%G-%V')
for key,g in d.groupby(['period','clock','lag','rule']):
    net=g.ret-.008;w=net.groupby(g.week).mean().dropna().sort_values()
    ref=d[(d.period==key[0])&(d.clock==key[1])&(d.lag==key[2])&(d.rule=='vol_only')]
    # Compare same name and week, excluding the trigger timestamps.
    bg=ref.merge(g[['symbol','t']].assign(trigger=1),on=['symbol','t'],how='left').query('trigger!=1')
    means=bg.groupby(['symbol','week']).ret.mean()
    peer=g.join(means.rename('control'),on=['symbol','week'])
    delta=(peer.ret-peer.control).groupby(peer.week).mean().dropna()
    summary.append(dict(period=key[0],minutes=key[1],lag=key[2],rule=key[3],names=g.symbol.nunique(),events=len(g),missing=net.isna().sum(),weeks=len(w),net_hit=(net.dropna()>0).mean(),net_bp=w.mean()*10000,drop2=w.iloc[:-2].mean()*10000 if len(w)>2 else np.nan,matched=(peer.ret.notna()&peer.control.notna()).sum(),matched_bp=delta.mean()*10000))
pd.DataFrame(summary).to_csv(OUT/'wide_summary.csv',index=False)
