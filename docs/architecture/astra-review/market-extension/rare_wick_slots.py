"""A single-slot diagnostic for the rare daily lower-wick follow-up."""
import pandas as pd
import numpy as np
from candle_study import OUT
x=pd.read_csv(OUT/'rare_precision_events.csv.gz',parse_dates=['ts','end'])
x=x.query("hours==24 and rule=='large_wick' and hold_bars==12 and lag==1").sort_values(['ts','symbol'])
rows=[]
for period,g in x.groupby('period'):
    for omit in [None,*sorted(g.symbol.unique())]:
        picks=[];until=None
        for r in g.itertuples():
            if r.symbol==omit or (until is not None and r.ts<until):continue
            picks.append(r.gross);until=r.end
        v=np.asarray(picks);n=np.isfinite(v).sum();net=v-0.013
        rows.append(dict(period=period,omitted=omit or 'none',attempts=len(v),observed=n,hit=(net[np.isfinite(net)]>0).mean() if n else None,mean_pct=np.nanmean(net)*100 if n else None))
pd.DataFrame(rows).to_csv(OUT/'rare_wick_slots.csv',index=False)
