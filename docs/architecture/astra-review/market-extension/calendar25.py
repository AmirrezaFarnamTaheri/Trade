"""Calendar-window paper replay and intraday event sensitivity."""
import sys
from collections import Counter
from unittest.mock import patch
import numpy as np
import pandas as pd
from candle_study import OUT, ROOT
sys.path.insert(0,str(OUT.parent/"windows"))
import run as harness
import gym.services.promoted_portfolio as engine

dest=OUT/"calendar25"
dest.mkdir(exist_ok=True)
db=engine.open_readonly_market_db(ROOT/"data/live/market.db")
with engine.readonly_snapshot(db):
    panel={s:engine.load_keyed_candles(db,s,"1d") for s in engine.BASE_13_SYMBOLS}
db.close()
targets,_,_=engine.build_frozen_slow_targets(panel)
op=pd.DataFrame({s:{b.ts_start.date():float(b.open) for b in bars} for s,bars in panel.items()})
fills_log=[]; summaries=[]; all_days=[]; periods=[]; actions=[]; reviews=[]
for months,count in [(1,10),(3,10),(6,5)]:
    starts=pd.date_range("2025-07-01",pd.Timestamp("2026-11-01")-pd.DateOffset(months=months),freq="MS")
    for idx in np.linspace(0,len(starts)-1,count).round().astype(int):
        first=starts[idx]; start=first.date(); end=(first+pd.DateOffset(months=months)).date()
        key=f"{months}m-{start}"; ts=[t for t in sorted(targets) if start<=t.date()<end]
        assert len(ts)==(end-start).days
        dates=iter(ts); raw_capture=[]; baseline=None; original=engine.apply_cost_aware_band
        def observe(raw,current,**opts):
            chosen=original(raw,current,**opts)
            day=next(dates).date()
            for s in current:
                w=current.get(s,0); t=chosen.get(s,0); r=raw.get(s,0)
                act=("enter" if w<=1e-7 and t>1e-6 else "exit" if w>1e-6 and t<=1e-7 else
                     "add" if t>w+1e-6 else "trim" if t<w-1e-6 else "blocked_entry" if w<=1e-7 and r>1e-6 else "hold" if w>1e-6 else "flat")
                raw_capture.append(dict(window=key,date=day,symbol=s,action=act,prior=w,raw=r,target=t))
            return chosen
        arms={}
        for arm,kw in [('incumbent',{}),('immediate',dict(use_cost_aware_band=False)),('scaled40',dict(exposure_scale=.4)),('gated',dict(enable_v3_gates=True)),('half_gold',{}),('cash',{})]:
            proposals=targets if arm not in ('half_gold','cash') else {t:({'XAUTUSDT':.5} if arm=='half_gold' else {}) for t in ts}
            harness.attribution.clear()
            rebalance=engine.SelfFinancingLedger.rebalance_to_targets
            def record_fills(account,stamp,weights,prices,**options):
                before=dict(account.units)
                executed=rebalance(account,stamp,weights,prices,**options)
                for f in executed:
                    category=('enter' if not before.get(f.symbol) else 'add') if f.side=='BUY' else ('trim' if account.units[f.symbol] else 'exit')
                    fills_log.append(dict(window=key,date=stamp.date(),symbol=f.symbol,action=category,price=float(f.price),notional=float(f.notional_quote)))
                return executed
            with patch.object(engine,'apply_cost_aware_band',observe if arm=='incumbent' else original), patch.object(engine.SelfFinancingLedger,'rebalance_to_targets',record_fills if arm=='incumbent' else rebalance):
                daily,r=harness.capture_arm(panel,proposals,ts,arm,**kw)
            a=pd.DataFrame(daily);a['window']=key;a['arm']=arm;a['daily_pct']=100*a.nav.pct_change();a.loc[0,'daily_pct']=a.nav[0]/10-100
            all_days.append(a);arms[arm]=r['ret_pct']
            summaries.append(dict(window=key,months=months,start=start,end=ts[-1].date(),arm=arm,**{k:r[k] for k in ['ret_pct','max_dd_pct','fills','fees_usdt']},exposure=a.exposure.mean(),trade_days=(a.fills>0).sum(),days=len(a)))
            if arm!='incumbent':continue
            baseline=a; att=pd.DataFrame(harness.attribution)
            contrib=att.groupby('symbol').pnl.sum().sort_values() if len(att) else pd.Series(dtype=float)
            drag=contrib.index[0] if len(contrib) else 'none';drag_amt=contrib.min() if len(contrib) else 0
            for size in (3,7,14,'month','whole'):
                groups=(pd.to_datetime(a.date).dt.month if size=='month' else np.zeros(len(a)) if size=='whole' else np.arange(len(a))//size)
                for _,g in a.groupby(groups,sort=False):
                    path=np.r_[1,(1+g.daily_pct/100).cumprod()]
                    periods.append(dict(window=key,horizon=size,start=g.date.iloc[0],end=g.date.iloc[-1],days=len(g),net=100*(path[-1]-1),dd=100*max(1-path/np.maximum.accumulate(path)),fills=g.fills.sum(),fees=g.fees.sum(),exposure=g.exposure.mean()))
        actions.extend(raw_capture)
        best=max(arms,key=arms.get);a=baseline;worst=a.loc[a.daily_pct.idxmin()];counts=Counter(x['action'] for x in raw_capture)
        reviews.append(dict(window=key,net=arms['incumbent'],winning_arm=best,winner_net=arms[best],weakest_asset=drag,asset_pnl=drag_amt,fees=a.fees.sum(),worst_day=worst.date,worst_pct=worst.daily_pct,trade_days=(a.fills>0).sum(),fills=a.fills.sum(),days=len(a),mean_exposure=a.exposure.mean(),target_entries=counts['enter'],target_exits=counts['exit'],blocked=counts['blocked_entry']))
for name,rows in [('fills',fills_log),('arms',summaries),('intervals',periods),('decisions',actions),('reviews',reviews)]:
    pd.DataFrame(rows).to_csv(dest/(name+'.csv'),index=False)
pd.concat(all_days).to_csv(dest/'daily.csv',index=False)
# Equal weight each observed trading date; challenge pooled event returns and more expensive fills.
hf=[]
for market in ['intraday','expanded_TMN','expanded_USDT']:
    x=pd.read_csv(OUT/(market+'_events.csv'))
    for (sel,h),g in x.groupby(['selected','h']):
        for signal in ['breakout','washout','momentum','drop']:
            z=g[(g[signal]==1)&(g.paired==1)]
            if z.empty:continue
            day=z.groupby('date').gross_bp.mean()
            hf.append(dict(market=market,low_corr=sel,minutes=h,signal=signal,paired=len(z),ready=g[signal].sum(),dates=len(day),avg_daily_gross_bp=day.mean(),worst_day_bp=day.min(),net16=((1+day.mean()/10000)*.9984/1.0016-1)*10000,net40=((1+day.mean()/10000)*.996/1.004-1)*10000))
pd.DataFrame(hf).to_csv(dest/'intraday.csv',index=False)

