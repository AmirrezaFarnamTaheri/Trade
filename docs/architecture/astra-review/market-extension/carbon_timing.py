"""Capacity-limited November taker timing experiment on observed portfolio intents."""
import csv,sqlite3
from datetime import datetime,timedelta,timezone
from candle_study import ROOT,OUT,write
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
rows=[]
with (OUT/'decisions.csv').open() as f:
    intents=[r for r in csv.DictReader(f) if r['date']>='2026-11-01' and float(r['fill_notional'])!=0]
for r in intents:
    start=datetime.fromisoformat(r['date']).replace(tzinfo=timezone.utc)
    fmt=lambda t:t.strftime('%Y-%m-%dT%H:%M:%S.000000Z')
    size=abs(float(r['fill_notional']));buy=r['action'] in ('enter','add')
    if not buy and r['action'] not in ('exit','trim'):continue
    quote=[]
    for ts,bid,ask,bq,aq in db.execute('select ts_avail,bid,ask,bid_qty,ask_qty from book_top where instrument_id=? and ts_avail>=? and ts_avail<? order by ts_avail',('wallex:'+r['symbol'],fmt(start),fmt(start+timedelta(hours=4)))):
        if not all((bid,ask,bq,aq)):continue
        b,a,bv,av=map(float,(bid,ask,bq,aq))
        if not 0<b<a or min(bv,av)<=0:continue
        price=a if buy else b
        if (av if buy else bv)*price<size:continue
        quote.append((ts,price,20000*(a-b)/(a+b),b if buy else a))
    origin=quote[0] if quote else None
    narrow=next((q for q in quote if q[2]<20),None)
    maker_state='no_capacity_quote'
    maker_price=None
    if origin:
        join=datetime.fromisoformat(origin[0].replace('Z','+00:00'))
        deadline=join+timedelta(hours=1)
        side='sell' if buy else 'buy'
        prints=db.execute("select ts_event,price,qty,aggressor from trades where instrument_id=? and ts_avail>? and ts_avail<=? order by ts_avail",
                          ('wallex:'+r['symbol'],origin[0],fmt(deadline)))
        through=sum(float(qty) for event,px,qty,agg in prints if event>origin[0] and str(agg).lower()==side
                    and (float(px)<origin[3] if buy else float(px)>origin[3]))
        if through*origin[3]>=size:
            maker_price=origin[3];maker_state='through_volume'
        else:
            fallback=next((q for q in quote if q[0]>=fmt(deadline)),None)
            maker_price=fallback[1] if fallback else None
            maker_state='fallback' if fallback else 'unresolved'
    rows.append(dict(date=r['date'],symbol=r['symbol'],side='buy' if buy else 'sell',size=size,maker_state=maker_state,maker_price=maker_price,
                     first=origin[0] if origin else '',tight=narrow[0] if narrow else '',
                     paired_savings_bp=10000*(1 if buy else -1)*(1-narrow[1]/origin[1]) if origin and narrow else ''))
write('carbon_spread_wait.csv',rows)
print('intents',len(rows),'paired',sum(x['paired_savings_bp']!='' for x in rows))
