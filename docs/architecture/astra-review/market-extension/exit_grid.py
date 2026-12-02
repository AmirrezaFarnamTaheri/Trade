import sqlite3
import numpy as np
import pandas as pd
from candle_study import ROOT,OUT
db=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
members=pd.read_csv(OUT/'v3_members.csv')
weeks=pd.date_range('2023-11-27','2026-11-23',freq='7D',tz='UTC')
rng=np.random.default_rng(427)
split=dict(zip(rng.permutation(weeks),np.resize(['train','train','validation','test'],len(weeks))))
rows=[]
for sym,g in members.groupby('symbol'):
 for res,clocks in [('1h',[60]),('1min',[10,30])]:
  x=pd.read_sql('select t,o,h,l,c from venue_candles where instrument_id=? and resolution=? and t>=? and t<? order by t',db,params=('wallex:'+sym,res,'2023-12' if res=='1h' else '2026-11','2026-11-25'))
  if x.empty:continue
  x.index=pd.to_datetime(x.pop('t'),utc=True)
  for m in clocks:
   k=x.astype(float).resample(f'{m}min');y=k.agg(dict(o='first',h='max',l='min',c='last')).where(k.c.count()==(1 if res=='1h' else m))
   wk=y.index.normalize()-pd.to_timedelta(y.index.weekday,unit='D')
   eligible=np.isin(y.index.strftime('%Y-%m'),g.month)
   for look in [6,12,24]:
    hi=y.h.shift().rolling(look).max();lo=y.l.shift().rolling(look).min()
    for sig,mask in [('up',y.c>hi),('down',y.c<lo)]:
     indices=np.flatnonzero(mask&eligible)
     for i in indices:
      for hold in [2,3,5,10,20]:
       j=i+1+hold
       if j>=len(y) or wk[i-look]!=wk[j]:continue
       a=y.to_numpy()[i+1:j+1]
       if not np.isfinite(a).all():continue
       entry=a[0,0]
       if entry<=0:continue
       for side in [1,-1]:
        r=side*(a[-1,0]/entry-1)
        hit=(a[:-1,1].max()>=entry*1.05 if side==1 else a[:-1,2].min()<=entry*.95)
        rows.append((wk[i],m,look,sig,hold,side,r-.008,(.05 if hit else r)-.008))
db.close()
d=pd.DataFrame(rows,columns='week minutes look signal hold side fixed target'.split())
d['split']=d.week.map(split)
keys=['minutes','look','signal','hold','side']
w=d.groupby(keys+['split','week'])[['fixed','target']].mean().reset_index()
s=w.groupby(keys+['split']).agg(weeks=('week','size'),fixed=('fixed','mean'),target=('target','mean')).reset_index()
s.to_csv(OUT/'exit_grid.csv',index=False)
p=s.melt(id_vars=keys+['split','weeks'],var_name='exit').pivot(index=keys+['exit'],columns='split',values=['value','weeks']).dropna()
print(s.groupby(['minutes','split']).weeks.max());print(p[(p.weeks.train>=8)&(p.weeks.validation>=4)].sort_values(('value','train')).tail(1).to_string())
