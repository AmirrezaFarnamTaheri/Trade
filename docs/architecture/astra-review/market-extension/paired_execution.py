"""Paired hourly order-path audit on the archived combined-arm order list."""
import sqlite3
import numpy as np
import pandas as pd
from candle_study import OUT, ROOT

orders = pd.read_csv(OUT/'v3_timing_orders.csv', parse_dates=['signal']).query('horizon==0')
weeks = pd.date_range('2025-06-30','2026-11-23',freq='7D',tz='UTC')
parts = dict(zip(np.random.default_rng(16271).permutation(weeks),
                 np.resize(['train','train','validation','test'],len(weeks))))
db = sqlite3.connect((ROOT/'data/live/market.db').as_uri()+'?mode=ro',uri=True)
db.execute('begin')
records = []
for symbol, group in orders.groupby('symbol'):
    x = pd.read_sql("select t,o,c,v from venue_candles where resolution='1h' and instrument_id=? order by t", db, params=('wallex:'+symbol,))
    x.index = pd.to_datetime(x.t,utc=True)
    for order in group.itertuples():
        t = order.signal
        path = x.reindex(pd.date_range(t, periods=13, freq='h'))
        prices = path.o.to_numpy(float)
        sign = 1 if order.side=='BUY' else -1
        immediate = prices[0]
        week = t.normalize()-pd.Timedelta(days=t.weekday())
        valid = np.isfinite(prices).all() and min(prices)>0
        gains = {k:np.nan for k in ('wait6','slice','touch','delayed','adverse','split_delayed')}
        if valid:
            moves = sign*(prices/immediate-1)
            def first(mask):
                hits = np.flatnonzero(mask[1:12])
                return hits[0]+1 if hits.size else 12
            j = first(moves<=-.005)
            a = first(moves>=.005)
            gains.update(wait6=-moves[6], slice=-moves[[0,3,6,9,12]].mean(),
                         touch=-moves[j], delayed=-moves[min(j+1,12)],
                         adverse=-moves[min(a+1,12)], split_delayed=-moves[min(j+1,12)]/2)
        volume = path.v.to_numpy(float)
        active = np.flatnonzero(volume > 0)
        # Diagnostic only: positive volume is known after the hour ends.
        first_trade = int(active[0]) if active.size else -1
        gaps = np.maximum(0, order.approved_qty - volume[0]) if np.isfinite(volume[0]) else np.nan
        records.append(dict(first_active_hour=first_trade, open_hour_volume=volume[0],
                            exceeds_hour_volume=bool(gaps>0),touch_hour_volume=volume[j] if valid else np.nan,
                            first_active_difference_bp=(prices[first_trade]/order.price-1)*10000 if active.size else np.nan,symbol=symbol,side=order.side,date=t,week=week,split=parts[week],
                            notional=order.approved_qty*order.price,valid=valid,
                            source_difference_bp=(immediate/order.price-1)*10000,**gains))
db.close()
d=pd.DataFrame(records)
d.to_csv(OUT/'paired_order_paths.csv',index=False)
rows=[]
for side in ['ALL','BUY','SELL']:
    frame=d if side=='ALL' else d[d.side==side]
    for policy in gains:
        for part in ['all','train','validation','test']:
            g=frame if part=='all' else frame[frame.split==part]
            # Missing required observations charged a 100bp shortfall.
            v=g[policy].fillna(-.01)*10000
            weekly=(v*g.notional).groupby(g.week).sum()/g.notional.groupby(g.week).sum()
            rows.append(dict(side=side,policy=policy,split=part,orders=len(g),weeks=len(weekly),
                             weighted_bp=np.average(v,weights=g.notional),weekly_bp=weekly.mean(),
                             drop2_bp=weekly.sort_values().iloc[:-2].mean(),missing=g[policy].isna().sum()))
s=pd.DataFrame(rows)
s.to_csv(OUT/'paired_execution.csv',index=False)
print(s.query("side=='ALL'").pivot(index='policy',columns='split',values='weighted_bp').round(1))
print('valid',d.valid.sum(),'source abs',d.source_difference_bp.abs().describe())
