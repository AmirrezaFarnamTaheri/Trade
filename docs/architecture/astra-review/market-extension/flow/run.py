"""Run from any directory using Python 3.11+. Reads fixed date intervals from a read-only SQLite snapshot."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from datetime import UTC, datetime, timedelta
import gzip
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from statistics import mean, median

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
MARKETS = "BTC ETH SOL XRP BNB DOGE LINK XAUT".split()
HORIZONS = (60, 300)
FEE = .0016
TICKET = 10.
SIGNALS = ("depth", "flow", "joint", "replenish", "union")


def iso(ts):
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%S")


def seconds(s):
    return datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()


def read_session(db, symbol, t0, stats, digest, decision_step=60):
    bounds = (f"wallex:{symbol}USDT", iso(t0-65), iso(t0+1800+330))
    quotes = []
    for row in db.execute("SELECT ts_avail,ts_event,bid,ask,bid_qty,ask_qty,flags FROM book_top WHERE instrument_id=? AND ts_avail>=? AND ts_avail<? ORDER BY ts_avail,rowid", bounds):
        stats["raw_quotes"] += 1
        a,e,b,s,bq,sq,flags = row
        t = seconds(a)
        try:
            b,s,bq,sq = map(float,(b,s,bq,sq))
            good = (not flags and 0 <= t-seconds(e) <= 10 and all(math.isfinite(x) for x in (b,s,bq,sq))
                    and 0<b<s and min(bq,sq)>0)
        except (ValueError,TypeError,AttributeError):
            good = False
        if not good:
            stats["invalid_or_flagged_quotes"] += 1
        # An unusable update still supersedes the prior state.
        quotes.append((t,(b,s,bq,sq) if good else None))
    trades = []
    for a,e,p,q,side in db.execute("SELECT ts_avail,ts_event,price,qty,aggressor FROM trades WHERE instrument_id=? AND ts_avail>=? AND ts_avail<? ORDER BY ts_avail,rowid", bounds):
        stats["raw_trades"] += 1
        try:
            t=seconds(a); v=float(p)*float(q)
            if 0 <= t-seconds(e)<=60 and side in ("BUY","SELL") and math.isfinite(v) and v>0:
                trades.append((t,v if side=="BUY" else -v))
        except (TypeError,ValueError,AttributeError):
            pass
    digest.update(repr((symbol,t0,quotes,trades)).encode())
    qt=[q[0] for q in quotes]
    tt=[r[0] for r in trades]
    def prior(t):
        i=bisect_right(qt,t)-1
        return quotes[i][1] if i>=0 and t-qt[i]<=10 else None
    def next_quote(t):
        i=bisect_left(qt,t)
        if i<len(qt) and qt[i]-t<=10:
            return quotes[i]
        return None,None
    rows=[]
    for offset in range(0,1800,decision_step):
        t=t0+offset
        stats["scheduled"]+=1
        book=prior(t)
        if book is None:continue
        stats["usable_decisions"]+=1
        b,s,bq,sq=book
        spread=20000*(s-b)/(s+b)
        imb=(bq-sq)/(bq+sq)
        tr=trades[bisect_right(tt,t-60):bisect_right(tt,t)]
        signed=sum(v for _,v in tr); total=sum(abs(v) for _,v in tr)
        buy=total>0 and signed/total>=.6 and len(tr)>=3
        sell=total>0 and signed/total<=-.6 and len(tr)>=3
        depth=imb>=.75
        old=prior(t-30)
        replenish=bool(sell and old and b>=old[0] and bq>=1.5*old[2])
        signals=dict(depth=depth,flow=buy,joint=depth and buy,replenish=replenish,union=(depth and buy) or replenish)
        entry_ts,entry=next_quote(t+2)
        _,delayed=next_quote(t+32)
        for h in HORIZONS:
            row=dict(symbol=symbol,day=iso(t)[:10],hour=iso(t)[11:13],time=int(t),h=h,spread=round(spread,4),
                     trades=len(tr),imbalance=round(imb,4),**{k:int(v) for k,v in signals.items()},
                     outcome="no_entry_quote",gross=None,net=None,mid=None,top_capacity=None,delayed_improvement=None)
            if entry:
                if entry[1]*entry[3]<TICKET: row["outcome"]="thin_ask"
                else:
                    _,exit_q=next_quote(entry_ts+h)
                    if not exit_q: row["outcome"]="no_exit_quote"
                    elif exit_q[2]<TICKET/entry[1]: row["outcome"]="thin_bid"
                    else:
                        ratio=exit_q[0]/entry[1]
                        row.update(outcome="observed",gross=10000*(ratio-1),net=10000*(ratio*(1-FEE)**2-1),
                                   mid=10000*((exit_q[0]+exit_q[1])/(entry[0]+entry[1])-1),
                                   top_capacity=min(entry[1]*entry[3],entry[1]*exit_q[2]))
                        if delayed and delayed[1]*delayed[3]>=TICKET and exit_q[2]>=TICKET/delayed[1]:
                            row["delayed_improvement"]=10000*exit_q[0]*(1-FEE)**2*(1/delayed[1]-1/entry[1])
            rows.append(row)
    return rows


def describe(pairs):
    if not pairs:return dict(pairs=0)
    treated, controls=zip(*pairs)
    excess=[a["net"]-b["net"] for a,b in pairs]
    byday=defaultdict(list)
    for a,b in pairs:byday[a["day"]].append(a["net"]-b["net"])
    return dict(pairs=len(pairs),days=len(byday),markets=len({r["symbol"] for r in treated}),
                mean_net_bps=mean(r["net"] for r in treated),median_net_bps=median(r["net"] for r in treated),
                mean_gross_bps=mean(r["gross"] for r in treated),mean_mid_bps=mean(r["mid"] for r in treated),
                control_net_bps=mean(r["net"] for r in controls),paired_delta_bps=mean(excess),
                positive_days=sum(mean(vals)>0 for vals in byday.values()),day_count=len(byday),
                winning_fills=sum(r["net"]>0 for r in treated))


def evaluate(rows,h,key):
    groups=defaultdict(list)
    attempts=Counter();pairs=[]
    for r in rows:
        if r["h"]==h:groups[(r["symbol"],r["day"],r["hour"])].append(r)
    for group in groups.values():
        last=-1e20;used=set()
        for a in group:
            if not a[key]:continue
            attempts["raw_signal"]+=1
            if a["time"]-last<h+12:continue
            last=a["time"]
            attempts[a["outcome"]]+=1
            if a["outcome"]!="observed":continue
            # Symmetric ex-post diagnostic match. Reuse is prohibited within an arm and session.
            controls=[b for b in group if not b[key] and b["outcome"]=="observed" and b["time"] not in used
                      and abs(a["time"]-b["time"])>=h+12 and abs(a["spread"]-b["spread"])<=max(2,.25*a["spread"])]
            if controls:
                b=min(controls,key=lambda b:(abs(a["spread"]-b["spread"]),abs(a["time"]-b["time"])))
                pairs.append((a,b));used.add(b["time"])
    return dict(signal=key,horizon_seconds=h,support=dict(attempts),all=describe(pairs),
                early=describe([(a,b) for a,b in pairs if a["day"]<"2026-11-14"]),
                late=describe([(a,b) for a,b in pairs if a["day"]>="2026-11-14"]))


def timing(rows):
    result={}
    for name,low,high in [("narrow",0,10),("normal",10,35),("wide",35,100000)]:
        group=[r for r in rows if r["h"]==300 and low<=r["spread"]<high]
        observed=[r for r in group if r["outcome"]=="observed"]
        paired=[r for r in observed if r["delayed_improvement"] is not None]
        deltas=[r["delayed_improvement"] for r in paired]
        result[name]=dict(eligible_decisions=len(group),observable_round_trips=len(observed),delay_pairs=len(deltas),
                          mean_net_bps=mean(r["net"] for r in observed),mean_mid_bps=mean(r["mid"] for r in observed),
                          delay_mean_bps=mean(deltas),delay_median_bps=median(deltas),delay_wins=sum(d>0 for d in deltas),
                          supports_100=sum(r["top_capacity"]>=100 for r in observed),
                          supports_1000=sum(r["top_capacity"]>=1000 for r in observed))
    return result


def main():
    db=sqlite3.connect(f"file:{(ROOT/'data/live/market.db').as_posix()}?mode=ro",uri=True)
    stats=Counter();digest=hashlib.sha256();rows=[]
    db.execute("BEGIN")
    for day in range(2,26):
        for hour in (0,6,12,18):
            t=datetime(2026,11,day,hour,tzinfo=UTC).timestamp()
            for s in MARKETS:rows.extend(read_session(db,s,t,stats,digest))
    db.close()
    with gzip.open(OUT/"observations.csv.gz","wt",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    results=[evaluate(rows,h,s) for h in HORIZONS for s in SIGNALS]
    (OUT/"results.json").write_text(json.dumps(dict(stats=stats,digest=digest.hexdigest(),results=results,
                                                   entry_timing=timing(rows)),indent=2))
    print(dict(stats))
    for r in results:print(r["signal"],r["horizon_seconds"],r["all"])


if __name__=="__main__":main()
