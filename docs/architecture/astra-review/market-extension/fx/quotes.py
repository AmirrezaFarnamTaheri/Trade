"""Sample a fixed historical grid using indexed before-time book lookups."""
import hashlib
import math
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from statistics import mean, median

from study import BASES, OUT, ROOT, write

START = datetime(2026, 11, 5, tzinfo=UTC)
END = datetime(2026, 11, 26, tzinfo=UTC)
FEE = .0016
db = sqlite3.connect((ROOT/"data/live/market.db").as_uri()+"?mode=ro",uri=True)
db.execute("BEGIN")
digest = hashlib.sha256()


@lru_cache(maxsize=512)
def load(symbol, at):
    row = db.execute("select ts_event,ts_avail,bid,ask,ask_qty,flags from book_top "
                     "where instrument_id=? and ts_avail<=? order by ts_avail desc limit 1",
                     ("wallex:"+symbol,at.isoformat(timespec="microseconds").replace("+00:00","Z"))).fetchone()
    digest.update(repr((symbol,at,row)).encode())
    if not row or row[5] or any(v is None for v in row[:5]):
        return None
    ages = [(at-datetime.fromisoformat(ts)).total_seconds() for ts in row[:2]]
    age = max(ages)
    bid, ask, qty = map(float,row[2:5])
    if min(ages) < 0 or not 0<bid<=ask or not math.isfinite(ask) or not 0<qty<math.inf:
        return None
    return ask, qty, age


def get_outputs(books, budget, age):
    if any(b is None or not 0<=b[2]<=age for b in books):
        return None
    local, usd, fx = books
    direct_units=budget/local[0]
    usdt=budget/fx[0]
    synthetic_units=usdt*(1-FEE)/usd[0]
    if direct_units>local[1] or usdt>fx[1] or synthetic_units>usd[1]:
        return None
    return direct_units*(1-FEE),synthetic_units*(1-FEE)


def main():
    tallies=defaultdict(lambda: defaultdict(int))
    observations=[]
    t=START
    while t<END:
        for base in BASES:
            at=lambda offset: t+timedelta(seconds=offset)
            decision=(load(base+"TMN",t),load(base+"USDT",t),load("USDTTMN",t))
            for size in (10,100):
                for age in (5,30):
                    for delay in (2,10):
                        key=(size,age,delay)
                        count=tallies[key]
                        count["scheduled"]+=1
                        if decision[-1] is None:
                            continue
                        budget=size*decision[-1][0]
                        dec=get_outputs(decision,budget,age)
                        if dec is None:
                            continue
                        count["decision_feasible"]+=1
                        alt=dec[1]>dec[0]
                        count["decision_switched"]+=alt
                        actual=(load(base+"TMN",at(delay)),load(base+"USDT",at(2*delay)),load("USDTTMN",at(delay)))
                        realized=get_outputs(actual,budget,age)
                        if realized is None:
                            count["unresolved_switches"]+=alt
                            continue
                        edge=10000*math.log(realized[1]/realized[0])
                        observations.append(dict(at=t.isoformat(),base=base,usdt_equiv=size,age=age,delay=delay,
                                                 switch=int(alt),signal_logbp=10000*math.log(dec[1]/dec[0]),
                                                 realized_advantage_logbp=edge,policy_saving_logbp=edge if alt else 0.))
        t+=timedelta(minutes=30)
    rows=[]
    for (size,age,delay),c in sorted(tallies.items()):
        matched=[r for r in observations if (r["usdt_equiv"],r["age"],r["delay"])==(size,age,delay)]
        switches=[r["policy_saving_logbp"] for r in matched if r["switch"]]
        rows.append(dict(usdt_equiv=size,age=age,delay=delay,scheduled=c["scheduled"],decision_feasible=c["decision_feasible"],
                         decision_switched=c["decision_switched"],unresolved_switches=c["unresolved_switches"],comparable=len(matched),
                         observed_switches=len(switches),positive_switches=sum(v>0 for v in switches),
                         mean_switch_logbp=mean(switches) if switches else None,median_switch_logbp=median(switches) if switches else None,
                         mean_policy_saving_logbp=mean(r["policy_saving_logbp"] for r in matched) if matched else None,
                         markets=len({r["base"] for r in matched}),dates=len({r["at"][:10] for r in matched})))
    write("quote-summary.csv",rows)
    if observations:
        write("quote-observations.csv",observations)
    (OUT/"quote-input-sha256.txt").write_text(digest.hexdigest()+"\n")
    db.rollback()
    db.close()
    print("quote observations",len(observations))

if __name__=="__main__":
    main()
