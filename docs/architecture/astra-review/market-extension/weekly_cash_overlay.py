"""Causal weekly cash overlay on the recorded account, with exposure-matched controls."""
import pandas as pd
import numpy as np
from candle_study import OUT
d=pd.read_csv(OUT/'native_capacity_paths.csv',parse_dates=['date']).query('capped==True')
rows=[]
for (fee,capital),g in d.groupby(['fee','capital']):
    nav=g.set_index('date').nav.sort_index()
    weekly=nav.resample('W-SUN').last().pct_change().dropna()
    for n in [1,2,4,8]:
        trail=np.log1p(weekly).rolling(n).sum().shift()
        for mode in ['after_loss','after_gain']:
            keep=trail.notna()
            r=weekly[keep];signal=trail[keep]
            weight=pd.Series(np.where(signal<0 if mode=='after_loss' else signal>0,.5,1.),index=r.index)
            turnover=weight.diff().abs().fillna(1-weight.iloc[0])
            net=weight*r-fee/10000*turnover
            excess=net-weight.mean()*r
            rng=np.random.default_rng(427)
            placebos=[]
            for shift in range(1,len(r)):
                w=np.roll(weight,shift)
                placebos.append(np.mean(w*r.to_numpy()-fee/10000*np.abs(np.diff(w,prepend=1))))
            rows.append((fee,capital,n,mode,len(r),100*((1+net).prod()-1),100*((1+r).prod()-1),10000*excess.mean(),10000*excess.sort_values().iloc[:-2].mean(),np.mean(np.array(placebos)>=net.mean()),10000*net[r<0].sub(r[r<0]).mean(),10000*net[r>0].sub(r[r>0]).mean()))
s=pd.DataFrame(rows,columns='fee capital lookback mode weeks total base excess_bp drop2 placebo_tail losing_week_gain_bp winning_week_gain_bp'.split())
s.to_csv(OUT/'weekly_cash_overlay.csv',index=False)
print(s.query("fee==40 and capital==1000").round(2).to_string(index=False))
print('all',len(s),'robust',len(s.query("drop2>0 and placebo_tail<.05")))
