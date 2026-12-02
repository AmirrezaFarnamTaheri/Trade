"""Frozen 6h top-five displayed-capacity replay. No private APIs or venue orders."""
from contextlib import closing
import json
import math
import sqlite3

import pandas as pd

from candle_study import OUT, ROOT
from gym.adapters.nobitex import nobitex_fee_schedule
from gym.domain.multi_asset_research import BASE_13_SYMBOLS

START = pd.Timestamp("2026-11-24 12:00Z")
END = pd.Timestamp("2026-11-28 06:00Z")
FEES = {"wallex": float(json.loads((ROOT/"data/live/structured_fees.json").read_text())["groups"]["USDT"][0]["taker"]),
        "nobitex": float(nobitex_fee_schedule("USDT").effective_rates(END)[1])}


def snapshot(path):
    con = sqlite3.connect((ROOT/"data/live"/path).as_uri()+"?mode=ro", uri=True)
    con.execute("BEGIN")
    con.execute("SELECT count(*) FROM sqlite_master").fetchone()
    return con


def stamp(t):
    return t.isoformat(timespec="microseconds").replace("+00:00", "Z")


def latest(con, symbol, at, venue):
    if venue == "wallex":
        return con.execute(
            "SELECT ts_avail,ts_event,bid,ask,bid_qty,ask_qty,depth,flags FROM book_top "
            "WHERE instrument_id=? AND ts_avail<=? ORDER BY ts_avail DESC,rowid DESC LIMIT 1",
            ("wallex:"+symbol, stamp(at))).fetchone()
    return con.execute(
        "SELECT ts_avail,ts_event,bid,ask,bid_qty,ask_qty,depth_json,NULL FROM venue_quotes "
        "WHERE venue='nobitex' AND symbol=? AND ts_avail<=? ORDER BY ts_avail DESC,id DESC LIMIT 1",
        (symbol, stamp(at))).fetchone()


def levels(raw, at, strict):
    if raw is None:
        return None
    receipt, event, bid, ask, bq, aq, data, flags = raw
    if flags or receipt is None or (strict and event is None):
        return None
    for ts in (receipt, event):
        if ts and not 0 <= (at-pd.Timestamp(ts)).total_seconds() <= 30:
            return None
    try:
        bid, ask, bq, aq = map(float,(bid,ask,bq,aq))
        if not 0 < bid < ask or min(bq,aq)<=0:
            return None
        bids, asks = json.loads(data) if data else ([(bid,bq)],[(ask,aq)])
        sides = []
        for ladder, top, amount, descending in ((bids,bid,bq,True),(asks,ask,aq,False)):
            pairs = [(float(p),float(q)) for p,q in ladder[:5]]
            if not pairs or pairs[0] != (top,amount) or not all(
                    math.isfinite(p) and math.isfinite(q) and p>0 and q>0 for p,q in pairs):
                return None
            prices = [p for p,q in pairs]
            if prices != sorted(set(prices),reverse=descending):
                return None
            sides.append(pairs)
        return sides
    except (TypeError,ValueError,IndexError):
        return None


def simulate(book, route, side, ticket, mid, fees):
    buy = side=="BUY"
    remaining = ticket/mid if mid else None
    legs = {"wallex":0., "nobitex":0.}
    cost = 0.
    available = []
    for venue, ladders in book.items():
        if ladders and (route=="split" or venue=="wallex"):
            for px,qty in ladders[int(buy)]:
                # Fee received in base for buys, in quote for sales.
                fee=fees[venue]
                effective=px/(1-fee) if buy else px*(1-fee)
                available.append((effective,qty*(1-fee) if buy else qty,venue))
    for px,qty,venue in sorted(available,reverse=not buy):
        take=min(remaining,qty)
        if take<=0:
            break
        legs[venue]+=take*mid
        cost+=(px-mid)*take*(1 if buy else -1)
        remaining-=take
    done=sum(legs.values())
    return dict(fill_fraction=done/ticket, both_used=all(v>0 for v in legs.values()),
                wallex_filled=legs["wallex"],nobitex_filled=legs["nobitex"],
                resolved_cost_usdt=cost, filled_cost_bp=10000*cost/done if done else None,
                missing_mark=mid is None, residual_usdt=max(0,ticket-done),
                shortfall_65bp_residual=10000*cost/ticket+65*max(0,1-done/ticket))



def replay_capital_sizes(books, parents):
    """Transport the same actual 1k-reference orders to subsequent quote slots."""
    # Exclude later-dated parent examples from the first observation.
    parents = parents[pd.to_datetime(parents.date,utc=True)<START]
    out=[]
    for (at,symbol),g in books[books.strict].groupby(["at","symbol"]):
        venues = {r.venue:json.loads(r.levels) if r.valid else None for r in g.itertuples()}
        ref=venues["wallex"] or venues["nobitex"]
        mid=(ref[0][0][0]+ref[1][0][0])/2 if ref else None
        for capital in (1000,10000,50000,100000):
            for f in parents[parents.symbol==symbol].itertuples():
                parent=f.notional*capital/1000
                for route in ("wallex","split"):
                    result=simulate(venues,route,f.side,parent,mid,FEES)
                    out.append(dict(slot=at,symbol=symbol,side=f.side,capital=capital,parent=parent,
                                    route=route,filled=parent*result["fill_fraction"],
                                    cost=result["resolved_cost_usdt"],residual=result["residual_usdt"]))
    d=pd.DataFrame(out)
    q=d.groupby(["capital","side","route"]).agg(scheduled=("parent","size"),parent=("parent","sum"),
                                                filled=("filled","sum"),resolved_cost=("cost","sum"),
                                                residual=("residual","sum")).reset_index()
    q["completion"]=q.filled/q.parent
    q["filled_cost_bp"]=10000*q.resolved_cost/q.filled
    q["shortfall_bp_65_residual"]=(10000*q.resolved_cost+65*q.residual)/q.parent
    q.to_csv(OUT/"venue_routing_capital.csv",index=False)


def main():
    records, books = [], []
    with closing(snapshot("market.db")) as w,closing(snapshot("multi_venue_quotes.sqlite3")) as n:
        for at in pd.date_range(START,END,freq="6h"):
            for symbol in BASE_13_SYMBOLS:
                raw={v:latest(c,symbol,at,v) for v,c in (("wallex",w),("nobitex",n))}
                for strict in (True,False):
                    book={v:levels(row,at,strict) for v,row in raw.items()}
                    paired=all(book.values())
                    for venue,ladder in book.items():
                        row=raw[venue]
                        bid=ladder[0][0][0] if ladder else None
                        ask=ladder[1][0][0] if ladder else None
                        books.append(dict(at=at,symbol=symbol,strict=strict,venue=venue,
                                          ts_avail=row[0] if row else None,ts_event=row[1] if row else None,
                                          valid=bool(ladder),bid=bid,ask=ask,
                                          spread_bp=20000*(ask-bid)/(bid+ask) if ladder else None,
                                          bid_depth=sum(p*q for p,q in ladder[0]) if ladder else None,
                                          ask_depth=sum(p*q for p,q in ladder[1]) if ladder else None,
                                          levels=json.dumps(ladder) if ladder else None))
                    ref=book["wallex"] or book["nobitex"]
                    mid=(ref[0][0][0]+ref[1][0][0])/2 if ref else None
                    for size in (1000,10000,50000,100000):
                        for side in ("BUY","SELL"):
                            for route in ("wallex","split"):
                                rec=simulate(book,route,side,size,mid,FEES)
                                records.append(dict(at=at,symbol=symbol,strict=strict,paired=paired,
                                                    size=size,side=side,route=route,mid=mid,**rec))
    b=pd.DataFrame(books)
    d=pd.DataFrame(records)
    b.to_csv(OUT/"venue_routing_books.csv",index=False)
    d.to_csv(OUT/"venue_routing_orders.csv",index=False)
    parts=[]
    for scope,g in (("scheduled",d),("both_fresh",d[d.paired])):
        q=g.groupby(["strict","size","side","route"]).agg(
            opportunities=("size","size"),mean_fill=("fill_fraction","mean"),
            completed=("fill_fraction",lambda x:(x>=1-1e-10).sum()),both_used=("both_used","sum"),
            resolved_cost=("resolved_cost_usdt","sum"),residual_usdt=("residual_usdt","sum"),
            filled_w=("wallex_filled","sum"),filled_n=("nobitex_filled","sum"),
            modeled_shortfall_bp=("shortfall_65bp_residual","mean")).reset_index()
        q["filled_cost_bp"]=10000*q.resolved_cost/(q.filled_w+q.filled_n)
        parts.append(q.assign(scope=scope))
    pd.concat(parts).to_csv(OUT/"venue_routing_summary.csv",index=False)
    archived = pd.read_csv(OUT/"capacity_baseline_fills.csv")
    parents = archived[archived.period.eq("discovery")]
    replay_capital_sizes(b, parents)
    print(b.groupby(["strict","venue"]).valid.agg(["sum","size"]))
    print(d.query("paired and size==1000 and side=='BUY' and route=='split'").groupby("strict").size())


if __name__=="__main__":
    main()
