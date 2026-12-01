"""Look for market-specific exceptions and benchmark each against same-name passive entries."""
import numpy as np
import pandas as pd
from candle_study import OUT
d=pd.read_csv(OUT/'all_market_events.csv.gz')
rows=[]
rng=np.random.default_rng(922)
for (symbol,horizon,split),g in d.groupby(['symbol','hold','split']):
    base=g[g.rule=='baseline']
    for name,z in g[g.rule!='baseline'].groupby('rule'):
        pool=base[~base.block.isin(z.block)]
        if len(pool)<2:continue
        for side in (1,-1):
            def outcome(v):
                gross=side*v.ret-.008-(.001*horizon if side<0 else 0)
                if side<0:gross=np.where(np.maximum(v.high,v.ret)>=.9,-1,gross)
                return np.where(v.resolved,gross,-.108)
            signal=outcome(z);control=outcome(pool)
            placebo=rng.choice(control,(250,len(signal)),replace=True).mean(axis=1)
            rows.append((symbol,horizon,name,side,split,len(z),signal.mean(),np.sort(signal)[:-2].mean() if len(z)>2 else np.nan,signal.mean()-placebo.mean()))
s=pd.DataFrame(rows,columns='symbol hold rule side split blocks mean drop2 excess'.split());s.to_csv(OUT/'all_market_local.csv',index=False)
k=['symbol','hold','rule','side']
p=s.pivot(index=k,columns='split',values=['blocks','mean','drop2','excess']).dropna()
keep=(p.blocks.train>=8)&(p.blocks.validation>=4)&(p.drop2.train>0)&(p.drop2.validation>0)&(p.excess.train>0)&(p.excess.validation>0)
# Selection ranking and pass criteria are calculated using training and validation only.
q=p[keep].sort_values(('drop2','validation'),ascending=False)
q.to_csv(OUT/'all_market_candidates.csv')
print('candidates',len(q),'test survivors',((q.blocks.test>=4)&(q.drop2.test>0)&(q.excess.test>0)).sum())
print(q.head(3).round(3).to_string())
pilot=p[p.index.get_level_values('symbol').isin(['BTCUSDT','ETHUSDT'])]
print('pilot survivors train/val',keep.reindex(pilot.index).sum())
