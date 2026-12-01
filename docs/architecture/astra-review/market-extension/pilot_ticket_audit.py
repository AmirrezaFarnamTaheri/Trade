"""Offline compatibility of archived Astra tickets with the installed pilot policy."""
import json
import pandas as pd
from candle_study import OUT,ROOT

policy=json.loads((ROOT/'data/live/arm-policy.json').read_text())
f=pd.read_csv(OUT/'capacity_baseline_fills.csv').query("period=='discovery'").copy()
allowed=set(policy['symbols'])
f['in_scope']=f.symbol.isin(allowed)
f['within_ticket_limit']=f.notional<=float(policy['max_order_quote'])
f['eligible_as_written']=f.in_scope&f.within_ticket_limit
f['minimum_children']=__import__('numpy').ceil(f.notional/float(policy['max_order_quote'])).astype(int)
f.to_csv(OUT/'pilot_ticket_audit.csv',index=False)
print(f.groupby('in_scope').agg(requests=('symbol','size'),notional=('notional','sum'),as_written=('eligible_as_written','sum')))
g=f[f.in_scope].groupby('date').minimum_children.sum()
print('days above daily child limit',sum(g>policy['max_orders_per_day']),'of',len(g))
