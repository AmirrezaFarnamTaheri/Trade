"""Compare the integrated rule in disjoint quarters and a later partial period."""
from dataclasses import replace
from datetime import date
import gym.services.promoted_portfolio as e
from candle_study import ROOT,write
path=ROOT/'data/live/market.db'
db=e.open_readonly_market_db(path)
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in e.BASE_13_SYMBOLS}
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
policy=e.SlowCorePolicy()
gold,active=e.conditional_gold_targets(panel,targets,policy.max_gross_weight)
bounds=list(map(date.fromisoformat,['2025-07-01','2025-10-01','2026-01-01','2026-04-01','2026-07-01','2026-10-01','2026-11-01','2026-11-25']))
rows=[]
for start,end in zip(bounds,bounds[1:]):
    dates=[t for t in sorted(targets) if start<=t.date()<end]
    assert len(dates)==(end-start).days
    for fee in (.0016,.004):
        pol=replace(policy,leg_fee_rate=fee)
        base,variant=[e._simulate_reference_arm(panel,v,dates,arm_name='PAPER',policy=pol) for v in (targets,gold)]
        rows.append(dict(start=start,end_exclusive=end,fee=fee,days=len(dates),active=len(active.intersection(dates)),base=base['ret_pct'],challenger=variant['ret_pct'],delta=round(variant['ret_pct']-base['ret_pct'],2),base_dd=base['max_dd_pct'],challenger_dd=variant['max_dd_pct']))
write('conditional_gold_transfer.csv',rows)
print(rows[::2])
latest=e.run_promoted_reference_portfolio(path,include_conditional_gold=True,lookback_days=20)
print(latest['conditional_gold_challenger']['arm'],latest['conditional_gold_challenger']['days'])
