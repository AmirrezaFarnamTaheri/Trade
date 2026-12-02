"""Capture the current Wallex USDT catalog and first knowable monthly-admission evidence."""
import csv
import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median

OUT = Path(__file__).resolve().parent
root = OUT.parents[3]
now = datetime.now(UTC)
stamp = now.isoformat().replace("+00:00", "Z")
day = now.date()
with sqlite3.connect((root/"data/live/market.db").as_uri()+"?mode=ro", uri=True) as db:
    db.execute("BEGIN")
    symbols = db.execute("select symbol,instrument_id from instruments where instrument_id like 'wallex:%' and symbol like '%USDT' order by symbol").fetchall()
    rows = []
    for symbol, instrument in symbols:
        bars = db.execute("select t,c,v,fetched_at from venue_candles where instrument_id=? and resolution='1d' and t<? and fetched_at<=? order by t desc limit 128", (instrument,day.isoformat(),stamp)).fetchall()
        recent = [float(c)*float(v) for t,c,v,_ in bars if t[:10]>=(day-timedelta(days=60)).isoformat() and c and v and float(c)>0 and float(v)>0]
        turnover = median(recent) if recent else 0
        rows.append(dict(as_observed_at=stamp,symbol=symbol,prior_bars=len(bars),recent_active_days=len(recent),
                         median_active_turnover=turnover,eligible=len(bars)>=128 and len(recent)>=54 and turnover>=1000,
                         input_sha256=hashlib.sha256(repr(bars).encode()).hexdigest()))
    db.rollback()
rank=0
for r in sorted(rows,key=lambda r:(-r["median_active_turnover"],r["symbol"])):
    if r["eligible"]:
        rank+=1
    r["rank"]=rank if r["eligible"] else None
path=OUT/("observed_market_membership_"+now.strftime("%Y%m%dT%H%M%SZ")+".csv")
with path.open("x",encoding="utf-8",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n");w.writeheader();w.writerows(rows)
print(len(rows),rank,path.name)
