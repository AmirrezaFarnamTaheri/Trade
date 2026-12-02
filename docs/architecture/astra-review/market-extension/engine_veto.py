"""Paired admission-veto and matched-placebo runs on the actual promoted paper ledger."""
import csv
import hashlib
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from candle_study import DAYS, OUT, ROOT, panel, select, write

sys.path.insert(0,str(OUT.parent/"windows"))
import run as harness
import gym.services.promoted_portfolio as engine


def main():
    bars, ids, _, _ = panel()
    _, _, flags = select(bars)
    symbols = set(engine.BASE_13_SYMBOLS)
    veto = {}
    for i, names in flags.items():
        selected = {ids[j].split(":")[1] for j in names["washout"] | names["failed_break"]} & symbols
        # Placebo draws the same number from the full basket. Chance overlap is allowed.
        remaining = sorted(symbols, key=lambda s:hashlib.sha256(f"{DAYS[i]}/{s}".encode()).digest())
        veto[DAYS[i]] = selected,set(remaining[:len(selected)])
    if any(len(a)!=len(b) for a,b in veto.values()):
        raise ValueError("unmatched placebo coverage")
    db=engine.open_readonly_market_db(ROOT/"data/live/market.db")
    with engine.readonly_snapshot(db):
        data={s:engine.load_keyed_candles(db,s,"1d") for s in symbols}
    db.close()
    targets,_,_=engine.build_frozen_slow_targets(data)
    original=engine.apply_cost_aware_band
    bounds=harness.BOUNDS+[date(2026,11,25)]
    records=[]
    for start,end in zip(bounds,bounds[1:]):
        ts=[t for t in sorted(targets) if start<=t.date()<end]
        assert len(ts)==(end-start).days
        for arm in ["baseline","veto","placebo"]:
            dates=iter(ts)
            affected=[]
            def filtered(raw,current,**options):
                t=next(dates).date()
                target=original(raw,current,**options)
                if arm=="baseline":
                    return target
                prohibited=set()
                for lag in range(3):
                    pair=veto.get(t-timedelta(days=lag),(set(),set()))
                    prohibited.update(pair[int(arm=="placebo")])
                for sym in prohibited:
                    if target.get(sym,0)>current.get(sym,0)+1e-6:
                        target[sym]=current.get(sym,0)
                        affected.append((t,sym))
                return target
            with patch.object(engine,"apply_cost_aware_band",filtered):
                daily,receipt=harness.capture_arm(data,targets,ts,arm)
            records.append(dict(start=start,end=ts[-1].date(),arm=arm,return_pct=receipt["ret_pct"],drawdown_pct=receipt["max_dd_pct"],
                                fills=receipt["fills"],fees=receipt["fees_usdt"],clipped_increases=len(affected),
                                affected_dates=len(set(d for d,_ in affected))))
    write("engine_veto.csv",records)


if __name__=="__main__":
    main()
