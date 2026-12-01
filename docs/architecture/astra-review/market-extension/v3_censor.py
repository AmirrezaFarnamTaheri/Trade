"""Keep unresolved sniper outcomes in an explicit adverse-exit sensitivity."""
import pandas as pd
from candle_study import OUT
x=pd.read_csv(OUT/'v3_sniper_events.csv');x['week']=pd.to_datetime(x.signal,utc=True).dt.strftime('%G-%V')
rows=[]
for key,g in x.groupby(['rule','h','lag']):
    for fee in (16,40,65):
        stressed=(1+g.gross.fillna(-.10))*(1-fee/10000)/(1+fee/10000)-1
        weeks=stressed.groupby(g.week).mean().sort_values()
        rows.append(dict(rule=key[0],h=key[1],lag=key[2],fee=fee,missing=g.gross.isna().sum(),mean_bp=10000*weeks.mean(),delete_two_bp=10000*weeks.iloc[:-2].mean()))
pd.DataFrame(rows).to_csv(OUT/'v3_sniper_unresolved.csv',index=False)
