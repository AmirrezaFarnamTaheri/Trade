"""Reset accounts at 25 frozen calendar starts. Cache only path-independent features."""
from decimal import Decimal
from functools import lru_cache
from dataclasses import replace
from unittest.mock import patch
import pandas as pd
from candle_study import OUT,ROOT
import gym.services.promoted_portfolio as e
from gym.domain import strategy_sleeves as ss
from gym.domain import covariance_models as a

db=e.open_readonly_market_db(ROOT/'data/live/market.db')
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
    limits=e._load_opening_capacity(db,None)
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
signals=ss.compute_slow_sleeves(panel,e.BASE_13_SYMBOLS)
dated=a.build_dated_returns_index(panel,e.BASE_13_SYMBOLS)
original=a.build_pairwise_horizon_cov
@lru_cache(None)
def cov(names,ts):
    return original(dated,names,ts)
schedule=pd.read_csv(OUT/'carbon_benchmark.csv').window.drop_duplicates()
rows=[]
with patch.object(ss,'compute_slow_sleeves',return_value=signals),patch.object(a,'build_dated_returns_index',return_value=dated),patch.object(a,'build_pairwise_horizon_cov',side_effect=lambda _,n,t:cov(n,t)):
    for label in schedule:
        if label=='continuous':continue
        duration,start=label.split('m-')
        lo=pd.Timestamp(start,tz='UTC');hi=lo+pd.DateOffset(months=int(duration))
        dates=sorted(t for t in targets if lo<=t<hi)
        for capital in (1000,100000):
            for fee in (16,40):
                r=e.run_reference_portfolio_arm(panel,targets,dates,replace(e.SlowCorePolicy(),leg_fee_rate=fee/10000),Decimal(capital),fill_limits=limits)
                rows.append(dict(window=label,capital=capital,fee=fee,days=len(dates),ret=r['ret_pct'],dd=r['max_dd_pct'],fills=r['fills']))
pd.DataFrame(rows).to_csv(OUT/'native_capacity_resets.csv',index=False)
