"""Paired tests of reserving a fifth of the risk budget for gold or cash."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from candle_study import OUT,ROOT
import gym.services.promoted_portfolio as e
sys.path.insert(0,str(OUT.parent/'windows'))
import run as h
db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
close=pd.DataFrame({s:{b.ts_start:float(b.close) for b in v} for s,v in panel.items()}).sort_index()
mom=close.pct_change(21,fill_method=None).shift()
crypto=mom.drop(columns='XAUTUSDT')
breadth=(crypto>0).sum(axis=1)/crypto.count(axis=1)
rows=[]
for months,n in [(1,10),(3,10),(6,5)]:
    starts=pd.date_range('2025-07-01',pd.Timestamp('2026-11-01')-pd.DateOffset(months=months),freq='MS')
    for idx in np.linspace(0,len(starts)-1,n).round().astype(int):
        st=starts[idx];en=st+pd.DateOffset(months=months)
        ts=[t for t in sorted(targets) if st.date()<=t.date()<en.date()]
        for arm in ['reserve_cash','constant_gold','gold_when_weak','cash_when_weak']:
            modified={};used=0
            for t in ts:
                defensive=breadth[t]<.5 and mom.loc[t,'XAUTUSDT']>0
                active=arm in ('reserve_cash','constant_gold') or defensive
                v={s:w*(.8 if active else 1) for s,w in targets[t].items()}
                if active and arm in ('constant_gold','gold_when_weak'):v['XAUTUSDT']=v.get('XAUTUSDT',0)+.19
                modified[t]=v;used+=active
            h.attribution.clear()
            _,r=h.capture_arm(panel,modified,ts,arm)
            rows.append(dict(window=f'{months}m-{st.date()}',arm=arm,active_days=used,net=r['ret_pct'],fees=r['fees_usdt'],fills=r['fills'],dd=r['max_dd_pct']))
pd.DataFrame(rows).to_csv(OUT/'calendar25'/'reserve.csv',index=False)
