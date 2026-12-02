"""Freeze daily desired units using the previous close. Retry residuals chronologically."""
import argparse
from decimal import Decimal as D
from dataclasses import replace
from functools import lru_cache
from unittest.mock import patch
import numpy as np
import pandas as pd
from candle_study import OUT, ROOT
import gym.services.promoted_portfolio as e
from gym.domain import covariance_models as a
from gym.domain import strategy_sleeves as ss

parser=argparse.ArgumentParser()
parser.add_argument("--adverse", action="store_true")
parser.add_argument("--resets", action="store_true")
parser.add_argument("--side-study", action="store_true")
args=parser.parse_args()
adverse=args.adverse
side_study=args.side_study
db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
    hours={s:{b.ts_start:b for b in e.load_keyed_candles(db,s,'1h',limit=100000)} for s in panel}
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
# Preserve the original signal and risk inputs. Supply previous closes for daily proposal marks.
marks={s:{} for s in panel}; modified={}
for s,bars in panel.items():
    previous={b.ts_avail:b.close for b in bars}
    modified[s]=[replace(b,open=previous.get(b.ts_start,b.open)) for b in bars]
    marks[s]={b.ts_start:D(str(b.close)) for b in bars}
signals=ss.compute_slow_sleeves(panel,e.BASE_13_SYMBOLS)
dated=a.build_dated_returns_index(panel,e.BASE_13_SYMBOLS)
original=a.build_pairwise_horizon_cov

@lru_cache(None)
def cov(names,t): return original(dated,names,t)
dates=sorted(t for t in targets if '2025-07-01'<=str(t.date())<='2026-11-24')
rows=[];paths=[]
with patch.object(ss,'compute_slow_sleeves',return_value=signals),patch.object(a,'build_dated_returns_index',return_value=dated),patch.object(a,'build_pairwise_horizon_cov',side_effect=lambda _,n,t:cov(n,t)):
    original_dates=dates
    windows=pd.read_csv(OUT/'carbon_benchmark.csv').window.drop_duplicates() if args.resets else ['continuous']
    for window in windows:
        if args.resets:
            if window=='continuous':continue
            months,start=window.split('m-')
            lo=pd.Timestamp(start,tz='UTC');hi=lo+pd.DateOffset(months=int(months))
            dates=[t for t in original_dates if lo<=t<hi]
        for fee in ([40] if args.resets else [16,40]):
            for capital in ([100000] if args.resets else [1000,100000]):
                arms=[('buy_retries',[0,6,12,18]),('sell_retries',[0,6,12,18])] if side_study else [('open',[0]),('six_hourly',[0,6,12,18]),('all_hours',range(24))]
                if args.resets:arms=arms[:2]
                for arm,slots in arms:
                    values=[]
                    class Ledger(e.SelfFinancingLedger):
                        def rebalance_to_targets(self,ts,weights,prices,*,tradable_symbols):
                            nav=self.mark_nav(prices)
                            desired={s:nav*D(str(weights.get(s,0)))/prices[s] for s in tradable_symbols if s in prices}
                            residual={s:q-self.units.get(s,D(0)) for s,q in desired.items()}
                            last=dict(prices)
                            for h in slots:
                                t=ts+pd.Timedelta(hours=h)
                                caps={}
                                for s in desired:
                                    b=hours[s].get(t)
                                    if h and ((arm=='buy_retries' and residual[s]<=0) or (arm=='sell_retries' and residual[s]>=0)):
                                        continue
                                    if b and b.volume>0:
                                        price=b.close
                                        if adverse:
                                            extreme=b.high if residual[s]>0 else b.low
                                            price += .25*(extreme-price)
                                        last[s]=D(str(price)); caps[s]=min(abs(residual[s]),D(str(b.volume))/10)
                                value=self.mark_nav(last)
                                local={s:float(max(D(0),self.units.get(s,D(0))+residual[s])*last[s]/value) for s in caps if abs(residual[s])>D('1e-9')}
                                fills=super().rebalance_to_targets(t,local,last,tradable_symbols=set(local),max_fill_units=caps)
                                for f in fills:
                                    residual[f.symbol]-=f.gross_qty if f.side=='BUY' else -f.gross_qty
                                    # Finalize completed gross request including fees taken in base.
                                    if abs(residual[f.symbol])*last[f.symbol]<self.min_trade_notional:residual[f.symbol]=D(0)
                            closing={s:marks[s].get(ts,p) for s,p in last.items()}
                            values.append(float(self.mark_nav(closing)))
                            return []
                    with patch.object(e,'SelfFinancingLedger',Ledger):
                        r=e.run_reference_portfolio_arm(modified,targets,dates,replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000),D(capital))
                    nav=np.array([capital]+values)
                    rows.append(dict(window=window,fee=fee,capital=capital,arm=arm,ret=100*(nav[-1]/capital-1),dd=100*max(1-nav/np.maximum.accumulate(nav)),fills=r['fills']))
                    paths.extend(dict(window=window,fee=fee,capital=capital,arm=arm,date=t,nav=v) for t,v in zip(dates,values))
                    print(rows[-1],flush=True)
pd.DataFrame(rows).to_csv(OUT/('residual_resets.csv' if args.resets else 'residual_sides.csv' if side_study else 'residual_adverse.csv' if adverse else 'residual_accounts.csv'),index=False)
pd.DataFrame(paths).to_csv(OUT/('residual_reset_daily.csv' if args.resets else 'residual_side_daily.csv' if side_study else 'residual_adverse_paths.csv' if adverse else 'residual_paths.csv'),index=False)
