"""Paired child-order schedules at fixed target quantity. Same mandatory terminal mark for all arms."""
import hashlib
import sqlite3
import numpy as np
import pandas as pd
from candle_study import OUT,ROOT

orders=pd.read_csv(OUT/'capacity_baseline_fills.csv',parse_dates=['date']).query("period=='discovery'")
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
rows=[]
digest=hashlib.sha256()
for symbol,g in orders.groupby('symbol'):
    x=pd.read_sql("select t,o,c,v from venue_candles where resolution='1h' and instrument_id=? and t>='2025-05' and t<'2026-11-27' order by t",db,params=('wallex:'+symbol,))
    digest.update(x.to_csv(index=False).encode())
    x.index=pd.to_datetime(x.pop('t'),utc=True)
    x=x.astype(float)
    span=pd.date_range(x.index.min(),x.index.max(),freq='h')
    x=x.reindex(span)
    trailing=x.v.groupby(x.index.hour).transform(lambda h:h.shift().rolling(28,min_periods=21).median())
    for o in g.itertuples():
        grid=pd.date_range(o.date,periods=25,freq='h')
        h=x.reindex(grid)
        prior=trailing.reindex(grid).iloc[:24].fillna(0).to_numpy()
        times=np.arange(24)
        # Rank hours using only observations from earlier days.
        ranked=np.argsort(-prior,kind='stable')
        seed=int.from_bytes(hashlib.sha256(f"{symbol}{o.date}".encode()).digest()[:4],"big")
        placebo=sorted(np.random.default_rng(seed).choice(24,4,replace=False))
        for scale in [1,10,100]:
            for arm,chosen in [('open',[0]),('random4',placebo),('first4',times[:4]),('six_hourly',times[::6]),('liquid4',sorted(ranked[:4])),('all_hours',times)]:
                qty=o.qty*scale
                rem=qty
                spent=0
                for hour in chosen:
                    b=h.iloc[hour]
                    if not (b.v>0 and b.c>0):continue
                    take=min(rem,.1*b.v)
                    spent+=take*b.c
                    rem-=take
                    if rem<=0:break
                mark=h.iloc[-1].o
                direction=1 if o.side=='BUY' else -1
                arrival=o.notional/o.qty
                # Explicit 100bp penalty on residual and arrival fallback if terminal mark missing.
                residual_px=(mark if mark>0 else arrival)*(1+direction*.01)
                shortfall=direction*((spent+rem*residual_px)/qty/arrival-1)*10000
                rows.append((o.date,symbol,o.side,scale,arm,o.notional,1-rem/qty,shortfall,shortfall-(rem/qty)*(mark if mark>0 else arrival)/arrival*100,bool(mark>0)))
db.close()
(OUT/'child_schedule_input.sha256').write_text(digest.hexdigest())
d=pd.DataFrame(rows,columns='date symbol side scale arm notional fraction shortfall_bp zero_penalty_bp terminal'.split())
d.to_csv(OUT/'child_orders.csv.gz',index=False)
d['week']=d.date.dt.tz_localize(None).dt.to_period('W-SUN')
w=d.groupby(['scale','arm','week']).apply(lambda g:np.average(g.shortfall_bp,weights=g.notional),include_groups=False).unstack('arm')
rows=[]
for (scale,arm),g in d.groupby(['scale','arm']):
    paired=w.loc[scale,'open']-w.loc[scale,arm]
    ci=np.quantile(np.random.default_rng(427).choice(paired,(5000,len(paired))).mean(axis=1),[.025,.975])
    rows.append(dict(scale=scale,arm=arm,fill_pct=np.average(g.fraction,weights=g.notional)*100,
                     gain_bp=paired.mean(),lo=ci[0],hi=ci[1],drop2=paired.sort_values().iloc[:-2].mean(),weeks=len(paired)))
s=pd.DataFrame(rows);s.to_csv(OUT/'child_schedules.csv',index=False);print(s.round(1).to_string(index=False))

extra=[]
for (scale,week),g in d.groupby(['scale','week']):
    for arm,z in g.groupby('arm'):
        extra.append((scale,week,arm,np.average(z.zero_penalty_bp,weights=z.notional)))
a=pd.DataFrame(extra,columns=['scale','week','arm','cost']).pivot(index=['scale','week'],columns='arm',values='cost')
rows=[]
for scale,g in a.groupby(level=0):
    for arm in ('liquid4','all_hours','six_hourly','first4'):
        for control in ('open','random4'):
            dif=g[control]-g[arm]
            labels=dict(zip(np.random.default_rng(427).permutation(len(dif)),np.resize(['train','train','validation','test'],len(dif))))
            for part in ('all','train','validation','test'):
                v=dif if part=='all' else dif.iloc[[i for i in range(len(dif)) if labels[i]==part]]
                ci=np.quantile(np.random.default_rng(427).choice(v,(5000,len(v))).mean(axis=1),[.025,.975])
                rows.append(dict(scale=scale,arm=arm,control=control,part=part,gain=v.mean(),drop2=v.sort_values().iloc[:-2].mean(),lo=ci[0],hi=ci[1]))
pd.DataFrame(rows).to_csv(OUT/'child_placebos.csv',index=False)
