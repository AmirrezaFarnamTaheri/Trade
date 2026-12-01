"""Five-session liquidation budget against a matched aggregate exposure control."""
from dataclasses import replace
from decimal import Decimal
from unittest.mock import patch
import numpy as np
import pandas as pd
from candle_study import OUT, ROOT
import gym.services.promoted_portfolio as e

db=e.open_readonly_market_db(ROOT/'data/live/market.db')
history={}; limits={}
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
    for s in panel:
        h={b.ts_start:b.volume for b in e.load_keyed_candles(db,s,'1h',limit=100000) if b.ts_start.hour==0}
        volume=pd.Series(h,dtype=float).asfreq('D').fillna(0)
        history[s]=volume.shift().rolling(28,min_periods=28).median().to_dict()
        for t,v in h.items():
            if v>0:limits.setdefault(t,{})[s]=Decimal(str(v))/10
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
dates=sorted(t for t in targets if '2025-07-01'<=str(t.date())<='2026-11-24')
rows=[];paths=[]
for capital in [100000,1000]:
    for fee in [16,40]:
        for arm in ['name_budget','equal_gross']:
            class Ledger(e.SelfFinancingLedger):
                def rebalance_to_targets(self,ts,weights,prices,**kwargs):
                    nav=float(self.mark_nav(prices))
                    clipped={}
                    for s,w in weights.items():
                        hist=history[s].get(ts,np.nan)
                        limit=.5*hist*float(prices.get(s,0))/nav if np.isfinite(hist) else 0.
                        clipped[s]=min(w,limit)
                    if arm=='equal_gross' and sum(weights.values())>0:
                        ratio=sum(clipped.values())/sum(weights.values())
                        clipped={s:w*ratio for s,w in weights.items()}
                    return super().rebalance_to_targets(ts,clipped,prices,**kwargs)
            with patch.object(e,'SelfFinancingLedger',Ledger):
                r=e.run_reference_portfolio_arm(panel,targets,dates,replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000),
                                        Decimal(capital),daily=True,fill_limits=limits)
            rows.append(dict(capital=capital,fee=fee,arm=arm,ret=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills']))
            paths.extend(dict(capital=capital,fee=fee,arm=arm,date=t,nav=v) for t,v in r['daily_nav'].items())
            print(rows[-1],flush=True)
pd.DataFrame(rows).to_csv(OUT/'liquidation_budget.csv',index=False)
pd.DataFrame(paths).to_csv(OUT/'liquidation_paths.csv',index=False)
