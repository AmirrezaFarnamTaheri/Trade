"""Regime attribution and deletion of the two best relative weeks."""
import numpy as np
import pandas as pd
import sqlite3
from candle_study import OUT,ROOT
d=pd.read_csv(OUT/'v2_paths.csv',parse_dates=['date'])
ret=d.pivot(index='date',columns='arm',values='net')
logs=np.log1p(ret)
weekly=logs.groupby(logs.index.to_period('W-SUN')).sum()
removed=[]
for arm in ret.columns:
    w=(weekly[arm]-weekly.base).sort_values(ascending=False)
    trimmed=w.iloc[2:]
    removed.append(dict(arm=arm,weeks=len(w),highest=str(w.index[0]),second=str(w.index[1]),
                        relative_pct=100*np.expm1(w.sum()),relative_without_two_pct=100*np.expm1(trimmed.sum()),
                        median_week_bp=10000*np.expm1(w.median())))
pd.DataFrame(removed).to_csv(OUT/'v2_week_deletion.csv',index=False)
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);db.execute('begin')
trace=pd.read_csv(OUT/'decision_trace.csv',parse_dates=['date'])
names=trace[trace.symbol!='XAUTUSDT'].symbol.unique()
yz=[];extremes=[]
def bar(sym,res):
    df=pd.read_sql("select t,o,h,l,c,v from venue_candles where instrument_id=? and resolution=? and t>='2025-01' and t<'2026-11-25' order by t",db,params=('wallex:'+sym,res))
    df.index=pd.to_datetime(df.t,utc=True).dt.tz_localize(None)
    return df.drop(columns='t').astype(float)
for s in names:
    b=bar(s,'1d').asfreq('D');ov=np.log(b.o/b.c.shift());oc=np.log(b.c/b.o);rs=np.log(b.h/b.o)*np.log(b.h/b.c)+np.log(b.l/b.o)*np.log(b.l/b.c)
    k=.34/(1.34+14/12)
    yz.append((ov.rolling(13).var()+k*oc.rolling(13).var()+(1-k)*rs.rolling(13).mean()).clip(lower=0).pow(.5))
    if s in ('BTCUSDT','ETHUSDT','SOLUSDT','XRPUSDT'):
        for h,m,frame in [('1d',1,b),('7d',7,b),('1h',1,bar(s,'1h').asfreq('h')),('5m',5,bar(s,'1min').asfreq('min'))]:
            rr=frame.c.pct_change(m,fill_method=None).dropna()
            extremes.append(dict(symbol=s,horizon=h,n=len(rr),p01_bp=rr.quantile(.01)*10000,p99_bp=rr.quantile(.99)*10000))
pd.DataFrame(extremes).to_csv(OUT/'v2_tail_ranges.csv',index=False)
vol=pd.concat(yz,axis=1).median(axis=1)
fx=bar('USDTTMN','1d').c.asfreq('D').pct_change(fill_method=None).rolling(7).std()
g=trace[trace.symbol!='XAUTUSDT'].groupby('date')
br=g.breadth.median();disp=g.s1.max()-g.s1.median()
# Marks at day t reflect exposure chosen earlier; label the outcome using state at previous open.
eq=(1+ret.base).cumprod()
flow=pd.read_csv(OUT/'flow/observations.csv.gz')
wide=flow.groupby('day').spread.median();wide.index=pd.to_datetime(wide.index)
flags={'broad':br>=.60,'rotation':(br<.4)&(disp>disp.shift().rolling(60).quantile(.75)),
       'crash':(br<.15)|(eq/eq.rolling(10).max()<.96),
       'chop':(vol<vol.shift().rolling(90).quantile(.25)).shift(),
       'fx_shock':(fx>fx.shift().rolling(90).quantile(.9)).shift(),
       'thin':wide>=35}
rows=[]
for label,indicator in flags.items():
    mask=indicator.reindex(ret.index).shift().eq(True)
    for arm in ret:
        r=ret.loc[mask,arm]
        rows.append(dict(regime=label,arm=arm,days=len(r),mean_daily_bp=r.mean()*10000))
pd.DataFrame(rows).to_csv(OUT/'v2_regimes.csv',index=False)
print(pd.DataFrame(removed).to_string(index=False))
print(pd.DataFrame(rows).query("arm=='combined'").to_string(index=False))
