"""Existing research detectors, conditional baselines and event-level excursion analysis."""
import csv
from collections import Counter,defaultdict
from datetime import UTC,datetime,timedelta
from statistics import mean,median
from gym.adapters.candle_reader import load_keyed_candles,open_readonly_market_db
from gym.domain import sub_2h_signals as m
from gym.services.promoted_portfolio import BASE_13_SYMBOLS,readonly_snapshot
from candle_study import OUT,ROOT,write


def outcome(bars,j,n,direction,stop,minutes):
    # Hold n completed bars between two exact opens. A missing clock interval is unresolved.
    if j+n>=len(bars):return None
    entry=bars[j];exit=bars[j+n]
    if exit.ts_start-entry.ts_start!=timedelta(minutes=minutes*n) or min(entry.open,exit.open)<=0:return None
    path=bars[j:j+n]
    hi=max(b.high for b in path)/entry.open-1
    lo=min(b.low for b in path)/entry.open-1
    ratio=exit.open/entry.open
    gross=10000*direction*(ratio-1)
    return dict(gross_bp=gross,net_bp=gross-16*(1+ratio),mfe_bp=10000*(hi if direction==1 else -lo),
                mae_bp=10000*(lo if direction==1 else -hi),touched_stop=int(10000*(-lo if direction==1 else hi)>=stop),
                active_entry_exit=int(entry.volume>0 and exit.volume>0),
                complete_path=int(all(b.clock_complete for b in [*path,exit])))


def main():
    with (OUT/"decision_trace.csv").open() as f:daily={(r["date"],r["symbol"]):r for r in csv.DictReader(f)}
    c=open_readonly_market_db(ROOT/"data/live/market.db")
    end=datetime(2026,11,25,tzinfo=UTC);events=[];counts=Counter();pool=defaultdict(list)
    with readonly_snapshot(c):
        for minutes in (30,60):
            for sym in BASE_13_SYMBOLS:
                if minutes==30:
                    bs=load_keyed_candles(c,sym,"1min",limit=50000,as_of=end,since_iso="2026-10-30")
                    bars=m.resample_1min_to_minutes(bs,30,min_bars_per_bucket=18)
                else:
                    bars=load_keyed_candles(c,sym,"1h",as_of=end,since_iso="2025-06-01")
                closes=[b.close for b in bars];vol=[b.volume for b in bars]
                rets=[0.]+[b/a-1 for a,b in zip(closes,closes[1:])]
                ef=m.compute_ema_series(closes,10);es=m.compute_ema_series(closes,30)
                for i,b in enumerate(bars[:-1]):
                    ctx=daily.get((str(b.ts_avail.date()),sym))
                    if not ctx or not ctx.get("s1") or not ctx.get("breadth"):continue
                    br=float(ctx["breadth"]);s1=float(ctx["s1"])
                    for name in ("n1","n4","ignition"):
                        direction=1 if name=="ignition" else -1
                        lookback=min(144,max(24,round(96/(minutes/60))))
                        warm={"n1":36,"n4":40,"ignition":max(48,lookback)}[name]
                        reason=""
                        if direction<0 and sym not in m.NOBITEX_MARGIN_ELIGIBLE_USDT:reason="outside_research_margin_list"
                        elif i<warm:reason="warmup"
                        elif bars[i+1].ts_start!=b.ts_avail:reason="next_open_gap"
                        elif not b.entry_eligible:reason="ineligible_bar"
                        elif direction<0 and br>(.20 if name=="n1" else .25):reason="breadth"
                        elif direction<0 and s1>(-.25 if name=="n1" else -.20):reason="daily_trend"
                        if reason:
                            counts[minutes,name,reason]+=1
                            continue
                        if name=="n1":sig=m.detect_n1_pullback_rejection_short(bars,ef,es,vol,rets,i,breadth=br,s1_daily=s1)
                        elif name=="n4":sig=m.detect_n4_coiled_down_short(bars,es,vol,rets,i,breadth=br,s1_daily=s1)
                        else:sig=m.detect_sub2h_ignition_long(bars,vol,rets,i,lookback_high=lookback)
                        counts[minutes,name,"triggered" if sig else "geometry_or_volume"]+=1
                        for n in (1,3,6):
                            result=outcome(bars,i+1,n,direction,sig.stop_bps if sig else 1e12,minutes)
                            key=minutes,name,b.ts_avail,n
                            if not sig:
                                if result:pool[key].append(result["net_bp"])
                                continue
                            events.append(dict(minutes=minutes,family=name,symbol=sym,decision=b.ts_avail.isoformat(),bars_held=n,
                                direction=direction,breadth=br,s1=s1,score=sig.score,stop_bp=sig.stop_bps,entry_clock_complete=int(b.clock_complete),
                                activity_fraction=b.nonzero_volume_fraction,known_bar_history=i+1,path_observed=int(result is not None),
                                **(result or {k:"" for k in ["gross_bp","net_bp","mfe_bp","mae_bp","touched_stop","active_entry_exit","complete_path"]})))
    c.close()
    for r in events:
        peers=pool.get((r["minutes"],r["family"],datetime.fromisoformat(r["decision"]),r["bars_held"]),[])
        r["peer_markets"]=len(peers);r["peer_net_bp"]=median(peers) if peers else ""
    write("detector_events.csv",events)
    write("detector_funnel.csv",[dict(minutes=m,family=n,first_reason=k,count=v) for (m,n,k),v in sorted(counts.items())])
    out=[]
    for minutes in (30,60):
        for n in (1,3,6):
            for family in ("n1","n4","ignition"):
                group=[r for r in events if (r["minutes"],r["bars_held"],r["family"])==(minutes,n,family)]
                valid=[r for r in group if r["path_observed"]];paired=[r for r in valid if r["peer_markets"]]
                active=[r for r in valid if r["active_entry_exit"] and r["complete_path"] and r["entry_clock_complete"]]
                def avg(rows,k):return mean(r[k] for r in rows) if rows else ""
                out.append(dict(minutes=minutes,bars_held=n,family=family,triggers=len(group),observed=len(valid),paired=len(paired),
                    dates=len({r["decision"][:10] for r in valid}),markets=len({r["symbol"] for r in valid}),
                    mean_net_bp=avg(valid,"net_bp"),median_net_bp=median(r["net_bp"] for r in valid) if valid else "",
                    paired_lift_bp=mean(r["net_bp"]-r["peer_net_bp"] for r in paired) if paired else "",
                    mean_mae_bp=avg(valid,"mae_bp"),mean_mfe_bp=avg(valid,"mfe_bp"),stop_touch_rate=avg(valid,"touched_stop"),
                    active_complete=len(active),active_complete_mean_bp=avg(active,"net_bp")))
    write("detector_metrics.csv",out)


if __name__=="__main__":main()
