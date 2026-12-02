"""At archived quote prices, independently measure the venue and internal ticket-floor constraints."""
import json,sqlite3
from decimal import Decimal as D, ROUND_DOWN
import pandas as pd
from candle_study import OUT,ROOT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);db.execute('begin')
rows=[]
quotes=pd.read_csv(OUT/'arrival_books.csv.gz',dtype={'bid':str,'ask':str,'ask_qty':str,'bid_qty':str})
policy=json.loads((ROOT/'data/live/arm-policy.json').read_text());cap=D(policy['max_order_quote'])
for s in policy['symbols']:
    spec=db.execute('select valid_from,valid_to,spec from instrument_specs where instrument_id=? order by valid_from',('wallex:'+s,)).fetchall()
    for q in quotes[(quotes.symbol==s)&quotes.valid&(quotes.latency==10)].itertuples():
        at=pd.Timestamp(q.time)+pd.Timedelta(seconds=10)
        matches=[json.loads(v) for lo,hi,v in spec if pd.Timestamp(lo)<=at and (hi is None or at<pd.Timestamp(hi))]
        if len(matches)!=1:continue
        v=matches[0]
        current='stepSize' in v
        if not current:
            earlier=[json.loads(j) for lo,hi,j in spec if pd.Timestamp(lo)<=at and 'stepSize' in json.loads(j)]
            if not earlier:continue
            v=earlier[-1]
        for side in ('ask','bid'):
            px=D(getattr(q,side));qty=min(cap/px,D(getattr(q,side+'_qty'))).quantize(D(1).scaleb(-int(v['stepSize'])),rounding=ROUND_DOWN)
            value=qty*px
            legal=qty>=D(v['minQty']) and value>=D(v['minNotional'])
            rows.append((s,q.time,side,current,str(value),v['minNotional'],v.get('isMarketTypeEnable'),legal,legal and value>=5))
db.close();d=pd.DataFrame(rows,columns='symbol t side current_spec quote_value venue_floor market_order_enabled venue_size_ok both_ok'.split())
d.to_csv(OUT/'pilot_grid.csv',index=False)
print(d.groupby(['symbol','side','current_spec']).agg(n=('t','size'),venue=('venue_size_ok','sum'),both=('both_ok','sum')))
