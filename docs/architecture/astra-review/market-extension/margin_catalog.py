import sqlite3,json,pandas as pd
from candle_study import OUT,ROOT
c=sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True);c.execute('begin')
rows=[]
for s,t,j in c.execute("select instrument_id,valid_from,spec from instrument_specs where source='rest:/hector/web/v1/markets' order by valid_from"):
    d=json.loads(j);rows.append((s,t,d.get('is_margin'),d.get('max_leverage'),d.get('is_spot')))
c.close()
d=pd.DataFrame(rows,columns='market ts margin max_leverage spot'.split()).drop_duplicates('market',keep='last')
d.to_csv(OUT/'margin_catalog.csv',index=False);print(d.margin.value_counts(dropna=False))
