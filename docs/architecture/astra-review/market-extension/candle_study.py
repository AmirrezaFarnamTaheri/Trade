"""Cross-sectional paper experiment. Run from any directory with Python and NumPy."""
import csv
import hashlib
import json
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
START = date(2025, 4, 1)
END = date(2026, 11, 24)
DAYS = [START + timedelta(days=i) for i in range((END-START).days+1)]
NAMES = ["breakout", "washout", "quiet_leader", "failed_break", "union"]


def write(name, rows):
    with (OUT/name).open("w", newline="", encoding="utf8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def panel():
    db = sqlite3.connect(f"file:{(ROOT/'data/live/market.db').as_posix()}?mode=ro", uri=True)
    db.execute("begin")
    ids = [r[0] for r in db.execute("select instrument_id from instruments where venue='wallex' and quote='USDT' order by instrument_id")]
    bars = np.full((len(DAYS), len(ids), 5), np.nan)
    counts = Counter()
    digest = hashlib.sha256()
    coverage = []
    for j, sym in enumerate(ids):
        records = db.execute("select t,o,h,l,c,v,fetched_at from venue_candles where instrument_id=? and resolution='1d' and t>=? and t<? order by t",
                             (sym, START.isoformat(), (END+timedelta(days=1)).isoformat()))
        first = last = None
        for record in records:
            counts["rows"] += 1
            digest.update(repr((sym,record)).encode())
            t,*values,fetched = record
            day = date.fromisoformat(t[:10])
            if fetched and fetched[:10] > (day+timedelta(days=1)).isoformat():
                counts["fetched_after_next_day"] += 1
            try:
                o,h,l,c,v = map(float, values)
                if not all(map(math.isfinite,(o,h,l,c,v))) or min(o,l,c)<=0 or h<max(o,c) or l>min(o,c) or v<0:
                    raise ValueError()
            except (ValueError, TypeError):
                counts["invalid"] += 1
                continue
            if not v:
                counts["zero_volume"] += 1
            bars[(day-START).days,j] = o,h,l,c,v
            first = first or str(day)
            last = str(day)
        coverage.append(dict(symbol=sym,first=first,last=last,valid_bars=int(np.isfinite(bars[:,j,0]).sum()),
                             positive_volume_bars=int((bars[:,j,4]>0).sum())))
    db.close()
    write("coverage.csv", coverage)
    counts["listed"] = len(ids)
    counts["with_valid_bars"] = sum(r["valid_bars"]>0 for r in coverage)
    return bars, ids, dict(counts), digest.hexdigest()


def select(bars):
    o,h,l,c,v = bars.transpose(2,0,1)
    selected, breadth, labels = {}, [], {}
    for i in range((date(2025,7,1)-START).days-1,len(DAYS)-1):
        # Decision after the close of i. Require 31 complete consecutive bars,
        # current positive activity and at least 24 active days in that window.
        ok = np.isfinite(c[i-30:i+1]).all(axis=0) & ((v[i-30:i+1]>0).sum(axis=0)>=24) & (v[i]>0)
        ix = np.flatnonzero(ok)
        if len(ix)<10:
            continue
        cc=c[i-30:i+1][:,ix]
        changes=np.diff(np.log(cc),axis=0)
        vol=changes.std(axis=0)
        mom=cc[-1]/cc[-21]-1
        medvol=np.median(v[i-20:i,ix],axis=0)
        volume=v[i,ix]/np.maximum(medvol,1e-20)
        high=h[i,ix]; low=l[i,ix]; close=c[i,ix]
        clv=(close-low)/np.maximum(high-low,1e-20)
        old_high=h[i-20:i,ix].max(axis=0); old_low=l[i-10:i,ix].min(axis=0)
        momentum_cut=np.quantile(mom,.80)
        masks=[
            (close>old_high)&(volume>=1.5),
            (low<old_low)&(clv>=.75)&(volume>=1.5),
            (mom>=momentum_cut)&(changes[-5:].std(axis=0)<.65*np.maximum(vol,1e-10))&(close>o[i,ix]),
            (high>old_high)&(close<old_high)&(clv<=.25)&(volume>=1.5),
        ]
        masks.append(np.logical_or.reduce(masks[:3]))
        labels[i+1] = {name: set(map(int,ix[mask])) for name,mask in zip(NAMES,masks)}
        breadth.append(dict(date=str(DAYS[i]),eligible=len(ix),**{n:int(m.sum()) for n,m in zip(NAMES,masks)}))
        for name,mask in zip(NAMES,masks):
            # Lexical tie-break with deterministic date rotation, independent of future prices.
            candidates=np.flatnonzero(mask)
            ordered=sorted(candidates,key=lambda j:hashlib.sha256(f"{i}/{ix[j]}".encode()).digest())[:5]
            available=set(np.flatnonzero(~mask))
            pairs=[]
            for j in ordered:
                if not available:
                    break
                peer=min(available,key=lambda k:(abs(vol[k]-vol[j]),k))
                available.remove(peer)
                pairs.append((int(ix[j]),int(ix[peer])))
            selected[i+1,name]=pairs
    return selected,breadth,labels


def regime(day):
    if day>=date(2026,10,1):
        return "2026-Q4 partial"
    return f"{day.year}-Q{(day.month-1)//3+1}"


def study(bars, selected, ids):
    op=bars[:,:,0]
    stats=defaultdict(list)
    event_log=[]
    for (i,name),pairs in selected.items():
        for horizon in (1,3,7):
            if i+horizon>=len(DAYS):
                continue
            diffs=[]; gross=[]; peers=[]
            for asset,peer in pairs:
                px=op[[i,i+horizon]][:,[asset,peer]]
                entry,exit=px
                history=bars[i-31:i,asset]
                event_log.append(dict(signal=name,date=str(DAYS[i]),symbol=ids[asset],peer=ids[peer],days=horizon,
                    signal_open=entry[0],peer_open=entry[1],signal_exit=exit[0],peer_exit=exit[1],
                    prior_20d_pct=100*(history[-1,3]/history[-21,3]-1),prior_30d_log_vol=np.std(np.diff(np.log(history[:,3]))),
                    prior_positive_volume_days=int((history[:,4]>0).sum()),decision_volume_ratio=history[-1,4]/max(1e-20,np.median(history[-21:-1,4])),
                    valid_pair=int(np.isfinite(px).all())))
                if np.isfinite(px).all():
                    a,b=px[1]/px[0]-1
                    diffs.append(a-b);gross.append(a);peers.append(b)
            if pairs:
                for phase in ("all",regime(DAYS[i])):
                    stats[name,horizon,phase].append((i,len(pairs),len(diffs),np.mean(diffs) if diffs else np.nan,np.mean(gross) if gross else np.nan,np.mean(peers) if peers else np.nan))
    output=[]
    for (name,h,phase),samples in stats.items():
        arr=np.array(samples)
        good=arr[np.isfinite(arr[:,3])]
        if not len(good):
            continue
        # Cluster event dates into contiguous calendar weeks, then resample whole weeks.
        weeks=defaultdict(list)
        for i,_,_,d,_,_ in good:weeks[int(i)//7].append(d)
        clusters=list(weeks.values())
        totals=np.array([sum(g) for g in clusters]);sizes=np.array([len(g) for g in clusters])
        draws=np.random.default_rng(2844).integers(len(clusters),size=(2000,len(clusters)))
        ci=np.quantile(totals[draws].sum(1)/sizes[draws].sum(1),[.025,.975])
        output.append(dict(signal=name,horizon=h,phase=phase,candidate_pairs=int(arr[:,1].sum()),complete_pairs=int(good[:,2].sum()),event_dates=len(good),
                           mean_signal_pct=100*good[:,4].mean(),mean_peer_pct=100*good[:,5].mean(),spread_bp=10000*good[:,3].mean(),
                           median_spread_bp=10000*np.median(good[:,3]),week_lo_bp=10000*ci[0],week_hi_bp=10000*ci[1]))
    write("daily_event_details.csv",event_log)
    return output


def portfolio(bars,selected,name,side,fee,delay):
    # Three separate cash sleeves. Each holds for three opens. A missing exit
    # carries until a later observed open. Terminal holdings use last known mark.
    op=bars[:,:,0]
    cash=np.full(3,1000/3)
    lots=[{} for _ in cash]
    marks={}; daily=[]
    for i,day in enumerate(DAYS):
        if day<date(2025,7,1):
            continue
        fills=missing=overdue=0
        fee_paid=0.
        for sl,book in enumerate(lots):
            for j,(qty,exit_i) in list(book.items()):
                p=op[i,j]
                if np.isfinite(p):
                    marks[j]=p
                if i>=exit_i:
                    if not np.isfinite(p):
                        overdue+=1
                        continue
                    cost=qty*p*fee;cash[sl]+=qty*p-cost;fee_paid+=cost
                    del book[j];fills+=1
        sl=i%3
        pairs=selected.get((i-delay,name),[])
        # Stop new positions in final three days, so normal lots can exit.
        if pairs and i+3<len(DAYS):
            budget=cash[sl]/len(pairs)
            for pair in pairs:
                j=pair[side]; p=op[i,j]
                if not np.isfinite(p) or j in lots[sl] or budget<=1e-10:
                    missing+=1
                    continue
                qty=budget/(1+fee)/p
                cash[sl]-=budget;fee_paid+=qty*p*fee;marks[j]=p
                lots[sl][j]=(qty,i+3);fills+=1
        value=sum(qty*marks[j] for book in lots for j,(qty,_) in book.items())
        nav=cash.sum()+value
        daily.append(dict(date=str(day),signal=name,side="signal" if side==0 else "peer",leg_bp=round(fee*10000),delay=delay,
                          nav=nav,invested=value/nav,fees=fee_paid,fills=fills,missed=missing,overdue=overdue))
    return daily


def main():
    bars,ids,counts,digest=panel()
    selected,breadth,_=select(bars)
    write("opportunities.csv",breadth)
    write("events.csv",study(bars,selected,ids))
    paths=[];summary=[]
    for name in NAMES:
        for side in (0,1):
            for fee,delay in ((.0016,0),(.004,0),(.0016,1)):
                path=portfolio(bars,selected,name,side,fee,delay)
                paths.extend(path)
                start=1000
                for phase in dict.fromkeys(regime(date.fromisoformat(r["date"])) for r in path):
                    block=[r for r in path if regime(date.fromisoformat(r["date"]))==phase]
                    nav=np.array([start]+[r["nav"] for r in block])
                    summary.append(dict(signal=name,side=block[0]["side"],leg_bp=round(fee*10000),delay=delay,phase=phase,
                                        return_pct=100*(nav[-1]/start-1),dd_pct=100*max(1-nav/np.maximum.accumulate(nav)),
                                        exposure=np.mean([r["invested"] for r in block]),fills=sum(r["fills"] for r in block)))
                    start=nav[-1]
    write("portfolio_daily.csv",paths);write("portfolio_quarters.csv",summary)
    (OUT/"panel.json").write_text(json.dumps(dict(start=str(START),end=str(END),sha256=digest,**counts),indent=2))


if __name__=="__main__":
    main()
