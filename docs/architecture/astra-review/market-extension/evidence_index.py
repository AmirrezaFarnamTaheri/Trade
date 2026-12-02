"""Generate robustness slices and an experiment-to-artifact inventory."""
import csv
import gzip
import hashlib
import json
import platform
import subprocess
from collections import defaultdict
from datetime import datetime,timedelta,UTC
from pathlib import Path
import numpy as np
from candle_study import OUT,ROOT,write


def robust():
    with (OUT/"detector_events.csv").open() as f:rows=list(csv.DictReader(f))
    groups=defaultdict(list)
    for r in rows:
        groups[r["minutes"],r["family"],r["bars_held"]].append(r)
    result=[]
    for (minutes,family,h),items in groups.items():
        valid=[r for r in items if r["net_bp"]]
        if not valid:continue
        for cohort,group in [("full",valid),("clock_and_volume",[r for r in valid if all(r[k]=="1" for k in ["active_entry_exit","complete_path","entry_clock_complete"])])]:
            if not group:continue
            group.sort(key=lambda r:(r["decision"],r["symbol"]))
            net=np.array([float(r["net_bp"]) for r in group])
            byday=defaultdict(list);bymarket=defaultdict(list);last={};disjoint=[]
            for r in group:
                val=float(r["net_bp"]);sym=r["symbol"];day=r["decision"][:10]
                byday[day].append(val);bymarket[sym].append(val)
                now=datetime.fromisoformat(r["decision"])
                if sym not in last or now>=last[sym]:
                    disjoint.append(val);last[sym]=now+timedelta(minutes=int(minutes)*int(h))
            x=np.array([np.mean(v) for v in byday.values()])
            rng=np.random.default_rng(601)
            boot=rng.choice(x,size=(2000,len(x)),replace=True).mean(axis=1)
            omitted=[np.mean([v for k,arr in bymarket.items() if k!=sym for v in arr]) for sym in bymarket if len(bymarket)>1]
            result.append(dict(minutes=minutes,family=family,bars_held=h,cohort=cohort,n=len(net),days=len(x),markets=len(bymarket),
                win_pct=100*np.mean(net>0),p05_bp=np.quantile(net,.05),median_bp=np.median(net),p95_bp=np.quantile(net,.95),
                day_equal_mean_bp=x.mean(),day_ci_low_bp=np.quantile(boot,.025),day_ci_high_bp=np.quantile(boot,.975),
                nonoverlap_n=len(disjoint),nonoverlap_mean_bp=np.mean(disjoint),leave_one_market_low_bp=min(omitted) if omitted else "",
                leave_one_market_high_bp=max(omitted) if omitted else "",break_even_one_way_bp=np.mean([float(r["gross_bp"])/(2+int(r["direction"])*float(r["gross_bp"])/10000) for r in group])))
    write("detector_robustness.csv",result)


def index():
    specs=[
        ("Final paper engine holding periods","final_returns.py","2022-01-01..2026-11-24","BASE_13","exact rolling calendar endpoints at 16/40/65 bp per side","earlier period and matched v3 paths","final_replays.csv final_paths.csv final_horizons.csv"),
        ("Rare pattern precision across clocks","rare_precision.py rare_wick_slots.py","2024..2026-11-24","monthly liquid USDT","1/2/4/12/24h candle clocks with cost and latency stress","chronological selection and weekly precision","rare_precision*.csv rare_precision*.csv.gz rare_wick_slots.csv"),
        ("Rare quote patterns","final_micro.py","November 2026 tape","archived Wallex flow panel","1/5-minute bid-ask markouts with missing quote counts","early vs late dates and midpoint diagnostic","final_micro*.csv"),
        ("V3 optimizer factorial and metals", "v3_cycle.py", "2025-07-01..2026-11-24","BASE_13 and PAXG", "four friction settings at three fees on 26 paths","incumbent and combined", "v3_replays.csv v3_paths.csv v3_episodes.csv"),
        ("V3 quality and monthly selection","v3_cycle.py v3_markets.py v3_contrasts.py","same 26 paths","14 fixed instruments and rotating top 25 plus metals","three admission rules; horizon-amortized fixed band","unfiltered dual and incumbent combined","v3_extension*.csv v3_members.csv v3_window_contrasts.csv v3_week_deletion.csv"),
        ("V3 delayed execution","v3_cycle.py v3_timing.py","512 daily decisions","BASE_13","12/24h wait and 25/50bp triggers","same approved quantities immediate execution","v3_timing_*.csv"),
        ("V3 reversal, compression and calendar","v3_markets.py v3_censor.py","2024..2026-11-24","monthly liquid USDT and local FX","1h/4h/1d next open plus 0/1 bar delay; 72h holdings","same-date random market; weekly bootstrap and deletion","v3_market_digest.json v3_sniper*.csv v3_weekend_impulses.csv v3_tehran.csv"),
        ("V3 historical data availability and depth","v3_vintage.py","monthly 2024..2026-11 and Nov 2026 tape","Wallex USDT catalog","128 receipts known at selection; 100 USDT sized quotes","native vintage and observed L1","v3_vintages.csv v3_recent_book.csv"),
        ("V2 combined and fill-only fee stress", "v2_combined.py", "2025-07-01..2026-11-24", "BASE_13", "continuous and 25 funded-paper resets; group caps and gate stress", "incumbent, component strategies, cash at zero", "v2_combined.csv v2_fill_stress.csv v2_groups.csv v2_omit_*.csv v2_paths.csv"),
        ("V2 rare signal funnels", "v2_rare.py", "2025-07-01..2026-11-24", "crypto, XAUT and local FX", "daily exhaustion and compression, weekend six-hour impulse, tail route screen", "eligible event and missing quote counts", "v2_rare*.csv v2_rare_input.json"),
        ("V2 extreme frame audit", "v2_extremes.py", "2026-11-14..2026-11-23", "four crypto majors", "native one-minute extremes with event-time and receipt-time matching", "payload digest verification", "v2_extremes.csv"),
        ("V2 regimes, tails and week deletion", "v2_slices.py", "2025-07-01..2026-11-24", "BASE_13, USDTTMN, recent book tape", "incident-state attribution of continuous paper paths", "paired incumbent weekly returns", "v2_tail_ranges.csv v2_regimes.csv v2_week_deletion.csv"),
        ("promoted lifecycle","lifecycle.py optimizer_trace.py","2025-07-01..2026-11-24","13 USDT","1,000 USDT shared account, 16 bp, next open","unchanged continuous baseline and seven one-rule alternatives","decisions.csv decision_trace.csv decision_days.csv positions.csv lifecycle_trials.csv"),
        ("daily cross-section","candle_study.py","2025-07-01..2026-11-24, warm-up from April","234 listed USDT screened","next open, three funded sleeves, 16/40 bp, delay 0/1","same-date trailing-volatility peers, cash","daily_event_details.csv panel.json coverage.csv opportunities.csv events.csv portfolio_daily.csv portfolio_quarters.csv"),
        ("veto","engine_veto.py","five complete quarters + partial 2026 Q4","13 USDT","1,000 USDT per reset, 16 bp","unchanged policy and random-name placebo","engine_veto.csv"),
        ("weekly selection","weekly_rotation.py","2025-07-01..2026-11-24","13 USDT","50% target, Monday/Thursday, 16/40 bp","equal basket and breadth-scaled basket","rotation.csv rotation_daily.csv"),
        ("minute bars","intraday.py","2026-11-02..25, expanded begins November 9","8 USDT and separately 32 USDT/32 TMN","1/5/15/30 minutes, exact observed opens, 16 bp each side","same-time peer median and chronological span split","intraday*csv expanded_*csv"),
        ("subminute book","seconds.py flow/run.py","2026-11-02..25 afternoon blocks","8 USDT","5/15/30 seconds, 2 seconds entry delay, 10 USDT, 16 bp","matched no-trigger quotes, sparse/dense decision clocks","seconds.json"),
        ("minute book","flow/run.py","2026-11-02..25 four blocks per day","8 USDT","60/300 seconds, observed sides, size and freshness","matched non-signal observations, 30-second delay","flow/results.json flow/observations.csv.gz"),
        ("TMN routes","fx/study.py fx/quotes.py","five historical quarters and 2026-11-05..25 books","13 paired markets and USDTTMN","direct vs sequential conversion, fee/delay/size stresses","same final asset and purchasing currency","fx/*.csv fx/receipt.json fx/quote-input-sha256.txt"),
        ("existing research detectors","detectors.py evidence_index.py","hourly Jul 2025..Nov 24 2026, 30m from Oct 30 2026","13 USDT, short eligibility from research margin list","1/3/6-bar fixed hold, signed 1x notional, 16 bp per leg","same-time eligible nontriggers, complete-path, disjoint, leave-market-out","detector*.csv"),
        ("single-slot hourly positions","short_book.py","2025-07-01..2026-11-24","13 USDT, three detector families","25% notional per position, 16/40 bp, hypothetical borrow at 0/10 bp daily","fixed three hours, fixed six hours, observed stop then next open","short_book.csv short_book_lots.csv"),
        ("raw trade lineage","raw_check.py","November 14, 18 and 23 2026","BTC/ETH/XRP/SOL USDT","first five stored trades by availability per symbol and date","raw payload hash, decoded fields, event-minute candle boundaries","raw_lineage.csv"),
        ("market-state allocation","regime.py","2025-07-01..2026-11-24","12 crypto assets plus XAUTUSDT","11 policies at 1/7/14-day schedules and 16/40 bp per side","cash, fixed mix, static gold, isolated gold and crypto sleeves","regime*.csv"),
        ("integrated entry confirmation","confirmation.py","2025Q3..2026-11-24","13 incumbent instruments","28 floor/wait/cost configurations and 13 symbol exclusions","incumbent ledger with frozen optimizer proposals","entry_confirmation*.csv"),
        ("one-slot event portfolios","single_slot.py","decision trace sample","eligible instruments","48 configurations with 50 seeded alternatives","same-date eligible alternatives","single_slot_counterfactuals.csv"),
        ('expanded volatility and direction', 'wide_patterns.py wide_selection.py', '2024..November 2026', 'monthly liquid USDT membership', 'three-bar events and two entry delays', 'weekly controls and early clock selection', 'wide*.csv wide*.csv.gz'),
        ('conditional markets and peg recovery', 'conditional_cells.py conditional_peg.py', 'early and late split July 2025', 'monthly USDT universe and available hourly peg pairs', 'delayed long three bars 80 bp round trip', 'clock-specific and cumulative clocks, weekly deletion', 'conditional_cells.csv conditional_peg.csv'),
        ('random week breakout exit grid', 'exit_grid.py', 'historical hourly and November minute bars', 'monthly eligible markets', 'two sides and five horizons with optional 5 percent target', 'random calendar weeks with boundary purge', 'exit_grid.csv'),
        ('first-hour execution capacity and prior activity', 'paired_execution.py capacity_warning.py capacity_replay.py capacity_delay.py', 'January 2024 through November 24 2026', 'archived combined orders and final BASE13', 'paired hourly schedules and closed-loop participation-limited fills', 'immediate orders, unrestricted engine, random-week groups and fee stress', 'paired_order_paths.csv paired_execution.csv capacity*.csv'),
        ('buy sizing and pilot compatibility', 'refine_buys.py refinement_stats.py pilot_ticket_audit.py pilot_scope.py', '512 days and 25 resets', 'BASE13 and BTC/ETH pilot', 'adverse hourly residual buys and opening capacity scope experiments', 'matched retry baseline, unconditional and randomized half buying, ticket ceiling', 'refinement*.csv refinement*.sha256 pilot_scope_results.csv pilot_ticket_audit.csv'),
        ('all markets and margin direction', 'all_market_trials.py all_market_local.py neutral_baskets.py bnb_phase.py pilot_grid.py margin_catalog.py', 'archived daily candles through November 25 2026 and November book sample', '373 Wallex daily markets', 'both directions and 1x to 3x collateral scenarios', 'random fortnights, same-market placebo, neutral baskets, calendar phase and FX controls', 'all_market*.csv all_market*.csv.gz neutral*.csv bnb_phase.csv pilot_grid.csv margin_catalog.csv'),
        ('native fill capacity and capital', 'native_capacity.py native_capacity_stats.py native_resets.py', 'July 2025 to November 24 2026 and 25 resets', 'daily BASE13', '10 percent hourly volume at three capital sizes and two fees', 'unrestricted matched ledgers and random-week attribution', 'native_capacity*.csv'),
        ('five-session position liquidation', 'liquidation_budget.py', '512 continuous days', 'daily BASE13', '28 preceding opening sessions estimate a five-session exit budget', 'asset-specific sizing and aggregate gross controls', 'liquidation*.csv'),
        ('intraday child orders and residual accounts', 'child_schedules.py child_market_deletions.py residual_accounts.py residual_stats.py', '512 continuous days', '243 archived parent orders and closed-loop BASE13', '10 percent volume multi-clock schedules and 0 or 100bp residual cost', 'immediate, four random hours, ranked hours, rotations, cash ledger', 'child_orders.csv.gz child_schedule*sha256 child_schedules.csv child_placebos.csv child_market_deletions.csv residual*.csv'),
        ('arriving book capacity and retries', 'arrival_books.py arrival_retries.py arrival_wait.py book_hour_selection.py', 'November 5 to 25 2026', '13 Wallex markets, hourly grid', 'bid and ask size, clock offsets 0/10/60 seconds, 30 second freshness', 'immediate versus retry, waiting on already feasible tickets', 'arrival*.csv arrival*.csv.gz arrival*sha256 book_hour_selection.csv'),
        ("rolling policy choice","regime.py","2025-11-04..2026-11-24","same 13 instruments","63/126 past marks, weekly or four-week selection, weekly fills, 16 bp","four fixed policies and equal blend from identical initial date","rolling*.csv"),
    ]
    def info(path):
        raw=path.read_bytes();meta=dict(path=path.relative_to(OUT).as_posix(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        if path.name.endswith((".csv",".csv.gz")):
            opener=gzip.open if path.suffix==".gz" else open
            with opener(path,"rt",newline="",encoding="utf-8-sig") as fd:
                reader=csv.reader(fd);meta["fields"]=next(reader);meta["rows"]=sum(1 for _ in reader)
        return meta
    experiments=[]
    for name,scripts,period,markets,model,control,patterns in specs:
        files=sorted({p for glob in patterns.split() for p in OUT.glob(glob)})
        experiments.append(dict(name=name,period=period,universe=markets,execution=model,controls=control,
             scripts=[info(OUT/s) for s in scripts.split()],outputs=[info(p) for p in files]))
    manifest=dict(commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        generated_utc=datetime.now(UTC).isoformat(),python=platform.python_version(),numpy=np.__version__,experiments=experiments,
        source="local SQLite read-only snapshots, source provenance in panel and flow/FX receipts when available",
        limits="Separate processes took separate snapshots. Output hashes identify these results. A full immutable input database image was not archived.")
    (OUT/"experiments.json").write_text(json.dumps(manifest,indent=2))


if __name__=="__main__":
    robust()
    index()
