"""Instrument every candidate of the unmodified promoted S1/S5 banded policy."""
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch
import gym.services.promoted_portfolio as engine
from candle_study import OUT,ROOT,write


def main():
    symbols=engine.BASE_13_SYMBOLS
    db=engine.open_readonly_market_db(ROOT/"data/live/market.db")
    with engine.readonly_snapshot(db):
        panel={s:engine.load_keyed_candles(db,s,"1d") for s in symbols}
    db.close()
    targets,_,_=engine.build_frozen_slow_targets(panel)
    times=[t for t in sorted(targets) if date(2025,7,1)<=t.date()<=date(2026,11,24)]
    marks={s:{b.ts_start:b.open for b in bs} for s,bs in panel.items()}
    decisions=[];days=[];episodes=[];active={}
    original=engine.SelfFinancingLedger
    # A single uninterrupted ledger. Isolate exit/entry price changes from fees.
    class Observed(original):
        def rebalance_to_targets(self,ts,target,prices,**opts):
            prior=dict(self.units); nav=self.mark_nav(prices)
            fills=super().rebalance_to_targets(ts,target,prices,**opts)
            by_symbol={f.symbol:f for f in fills}
            post=self.mark_nav(prices)
            i=len(days)
            assert set(prices)==set(symbols)
            for s in symbols:
                price=prices[s]; old=prior.get(s,0); new=self.units.get(s,0)
                cw=float(old*price/nav); raw=targets[ts].get(s,0.)
                want=target.get(s,0.);f=by_symbol.get(s)
                if f:
                    if f.side=="BUY":
                        label="add" if old else "enter"
                    else:
                        label="trim" if new else "exit"
                    flow=float(f.notional_quote)
                    if label=="enter":
                        active[s]=dict(symbol=s,start=str(ts.date()),start_i=i,buys=0.,net_sells=0.,peak_weight=0.)
                    ep=active[s]
                    if f.side=="BUY":
                        ep["buys"]+=flow
                    else:
                        ep["net_sells"]+=flow-float(f.fee_amount)
                elif s not in opts["tradable_symbols"]:
                    label="ineligible"
                elif old==0 and raw<=1e-6:
                    label="flat_zero_target"
                elif abs(raw-cw)<.032 and raw>0 and abs(want-cw)<.00001:
                    label="band_hold" if old else "band_blocks_entry"
                elif abs(want-cw)*float(nav)<5:
                    label="minimum_or_rounding"
                else:
                    label="other_unfilled"
                w=float(new*price/post)
                if s in active:
                    ep=active[s];ep["peak_weight"]=max(ep["peak_weight"],w)
                    if not new or i==len(times)-1:
                        episodes.append(dict(symbol=s,start=ep["start"],end=str(ts.date()),state="open" if new else "closed",
                                             days=i-ep["start_i"],buys=ep["buys"],net_sells=ep["net_sells"],
                                             net_pnl=ep["net_sells"]+float(new*price)-ep["buys"],peak_weight=ep["peak_weight"]))
                        del active[s]
                row=dict(date=str(ts.date()),symbol=s,eligible=int(s in opts["tradable_symbols"]),prior_weight=cw,
                         raw_target=raw,adjusted_target=want,post_weight=w,action=label,fill_notional=float(f.notional_quote) if f else 0.)
                for h in (1,3,7,14):
                    p=marks[s].get(times[i+h]) if i+h<len(times) else None
                    row[f"next_{h}d_pct"]=100*(p/float(price)-1) if p else ""
                decisions.append(row)
            days.append(dict(date=str(ts.date()),nav=float(post),n_fills=len(fills),holdings=sum(v>0 for v in self.units.values()),
                             invested=float(1-self.cash/post),max_weight=max(r["post_weight"] for r in decisions[-len(symbols):]),
                             turnover=float(self.cumulative_turnover_quote),fees=float(self.total_fees_quote_equiv)))
            return fills
    with patch.object(engine,"SelfFinancingLedger",Observed):
        receipt=engine._simulate_reference_arm(panel,targets,times,arm_name="S1_S5_BAND",policy=engine.SlowCorePolicy())
    assert len(times)==512 and len(decisions)==len(times)*len(symbols)
    assert abs(sum(ep["net_pnl"] for ep in episodes)-(days[-1]["nav"]-1000))<1e-6
    assert sum(d["n_fills"] for d in days)==receipt["fills"]
    write("decisions.csv",decisions);write("positions.csv",episodes);write("decision_days.csv",days)
    band=engine.apply_cost_aware_band
    trials=[]
    for variant in ("baseline","narrow_entry","narrow_add","no_add","defer_exit_once","hard_target_cap","no_gold","cap_matched_no_band"):
        pending=set()
        def rules(raw,current,**opts):
            adjusted=band(raw,current,**opts)
            for s in symbols:
                w=current.get(s,0.); t=raw.get(s,0.)
                if variant=="narrow_entry" and w==0 and t>=.01:
                    adjusted[s]=t
                if variant=="narrow_add" and w>0 and t-w>=.01:
                    adjusted[s]=t
                if variant=="no_add" and w>0 and adjusted.get(s,0)>w:
                    adjusted[s]=w
                if variant=="defer_exit_once" and w>0 and t==0:
                    if s not in pending:
                        pending.add(s);adjusted[s]=w
                else:
                    pending.discard(s)
                if variant=="hard_target_cap" and adjusted.get(s,0)>.30:
                    adjusted[s]=.30
                if variant=="no_gold" and s=="XAUTUSDT":
                    adjusted[s]=0.
                if variant=="cap_matched_no_band":
                    adjusted[s]=t
            total=sum(adjusted.values())
            if total>.95+1e-5:
                adjusted={s:v*.95/total for s,v in adjusted.items()}
            return adjusted
        history=[]
        class Trace(original):
            def rebalance_to_targets(self,t,target,prices,**kwargs):
                fills=super().rebalance_to_targets(t,target,prices,**kwargs)
                history.append((t,float(self.mark_nav(prices))))
                return fills
        with patch.object(engine,"apply_cost_aware_band",rules),patch.object(engine,"SelfFinancingLedger",Trace):
            rc=engine._simulate_reference_arm(panel,targets,times,arm_name=variant,policy=engine.SlowCorePolicy())
        row=dict(variant=variant,net_pct=rc["ret_pct"],dd_pct=rc["max_dd_pct"],fills=rc["fills"],fees=rc["fees_usdt"])
        prior=1000
        for t,nav in history:
            key=f"{t.year}-Q{(t.month-1)//3+1}"
            if key not in row:base=prior
            row[key]=100*(nav/base-1)
            prior=nav
        trials.append(row)
    assert abs(trials[0]["net_pct"]-receipt["ret_pct"])<.011
    write("lifecycle_trials.csv",trials)


if __name__=="__main__":
    main()
