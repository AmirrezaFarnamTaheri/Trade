"""Paired closed-loop and defensive experiments at daily opens."""
import csv
import argparse
from decimal import Decimal
from dataclasses import replace
from functools import lru_cache
from unittest.mock import patch
import hashlib
import json
from candle_study import OUT,ROOT,write
import gym.services.promoted_portfolio as e
from gym.domain import covariance_models as a
from gym.domain.strategy_sleeves import compute_slow_sleeves

parser=argparse.ArgumentParser()
parser.add_argument("--fill-stress",action="store_true")
parser.add_argument("--group-budget",action="store_true")
parser.add_argument("--omit",choices=e.BASE_13_SYMBOLS)
args=parser.parse_args()
fill_stress=args.fill_stress
group_budget=args.group_budget
db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
db.close()
digest=hashlib.sha256()
for sym,bars in sorted(panel.items()):
    for b in bars:digest.update(repr((sym,b)).encode())
baseline,_,_=e.build_frozen_slow_targets(panel)
signals=compute_slow_sleeves(panel,e.BASE_13_SYMBOLS)
returns=a.build_dated_returns_index(panel,e.BASE_13_SYMBOLS)
gold,weak=e.conditional_gold_targets(panel,{t:{} for t in baseline},.95)
@lru_cache(None)
def cov(t,syms):return a.build_pairwise_horizon_cov(returns,syms,t)
with (OUT/'calendar25/arms.csv').open() as f:
    windows=[(r['window'],r['start'],r['end']) for r in csv.DictReader(f) if r['arm']=='incumbent']
from datetime import date,timedelta
veto=set()
if group_budget:
    with (OUT/'daily_event_details.csv').open() as f:
        for r in csv.DictReader(f):
            if r['signal'] in ('failed_break','washout'):
                for lag in range(3):
                    veto.add((date.fromisoformat(r['date'])+timedelta(days=lag),r['symbol'].split(':')[-1]))
rows=[]
paths=[]
for window,start,end in [('continuous','2025-07-01','2026-11-24')]+([] if fill_stress or group_budget or args.omit else windows):
    dates=[t for t in sorted(baseline) if start<=str(t.date())<=end]
    for fee in ((16,40,65) if window=='continuous' and not args.omit else (16,)):
        decision_fee=16 if fill_stress else fee
        policy=replace(e.SlowCorePolicy(),leg_fee_rate=decision_fee/10000)
        for arm in (('combined',) if args.omit else ('group_budget','group_gate') if group_budget else ('base','defense','risk_signal','combined','combined_dd')):
            nav=[];book=[];streak={}
            class Ledger(e.SelfFinancingLedger):
                def __init__(self,*args,**kw):
                    kw["fee_rate"]=Decimal(fee)/10000
                    super().__init__(*args,**kw);book.append(self)
                def mark_nav(self,prices):
                    result=super().mark_nav(prices);self.current=float(result);return result
                def rebalance_to_targets(self,*args,**kw):
                    fills=super().rebalance_to_targets(*args,**kw);nav.append(float(self.mark_nav(args[2])));return fills
            def target(t,w):
                v=baseline[t]
                if group_budget or arm in ('risk_signal','combined','combined_dd'):
                    sig=dict(signals[t]);syms=tuple(s for s in e.BASE_13_SYMBOLS if s in sig and s!=args.omit)
                    if 'XAUTUSDT' in sig and sig['XAUTUSDT'].s5_defensive_gold==0:
                        sig['XAUTUSDT']=replace(sig['XAUTUSDT'],s5_defensive_gold=None)
                    v=dict(zip(syms,a.solve_s1_s5_admm_weights(syms,sig,tuple(w[s] for s in syms),cov(t,syms),fee_rate=decision_fee/10000)))
                if group_budget:
                    stressed=t in weak or book[0].current<.96*max([book[0].current]+nav[-10:])
                    saved=a.solve_convex_portfolio
                    def limit(problem):
                        crypto=tuple(i for i,s in enumerate(syms) if s!='XAUTUSDT')
                        metal=tuple(i for i,s in enumerate(syms) if s=='XAUTUSDT')
                        budget=.8*sum(v[syms[i]] for i in crypto) if stressed else .95
                        return saved(replace(problem,underlying_groups={'crypto':crypto},
                                             max_underlying_weight=budget,issuer_groups={'metal':metal},
                                             max_issuer_weight=.20))
                    with patch.object(a,'solve_convex_portfolio',limit):
                        v=dict(zip(syms,a.solve_s1_s5_admm_weights(syms,sig,tuple(w[s] for s in syms),cov(t,syms),fee_rate=decision_fee/10000)))
                dd=arm=='combined_dd' and book[0].current<.96*max([book[0].current]+nav[-10:])
                if arm in ('defense','combined','combined_dd') and (t in weak or dd):
                    v={s:x*(1 if s=='XAUTUSDT' else .8) for s,x in v.items()}
                    v['XAUTUSDT']=min(.30,v.get('XAUTUSDT',0)+gold[t].get('XAUTUSDT',0),max(0,.95-sum(x for s,x in v.items() if s!='XAUTUSDT')))
                if args.omit:v.pop(args.omit,None)
                return v
            original_band=e.apply_cost_aware_band
            stamp=iter(dates)
            def gate(raw,current,**kw):
                date=next(stamp)
                targets=original_band(raw,current,**kw)
                for sym,w in current.items():
                    r=raw.get(sym,0)
                    streak[sym]=streak.get(sym,0)+1 if w==0 and r>=.02 else 0
                    if w==0 and streak[sym]>=2:targets[sym]=r
                    if w>0 and r-w>=.02:targets[sym]=r
                    if w>0 and r>w and (date.date(),sym) in veto:targets[sym]=w
                scale=min(1,.95/max(1e-12,sum(targets.values())))
                return {s:v*scale for s,v in targets.items()}
            with patch.object(e,'SelfFinancingLedger',Ledger),patch.object(e,'apply_cost_aware_band',gate if arm=='group_gate' else original_band):
                r=e._simulate_reference_arm(panel,baseline,dates,arm_name=arm,policy=policy,target_provider=target)
            if fill_stress and fee==16:
                previous=1000
                for t,n in zip(dates,nav,strict=True):
                    paths.append(dict(arm=arm,date=t.date(),net=n/previous-1,nav=n))
                    previous=n
            rows.append(dict(window=window,fee_bp=fee,arm=arm,net=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills'],fees=r['fees_usdt'],input_sha256=digest.hexdigest()))
    write(f'v2_omit_{args.omit}.csv' if args.omit else 'v2_groups.csv' if group_budget else 'v2_fill_stress.csv' if fill_stress else 'v2_combined.csv',rows)

if paths:write("v2_paths.csv",paths)
