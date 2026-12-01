"""Trace ten distinct extreme minute episodes to native prints and raw payloads."""
from collections import defaultdict
from datetime import datetime,timedelta
import hashlib,io,json,sqlite3
import zstandard as zs
from candle_study import ROOT,write
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
cand=[]
for sym in ('BTCUSDT','ETHUSDT','SOLUSDT','XRPUSDT'):
    sql="select t,o,c,v,fetched_at from venue_candles where instrument_id=? and resolution='1min' and t>='2026-11-14' and t<'2026-11-24' and cast(v as real)>0 and cast(o as real)>0 order by abs(cast(c as real)/cast(o as real)-1) desc limit 100"
    for t,o,c,v,f in db.execute(sql,('wallex:'+sym,)):
        cand.append((abs(float(c)/float(o)-1),sym,t,o,c,v,f))
rows=[];groups=defaultdict(list);seen=set()
for _,sym,t,o,c,v,f in sorted(cand,reverse=True):
    if t[:13] in seen:continue
    end=(datetime.fromisoformat(t)+timedelta(minutes=1)).strftime('%Y-%m-%dT%H:%M:%S.000000Z')
    trade=db.execute("select ts_event,ts_avail,price,seg_ref from trades where instrument_id=? and ts_avail>=? and ts_avail<? and ts_event>=? and ts_event<? order by ts_avail limit 1",('wallex:'+sym,t,end,t,end)).fetchone()
    if not trade:continue
    event,avail,price,ref=trade
    seg,seq=ref.rsplit('#',1)
    if not (ROOT/'data/live/raw'/seg).is_file():continue
    r=dict(symbol=sym,t=t,move_bp=10000*(float(c)/float(o)-1),volume=v,fetched_at=f,event=event,available=avail,lag_s=(datetime.fromisoformat(avail)-datetime.fromisoformat(event)).total_seconds(),sample_price=price,segment=seg,sequence=seq,hash_valid=False)
    rows.append(r);groups[seg].append(r);seen.add(t[:13])
    if len(rows)==10:break
for seg,items in groups.items():
    wanted={r['sequence'].encode():r for r in items}
    with (ROOT/'data/live/raw'/seg).open('rb') as f,io.BufferedReader(zs.ZstdDecompressor().stream_reader(f)) as stream:
        for line in stream:
            seq=line.split(b',',1)[0].split(b':',1)[-1].strip()
            if seq not in wanted:continue
            rec=json.loads(line);r=wanted.pop(seq);r['hash_valid']=hashlib.sha256(rec['raw'].encode()).hexdigest()==rec['sha256']
            if not wanted:break
write('v2_extremes.csv',rows)
print(len(rows),sum(r['hash_valid'] for r in rows))
