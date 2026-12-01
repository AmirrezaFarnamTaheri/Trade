"""Reverse-label fixed-horizon moves. Whole 28-day blocks, purged on both sides."""
import sqlite3
import numpy as np
import pandas as pd
from candle_study import OUT,ROOT
rng=np.random.default_rng(4137)
start=pd.Timestamp('2024-01-01',tz='UTC')
blocks=rng.permutation(36)
parts={b:k for k,ls in [('train',blocks[:18]),('validation',blocks[18:27]),('test',blocks[27:])] for b in ls}
pd.Series(parts,name='split').rename_axis('block').sort_index().to_csv(OUT/'reverse_split.csv')
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);db.execute('begin')
rows=[];features=[];out=[];trials=[]
for sym in ('BTC','ETH','SOL','XRP','BNB','LTC'):
    x=pd.read_sql("select t,o,h,l,c,v from venue_candles where instrument_id=? and resolution='1h' and t>='2024-01' order by t",db,params=('wallex:'+sym+'USDT',))
    x.index=pd.to_datetime(x.pop('t'),utc=True);x=x.astype(float).asfreq('h')
    for h in (2,12):
        y=x.resample(f'{h}h').agg(dict(o='first',h='max',l='min',c='last',v='sum'))
        y.loc[x.c.resample(f'{h}h').count()!=h]=np.nan
        r=np.log(y.c/y.c.shift());v=np.log1p(y.v).diff();f=pd.DataFrame(index=y.index)
        for i in range(8):
            for n,k in [('return',r),('volume_change',v),('range',np.log(y.h/y.l)),('body',np.log(y.c/y.o))]:f[f'{n}_{i}']=k.shift(i)
        f['volatility']=r.rolling(12).std();f['momentum']=r.rolling(12).sum();f['close_location']=(y.c-y.l)/(y.h-y.l).replace(0,np.nan)
        features=list(f);f['gross']=y.o.shift(-4)/y.o.shift(-1)-1
        elapsed=(y.index-start)/pd.Timedelta(hours=1);f['block']=(elapsed//672).astype(int)
        f=f[(elapsed%672>=12*h)&(elapsed%672+4*h<672)].replace([np.inf,-np.inf],np.nan).dropna()
        f['symbol']=sym;f['h']=h;f['split']=f.block.map(parts);rows.append(f.dropna())
db.close();data=pd.concat(rows)
for h,d in data.groupby('h'):
    train=d[d.split=='train'];mu=train[features].mean();sd=train[features].std().clip(lower=1e-8)
    transform=lambda g:((g[features]-mu)/sd).clip(-6,6).values
    X=transform(train);axes=np.linalg.eigh(X.T@X/len(X))[1][:,-8:]
    for sign in (1,-1):
        label=lambda g:(sign*g.gross>.016).values
        Y=label(train);diff=X[Y].mean(0)-X[abs(train.gross.values)<=.016].mean(0)
        ix=np.argmax(abs(diff));models={'case_profile':lambda x:x@diff,'single':lambda x:x[:,ix]*np.sign(diff[ix])}
        Z=X@axes;w=np.zeros(8);b=np.log(Y.mean()/(1-Y.mean()))
        for _ in range(80):
            p=1/(1+np.exp(-np.clip(Z@w+b,-25,25)));w-=.08*(Z.T@(p-Y)/len(Y)+.01*w);b-=.08*(p-Y).mean()
        models['pca_logistic']=lambda x:(x@axes)@w+b
        val=d[d.split=='validation'];candidates=[]
        for name,fn in models.items():
            for q in (.90,.98):
                cut=np.quantile(fn(X),q);hit=fn(transform(val))>=cut
                precision=label(val)[hit].mean() if hit.any() else 0
                candidates.append((precision,name,cut,q));trials.append(dict(h=h,sign=sign,model=name,q=q,validation_precision=precision))
        _,name,cut,q=max(candidates);test=d[d.split=='test'].copy();hit=models[name](transform(test))>=cut;y=label(test)
        test['hit']=hit;test['actual']=y;test['neutral']=abs(test.gross)<=.016
        # Shuffle predictions within market and time block, preserving alert count.
        null=[]
        for _ in range(100):
            z=test.groupby(['block','symbol']).hit.transform(lambda a:rng.permutation(a.values)).values
            null.append(y[z].mean() if z.any() else 0)
        test.assign(sign=sign,model=name).reset_index()[['t','symbol','h','sign','block','model','gross','hit','actual','neutral']].to_csv(OUT/f'reverse_errors_{h}_{sign}.csv.gz',index=False)
        out.append(dict(h=h,sign=sign,model=name,q=q,strongest=features[ix],case_delta_sd=diff[ix],n=len(test),base=y.mean(),tp=sum(hit&y),fp=sum(hit&~y),fn=sum(~hit&y),tn=sum(~hit&~y),precision=y[hit].mean(),recall=hit[y].mean(),neutral_alert=test.loc[test.neutral,'hit'].mean(),placebo95=np.quantile(null,.95),net_bp=(sign*test.gross[hit].mean()-.008)*10000))
pd.DataFrame(out).to_csv(OUT/'reverse_test.csv',index=False);pd.DataFrame(trials).to_csv(OUT/'reverse_validation.csv',index=False)
print(pd.DataFrame(out).round(3).to_string(index=False))
