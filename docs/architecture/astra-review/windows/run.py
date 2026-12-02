"""Run from repository root using gym-core/.venv/Scripts/python.exe."""
import csv
import hashlib
import json
import math
import subprocess
import sys
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import gym.services.promoted_portfolio as engine
import gym.services.experiments.quant_v3_audit as catalog

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
BOUNDS = [date.fromisoformat(s) for s in (
    "2025-07-01", "2025-10-01", "2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01")]
rows, periods, summaries = [], [], []
attribution = []


def series(start, name, daily):
    quarter = str(start)
    previous_nav = 1000
    for item in daily:
        item["ret"] = item["nav"] / previous_nav - 1
        item.update(quarter=quarter, arm=name)
        previous_nav = item["nav"]
    rows.extend(daily)
    for label in ["3d", "7d", "14d", "month", "quarter"]:
        buckets = defaultdict(list)
        for row in daily:
            day = date.fromisoformat(row["date"])
            key = day.month if label == "month" else 0 if label == "quarter" else (day-start).days//int(label[:-1])
            buckets[key].append(row)
        for bucket in buckets.values():
            peak = nav = 1.0
            dd = 0
            for row in bucket:
                nav *= 1+row["ret"]
                peak = max(nav,peak)
                dd = max(dd,1-nav/peak)
            periods.append(dict(quarter=quarter,arm=name,horizon=label,start=bucket[0]["date"],end=bucket[-1]["date"],
                                days=len(bucket),return_pct=100*(nav-1),max_drawdown_pct=100*dd,
                                fees=sum(r["fees"] for r in bucket),fills=sum(r["fills"] for r in bucket),
                                mean_exposure=mean(r["exposure"] for r in bucket)))


def capture_arm(panel, targets, timestamps, name, **kwargs):
    daily = []
    class ObservedLedger(engine.SelfFinancingLedger):
        previous_prices = {}

        def rebalance_to_targets(self, ts, targets, prices, **options):
            fees = self.total_fees_quote_equiv
            pnl = {s: float(units * (prices[s] - self.previous_prices[s]))
                   for s, units in self.units.items() if units and s in prices and s in self.previous_prices}
            self.previous_prices = dict(prices)
            fills = super().rebalance_to_targets(ts, targets, prices, **options)
            nav = self.mark_nav(prices)
            net_fee = float(self.total_fees_quote_equiv-fees)
            change = float(nav) - (daily[-1]["nav"] if daily else 1000.)
            assert abs(change - sum(pnl.values()) + net_fee) < 0.0001
            attribution.extend(dict(quarter=str(timestamps[0].date()),arm=name,date=str(ts.date()),symbol=s,pnl=value)
                               for s,value in pnl.items())
            daily.append(dict(date=ts.date().isoformat(), nav=float(nav), exposure=float(1-self.cash/nav),
                              fees=float(self.total_fees_quote_equiv-fees), fills=len(fills)))
            return fills
    with patch.object(engine, "SelfFinancingLedger", ObservedLedger):
        policy = kwargs.pop("policy", engine.SlowCorePolicy())
        receipt = engine._simulate_reference_arm(panel, targets, timestamps, arm_name=name, policy=policy, **kwargs)
    assert abs(daily[-1]["nav"]-receipt["ending_nav"]) < .011
    return daily, receipt


def run_catalog(item, prepared):
    # Observe the actual runner's net returns and decisions without changing them.
    trail = []
    def instrument(*args):
        strategy = original(*args)
        class Observer:
            def decide(self, snap, holding):
                trail.append([holding,None])
                action = strategy.decide(snap, holding)
                trail[-1][1] = action[0]
                return action
        return Observer()
    original = catalog.create_strategy
    captured = []
    def collect(values):
        captured.extend(values)
        return mean(values)
    with patch.object(catalog, "create_strategy", instrument), patch.object(catalog, "mean", collect):
        receipt = catalog._simulate_strategy_on_bars(item["id"], dict(item.get("default_params") or {}), prepared)
    daily = []
    nav = 1000.
    for i, ((snap, _, ret), (held, action)) in enumerate(zip(prepared,trail,strict=True)):
        buy = action == "BUY_REQUEST" and not held
        sell = action == "SELL_REQUEST" and held
        after = (held or buy) and not sell
        fills = int(buy or sell) + int(i == len(trail)-1 and after)
        fee = nav * .0016 * fills
        delta = (ret if held else 0)-fills*.0016
        if captured:
            assert abs(delta-captured[i]) < 1e-12
        nav *= 1+delta
        daily.append(dict(date=snap.bar.start.date().isoformat() if hasattr(snap.bar,"start") else "",nav=nav,
                          fees=fee,fills=fills,exposure=int(held)))
    return daily, receipt


def write_csv(name, data):
    with (OUT/name).open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(data[0])); w.writeheader(); w.writerows(data)


def main():
    conn = engine.open_readonly_market_db(ROOT/"data/live/market.db")
    with engine.readonly_snapshot(conn):
        panel = {s:[b for b in engine.load_keyed_candles(conn,s,"1d") if b.ts_start.date()<=BOUNDS[-1]]
                 for s in engine.BASE_13_SYMBOLS}
    conn.close()
    digest=hashlib.sha256(repr(panel).encode()).hexdigest()
    targets,_,_=engine.build_frozen_slow_targets(panel)
    # Exploratory overlay chosen after inspecting the primary arms. Only closed bars enter breadth.
    close_at = {s: {b.ts_avail: b.close for b in bars} for s,bars in panel.items()}
    overlays = {"BREADTH_HALF": {}, "FIXED_HALF": {}}
    for t, weights in targets.items():
        prior = t - timedelta(days=30)
        ready = [s for s in panel if t in close_at[s] and prior in close_at[s]]
        breadth = sum(close_at[s][t] > close_at[s][prior] for s in ready) / len(ready) if ready else 0.
        for arm, active in [("BREADTH_HALF",len(ready)==len(panel) and breadth>=.60),("FIXED_HALF",True)]:
            top_up = max(0., .5-sum(weights.values())) if active else 0.
            overlays[arm][t] = {s:weights.get(s,0.)+top_up/len(panel) for s in panel}
    for start,end in zip(BOUNDS,BOUNDS[1:]):
        ts=[t for t in sorted(targets) if start<=t.date()<end]
        assert len(ts)==(end-start).days,(start,len(ts))
        for name, opts in [("S1_S5_BAND",{}),("S1_S5_RAW",dict(use_cost_aware_band=False)),
                           ("S1_S5_40",dict(exposure_scale=.4)),("S1_S5_GATED",dict(enable_v3_gates=True)),
                           ("RAW_DOUBLE_FEE",dict(use_cost_aware_band=False,policy=replace(engine.SlowCorePolicy(),leg_fee_rate=2*engine.SlowCorePolicy().leg_fee_rate))),
                           ("BAND_DOUBLE_FEE",dict(policy=replace(engine.SlowCorePolicy(),leg_fee_rate=2*engine.SlowCorePolicy().leg_fee_rate)))]:
            daily,receipt=capture_arm(panel,targets,ts,name,**opts)
            series(start,name,daily);summaries.append(dict(quarter=str(start),**receipt))
        for name,overlay in overlays.items():
            daily,receipt=capture_arm(panel,overlay,ts,name)
            series(start,name,daily);summaries.append(dict(quarter=str(start),**receipt))
        series(start,"CASH",[dict(date=t.date().isoformat(),nav=1000,fees=0,fills=0,exposure=0) for t in ts])
        bars=[b for b in panel["BTCUSDT"] if start<=b.ts_start.date()<end]
        assert len(bars)==len(ts)
        for arm,symbols in [("BTC_OPEN_HOLD",["BTCUSDT"]),("EQUAL13_OPEN_HOLD",list(panel))]:
            by_day={s:{b.ts_start:b.open for b in panel[s]} for s in symbols}
            fee_rate=float(engine.SlowCorePolicy().leg_fee_rate)
            daily=[]
            for i,t in enumerate(ts):
                nav=1000*(1-fee_rate)*mean(by_day[s][t]/by_day[s][ts[0]] for s in symbols)
                daily.append(dict(date=str(t.date()),nav=nav,fees=1000*fee_rate if i==0 else 0.,
                                  fills=len(symbols) if i==0 else 0,exposure=1))
            series(start,arm,daily)
        snapshots=catalog._prepare_snapshots(bars,"BTCUSDT")
        for item in catalog.catalog():
            daily,receipt=run_catalog(item,snapshots)
            for row,b in zip(daily,bars,strict=True):row["date"]=b.ts_start.date().isoformat()
            series(start,"BTC:"+item["id"],daily);summaries.append(dict(quarter=str(start),**receipt))
        nav=1000.;daily=[]
        for i,b in enumerate(bars):
            fee=nav*.0016 if i in (0,len(bars)-1) else 0.
            nav=(nav-fee)*(b.close/(bars[i-1].close if i else b.close))
            daily.append(dict(date=b.ts_start.date().isoformat(),nav=nav,fees=fee,fills=int(fee>0),exposure=int(i>0)))
        series(start,"BTC_HOLD",daily)
    write_csv("periods.csv",periods);write_csv("daily.csv",rows)
    write_csv("attribution.csv",attribution)
    (OUT/"receipts.json").write_text(json.dumps(dict(head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
         panel_digest=digest, coverage={s:[len(bs),str(bs[0].ts_start),str(bs[-1].ts_start)] for s,bs in panel.items()},
         receipts=summaries),indent=2))

if __name__=="__main__": main()
