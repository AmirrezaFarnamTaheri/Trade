"""Single-slot hypothetical short/long account. Reject concurrent signals, carry unresolved exits."""
import csv
from collections import defaultdict,Counter
from datetime import datetime,timedelta
from statistics import median
from gym.adapters.candle_reader import load_keyed_candles,open_readonly_market_db
from gym.services.promoted_portfolio import BASE_13_SYMBOLS,readonly_snapshot
from candle_study import OUT,ROOT,write


def main():
    db=open_readonly_market_db(ROOT/"data/live/market.db")
    end=datetime.fromisoformat("2026-11-25T00:00:00+00:00")
    start=datetime.fromisoformat("2025-07-01T00:00:00+00:00")
    with readonly_snapshot(db):
        bars={s:{b.ts_start:b for b in load_keyed_candles(db,s,"1h",as_of=end,since_iso="2025-07-01")} for s in BASE_13_SYMBOLS}
    db.close()
    at=defaultdict(list)
    with (OUT/"detector_events.csv").open() as f:
        for r in csv.DictReader(f):
            if r["minutes"]=="60" and r["bars_held"]=="3":at[datetime.fromisoformat(r["decision"])].append(r)
    result=[];trades=[]
    for family in ["n1","n4","ignition"]:
        for rule in ["fixed3","fixed6","stop_next_open6"]:
            for fee_bp,borrow_bp_day in [(16,0),(40,10)]:
                cash=peak=1000.;dd=fees=carry=0.;lot=None;counts=Counter();last=None
                for hour in range(int((end-start).total_seconds()/3600)):
                    t=start+timedelta(hours=hour)
                    if lot:
                        s,d,qty,entry,when,stop=lot
                        age=(t-when).total_seconds()/3600
                        if d<0:
                            accrued=qty*last*borrow_bp_day/24/10000;cash-=accrued;carry+=accrued
                        b=bars[s].get(t);prev=bars[s].get(t-timedelta(hours=1))
                        if prev and rule.startswith("stop") and (prev.low<=stop if d==1 else prev.high>=stop):
                            must_exit=True
                        due=must_exit or age>=(3 if rule=="fixed3" else 6)
                        if b:last=b.open
                        if due and b:
                            charge=qty*last*fee_bp/10000;fees+=charge;cash+=d*qty*(last-entry)-charge
                            trades.append(dict(family=family,rule=rule,fee_bp=fee_bp,symbol=s,side=d,entry=when,exit=t,
                                hours=age,entry_px=entry,exit_px=last,qty=qty,reason="stop_next_open" if must_exit else "time",
                                price_pnl=d*qty*(last-entry),two_leg_fees=qty*(entry+last)*fee_bp/10000))
                            lot=None;counts["exit"]+=1
                        elif due:counts["missing_exit_hour"]+=1
                    candidates=[r for r in at[t] if r["family"]==family]
                    if lot:counts["occupied_skip"]+=len(candidates)
                    elif candidates and t+timedelta(hours=7)<end:
                        available=[r for r in candidates if t in bars[r["symbol"]]]
                        counts["missing_entry"]+=len(candidates)-len(available)
                        if available:
                            r=max(available,key=lambda x:(float(x["score"]),x["symbol"]))
                            counts["ranking_skip"]+=len(available)-1;counts["enter"]+=1
                            s=r["symbol"];d=int(r["direction"]);entry=last=bars[s][t].open
                            qty=cash*.25/entry;charge=qty*entry*fee_bp/10000;fees+=charge;cash-=charge
                            lot=(s,d,qty,entry,t,entry*(1-d*float(r["stop_bp"])/10000));must_exit=False
                    else:counts["terminal_skip"]+=len(candidates)
                    nav=cash if lot is None else cash+lot[1]*lot[2]*(last-lot[3])
                    peak=max(peak,nav);dd=max(dd,1-nav/peak)
                result.append(dict(family=family,rule=rule,fee_bp=fee_bp,borrow_bp_day=borrow_bp_day,net_pct=(nav/1000-1)*100,
                    dd_pct=100*dd,fees=fees,carry=carry,open_at_end=int(lot is not None),
                    **{k:counts[k] for k in ["enter","exit","occupied_skip","ranking_skip","terminal_skip","missing_entry","missing_exit_hour"]}))
    write("short_book.csv",result);write("short_book_lots.csv",trades)


if __name__=="__main__":main()
