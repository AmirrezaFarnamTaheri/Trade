"""Equal-notional long/short baskets matched to same-block random portfolios."""
import numpy as np
import pandas as pd
from candle_study import OUT
d=pd.read_csv(OUT/'all_market_events.csv.gz')
rows=[]
rng=np.random.default_rng(921)
for (quote,block,hold),g in d.groupby(['quote','block','hold']):
    base=g[g.rule=='baseline'].set_index('symbol')
    long=np.where(base.resolved,base.ret-.008,-.108)
    short=np.where(base.resolved,np.where(np.maximum(base.high,base.ret)>=.9,-1,-base.ret-.008-.001*hold),-.108)
    for a,b in [('uptrend','downtrend'),('dip_in_uptrend','bounce_in_downtrend'),('range_break_up','range_break_down'),('flush_recovery','rally_rejection')]:
        pos=np.flatnonzero(base.index.isin(g[g.rule==a].symbol)); neg=np.flatnonzero(base.index.isin(g[g.rule==b].symbol))
        if min(len(pos),len(neg))<2:continue
        for reverse in [False,True]:
            l,s=(neg,pos) if reverse else (pos,neg)
            ret=(long[l].mean()+short[s].mean())/2
            orders=np.argsort(rng.random((100,len(base))),axis=1)
            placebo=(long[orders[:,:len(l)]].mean()+short[orders[:,len(l):len(l)+len(s)]].mean())/2
            rows.append((quote,block,base.split.iloc[0],hold,a,reverse,len(l),len(s),ret,placebo))
g=pd.DataFrame(rows,columns='quote block split hold family reverse longs shorts net placebo'.split())
g['excess']=g.net-g.placebo
g.to_csv(OUT/'neutral_blocks.csv',index=False)
s=g.groupby(['quote','hold','family','reverse','split']).agg(blocks=('net','size'),net=('net','mean'),excess=('excess','mean'),drop2=('net',lambda z:z.sort_values().iloc[:-2].mean())).reset_index()
s.to_csv(OUT/'neutral_summary.csv',index=False)
