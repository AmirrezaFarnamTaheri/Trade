"""Native-ledger capacity, fee, and capital-size factorial on one read-only snapshot."""
from dataclasses import replace
from decimal import Decimal
import pandas as pd
from candle_study import OUT,ROOT
import gym.services.promoted_portfolio as e

db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
    limits={}
    for s in panel:
        for b in e.load_keyed_candles(db,s,'1h',limit=100000):
            if b.ts_start.hour==0 and b.volume>0:
                limits.setdefault(b.ts_start,{})[s]=Decimal(str(b.volume))/10
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
dates=sorted(t for t in targets if '2025-07-01'<=str(t.date())<='2026-11-24')
rows=[]; paths=[]
for fee in (16,40):
    for capital in (1000,10000,100000):
        for capped in (True,False):
            result=e.run_reference_portfolio_arm(panel,targets,dates,replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000),
                                         Decimal(capital),daily=True,fill_limits=limits if capped else None)
            rows.append(dict(fee=fee,capital=capital,capped=capped,ret=result['ret_pct'],dd=result['max_dd_pct'],fills=result['fills']))
            paths.extend(dict(fee=fee,capital=capital,capped=capped,date=t,nav=v) for t,v in result['daily_nav'].items())
            print(rows[-1],flush=True)
pd.DataFrame(rows).to_csv(OUT/'native_capacity.csv',index=False)
pd.DataFrame(paths).to_csv(OUT/'native_capacity_paths.csv',index=False)
