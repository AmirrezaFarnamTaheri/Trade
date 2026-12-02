"""Design only. Round proposed ticket units before every ledger fill."""
from collections import Counter
from contextlib import closing
from dataclasses import replace
from decimal import Decimal as D, ROUND_DOWN
from functools import lru_cache
import json
from unittest.mock import patch

import pandas as pd

from candle_study import OUT
from venue_routing import END, latest, levels, snapshot
import gym.services.promoted_portfolio as engine
from gym.domain import strategy_sleeves
from gym.services.experiments import admm_helpers

SYMBOLS = ("BTCUSDT","ETHUSDT","XAUTUSDT")
CAPS = (5,10,15,25)


def specs(con):
    history={}
    for s in SYMBOLS:
        rows=con.execute("SELECT valid_from,valid_to,spec FROM instrument_specs WHERE instrument_id=? ORDER BY valid_from",("wallex:"+s,)).fetchall()
        history[s]=[]
        for lo,hi,blob in rows:
            rec=json.loads(blob)
            rule=None
            if all(k in rec for k in ("stepSize","minQty","minNotional")):
                rule=(int(rec["stepSize"]),D(rec["minQty"]),D(rec["minNotional"]))
            history[s].append((pd.Timestamp(lo),pd.Timestamp(hi) if hi else None,rule))
    return history


def lookup(history,s,t):
    active=[rule for lo,hi,rule in history[s] if lo<=t and (hi is None or t<hi)]
    return active[0] if len(active)==1 else None


def lots(qty,price,cap,rule):
    if not rule or qty<=0 or price<=0:
        return D(0)
    places,minimum,floor=rule
    q=min(qty,D(cap)/price).quantize(D(1).scaleb(-places),rounding=ROUND_DOWN)
    return q if q>=minimum and q*price>=max(D(5),floor) else D(0)


def feasibility(con,history):
    rows=[]
    for t in pd.date_range("2026-11-01T00:00Z",END,freq="h"):
        at=t+pd.Timedelta(seconds=10)
        for symbol in SYMBOLS:
            raw=latest(con,symbol,at,"wallex")
            book=levels(raw,at,True)
            spec=lookup(history,symbol,at)
            for cap in CAPS:
                for side,idx in (("bid",0),("ask",1)):
                    q=D(0)
                    if book and spec:
                        # Preserve archived decimal precision for price and quantity.
                        p=D(raw[2+idx])
                        available=D(raw[4+idx])
                        q=lots(available,p,cap,spec)
                    rows.append(dict(at=at,symbol=symbol,side=side,cap=cap,fresh=bool(book),
                                     known_spec=bool(spec),feasible=q>0,qty=str(q),
                                     quote_value=str(q*p) if q else "0"))
    return pd.DataFrame(rows)


def replay(panel, capacity, history):
    targets,_,_=engine.build_frozen_slow_targets(panel)
    dates=sorted(t for t in targets if "2025-07-01"<=str(t.date())<="2026-11-24")
    assert len(dates)==512
    signals=strategy_sleeves.compute_slow_sleeves(panel,engine.BASE_13_SYMBOLS)
    dated=admm_helpers.build_dated_returns_index(panel,engine.BASE_13_SYMBOLS)
    original=admm_helpers.build_pairwise_horizon_cov
    @lru_cache(None)
    def cov(names,t):
        return original(dated,names,t)
    rows=[]
    paths=[]
    with patch.object(strategy_sleeves,"compute_slow_sleeves",return_value=signals), patch.object(
        admm_helpers,"build_dated_returns_index",return_value=dated), patch.object(
        admm_helpers,"build_pairwise_horizon_cov",side_effect=lambda _,n,t:cov(n,t)):
        for mode in ("point_in_time","november_spec_sensitivity"):
            for symbols in (SYMBOLS[:2],SYMBOLS):
                for cap in CAPS:
                    counts=Counter()
                    fills=[]
                    class Ledger(engine.SelfFinancingLedger):
                        def rebalance_to_targets(self,ts,weights,prices,*,tradable_symbols,max_fill_units):
                            nav=self.mark_nav(prices)
                            legal={}
                            for s in tradable_symbols.intersection(symbols):
                                p=prices[s]
                                delta=nav*D(str(round(max(0.,weights.get(s,0.)),8)))/p-self.units.get(s,D(0))
                                if abs(delta)*p<5:
                                    continue
                                counts["intended"]+=1
                                spec=lookup(history,s,ts if mode=="point_in_time" else END)
                                if spec is None:
                                    counts["unknown_spec"]+=1
                                q=lots(min(abs(delta),max_fill_units.get(s,D(0))),p,cap,spec)
                                if q:
                                    legal[s]=q
                            step=super().rebalance_to_targets(ts,weights,prices,tradable_symbols=set(symbols),max_fill_units=legal)
                            for f in step:
                                rule=lookup(history,f.symbol,ts if mode=="point_in_time" else END)
                                assert f.notional_quote<=cap and f.gross_qty==lots(f.gross_qty,f.price,cap,rule)
                            fills.extend(step)
                            return step
                    with patch.object(engine,"SelfFinancingLedger",Ledger):
                        result=engine.run_reference_portfolio_arm(panel,targets,dates,replace(engine.SlowCorePolicy(),leg_fee_rate=.004),
                                                         D(1000),daily=True,fill_limits=capacity)
                    tag="BTC_ETH_XAUT" if len(symbols)==3 else "BTC_ETH"
                    info=dict(spec_mode=mode,scope=tag,cap=cap)
                    rows.append(dict(**info,days=len(dates),fills=len(fills),ret_pct=result["ret_pct"],dd_pct=result["max_dd_pct"],
                                     intended=counts["intended"],unknown_spec=counts["unknown_spec"]))
                    paths.extend(dict(**info,date=t,nav=v) for t,v in result["daily_nav"].items())
    pd.DataFrame(paths).to_csv(OUT/"pilot_ticket_paths.csv",index=False)
    return pd.DataFrame(rows)


def main():
    with closing(snapshot("market.db")) as con:
        history=specs(con)
        pd.DataFrame([dict(symbol=s,valid_from=lo,valid_to=hi,qty_decimals=v[0] if v else None,
                           min_qty=v[1] if v else None,min_notional=v[2] if v else None)
                      for s in history for lo,hi,v in history[s] if lo<=END]).to_csv(OUT/"pilot_ticket_specs.csv",index=False)
        tickets=feasibility(con,history)
        panel={s:engine.load_keyed_candles(con,s,"1d",as_of=END) for s in engine.BASE_13_SYMBOLS}
        capacity=engine._load_opening_capacity(con,END)
    tickets.to_csv(OUT/"pilot_ticket_tickets.csv",index=False)
    results=replay(panel,capacity,history)
    by_scope=[]
    for name,syms in (("BTC_ETH",SYMBOLS[:2]),("BTC_ETH_XAUT",SYMBOLS)):
        g=tickets[tickets.symbol.isin(syms)].copy()
        g["size_testable"]=g.fresh & g.known_spec
        g["fraction"]=pd.to_numeric(g.quote_value)/g.cap
        g["near_cap"]=g.fraction.ge(.99)
        by_scope.append(g.groupby("cap").agg(scheduled=("fresh","size"),fresh=("fresh","sum"),
                                             testable=("size_testable","sum"),feasible=("feasible","sum"),
                                             at_least_99pct_cap=("near_cap","sum"),mean_displayed_fraction=("fraction","mean")).reset_index().assign(scope=name))
    results.merge(pd.concat(by_scope),on=["cap","scope"],validate="many_to_one").to_csv(OUT/"pilot_ticket_design.csv",index=False)


if __name__=="__main__":
    main()
