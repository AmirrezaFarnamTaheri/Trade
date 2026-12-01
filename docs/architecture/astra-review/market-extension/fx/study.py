"""Python + NumPy. Run from any directory with gym-core/.venv/Scripts/python.exe."""
import csv
import hashlib
import json
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
BASES = "BTC ETH SOL XRP BNB DOGE LTC BCH TRX ADA LINK AAVE XAUT".split()
START = datetime(2025, 7, 1, tzinfo=UTC)
END = datetime(2026, 10, 1, tzinfo=UTC)
N = int((END - START).total_seconds() / 3600)
TIMES = [datetime.fromtimestamp(START.timestamp() + i * 3600, UTC) for i in range(N)]
Q = np.array([str(t.year) + "Q" + str((t.month - 1)//3+1) for t in TIMES])
digest = hashlib.sha256()


def panel(db, symbol):
    matrix = np.full((N, 7), np.nan)
    select = ("select t,o,h,l,c,v,fetched_at from venue_candles where instrument_id=? "
              "and resolution='1h' and t>=? and t<? order by t")
    found = 0
    for row in db.execute(select, ("wallex:" + symbol, START.strftime("%Y-%m-%d"), END.strftime("%Y-%m-%d"))):
        digest.update(repr((symbol, row)).encode())
        t = datetime.fromisoformat(row[0])
        i, remainder = divmod(int((t-START).total_seconds()), 3600)
        if remainder or not 0 <= i < N:
            continue
        found += 1
        o,h,l,c,v = map(float, row[1:6])
        delay = (datetime.fromisoformat(row[6])-t).total_seconds()/3600 if row[6] else np.nan
        matrix[i] = (o,h,l,c,v,delay, float(all(np.isfinite([o,h,l,c,v])) and 0<l<=min(o,c)<=max(o,c)<=h and v>0))
    return matrix, found


def write(name, rows):
    with (OUT/name).open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def mean(x):
    return round(float(np.mean(x)), 4) if len(x) else None


def summarize(rows):
    metrics = {}
    for name in ["route", "direction", "outright", "control"]:
        values = [r[name] for r in rows if r[name] is not None]
        metrics[name+"_mean_logbp"] = mean(values)
        metrics[name+"_median_logbp"] = round(float(np.median(values)),4) if values else None
    matched = [r["outright"]-r["control"] for r in rows if r["control"] is not None]
    metrics["outright_minus_control_mean_logbp"] = mean(matched)
    metrics["matched"] = len(matched)
    by_day = defaultdict(list)
    for r in rows:
        by_day[r["date"]].append(r["route"])
    metrics["days"] = len(by_day)
    metrics["day_balanced_route_logbp"] = mean([np.mean(x) for x in by_day.values()])
    metrics["positive_route_share"] = mean([r["route"]>0 for r in rows])
    return dict(events=len(rows), **metrics)


def main():
    db = sqlite3.connect((ROOT/"data/live/market.db").as_uri()+"?mode=ro", uri=True)
    db.execute("BEGIN")
    fx,_ = panel(db, "USDTTMN")
    quality, events, coverage, summary = [], [], [], []
    for base in BASES:
        local, nl = panel(db, base+"TMN")
        usd, nu = panel(db, base+"USDT")
        triple = np.stack([local,usd,fx],axis=0)
        good = np.all(triple[:,:,6]==1,axis=0)
        active = good & np.all(triple[:,:,1]>triple[:,:,2],axis=0)
        closes = np.log(triple[:,:,3], where=triple[:,:,3]>0, out=np.full((3,N),np.nan))
        opens = np.log(triple[:,:,0], where=triple[:,:,0]>0, out=np.full((3,N),np.nan))
        basis = (closes[0]-closes[1]-closes[2])*10000
        ob = (opens[0]-opens[1]-opens[2])*10000
        quality.append(dict(base=base, scheduled=N,local_rows=nl,usdt_rows=nu,triple_valid=int(sum(good)),
                            triple_nonflat=int(sum(active)),decision_basis_over_1000bp=int(sum(good & (abs(basis)>1000))),
                            latest_fetched_within_1h_after_close=int(sum(good & np.all((triple[:,:,5]>=1)&(triple[:,:,5]<=2),axis=0))),
                            latest_fetched_before_close=int(sum(good & np.any(triple[:,:,5]<1,axis=0))),
                            median_basis=round(float(np.median(basis[good])),3) if any(good) else None))
        for delay,hold,cost,cut in [(1,6,16,50),(2,6,16,50),(1,6,32,50),(1,24,16,50),(1,6,16,100)]:
            leg = -10000*np.log1p(-cost/10000)
            groups = defaultdict(list)
            pending = []
            counts = defaultdict(lambda:[0,0,0,0])
            for i in range(5,N,6):
                if not active[i] or abs(basis[i])>1000:
                    continue
                side = "rich" if basis[i]>cut else "cheap" if basis[i]<-cut else "neutral"
                j,k = i+delay,i+delay+hold
                counts[side][0] += 1
                if k>=N or Q[i]!=Q[k]:
                    counts[side][1]+=1
                    continue
                # Only non-missing positive opens at execution/mark; future volume/range never selects a signal.
                if not np.all(np.isfinite(opens[:,j])):
                    counts[side][2]+=1
                    continue
                if not np.all(np.isfinite(opens[:,k])):
                    counts[side][3]+=1
                    continue
                # Log-relative TMN wealth of two long spot routes. Direct pays two fees, synthetic pays four.
                direct = (opens[0,k]-opens[0,j])*10000-2*leg
                synth = (opens[1,k]+opens[2,k]-opens[1,j]-opens[2,j])*10000-4*leg
                key=(TIMES[i].year,TIMES[i].month,TIMES[i].hour)
                if side=="neutral":
                    groups[key].append((direct,synth))
                    continue
                # Positive means the sign of the basis change favors the cheaper route, excluding fees.
                direction=(ob[k]-ob[j])*(1 if side=="cheap" else -1)
                # An intended TMN-funded buyer spends an extra conversion fee when taking the synthetic path.
                route=ob[j]-leg if side=="rich" else 0.
                pending.append((key,dict(base=base,date=str(TIMES[i].date()),quarter=Q[i],hour=TIMES[i].hour,
                                         delay=delay,hold=hold,cost=cost,cut=cut,side=side,
                                         basis=round(basis[i],5),route=round(route,5),direction=round(direction,5),
                                         outright=round(direct if side=="cheap" else synth,5))))
            for key,r in pending:
                index=0 if r["side"]=="cheap" else 1
                vals=[v[index] for v in groups[key]]
                r["control"]=mean(vals)
                events.append(r)
            for side,(s,b,en,ex) in counts.items():
                coverage.append(dict(base=base,delay=delay,hold=hold,cost=cost,cut=cut,side=side,signals=s,
                                     quarter_boundary=b,missing_open_entry=en,missing_open_exit=ex))
    db.rollback()
    db.close()
    by = defaultdict(list)
    for r in events:
        for quarter,base in [("ALL","ALL"),(r["quarter"],"ALL"),("ALL",r["base"])]:
            by[(r["delay"],r["hold"],r["cost"],r["cut"],r["side"],quarter,base)].append(r)
    for key,rows in sorted(by.items()):
        summary.append(dict(zip(["delay","hold","cost","cut","side","quarter","base"],key),**summarize(rows)))
    write("coverage.csv",coverage)
    write("quality.csv",quality)
    write("metrics.csv",summary)
    write("events.csv",events)
    (OUT/"receipt.json").write_text(json.dumps(dict(input_digest=digest.hexdigest(),start=str(START),exclusive_end=str(END),
        rows=len(events),assets=BASES,fee_unit="bp per conversion",basis_unit="10000 * natural log price ratio"),indent=2)+"\n",encoding="utf8")
    print("events",len(events))

if __name__=="__main__":
    main()
