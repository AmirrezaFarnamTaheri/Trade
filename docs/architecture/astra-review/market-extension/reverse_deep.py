"""Purged block and chronological two-stage event classification."""
import sqlite3
import numpy as np
import pandas as pd
from candle_study import ROOT,OUT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);db.execute('begin')
parts=pd.read_csv(OUT/'reverse_split.csv').set_index('block').split
rows=[];scores=[]
def fit(X,y):
    w=np.zeros(X.shape[1]);b=np.log((sum(y)+1)/(len(y)-sum(y)+1))
    for _ in range(70):
        err=1/(1+np.exp(-np.clip(X@w+b,-30,30)))-y
        w-=.12*(X.T@err/len(y)+.01*w);b-=.12*err.mean()
    return lambda a:1/(1+np.exp(-np.clip(a@w+b,-30,30)))
for h in (1,2,4,12,24):
    frames=[]
    for sym in 'BTC ETH SOL XRP BNB LTC AAVE BCH DOGE LINK ADA TRX'.split():
        x=pd.read_sql("select t,o,h,l,c,v from venue_candles where instrument_id=? and resolution='1h' and t>='2024-01' and t<'2026-11-25' order by t",db,params=('wallex:'+sym+'USDT',))
        x.index=pd.to_datetime(x.pop('t'),utc=True);x=x.astype(float).asfreq('h')
        k=x.resample(f'{h}h');y=k.agg(dict(o='first',h='max',l='min',c='last',v='sum'));y.loc[k.c.count()!=h]=np.nan
        r=np.log(y.c/y.c.shift());v=np.log1p(y.v);f=pd.DataFrame(index=y.index)
        for n in (1,3,8):
            f[f'mom{n}']=r.rolling(n).sum();f[f'range{n}']=np.log(y.h/y.l).rolling(n).mean()
            f[f'volume{n}']=v.rolling(n).mean()-v.rolling(12).mean()
        f['wick']=(2*y.c-y.l-y.h)/(y.h-y.l).replace(0,np.nan);f['shock']=r/r.rolling(12).std().shift();f['interaction']=f.shock*f.wick
        cols=list(f);f['ret']=y.o.shift(-4)/y.o.shift(-1)-1
        elapsed=(f.index-pd.Timestamp('2024-01-01',tz='UTC'))/pd.Timedelta(hours=1)
        f['block']=(elapsed//672).astype(int);f['sym']=sym
        frames.append(f[(elapsed%672>=13*h)&(elapsed%672+4*h<672)&(f.block<36)].replace([np.inf,-np.inf],np.nan).dropna())
    d=pd.concat(frames);d['relative']=d.mom3-d.groupby(level=0).mom3.transform('median');cols=cols+['relative']
    for split in ('random','forward'):
        fold=d.block.map(parts) if split=='random' else np.select([d.block<18,d.block<27],['train','validation'],default='test')
        tr=d[fold=='train'];mu=tr[cols].mean();sd=tr[cols].std().clip(lower=.00001)
        def X(g):return ((g[cols]-mu)/sd).clip(-5,5).values
        for hurdle in (.016,.032):
            big=tr.ret.abs()>hurdle
            size=fit(X(tr),big.values.astype(float));direction=fit(X(tr[big]),(tr[big].ret>0).values.astype(float))
            for side in (1,-1):
                direct=fit(X(tr),(side*tr.ret>hurdle).values.astype(float))
                def prob(g):
                    p=direction(X(g));return size(X(g))*(p if side==1 else 1-p)
                for model,fn in [('two_stage',prob),('direct',lambda g:direct(X(g)))]:
                    cutoffs=np.quantile(fn(tr),[.9,.98]);v=d[fold=='validation'];vp=fn(v)
                    def metric(c):
                        a=v[vp>=c];return (side*a.ret>hurdle).mean() if len(a)>=10 else -1
                    cut=max(cutoffs,key=metric);t=d[fold=='test'];hit=fn(t)>=cut;pred=t[hit];truth=side*t.ret>hurdle
                    pnl=side*pred.ret-.008;by=pnl.groupby(pred.block).mean().sort_values()
                    q=size(X(t))>=np.quantile(size(X(tr)),.9)
                    rows.append(dict(h=h,split=split,hurdle=hurdle,side=side,model=model,n=len(t),alerts=len(pred),tp=sum(hit&truth),fp=sum(hit&~truth),fn=sum(~hit&truth),base=truth.mean(),precision=(side*pred.ret>hurdle).mean(),net_bp=pnl.mean()*10000,drop2_bp=by.iloc[:-2].mean()*10000,blocks=len(by),move_base=(t.ret.abs()>hurdle).mean(),move_precision=(t[q].ret.abs()>hurdle).mean(),direction_accuracy=((direction(X(t[t.ret.abs()>hurdle]))>.5)==(t[t.ret.abs()>hurdle].ret>0)).mean()))
    pd.DataFrame(rows).to_csv(OUT/'reverse_deep_results.csv',index=False)
db.close()
