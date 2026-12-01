"""Frozen rare-event funnels. Native candles are historical reconstructions."""
import hashlib,json,sqlite3
import numpy as np
import pandas as pd
from candle_study import ROOT,OUT
from gym.domain.multi_asset_research import BASE_13_SYMBOLS

db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
digest=hashlib.sha256()
def bars(symbol,res):
    q="select t,o,h,l,c,v,fetched_at from venue_candles where instrument_id=? and resolution=? and t>='2024-06' and t<'2026-11-25' order by t"
    df=pd.read_sql(q,db,params=('wallex:'+symbol,res))
    digest.update(df.to_csv(index=False).encode())
    df.index=pd.to_datetime(df.t,utc=True)
    for c in 'ohlcv':df[c]=pd.to_numeric(df[c])
    return df.asfreq('D' if res=='1d' else 'h') if len(df) else df
def spread(symbol,when):
    fmt=lambda x:x.strftime('%Y-%m-%dT%H:%M:%S.000000Z')
    r=db.execute('select bid,ask from book_top where instrument_id=? and ts_avail<=? and ts_avail>=? order by ts_avail desc limit 1',('wallex:'+symbol,fmt(when),fmt(when-pd.Timedelta(seconds=30)))).fetchone()
    digest.update(repr((symbol,when,r)).encode())
    if r and 0<float(r[0])<float(r[1]):return 20000*(float(r[1])-float(r[0]))/(float(r[1])+float(r[0]))
    return np.nan
def yz(df,n):
    ov=np.log(df.o/df.c.shift());oc=np.log(df.c/df.o)
    rs=np.log(df.h/df.o)*np.log(df.h/df.c)+np.log(df.l/df.o)*np.log(df.l/df.c)
    k=.34/(1.34+n/(n-2))
    return (ov.rolling(n-1).var()+k*oc.rolling(n-1).var()+(1-k)*rs.rolling(n-1).mean()).clip(lower=0)**.5
crypto=[s for s in BASE_13_SYMBOLS if s!='XAUTUSDT']
daily={s:bars(s,'1d') for s in crypto}
cl=pd.DataFrame({s:b.c for s,b in daily.items()})
ret=cl.pct_change(fill_method=None)
z=ret/ret.rolling(30).std().shift()
panic=(z< -2.5).sum(axis=1)/z.count(axis=1)
m=cl/cl.shift(21)-1
breadth=(m>0).sum(axis=1)/m.count(axis=1)
fx=bars('USDTTMN','1d');btc=bars('BTCTMN','1d')
basis=np.log(btc.c/(daily['BTCUSDT'].c*fx.c))
rows=[];counts=[]
for s,b in daily.items():
    vr=b.v/b.v.rolling(30).median().shift()
    vol=yz(b,14)
    vol_low=(vol<=vol.rolling(180).quantile(.05).shift())&(vol/yz(b,90)<.45)
    rules={'compression':(vol_low.shift(1,fill_value=False)&((breadth>=.45)|(breadth>breadth.shift(10))), (b.c>b.h.rolling(45).max().shift())&(vr>=2.5)),
           'exhaustion':((panic>=.75)&(z.count(axis=1)>=10)&(s in ('BTCUSDT','ETHUSDT')), (vr>4)&((b.c-b.l)/(b.h-b.l)>=.6))}
    for rule,(state,trigger) in rules.items():
        period=(b.index>=pd.Timestamp('2025-07-01',tz='UTC'))
        idx=b.index[period&state&trigger];passed=0
        for t in idx:
            at=t+pd.Timedelta(days=1)
            observed=spread(s,at) if rule=='compression' else basis.diff().get(t,np.nan)
            ok=np.isfinite(observed) and (observed<20 if rule=='compression' else observed<=0)
            passed+=int(ok)
            rows.append(dict(rule=rule,symbol=s,at=at,state_trigger=True,observation=observed,eligible=ok))
        counts.append(dict(rule=rule,symbol=s,state_days=int((state&period).sum()),trigger=len(idx),eligible=passed))
# Six-hour weekend impulse; archived USDTTMN asks must corroborate at both endpoints.
g=bars('XAUTUSDT','1h')
move=g.c/g.c.shift(6)-1
impulse=(move>2.5*move.rolling(120).std().shift())&(move>0)&((g.index+pd.Timedelta(hours=1)).dayofweek>=5)&(g.index>=pd.Timestamp('2025-07-01',tz='UTC'))
for ts in g.index[impulse]:
    at=ts+pd.Timedelta(hours=1)
    def ask(t):
        f=lambda x:x.strftime('%Y-%m-%dT%H:%M:%S.000000Z')
        r=db.execute("select ask from book_top where instrument_id='wallex:USDTTMN' and ts_avail between ? and ? order by ts_avail desc limit 1",(f(t-pd.Timedelta(seconds=30)),f(t))).fetchone()
        digest.update(repr((t,r)).encode())
        return float(r[0]) if r else np.nan
    delta=ask(at)/ask(at-pd.Timedelta(hours=6))-1
    rows.append(dict(rule='weekend_gold',symbol='XAUTUSDT',at=at,state_trigger=True,observation=delta,eligible=bool(delta>0)))
counts.append(dict(rule='weekend_gold',symbol='XAUTUSDT',state_days=None,trigger=int(impulse.sum()),eligible=sum(r['eligible'] for r in rows if r['rule']=='weekend_gold')))
# Paired quote study is an opportunity screen; it does not contain four-leg executable depth.
quotes=pd.read_csv(OUT/'fx/quote-observations.csv')
q=quotes[(quotes.age==30)&(quotes.delay==2)&(quotes.usdt_equiv==10)]
counts.append(dict(rule='fx_tail_route_screen',symbol='all',state_days=None,trigger=int((q.signal_logbp.abs()>=200).sum()),eligible=None))
ev=pd.DataFrame(rows)
ev.to_csv(OUT/'v2_rare_events.csv',index=False)
pd.DataFrame(counts).to_csv(OUT/'v2_rare_funnel.csv',index=False)
print(pd.DataFrame(counts).groupby('rule')[['trigger','eligible']].sum())
print('qualified dates',len(ev[ev.eligible]))
(OUT/'v2_rare_input.json').write_text(json.dumps(dict(native_and_queries_sha256=digest.hexdigest(),fx_sha256=hashlib.sha256((OUT/'fx/quote-observations.csv').read_bytes()).hexdigest())))
