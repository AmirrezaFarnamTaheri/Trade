"""Rare pattern discovery with frozen chronological split, week clusters and individual-episode precision."""
import sqlite3,hashlib
import numpy as np
import pandas as pd
from candle_study import ROOT,OUT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
membership=pd.read_csv(OUT/'v3_members.csv').groupby('month').symbol.apply(set).to_dict()
events=[];split=pd.Timestamp('2025-07-01',tz='UTC')
for symbol in sorted(set.union(*membership.values())):
    for h in (1,2,4,12,24):
        source='1d' if h==24 else '1h'
        x=pd.read_sql("select t,o,h,l,c,v from venue_candles where instrument_id=? and resolution=? and t>='2023-07' and t<'2026-11-25' order by t",db,params=('wallex:'+symbol,source))
        if x.empty:continue
        x.index=pd.to_datetime(x.pop('t'),utc=True);x=x.astype(float).asfreq('D' if h==24 else 'h')
        if h in (2,4,12):
            n=x.c.resample(f'{h}h').count();x=x.resample(f'{h}h').agg(dict(o='first',h='max',l='min',c='last',v='sum'));x.loc[n!=h]=np.nan
        r=x.c.pct_change(fill_method=None);sd=r.rolling(60).std().shift()
        move=r/sd;vr=x.v/x.v.rolling(30).median().shift().replace(0,np.nan)
        spread=(x.h-x.l).replace(0,np.nan);loc=(x.c-x.l)/spread
        active=pd.Series([symbol in membership.get(t.strftime('%Y-%m'),set()) for t in x.index],index=x.index)&(x.index>=pd.Timestamp('2024-01-01',tz='UTC'))
        clean=(x.v>0)&(x.l>0)&(x.h>=x[['o','c']].max(axis=1))&(x.l<=x[['o','c']].min(axis=1))
        oldlow=x.l.rolling(30).min().shift();oldhigh=x.h.rolling(30).max().shift()
        coil=(spread/x.c)<(spread/x.c).rolling(90).quantile(.10).shift()
        rules={'single_panic':move < -4,
            'single_volume':vr>8,
            'volatility_shift':(r.rolling(6).std()>3*r.rolling(90).std().shift(6))&(x.c>x.h.rolling(6).max().shift()),
            'pressure_acceleration':((loc-.5)*np.log1p(vr)).rolling(3).mean().diff().gt(1)&(r.rolling(6).sum()<0),
            'failed_low_reclaim':(x.l<oldlow)&(x.c>oldlow)&(loc>.8)&(vr>2),
            'panic_then_inside':(move.shift()<-2.5)&(x.l>x.l.shift())&(loc>.75)&(x.c>x.o),
            'three_quiet_then_escape':(coil.shift().rolling(5).sum()>=3)&(x.c>oldhigh)&(vr>2),
            'high_retest':(x.c.shift(2)>oldhigh.shift(2))&(x.l<=oldhigh.shift(2))&(x.c>oldhigh.shift(2))&(loc>.8),
            'downside_volume_dries':(move.shift(2)<-2)&(x.l>=x.l.shift())&(vr<.4)&(x.c>x.o),
            'large_wick':(loc>.9)&((x.o-x.l)/spread>.7)&(vr>=3),
            'upper_rejection':(x.h>oldhigh)&(x.c<oldhigh)&(loc<.2)&(vr>2)}
        for rule,mask in rules.items():
            ids=np.flatnonzero(active&clean&mask)
            for i in ids:
                for bars in (1,3,12):
                    for lag in (0,1):
                        j=i+1+lag;k=j+bars
                        val=x.o.iloc[k]/x.o.iloc[j]-1 if k<len(x) and x.o.iloc[j]>0 else np.nan
                        events.append((x.index[i],symbol,h,rule,bars,lag,val))
db.close()
d=pd.DataFrame(events,columns=['ts','symbol','hours','rule','hold_bars','lag','gross'])
d['end']=d.ts+pd.to_timedelta(d.hours*(1+d.lag+d.hold_bars),unit='h')
d=d[(d.end<split)|(d.ts>=split)].copy()
d['period']=np.where(d.ts<split,'selection','evaluation')
d['week']=d.ts.dt.strftime('%G-%V')
d.to_csv(OUT/'rare_precision_events.csv.gz',index=False,compression='gzip')
rows=[]
for key,g in d.groupby(['period','hours','rule','hold_bars','lag']):
    for fee in (16,40,65):
        # Bearish rule is scored as an avoided spot loss; no borrowing or short fill assumed.
        direction=-1 if key[2]=='upper_rejection' else 1
        net=direction*g.gross-2*fee/10000
        week=net.groupby(g.week).mean().dropna().sort_values()
        n=len(week)
        if not n:continue
        hit=(week>0).mean(); z=1.96
        lower=(hit+z*z/(2*n)-z*np.sqrt(hit*(1-hit)/n+z*z/(4*n*n)))/(1+z*z/n)
        rows.append(dict(period=key[0],hours=key[1],rule=key[2],hold_bars=key[3],lag=key[4],fee=fee,events=len(g),missing=net.isna().sum(),event_hit=(net.dropna()>0).mean(),direction_hit=(direction*g.gross.dropna()>0).mean(),weeks=n,hit=hit,lower=lower,mean_bp=week.mean()*10000,delete_two_bp=week.iloc[:-2].mean()*10000 if n>2 else np.nan))
s=pd.DataFrame(rows);s.to_csv(OUT/'rare_precision_trials.csv',index=False)
by_clock=s.query("period=='selection' and lag==1 and fee==40 and weeks>=10").sort_values(['lower','mean_bp'],ascending=False).groupby('hours').head(1)
keys=['hours','rule','hold_bars','lag','fee']
by_clock.merge(s.query("period=='evaluation'"),on=keys,suffixes=('_early','_later'),how='left').to_csv(OUT/'rare_precision_clocks.csv',index=False)
sel=s.query("period=='selection' and lag==1 and fee==40 and weeks>=10").sort_values(['lower','mean_bp'],ascending=False).head(5)
keys=['hours','rule','hold_bars','lag','fee']
sel.merge(s.query("period=='evaluation'"),on=keys,suffixes=('_early','_later'),how='left').to_csv(OUT/'rare_precision_holdout.csv',index=False)
