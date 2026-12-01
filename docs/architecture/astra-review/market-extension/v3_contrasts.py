"""Paired rolling-window contrasts and deletion of the two largest weekly advantages."""
import numpy as np
import pandas as pd
from candle_study import OUT
r=pd.concat([pd.read_csv(OUT/f) for f in ['v3_replays.csv','v3_extension.csv']],ignore_index=True)
paths=pd.concat([pd.read_csv(OUT/f) for f in ['v3_paths.csv','v3_extension_paths.csv']],ignore_index=True)
base=r.query("arm=='combined' and l1_multiplier==1 and band=='scaled'").set_index(['window','fee'])
weeks=[]
for (arm,fee,mult,band),g in paths.groupby(['arm','fee','mult','band']):
    b=paths.query("arm=='combined' and fee==@fee and mult==1 and band=='scaled'").set_index('date').nav
    nav=g.set_index('date').nav
    rel=np.log(nav/nav.shift().fillna(1000))-np.log(b/b.shift().fillna(1000))
    w=rel.groupby(pd.to_datetime(rel.index).to_period('W')).sum().sort_values()
    weeks.append(dict(arm=arm,fee=fee,mult=mult,band=band,weeks=len(w),delete_two=100*np.expm1(w.iloc[:-2].sum()),relative=100*np.expm1(w.sum())))
pd.DataFrame(weeks).to_csv(OUT/'v3_week_deletion.csv',index=False)
out=[]
for (arm,fee,mult,band),g in r[r.window!='continuous'].groupby(['arm','fee','l1_multiplier','band']):
    ref=base.loc[[(w,fee) for w in g.window]]
    net=g.net.values-ref.net.values;dd=g.dd.values-ref.dd.values
    out.append(dict(arm=arm,fee=fee,mult=mult,band=band,n=len(g),net_wins=int((net>0).sum()),dd_wins=int((dd<0).sum()),median_delta=np.median(net),median_dd_delta=np.median(dd)))
pd.DataFrame(out).to_csv(OUT/'v3_window_contrasts.csv',index=False)
