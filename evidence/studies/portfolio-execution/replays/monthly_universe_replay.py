"""Same spot allocator and opening participation, with membership-isolated monthly breadth."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from unittest.mock import patch

import pandas as pd
from replay_paths import OUT, ROOT
import gym.services.promoted_portfolio as e
from gym.domain import portfolio_policy

members = pd.read_csv(OUT/"v3_members.csv")
months = pd.period_range("2026-05","2026-11",freq="M").astype(str)
monthly = {m:tuple(sorted(set(members.loc[members.month.eq(m),"symbol"])|{"XAUTUSDT"})) for m in months}
original=e.BASE_13_SYMBOLS
universe=tuple(sorted(set(original).union(*monthly.values())))
start=pd.Timestamp("2026-05-28",tz="UTC")
end=pd.Timestamp("2026-11-28",tz="UTC")
policy=replace(e.SlowCorePolicy(),leg_fee_rate=.004)
with closing(e.open_readonly_market_db(ROOT/"data/live/market.db")) as db, e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,"1d",as_of=end) for s in universe}
    with patch.object(e,"BASE_13_SYMBOLS",universe):
        caps=e._load_opening_capacity(db,end)
base,_,_=e.build_frozen_slow_targets(panel)
dates=sorted(t for t in base if start<=t<end)
rows=[]
for name in ("fixed_13","monthly"):
    providers={}
    for month in months:
        names=monthly[month] if name=="monthly" else original
        days=[t for t in dates if t.strftime("%Y-%m")==month]
        with patch.object(portfolio_policy,"BASE_13_SYMBOLS",names):
            providers[month]=e.build_target_provider({s:panel[s] for s in names},days,policy)
    def target(t,weights):
        month=t.strftime("%Y-%m")
        active=monthly[month] if name=="monthly" else original
        with patch.object(portfolio_policy,"BASE_13_SYMBOLS",active):
            return providers[month](t,weights)
    with patch.object(e,"BASE_13_SYMBOLS",original if name=="fixed_13" else universe):
        result=e._simulate_reference_arm(panel,base,dates,arm_name="REFERENCE_SPOT_V1",policy=policy,starting_cash=Decimal(1000),
                                         target_provider=target,include_nav=True,fill_limits=caps,enforce_holdings_caps=True)
    for day,value in result["daily_nav"].items():
        rows.append(dict(arm=name,date=day,nav=value))
    print(name,result["ret_pct"],result["max_dd_pct"],result["fills"],flush=True)
pd.DataFrame(rows).to_csv(OUT/"canonical_monthly_universe_replay.csv",index=False)
