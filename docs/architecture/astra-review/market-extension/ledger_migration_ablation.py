"""Paired six-month execution paths on the frozen spot allocation."""
from dataclasses import replace
from decimal import Decimal
import pandas as pd
from candle_study import OUT,ROOT
import gym.services.promoted_portfolio as e
from gym.domain.paper_ledger import SelfFinancingLedger

start=pd.Timestamp("2026-05-28",tz="UTC")
end=pd.Timestamp("2026-11-28",tz="UTC")
db=e.open_readonly_market_db(ROOT/"data/live/market.db")
try:
    with e.readonly_snapshot(db):
        panel={s:e.load_keyed_candles(db,s,"1d",as_of=end) for s in e.BASE_13_SYMBOLS}
        hours={s:{b.ts_start:b for b in e.load_keyed_candles(db,s,"1h",as_of=end,limit=10000)
                  if start<=b.ts_start<end} for s in panel}
finally:
    db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
dates=sorted(t for t in targets if start<=t<end)
from unittest.mock import patch
import csv

def replay(slots):
    result = e.run_reference_portfolio_arm(panel, targets, dates,
        replace(e.SlowCorePolicy(), leg_fee_rate=.004), Decimal(1000),
        daily=True, hourly=hours, slots=slots)
    return result["daily_nav"]

with (OUT/"ledger_migration_ablation.csv").open("w",newline="") as output:
    writer = csv.writer(output)
    writer.writerow(["schedule","date","legacy_ledger_nav","canonical_nav","delta_usdt"])
    for name, slots in (("opening",(0,)),("six_hourly",(0,6,12,18))):
        with patch.object(e,"HistoricalPortfolioLedger",SelfFinancingLedger):
            previous = replay(slots)
        current = replay(slots)
        assert previous.keys() == current.keys()
        for date in sorted(previous):
            writer.writerow([name,date,previous[date],current[date],
                             float(current[date])-float(previous[date])])
