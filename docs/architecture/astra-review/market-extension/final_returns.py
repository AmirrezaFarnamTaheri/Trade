"""Evaluate the integrated arm on the discovery period and earlier complete calendar years."""
from decimal import Decimal
from dataclasses import replace
import hashlib
import pandas as pd
import numpy as np
from candle_study import ROOT,OUT
import gym.services.promoted_portfolio as e

db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
ts=sorted(targets)
print('available',ts[0],ts[-1],flush=True)
results=[];paths=[];windows=[]
for label,lo,hi in [('discovery','2025-07-01','2026-11-24'),('earlier','2022-01-01','2025-06-30')]:
    dates=[t for t in ts if lo<=str(t.date())<=hi]
    if not dates:continue
    for fee in [16,40,65]:
        policy=replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000)
        out=e.run_reference_portfolio_arm(panel,targets,dates,policy,Decimal(1000),daily=True)
        nav=pd.Series(out.pop('daily_nav'),dtype=float);nav.index=pd.to_datetime(nav.index)
        results.append(dict(period=label,start=nav.index.min(),end=nav.index.max(),fee_bp=fee,**out))
        paths.extend(dict(period=label,fee_bp=fee,date=t,nav=v) for t,v in nav.items())
        for name,offset in [('week',pd.DateOffset(days=7)),('month',pd.DateOffset(months=1)),('quarter',pd.DateOffset(months=3)),('year',pd.DateOffset(years=1))]:
            vals=[100*(nav[t+offset]/v-1) for t,v in nav.items() if t+offset in nav.index]
            if vals:
                windows.append(dict(period=label,horizon=name,fee_bp=fee,n=len(vals),median=np.median(vals),p10=np.quantile(vals,.1),p90=np.quantile(vals,.9),worst=min(vals),best=max(vals),positive=np.mean(np.array(vals)>0)))
        for f,data in [('final_horizons',windows),('final_paths',paths),('final_replays',results)]:pd.DataFrame(data).to_csv(OUT/(f+'.csv'),index=False)
