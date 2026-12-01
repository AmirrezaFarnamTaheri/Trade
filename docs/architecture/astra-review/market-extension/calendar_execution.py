"""Run exit-only minimum-notional sensitivity and entry-side band ablations."""
from decimal import Decimal
from unittest.mock import patch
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

base=e.SelfFinancingLedger
band=e.apply_cost_aware_band
rows=[]
for w in pd.read_csv(OUT/'calendar25'/'reviews.csv').itertuples():
    n,day=w.window.split('-',1);st=pd.Timestamp(day); en=st+pd.DateOffset(months=int(n[:-1]))
    ts=[t for t in sorted(targets) if st.date()<=t.date()<en.date()]
    for arm in ['small_exit','entry_immediate','increase_immediate','decrease_immediate']:
        def choose(raw,current,**kw):
            chosen=band(raw,current,**kw)
            if arm=='small_exit':return chosen
            for s in current:
                r=raw.get(s,0);c=current[s]
                release=(arm=='entry_immediate' and not c and r>0 or arm=='increase_immediate' and r>c or arm=='decrease_immediate' and r<c)
                if release:chosen[s]=r
            gross=sum(chosen.values());cap=kw['max_gross']
            return {s:v*min(1,cap/max(gross,1e-12)) for s,v in chosen.items()}
        class DustLedger(base):
            def rebalance_to_targets(self,ts,weights,prices,**opts):
                if arm=='small_exit':
                    small={s for s,q in self.units.items() if s in prices and 0<q*prices[s]<self.min_trade_notional and not weights.get(s)}
                    if small:
                        old=self.min_trade_notional;self.min_trade_notional=Decimal('0.00000001')
                        first=super().rebalance_to_targets(ts,weights,prices,tradable_symbols=small & opts['tradable_symbols'])
                        self.min_trade_notional=old
                        return first+super().rebalance_to_targets(ts,weights,prices,**opts)
                return super().rebalance_to_targets(ts,weights,prices,**opts)
        h.attribution.clear()
        with patch.object(e,'SelfFinancingLedger',DustLedger),patch.object(e,'apply_cost_aware_band',choose):
            _,r=h.capture_arm(panel,targets,ts,arm)
        rows.append(dict(window=w.window,arm=arm,net=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills'],fees=r['fees_usdt']))
pd.DataFrame(rows).to_csv(OUT/'calendar25'/'execution.csv',index=False)
