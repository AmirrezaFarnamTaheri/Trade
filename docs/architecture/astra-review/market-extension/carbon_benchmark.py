"""Carbon feedback benchmark. Replay actual holdings through the canonical paper ledger."""
import csv
from bisect import bisect_right
from dataclasses import replace
from datetime import date,timedelta
from functools import lru_cache
import numpy as np
from candle_study import OUT,ROOT,write
import gym.services.promoted_portfolio as e
from gym.domain import covariance_models as a
from gym.domain.strategy_sleeves import compute_slow_sleeves

db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
db.close()
baseline,_,_=e.build_frozen_slow_targets(panel)
signals=compute_slow_sleeves(panel,e.BASE_13_SYMBOLS)
returns=a.build_dated_returns_index(panel,e.BASE_13_SYMBOLS)
pol=e.SlowCorePolicy()
defensive,active=e.conditional_gold_targets(panel,baseline,pol.max_gross_weight)

@lru_cache(None)
def covariance(ts,syms,repaired):
    if not repaired:return a.build_shrunk_horizon_cov(returns,syms,ts)
    return a.build_pairwise_horizon_cov(returns,syms,ts)

def provider(arm):
    def target(ts,weights):
        sig=signals[ts]
        syms=tuple(s for s in e.BASE_13_SYMBOLS if s in sig and (arm!='ex_gold' or s!='XAUTUSDT'))
        repaired=arm in ('risk','risk_signal','ex_gold')
        if arm=='risk_signal' and 'XAUTUSDT' in sig and sig['XAUTUSDT'].s5_defensive_gold==0:
            sig=dict(sig);sig['XAUTUSDT']=replace(sig['XAUTUSDT'],s5_defensive_gold=None)
        sol=a.solve_s1_s5_admm_weights(syms,sig,tuple(weights[s] for s in syms),covariance(ts,syms,repaired),fee_rate=pol.leg_fee_rate)
        return dict(zip(syms,sol))
    return target
with (OUT/'calendar25/arms.csv').open() as f:
    windows=[(r['window'],r['start'],r['end']) for r in csv.DictReader(f) if r['arm']=='incumbent']
rows=[]
for name,start,end in [('continuous','2025-07-01','2026-11-24')]+windows:
    ts=[t for t in sorted(baseline) if start<=str(t.date())<=end]
    for arm in ('base','closed','closed_immediate','risk','risk_signal','ex_gold','defensive'):
        opts={} if arm in ('base','defensive') else dict(target_provider=provider(arm))
        result=e._simulate_reference_arm(panel,defensive if arm=='defensive' else baseline,ts,arm_name=arm,policy=pol,use_cost_aware_band=arm!='closed_immediate',**opts)
        rows.append(dict(window=name,arm=arm,days=len(ts),net=result['ret_pct'],dd=result['max_dd_pct'],fills=result['fills'],fees=result['fees_usdt']))
    write('carbon_benchmark.csv',rows)
