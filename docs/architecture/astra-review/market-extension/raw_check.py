"""Check a bounded sample from raw feed payload through stored tick and venue minute candle."""
import hashlib
import io
import json
import sqlite3
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from datetime import datetime,UTC
import zstandard
from candle_study import OUT,ROOT,write


def main():
    db=sqlite3.connect(f"file:{(ROOT/'data/live/market.db').as_posix()}?mode=ro",uri=True)
    db.execute("begin")
    wanted=defaultdict(lambda:defaultdict(list))
    for day in (14,18,23):
        date=f"2026-11-{day}"
        for sym in ("BTCUSDT","ETHUSDT","XRPUSDT","SOLUSDT"):
            rows=db.execute("select ts_event,ts_avail,price,qty,seg_ref from trades where instrument_id=? and ts_avail>=? and ts_avail<? order by ts_avail limit 5",("wallex:"+sym,date,date+"Z"))
            for event,avail,price,qty,ref in rows:
                seg,seq=ref.rsplit("#",1)
                candle=db.execute("select l,h,v from venue_candles where instrument_id=? and resolution='1min' and t=?",("wallex:"+sym,event[:16]+":00.000000Z")).fetchone()
                row=dict(symbol=sym,event=event,available=avail,segment=seg,sequence=seq,price=price,qty=qty,
                    event_to_available_s=(datetime.fromisoformat(avail)-datetime.fromisoformat(event)).total_seconds(),
                    candle_present=int(bool(candle)),in_candle_range=int(Decimal(candle[0])<=Decimal(price)<=Decimal(candle[1])) if candle else "",
                    candle_volume_ge_trade=int(Decimal(candle[2])>=Decimal(qty)) if candle else "",
                    raw_found=0,raw_hash_valid="",channel_matches="",trade_fields_match="")
                wanted[seg][int(seq)].append(row)
    for seg,refs in wanted.items():
        path=ROOT/"data/live/raw"/seg
        if not path.is_file():continue
        sought={str(seq).encode() for seq in refs}
        with path.open("rb") as fd,io.BufferedReader(zstandard.ZstdDecompressor().stream_reader(fd)) as stream:
            for line in stream:
                # The writer serializes seq first. Avoid decoding unrelated public frames.
                first=line.split(b",",1)[0].split(b":",1)[-1].strip()
                if first not in sought:continue
                rec=json.loads(line);seq=rec["seq"];sought.remove(first)
                payload=rec["raw"];source=json.loads(payload);push=source.get("push",{}) if isinstance(source,dict) else {}
                for row in refs[seq]:
                    row["raw_found"]=1;row["raw_hash_valid"]=int(hashlib.sha256(payload.encode()).hexdigest()==rec["sha256"])
                    row["source"]=rec["src"]
                    if push:
                        msg=push["pub"]["data"];row["channel_matches"]=int(push["channel"]=="public:"+row["symbol"]+"@trade")
                        row["trade_fields_match"]=int(Decimal(str(msg["price"]))==Decimal(row["price"]) and Decimal(str(msg["quantity"]))==Decimal(row["qty"]) and datetime.fromisoformat(msg["timestamp"])==datetime.fromisoformat(row["event"]))
                    elif rec["src"].split("?",1)[0]=="rest:/v1/trades":
                        trades=source["result"]["latestTrades"]
                        row["channel_matches"]=int(any(msg["symbol"]==row["symbol"] for msg in trades))
                        row["trade_fields_match"]=int(any(msg["symbol"]==row["symbol"] and Decimal(msg["price"])==Decimal(row["price"]) and Decimal(msg["quantity"])==Decimal(row["qty"]) and datetime.fromisoformat(msg["timestamp"])==datetime.fromisoformat(row["event"]) for msg in trades))
                if not sought:break
    db.close();write("raw_lineage.csv",[r for group in wanted.values() for rows in group.values() for r in rows])


if __name__=="__main__":main()
