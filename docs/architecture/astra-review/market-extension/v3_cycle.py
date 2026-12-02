"""V3 paired daily paper replays. Load all markets once from one read-only snapshot."""
import argparse
import csv
import hashlib
from dataclasses import replace
from datetime import timedelta
from functools import lru_cache
from unittest.mock import patch
import numpy as np
import pandas as pd
from candle_study import ROOT,OUT,write
import gym.services.promoted_portfolio as e
from gym.domain.strategy_sleeves import compute_slow_sleeves
from gym.domain import covariance_models as a

parser=argparse.ArgumentParser()
parser.add_argument("--extension",action="store_true")
parser.add_argument("--verify-metals-caps",action="store_true")
args=parser.parse_args()
verify_caps=args.verify_metals_caps
extension=args.extension
base=e.BASE_13_SYMBOLS
metals=('XAUTUSDT','PAXGUSDT')
crypto=tuple(s for s in base if s not in metals)
universe=base+('PAXGUSDT',)
members=pd.read_csv(OUT/'v3_members.csv') if extension else None
expanded=tuple(sorted(set(universe)|set(members.symbol))) if extension else universe
db=e.open_readonly_market_db(ROOT/'data/live/market.db')
try:
    with e.readonly_snapshot(db):
        panel={s:e.load_keyed_candles(db,s,'1d') for s in expanded}
        if extension:
            hourly={s:{b.ts_start:b.open for b in e.load_keyed_candles(db,s,'1h') if b.open>0} for s in base}
finally:
    db.close()
digest=hashlib.sha256()
for s in universe:
    for b in panel[s]:digest.update(repr((s,b)).encode())
baseline,_,_=e.build_frozen_slow_targets(panel)
signals=compute_slow_sleeves(panel,base)
pax=compute_slow_sleeves(panel,crypto+('PAXGUSDT',),gold_symbol='PAXGUSDT')
returns=a.build_dated_returns_index(panel,expanded)
if extension:
    extended_signals=compute_slow_sleeves(panel,expanded)
    monthly=members.groupby('month').symbol.apply(set).to_dict()
gold,weak=e.conditional_gold_targets(panel,{t:{} for t in baseline},.95)
byday={s:{b.ts_start:b for b in panel[s]} for s in universe}
@lru_cache(None)
def cov(t,names):
    return a.build_pairwise_horizon_cov(returns,names,t)
@lru_cache(None)
def features(t):
    out={}
    for s in crypto:
        pairs=[(byday[s].get(t-timedelta(days=i)),byday[s].get(t-timedelta(days=i+1))) for i in range(1,61)]
        valid=[(b,p) for b,p in pairs if b and p and b.ts_avail<=t and p.ts_avail<=t and b.close>0 and p.close>0 and b.volume>0]
        impact=[abs(b.close/p.close-1)/(b.close*b.volume) for b,p in valid]
        out[s]=(1-len(valid)/60,float(np.median(impact)) if impact else np.inf)
    return out
signals_trace=pd.read_csv(OUT/'decision_trace.csv').set_index(['date','symbol'])
episodes=pd.read_csv(OUT/'positions.csv')
rows=[]
for r in episodes.itertuples():
    if r.symbol not in crypto:continue
    t=pd.Timestamp(r.start,tz='UTC').to_pydatetime()
    quality=features(t)
    invalid,impact=quality[r.symbol]
    trace=signals_trace.loc[(r.start,r.symbol)]
    rows.append(dict(symbol=r.symbol,start=r.start,end=r.end,state=r.state,net=r.net_pnl,
                     prior_bad_fraction=invalid,amihud=impact,raw_target=trace.raw_target,
                     illiquid=impact>=np.quantile([v[1] for v in quality.values()],.75)))
if not extension and not verify_caps:write('v3_episodes.csv',rows)

solver=a.solve_convex_portfolio
windows=pd.read_csv(OUT/'calendar25/arms.csv').query("arm=='incumbent'")
windows=[('continuous','2025-07-01','2026-11-24')]+list(windows[['window','start','end']].itertuples(index=False,name=None))
if verify_caps:windows.insert(1,("earlier","2022-01-01","2025-06-30"))
result=[];paths=[];approved=[];breaches=[]
for label,start,end in windows:
    dates=[t for t in sorted(baseline) if start<=str(t.date())<=end]
    arms=[('combined',f,m,b) for f in (16,40,65) for m in (.4,1.) for b in ('fixed','scaled')]
    arms.extend((arm,16,1.,'scaled') for arm in ('incumbent','dual','quality','placebo'))
    if extension:
        arms=[(arm,fee,.4,'fixed') for arm in ('dual','bad_activity','impact','joint','expanded') for fee in (16,40)]
        if label=='continuous':arms.append(('timing',16,1.,'scaled'))
    if verify_caps:arms=[(arm,fee,.4,'fixed') for arm in ('dual','impact') for fee in (16,40)]
    for arm,fee,mult,band in arms:
        policy=replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000,fee_band_multiplier=0 if band=='fixed' else 20)
        hits=[];nav=[];maxmetal=[];maxissuer=[]
        class Ledger(e.SelfFinancingLedger):
            def rebalance_to_targets(self,ts,weights,prices,**kw):
                fill=super().rebalance_to_targets(ts,weights,prices,**kw)
                n=self.mark_nav(prices);nav.append(float(n))
                if arm=='timing':approved.extend(fill)
                w=self.current_weights(metals,prices)
                maxmetal.append(sum(w));maxissuer.append(max(w))
                if verify_caps and (sum(w)>.3000001 or max(w)>.2000001):
                    breaches.append(dict(window=label,arm=arm,fee=fee,date=ts.date(),xaut=w[0],paxg=w[1],
                        xaut_tradable=metals[0] in kw['tradable_symbols'],paxg_tradable=metals[1] in kw['tradable_symbols']))
                return fill
        def target(t,w):
            if arm=='incumbent':return baseline[t]
            sig=dict(signals[t])
            is_dual=arm in ('dual','bad_activity','impact','joint','expanded')
            if arm=='expanded':sig={s:v for s,v in extended_signals.get(t,{}).items() if s in monthly.get(t.strftime('%Y-%m'),set()) or s in metals}
            if is_dual and t in pax and 'PAXGUSDT' in pax[t]:sig['PAXGUSDT']=pax[t]['PAXGUSDT']
            names=tuple(s for s in (expanded if arm=="expanded" else universe) if s in sig)
            for s in metals:
                if s not in sig:continue
                v=sig[s]
                if is_dual and t in weak and (v.s1_trend or 0)>=-.25:
                    # A positive defensive forecast in both metals, calibrated to breadth weakness.
                    prior=[byday[k].get(t-timedelta(days=1)) for k in crypto]
                    older=[byday[k].get(t-timedelta(days=22)) for k in crypto]
                    observed=[b.close>p.close for b,p in zip(prior,older) if b and p and b.clock_complete and p.clock_complete and b.ts_avail<=t and p.ts_avail<=t and p.close>0]
                    boost=1-2*sum(observed)/len(observed)
                    sig[s]=replace(v,s5_defensive_gold=max(boost,v.s5_defensive_gold or 0))
                elif v.s5_defensive_gold==0:sig[s]=replace(v,s5_defensive_gold=None)
            def group_solve(problem):
                ix=tuple(i for i,s in enumerate(names) if s in metals)
                return solver(replace(problem,underlying_groups={'metals':ix},max_underlying_weight=.30,
                                      issuer_groups={names[i]:(i,) for i in ix},max_issuer_weight=.20))
            with patch.object(a,'solve_convex_portfolio',group_solve if is_dual else solver):
                solution=a.solve_s1_s5_admm_weights(names,sig,tuple(w[s] for s in names),cov(t,names),fee_rate=mult*fee/10000)
            v=dict(zip(names,solution))
            if t in weak:
                v={s:x if s in metals else .8*x for s,x in v.items()}
                if not is_dual:v[metals[0]]=min(.30,v.get(metals[0],0)+gold[t].get(metals[0],0),max(0,.95-sum(x for s,x in v.items() if s not in metals)))
            if arm in ('quality','placebo','bad_activity','impact','joint'):
                q=features(t);threshold=np.quantile([v[1] for v in q.values()],.75)
                excluded={s for s,(bad,ill) in q.items() if bad>.10 or ill>=threshold}
                if arm=='bad_activity':excluded={s for s,(bad,ill) in q.items() if bad>.10}
                if arm=='impact':excluded={s for s,(bad,ill) in q.items() if ill>=threshold}
                if arm=='placebo':
                    excluded=set(sorted(crypto,key=lambda s:hashlib.sha256(f'v3/{t}/{s}'.encode()).digest())[:len(excluded)])
                for s in excluded:
                    if not w[s] and v.get(s,0)>0:v[s]=0;hits.append((t,s))
            return v
        with patch.object(e,'BASE_13_SYMBOLS',expanded if arm=='expanded' else universe if arm in ('dual','bad_activity','impact','joint') else base),patch.object(e,'SelfFinancingLedger',Ledger):
            r=e._simulate_reference_arm(panel,baseline,dates,arm_name=arm,policy=policy,target_provider=target,enforce_holdings_caps=verify_caps)
        result.append(dict(window=label,arm=arm,fee=fee,l1_multiplier=mult,band=band,net=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills'],fees=r['fees_usdt'],suppressed=len(hits),peak_metals=max(maxmetal),peak_issuer=max(maxissuer),input_digest=digest.hexdigest()))
        if arm=='timing':
            from v3_timing import replay
            replay(approved,hourly,byday,dates)
        if label=='continuous':
            paths.extend(dict(date=t.date(),arm=arm,fee=fee,mult=mult,band=band,nav=n) for t,n in zip(dates,nav,strict=True))
    if verify_caps:
        for row in result[-len(arms):]:
            row.update(start=dates[0].date(),end=dates[-1].date(),days=len(dates))
        pd.DataFrame(breaches,columns=['window','arm','fee','date','xaut','paxg','xaut_tradable','paxg_tradable']).to_csv(OUT/'metals_cap_exceptions.csv',index=False)
        write('metals_holdings_caps.csv',result)
        continue
    write('v3_extension.csv' if extension else 'v3_replays.csv',result)
    if label=='continuous':write('v3_extension_paths.csv' if extension else 'v3_paths.csv',paths)
