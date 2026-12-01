"""Closed-loop first-hour participation sensitivity; volume controls simulated settlement."""
from dataclasses import replace
from decimal import Decimal
from unittest.mock import patch
import pandas as pd
from candle_study import OUT, ROOT
import gym.services.promoted_portfolio as engine

import argparse
parser=argparse.ArgumentParser()
parser.add_argument("--delay-buys",action="store_true")
delay_buys=parser.parse_args().delay_buys

db=engine.open_readonly_market_db(ROOT/'data/live/market.db')
with engine.readonly_snapshot(db):
    panel={s:engine.load_keyed_candles(db,s,'1d') for s in engine.BASE_13_SYMBOLS}
    prior={}
    volumes={}
    for symbol in panel:
        if delay_buys:
            prior[symbol]={str((pd.Timestamp(t)+pd.Timedelta(hours=1)).date()):float(v)
                           for t,v in db.execute("select t,v from venue_candles where resolution='1h' and instrument_id=? and substr(t,12,2)='23'",('wallex:'+symbol,))}
        records=db.execute("select t,v from venue_candles where resolution='1h' and instrument_id=? and substr(t,12,2)='00'",('wallex:'+symbol,))
        volumes[symbol]={t[:10]:float(v) for t,v in records}
db.close()
targets,_,_=engine.build_frozen_slow_targets(panel)
rows=[]
details=[]
for period,start,end in [('earlier','2024-01-01','2025-06-30'),('discovery','2025-07-01','2026-11-24')]:
    dates=sorted(t for t in targets if start<=str(t.date())<=end)
    for fee in (16,40):
        for participation in ((.1,) if delay_buys else (None,1,.1)):
            class Ledger(engine.SelfFinancingLedger):
                def rebalance_to_targets(self,ts,weights,prices,*,tradable_symbols):
                    if participation is not None:
                        weights=weights.copy()
                        tradable_symbols=set(tradable_symbols)
                        nav=float(self.mark_nav(prices))
                        for symbol in tuple(tradable_symbols):
                            capacity=volumes[symbol].get(str(ts.date()))
                            if not capacity or capacity<=0:
                                tradable_symbols.remove(symbol)
                                continue
                            px=float(prices[symbol])
                            current=float(self.units.get(symbol,0))*px/nav
                            band=capacity*participation*px/nav
                            if delay_buys and prior[symbol].get(str(ts.date()))==0 and weights.get(symbol,0)>current:
                                band=0
                            weights[symbol]=min(current+band,max(current-band,weights.get(symbol,0)))
                    fills=super().rebalance_to_targets(ts,weights,prices,tradable_symbols=tradable_symbols)
                    for f in (fills if participation is None and fee==16 else []):
                        v=volumes[f.symbol].get(str(ts.date()))
                        details.append(dict(period=period,date=ts,symbol=f.symbol,side=f.side,qty=float(f.gross_qty),volume=v,notional=float(f.gross_qty*f.price)))
                    return fills
            with patch.object(engine,'SelfFinancingLedger',Ledger):
                r=engine.run_reference_portfolio_arm(panel,targets,dates,replace(engine.SlowCorePolicy(),leg_fee_rate=fee/10000),Decimal(1000))
            rows.append(dict(period=period,fee=fee,participation=str(participation),days=len(dates),
                             ret=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills']))
            print(rows[-1],flush=True)
pd.DataFrame(rows).to_csv(OUT/('capacity_delay_buys.csv' if delay_buys else 'capacity_replay.csv'),index=False)

if details:
    pd.DataFrame(details).to_csv(OUT/'capacity_baseline_fills.csv',index=False)
