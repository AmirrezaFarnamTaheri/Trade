"""Causal buy throttles on top of the native six-hour residual account."""
import argparse
from dataclasses import replace
from decimal import Decimal
from functools import lru_cache
from unittest.mock import patch
import hashlib
import pandas as pd
from candle_study import OUT,ROOT
import gym.services.promoted_portfolio as e
from gym.domain import strategy_sleeves as ss
from gym.domain import covariance_models as a

parser=argparse.ArgumentParser()
parser.add_argument('--resets',action='store_true')
args=parser.parse_args()
db=e.open_readonly_market_db(ROOT/'data/live/market.db')
digest=hashlib.sha256()
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
    hourly={s:{b.ts_start:b for b in e.load_keyed_candles(db,s,'1h',limit=100000)} for s in panel}
db.close()
for bars in [panel,hourly]:
    for s,v in bars.items():
        for b in (v.values() if isinstance(v,dict) else v):
            digest.update(repr(b).encode())
targets,_,_=e.build_frozen_slow_targets(panel)
signals=ss.compute_slow_sleeves(panel,e.BASE_13_SYMBOLS)
dated=a.build_dated_returns_index(panel,e.BASE_13_SYMBOLS)
original=a.build_pairwise_horizon_cov
execute=e.execute_daily_schedule
@lru_cache(None)
def cov(names,t):return original(dated,names,t)
prices=pd.DataFrame({s:pd.Series({b.ts_avail:b.close for b in bars}) for s,bars in panel.items()})
prices=prices.asfreq('D')
momentum=prices.drop(columns='XAUTUSDT').pct_change(7,fill_method=None)
breadth=(momentum>0).sum(axis=1)/momentum.count(axis=1)
stress=(breadth<.4)&(breadth<breadth.shift(3))&(momentum.count(axis=1)>=10)
# Seeded negative control has the same calendar prevalence over the analysis period.
dates=sorted(t for t in targets if '2025-07-01'<=str(t.date())<='2026-11-24')
scrambled=stress.reindex(dates).sample(frac=1,random_state=427).to_numpy()
placebo=dict(zip(dates,scrambled))
arms=['six_hourly','always_half','breadth_half','placebo_half','no_chase']
windows=pd.read_csv(OUT/'carbon_benchmark.csv').window.drop_duplicates().tolist() if args.resets else ['continuous']
rows=[];paths=[]
def run(arm,calendar,fee,capital):
    def adjust(ledger,ts,weights,marks,tradable,hours,slots):
        weights=weights.copy()
        nav=ledger.mark_nav(marks)
        for s in tradable:
            if s=='XAUTUSDT':continue
            held=float(ledger.units.get(s,0)*marks[s]/nav)
            request=weights.get(s,0)-held
            if request<=0:continue
            hot=momentum.at[ts,s]>.10 if s in momentum and ts in momentum.index else False
            slow=(arm=='always_half' or (arm=='breadth_half' and stress.get(ts,False)) or
                  (arm=='placebo_half' and placebo[ts]) or (arm=='no_chase' and hot))
            if slow:weights[s]=held+.5*request
        return execute(ledger,ts,weights,marks,tradable,hours,slots)
    with patch.object(e,'execute_daily_schedule',adjust):
        return e.run_reference_portfolio_arm(panel,targets,calendar,replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000),Decimal(capital),daily=True,hourly=hourly)
with patch.object(ss,'compute_slow_sleeves',return_value=signals),patch.object(a,'build_dated_returns_index',return_value=dated),patch.object(a,'build_pairwise_horizon_cov',side_effect=lambda _,n,t:cov(n,t)):
    for window in windows:
        if args.resets and window=='continuous':continue
        calendar=dates
        if window!='continuous':
            months,start=window.split('m-');lo=pd.Timestamp(start,tz='UTC');hi=lo+pd.DateOffset(months=int(months))
            calendar=[t for t in dates if lo<=t<hi]
        for fee in ([40] if args.resets else [16,40]):
            for capital in ([1000] if args.resets else [1000,100000]):
                for arm in arms:
                    r=run(arm,calendar,fee,capital)
                    rows.append(dict(window=window,fee=fee,capital=capital,arm=arm,ret=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills']))
                    paths.extend(dict(window=window,fee=fee,capital=capital,arm=arm,date=t,nav=v) for t,v in r['daily_nav'].items())
        print(window,flush=True)
suffix='resets' if args.resets else 'continuous'
pd.DataFrame(rows).to_csv(OUT/f'refinement_{suffix}.csv',index=False)
pd.DataFrame(paths).to_csv(OUT/f'refinement_{suffix}_nav.csv',index=False)
(OUT/f'refinement_{suffix}.sha256').write_text(digest.hexdigest())
