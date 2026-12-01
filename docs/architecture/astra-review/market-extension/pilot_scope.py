"""Joint asset-scope and ticket-size counterfactual on the actual daily account."""
from dataclasses import replace
from decimal import Decimal
from functools import lru_cache
from unittest.mock import patch
import json
import pandas as pd
from candle_study import OUT,ROOT
import gym.services.promoted_portfolio as e
from gym.domain import covariance_models as a
from gym.domain import strategy_sleeves as ss

policy=json.loads((ROOT/'data/live/arm-policy.json').read_text())
allowed=set(policy['symbols'])
ceiling=Decimal(policy['max_order_quote'])
db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
    limits=e._load_opening_capacity(db,None)
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
dates=sorted(t for t in targets if '2025-07-01'<=str(t.date())<='2026-11-24')
signals=ss.compute_slow_sleeves(panel,e.BASE_13_SYMBOLS)
dated=a.build_dated_returns_index(panel,e.BASE_13_SYMBOLS)
original=a.build_pairwise_horizon_cov
@lru_cache(None)
def cov(names,t):return original(dated,names,t)
rows=[]
with patch.object(ss,'compute_slow_sleeves',return_value=signals), patch.object(a,'build_dated_returns_index',return_value=dated), patch.object(a,'build_pairwise_horizon_cov',side_effect=lambda _,n,t:cov(n,t)):
    for arm in ['all','scope','scope_and_ticket']:
        for fee in (16,40):
            class Ledger(e.SelfFinancingLedger):
                def rebalance_to_targets(self,ts,weights,prices,*,tradable_symbols,max_fill_units):
                    if arm!='all':tradable_symbols=tradable_symbols&allowed
                    if arm=='scope_and_ticket':
                        max_fill_units={s:min(q,ceiling/prices[s]) for s,q in max_fill_units.items() if s in tradable_symbols}
                    return super().rebalance_to_targets(ts,weights,prices,tradable_symbols=tradable_symbols,max_fill_units=max_fill_units)
            with patch.object(e,'SelfFinancingLedger',Ledger):
                r=e.run_reference_portfolio_arm(panel,targets,dates,replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000),Decimal(1000),fill_limits=limits)
            rows.append(dict(arm=arm,fee=fee,ret=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills']))
pd.DataFrame(rows).to_csv(OUT/'pilot_scope_results.csv',index=False);print(rows)
