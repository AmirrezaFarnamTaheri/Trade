from calendar import monthrange
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess

from gym.services.trading.promoted_portfolio import (
    BASE_13_SYMBOLS, SlowCorePolicy, _reference_input_history, build_frozen_slow_targets,
    open_readonly_market_db, readonly_snapshot, run_reference_portfolio_arm,
)

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
DB = ROOT / "data/live/market.db"
CUTOFF = datetime(2026, 12, 2, tzinfo=UTC) - timedelta(hours=1)
STARTING = Decimal("1000")
policy = SlowCorePolicy()

def prior_months(day, months):
    count = day.year * 12 + day.month - 1 - months
    year, month = divmod(count, 12)
    month += 1
    return day.replace(year=year, month=month, day=min(day.day, monthrange(year, month)[1]))

def audit_source():
    files = ["src/gym/services/trading/promoted_portfolio.py", "src/gym/domain/portfolio_policy.py",
             "src/gym/services/trading/portfolio_engine.py", "src/gym/adapters/candle_reader.py",
             "src/gym/domain/strategies/forward_signals.py", "src/gym/domain/promoted_strategies.py"]
    return {name: hashlib.sha256((ROOT / "gym-core" / name).read_bytes()).hexdigest() for name in files}

with open_readonly_market_db(DB) as con:
    with readonly_snapshot(con):
        panel, _, _, limits, _ = _reference_input_history(
            con, CUTOFF, pilot_policy=None, opening_capacity=True,
            retry_challenger=False, venue_quanta_audit=False,
        )
targets, _, _ = build_frozen_slow_targets(panel)
dates = [at for at in sorted(targets) if at + timedelta(hours=1) <= CUTOFF]
if not dates:
    raise RuntimeError("No eligible historical decision times")
source = audit_source()

def replay(samples, policy, constrained=True):
    out = run_reference_portfolio_arm(panel, targets, samples, policy, STARTING,
                                      daily=True, fill_limits=limits if constrained else None)
    out["window_start"] = samples[0].date().isoformat()
    out["window_end"] = samples[-1].date().isoformat()
    counts = {"missing": 0, "zero": 0, "positive": 0}
    daily_coverage = {}
    for at in samples:
        day_counts = {k: 0 for k in counts}
        for symbol in BASE_13_SYMBOLS:
            value = limits.get(at, {}).get(symbol)
            day_counts["missing" if value is None else "zero" if not value else "positive"] += 1
        daily_coverage[at.date().isoformat()] = list(day_counts.values())
        for name in counts:
            counts[name] += day_counts[name]
    out["coverage"] = counts
    out["daily_coverage"] = daily_coverage
    return out

runs = {}
for months in (1, 3, 6, 12, 24, None):
    start = prior_months(dates[-1], months) if months else dates[0]
    samples = [at for at in dates if at >= start]
    key = str(months) if months else "all"
    runs[key] = replay(samples, policy)
    print(key, runs[key]["window_start"], runs[key]["window_end"], runs[key]["ret_pct"], flush=True)

six = [at for at in dates if at >= prior_months(dates[-1], 6)]
runs["fee"] = replay(six, replace(policy, leg_fee_rate=.004))
runs["open"] = replay(six, policy, constrained=False)
payload = {
    "engine": "REFERENCE_SPOT_V1", "checkout": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    "source_sha256": source, "market_store": "data/live/market.db", "cutoff": CUTOFF.isoformat(),
    "capital": float(STARTING), "policy": asdict(policy), "stress_fee": .004,
    "symbols": BASE_13_SYMBOLS, "runs": runs,
}
(OUT / "replay-results.json").write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False), encoding="utf-8")