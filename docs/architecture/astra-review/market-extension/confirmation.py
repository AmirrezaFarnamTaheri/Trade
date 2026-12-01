import csv
from datetime import datetime,UTC
from decimal import Decimal
from collections import defaultdict
from candle_study import OUT,ROOT,write
import gym.services.promoted_portfolio as e

def main(exclusions=False):
    with (OUT/"decision_trace.csv").open() as f:rows=list(csv.DictReader(f))
    days=defaultdict(dict);eligible=defaultdict(set)
    for r in rows:
        days[r["date"]][r["symbol"]]=float(r["raw_target"])
        if r["eligible"]=="1":eligible[r["date"]].add(r["symbol"])
    db=e.open_readonly_market_db(ROOT/"data/live/market.db")
    with e.readonly_snapshot(db):
        px={s:{str(b.ts_start.date()):Decimal(str(b.open)) for b in e.load_keyed_candles(db,s,"1d")} for s in e.BASE_13_SYMBOLS}
    db.close()
    results=[];periods=[]
    for omitted in (sorted(px) if exclusions else [None]):
      for fee in ((16,) if exclusions else (16,25,40,65)):
        for floor in ((.02,) if exclusions else (.032,.02,.01)):
            for wait in ((1,) if exclusions else (0,1,2)):
                if floor==.032 and wait:continue
                acct=e.SelfFinancingLedger(Decimal(1000),fee_rate=Decimal(fee)/10000)
                streak=defaultdict(int);navs=[];quarters=defaultdict(list);attempts=0
                for day,raw in days.items():
                    prices={s:px[s][day] for s in raw};w=acct.current_weights(tuple(raw),prices)
                    prior=dict(zip(raw,w));target=e.apply_cost_aware_band(raw,prior,max_gross=.95)
                    for s in raw:
                        small=s!=omitted and not prior[s] and floor<=raw[s]<.032 and s in eligible[day]
                        streak[s]=streak[s]+1 if small else 0
                        if small and streak[s]>wait:target[s]=raw[s];attempts+=1
                    total=sum(target.values())
                    if total>.95001:target={s:v*.95/total for s,v in target.items()}
                    acct.rebalance_to_targets(datetime.fromisoformat(day).replace(tzinfo=UTC),target,prices,tradable_symbols=eligible[day])
                    nav=float(acct.mark_nav(prices));q=day[:4]+'Q'+str((int(day[5:7])-1)//3+1)
                    if not quarters[q]:quarters[q].append(navs[-1] if navs else 1000)
                    quarters[q].append(nav);navs.append(nav)
                peak=1000;dd=0
                for n in navs:peak=max(peak,n);dd=max(dd,1-n/peak)
                results.append(dict(omitted=omitted,fee=fee,floor=floor,wait=wait,net=navs[-1]/10-100,dd=100*dd,fills=len(acct.fills),fees=float(acct.total_fees_quote_equiv),released=attempts))
                for q,v in quarters.items():periods.append(dict(fee=fee,floor=floor,wait=wait,quarter=q,net=100*(v[-1]/v[0]-1)))
    if exclusions:
        write("entry_confirmation_exclusions.csv",results)
        return
    assert abs(results[0]["net"]-9.68)<.01 and results[0]["fills"]==182
    write("entry_confirmation.csv",results);write("entry_confirmation_quarters.csv",periods)
if __name__=="__main__":
    main()
    main(exclusions=True)
