"""gymctl: one entry point for observatory, research and operator commands."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
from decimal import Decimal, DecimalException
from pathlib import Path

from .commands.account import (
    account_cmd,
    conversion_report_cmd,
    external_observe_cmd,
    key_cmd,
    operator_review_cmd,
    probe_budget_stage_cmd,
    ticket_preview_cmd,
    ticket_queue_add_cmd,
    ticket_queue_review_cmd,
    venue_fact_import_cmd,
)
from .commands.common import (
    FEE_HELP,
    default_data_root,
    open_db,
    store_root,
)
from .commands.daemon import demo_seed, serve
from .commands.maintenance import (
    account_reconcile_cmd,
    account_settlement_buy_cmd,
    account_twin_cmd,
    account_workflows_cmd,
    actions_cmd,
    arm_policy_cmd,
    arm_preflight_cmd,
    backup_once_cmd,
    backup_research_cmd,
    compact_cmd,
    doctor_cmd,
    drift_cmd,
    market_paper_terms_cmd,
    paper_sweep_cmd,
    pin_l2_dataset_cmd,
    raw_move_cmd,
    recover_segments_cmd,
    release_cmd,
    research_restore_drill_cmd,
    restore_backup_cmd,
    restore_drill_cmd,
    restore_research_cmd,
    timeline_cmd,
    update_check_cmd,
    verify_backup_manifest_cmd,
    verify_segments_cmd,
)
from .commands.qualification_status import qualification_cmd
from .commands.research import (
    allocate_cmd,
    breadth_journal_cmd,
    calibrate_cmd,
    candles_cmd,
    convert_route_cmd,
    evidence_cmd,
    export_target_market_cmd,
    export_target_research_cmd,
    export_target_turnover_cmd,
    history_cmd,
    market_statistics_cmd,
    mix_journal_cmd,
    paper_research_cmd,
    reference_portfolio_cmd,
    replay_cmd,
    research_cmd,
    session_cmd,
    shadow_portfolio_cmd,
    summary_cmd,
    technical_report_cmd,
)
from .domain.bars import FIXED_RESOLUTIONS, RESOLUTIONS
from .domain.model import InstrumentId, now_utc, parse_ts
from .services.collector import parse_asset_count
from .services.rules import RuleService


def _crash_log(args) -> None:
    """The scheduled collector runs under pythonw, which discards stderr: keep the traceback where doctor can see it."""
    import traceback

    from .domain.model import iso
    root = store_root(args)
    root.mkdir(parents=True, exist_ok=True)
    with open(root / "collector-crash.log", "a", encoding="utf-8") as f:
        f.write(f"=== {iso(now_utc())}\n{traceback.format_exc()}\n")


def _run_collector(args) -> int:
    """Collector, local API and UI until stopped; a low-disk stop exits 2, a crash is logged then raised."""
    from .adapters.store import DiskLow
    try:
        asyncio.run(serve(args))
    except KeyboardInterrupt:
        pass
    except BaseExceptionGroup as group:  # the collector TaskGroup wraps a low-disk stop
        low = group.subgroup(DiskLow)
        if low is None:
            _crash_log(args)
            raise
        print(f"error: {low.exceptions[0]}", file=sys.stderr)
        return 2
    except Exception:
        _crash_log(args)
        raise
    return 0


def main(argv=None):
    """Parse the native CLI and invoke the selected bounded command handler."""
    p = argparse.ArgumentParser(prog="gymctl")
    p.add_argument("--data", default=str(default_data_root()),
                   help="data directory (defaults to repository data/ in source checkouts)")
    sub = p.add_subparsers(dest="cmd", required=True)
    reference = sub.add_parser("reference-portfolio", aliases=["astra-paper"], help="replay the daily spot portfolio and controls")
    reference.add_argument("--lookback-days", dest="days", type=int, help="calendar lookback from the latest decision (inclusive cutoff)")
    reference.add_argument("--compare-retries", action="store_true", help="compare six-hourly residual fills against a matched opening-only paper account")
    reference.add_argument("--ledger-audit", action="store_true", help="compare reference spot transitions against a simulated double-entry journal")
    reference.add_argument("--venue-quanta-audit", action="store_true", help="run the venue-denominated reference challenger with archived opening participation")
    reference.add_argument("--normalized-target-manifest", type=Path, help="replay certified targets from a pinned research and market manifest")
    reference.add_argument("--normalized-target-sha256", help="expected SHA-256 of the normalized target manifest")
    reference.add_argument("--paper-cash", type=Decimal, default=Decimal("1000"), help="starting simulated USDT")
    reference.add_argument("--demo", action="store_true")
    target_turnover = sub.add_parser("export-target-turnover", help="derive daily quote turnover from pinned positioned Wallex trades")
    target_turnover.add_argument("request", help="JSON file describing periods and pinned capture windows")
    target_turnover.add_argument("--output", required=True, type=Path)
    target_market = sub.add_parser("export-target-market", help="export target receipts from archived candles and pinned quote turnover")
    target_market.add_argument("--symbols", required=True, help="ordered comma-separated Wallex USDT symbols")
    target_market.add_argument("--start", required=True, help="first period close, inclusive, in zoned ISO format")
    target_market.add_argument("--end", required=True, help="last period close, inclusive, in zoned ISO format")
    target_market.add_argument("--through", required=True, help="latest knowledge time in zoned ISO format")
    target_market.add_argument("--turnover", required=True, type=Path)
    target_market.add_argument("--turnover-sha256", required=True)
    target_market.add_argument("--output", required=True, type=Path)
    target_research = sub.add_parser("export-target-research", help="export decision-time historical gross forecasts")
    target_research.add_argument("--symbols", required=True, help="ordered comma-separated Wallex USDT symbols")
    target_research.add_argument("--start", required=True, help="first decision at UTC midnight, inclusive")
    target_research.add_argument("--end", required=True, help="last decision at UTC midnight, inclusive")
    target_research.add_argument("--horizon-days", required=True, type=int)
    target_research.add_argument("--calibration-samples", type=int, help="estimate uncertainty from this many resolved nonoverlapping forecast errors")
    target_research.add_argument("--output", required=True, type=Path)
    shadow = sub.add_parser("shadow-portfolio", help="record or score the prospective paper portfolio")
    shadow.add_argument("action", choices=("record", "score", "preview", "universe"))
    shadow.add_argument("--demo", action="store_true")
    shadow.add_argument("--policy-file", type=Path, help="owner policy for shadow record, score or preview")
    native_review = sub.add_parser("operator-review", help="explicit protected Windows operator intent; never submits an order")
    native_review.add_argument("input", help="native review JSON file (status, inspect, approve, prepare or revoke)")
    research = sub.add_parser("research", help="paper hypotheses, shadow accounting and schedules")
    from .services.research_actions import CLI_ACTIONS
    research.add_argument("action", choices=CLI_ACTIONS)
    research.add_argument("input", nargs="?", help="input JSON file, or job ID for pause/resume")
    research.add_argument("--at", help="zoned ISO time for a bounded scheduler tick")
    research.add_argument("--poll-seconds", type=float, default=5, help="supervised research polling interval, 1..60 seconds")
    research.add_argument("--demo", action="store_true", help="use the isolated DEMO research ledger")
    r = sub.add_parser("run", help="run collector + local API + UI")
    r.add_argument("--demo", action="store_true", help="synthetic DEMO feed, stored separately")
    r.add_argument("--port", type=int, default=8765)
    r.add_argument("--no-browser", action="store_true", help="print the private workspace link without opening a browser")
    r.add_argument("--link-file", help="also write the private link to this file (for starts without a console); keep it in your profile")
    r.add_argument("--archive-to", metavar="FOLDER",
                   help="once a day, move finished raw day folders older than --keep-days to this folder (another drive)")
    r.add_argument("--keep-days", type=int, default=7, choices=range(1, 366), metavar="1..365")
    r.add_argument("--depth-levels", type=int, default=0, metavar="0..20",
                   help="store this many order-book levels per side with each quote for --walk-depth replays (more disk)")
    r.add_argument("--assets", type=parse_asset_count, default=None, metavar="all|1..500",
                   help="all supported spot assets by default (including flagged listings), or a ranked non-risky count; live auto-universe only")
    r.add_argument("--watch", help="explicit comma-separated market override; otherwise select --assets from the full catalog")
    r.add_argument("--add-symbols", default="", help="comma-separated catalog markets to add after selection")
    r.add_argument("--remove-symbols", default="", help="comma-separated markets to remove after selection")
    ru = sub.add_parser("rules", help="venue rules")
    ru.add_argument("--demo", action="store_true", help="operate on the demo store")
    rs = ru.add_subparsers(dest="op", required=True)
    rs.add_parser("list").add_argument("--at", help="rule vintage as of this ISO time")
    for name in ("add", "edit", "import"):
        rs.add_parser(name).add_argument("file", help="JSON file (import: a list)")
    rs.add_parser("export").add_argument("file", nargs="?")
    rs.add_parser("disable").add_argument("id")
    rb = rs.add_parser("rollback")
    rb.add_argument("id")
    rb.add_argument("seq", type=int)
    rs.add_parser("preset").add_argument("name")
    ck = rs.add_parser("check", help="what does the rule set say for this order?")
    ck.add_argument("symbol")
    ck.add_argument("side", choices=["BUY", "SELL"])
    ck.add_argument("intent", choices=["ENTRY", "EXIT"])
    ck.add_argument("--at")
    ck.add_argument("--used", default="0", help="quota already used today (all channels)")
    from .domain.registry import catalog
    replay = sub.add_parser("paper", help="replay a registered strategy with matched baselines and costs")
    replay.add_argument("--strategy", choices=[entry["id"] for entry in catalog()], default="ema-trend")
    replay.add_argument("--params", help="strategy parameter JSON; omitted values use registry defaults")
    comparison = sub.add_parser("compare", help="paired PAPER ONLY replay on identical data, costs and snapshots")
    comparison.add_argument("--candidate", action="append", required=True,
                            help='candidate JSON, e.g. {"strategy":"ema-trend","params":{"fast":3,"slow":8}}; repeat 2..4 times')
    validation = sub.add_parser("validate", help="chronological 70/30 paper selection diagnostic, with one decision period purged")
    validation.add_argument("--candidate", action="append", required=True, help="registered candidate JSON; repeat 2..4 times")
    validation.add_argument("--folds", type=int, choices=range(1, 6), default=1,
                            help="1..5 successive independent 70/30 windows; default 1, not an expanding training run")
    shared = sub.add_parser("portfolio", help="legacy tick-strategy paper replay over 2..500 markets with shared cash")
    shared.add_argument("--strategy", choices=[entry["id"] for entry in catalog()], default="ema-trend")
    shared.add_argument("--params", help="strategy parameter JSON; omitted values use registry defaults")
    shared.add_argument("--policy", help="portfolio allocation and risk policy JSON; paper only")
    for command in (replay, comparison, validation, shared):
        command.add_argument("symbol", help="market, or comma-separated markets for portfolio")
        command.add_argument("--demo", action="store_true")
        command.add_argument("--from", dest="start", help="UTC ISO time with zone (default: first stored quote)")
        command.add_argument("--to", dest="end", help="exclusive UTC ISO cut (default: last stored quote)")
        command.add_argument("--res", default="15min", choices=list(RESOLUTIONS), help="decision close from the shared bar engine")
        command.add_argument("--subscribe", default="", help="comma-separated additional on-close resolutions")
        command.add_argument("--cash", help="starting quote cash (default 1000 USDT or 300,000,000 TMN)")
        command.add_argument("--fee", default=None, help=FEE_HELP + "; if omitted, use recent read-only fee snapshot if available")
        command.add_argument("--latency-ms", type=int, default=None,
                             help="explicit milliseconds; otherwise recent local feed calibration if available")
        command.add_argument("--participation", help="max share (0..1] of the displayed best-level size per fill; larger orders are resized")
        command.add_argument("--walk-depth", action="store_true",
                             help="fill across stored order-book levels at their volume-weighted price (needs run --depth-levels)")
        command.add_argument("--order-type", choices=["market", "limit"], default="market",
                             help="limit: rest at the near touch and fill from later trade prints (queue-aware) or expire")
        command.add_argument("--maker-fee", help="limit maker fee fraction; otherwise latest read-only fee snapshot or --fee")
        command.add_argument("--max-fraction", help="cap every entry at this share (0..1] of cash, e.g. a fractional-Kelly figure")
        command.add_argument("--vol-target", help="scale entries so the position's per-bar volatility is about this (0..1], e.g. 0.002")
        command.add_argument("--cost-models-json", help="opt-in JSON cost_models from execution-model-calibrate; all receipts must precede replay start")
        command.add_argument("--volatility-model", choices=["close-std", "parkinson-ewma"], default="close-std",
                             help="opt-in high-low EWMA paper sizing; defaults preserve run identity")
        command.add_argument("--carry-remainder", action="store_true",
                             help="keep working a resized order on later quotes until it fills or max wait passes")
        command.add_argument("--rules", choices=["point-in-time", "today"], default="point-in-time")
        command.add_argument("--max-bad-share",
                             help="opt-in maximum missing plus stale share 0..1 before recording paper results")
        command.add_argument("--hypothesis", default="ad-hoc",
                             help="research-question label for durable global trial counting; no change to run IDs")
    research = sub.add_parser("paper-research", help="offline market, portfolio, cash-flow return and forecast scoring diagnostics")
    research.add_argument("path", help='JSON object with "model" and exact "parameters"; decimals are strings')
    research.add_argument("--output", help="create a JSON report outside data/; never overwrite")
    for name, help_text in (("spreads", "observed spread distributions by pair and Tehran hour"),
                            ("trade-flow", "observed VWAP, volume and aggressor flow, bounded by receipt time")):
        statistics = sub.add_parser(name, help=help_text)
        statistics.add_argument("symbol", nargs="?", help="default: every observed market")
        statistics.add_argument("--demo", action="store_true")
        statistics.add_argument("--from", dest="start")
        statistics.add_argument("--to", dest="end")
        statistics.add_argument("--output", help="create a JSON report (never overwrite an existing file)")
    technicals = sub.add_parser("technicals", help="read-only closed-bar averages, RSI/MACD, ATR/ADX, Keltner and TRIX; no trading signals")
    technicals.add_argument("symbol")
    technicals.add_argument("--from", dest="start", required=True)
    technicals.add_argument("--to", dest="end", required=True)
    technicals.add_argument("--res", action="append", choices=list(FIXED_RESOLUTIONS), help="fixed resolution; repeat for up to four views of one snapshot (default: 15min)")
    technicals.add_argument("--demo", action="store_true")
    technicals.add_argument("--output", help="create a new JSON report; never overwrite")
    candles = sub.add_parser("candles", help="cross-check internal trade bars against venue candles")
    candles.add_argument("symbol")
    candles.add_argument("--demo", action="store_true")
    candles.add_argument("--from", dest="start", help="default: two hours before --to")
    candles.add_argument("--to", dest="end", help="default: now")
    candles.add_argument("--tolerance-bps", default="10")
    candles.add_argument("--as-of", help="exclude receipts/fetches at or after this zoned knowledge cutoff")
    candles.add_argument("--fetch", action="store_true", help="fetch venue candles for the range first")
    candles.add_argument("--fill-gaps", action="store_true", help="fetch venue 1min candles only for quote gaps over 120 s and log each backfill")
    candles.add_argument("--record", action="store_true", help="write CROSS_FEED_DIVERGENCE quality events")
    candles.add_argument("--json", action="store_true")
    hist = sub.add_parser("history", help="backfill long public venue candles (1min, 1h or 1d)")
    hist.add_argument("symbols", nargs="+", help="markets such as BTCUSDT ETHUSDT USDTTMN BTCTMN")
    hist.add_argument("--resolution", choices=["1min", "1h", "1d"], default="1h")
    hist.add_argument("--from", dest="start", required=True, help="oldest time to fetch, e.g. 2020-01-01T00:00:00Z")
    hist.add_argument("--to", dest="end", help="default: now")
    hist.add_argument("--best-effort", action="store_true", help="try remaining symbols after a failed refresh and report partial failure")
    hist.add_argument("--demo", action="store_true")
    route = sub.add_parser("convert-route", help="cheapest way to convert between Toman and USDT now (proposal only)")
    route.add_argument("amount", help="amount to convert, in the currency you hold")
    route.add_argument("--to", choices=("USDT", "TMN"), default="USDT", help="currency you want")
    route.add_argument("--fee", default="0.001", help="fee rate per leg")
    mix = sub.add_parser("mix-journal", help="forward paper record of the passive multi-asset mix on Wallex prices")
    mix.add_argument("--cash", default="1000", help="starting paper cash in USDT")
    mix.add_argument("--require-completed-day", action="store_true", help="require a decision for the preceding UTC day")
    breadth = sub.add_parser("breadth-journal", help="forward paper record of trial breadth-trend-forward on Wallex prices")
    breadth.add_argument("--cash", default="1000", help="starting paper cash in USDT")
    breadth.add_argument("--refresh", action="store_true", help="first fetch the last 5 daily candles of every USDT market")
    alloc = sub.add_parser("allocate", help="legacy daily trend paper journal (see shadow-portfolio for the reference account)")
    alloc.add_argument("symbols", nargs="+", help="markets such as BTCUSDT ETHUSDT")
    alloc.add_argument("--cash", default="1000", help="starting paper cash per market, in its quote currency")
    alloc.add_argument("--lookback", type=int, default=50, help="days in the moving average")
    alloc.add_argument("--vol-target", type=float, default=0.4, help="annualised volatility the position is sized to")
    alloc.add_argument("--band", type=float, default=0.2, help="skip exposure changes smaller than this")
    alloc.add_argument("--demo", action="store_true")
    alloc.add_argument("--require-completed-day", action="store_true", help="require a decision for the preceding UTC day for every symbol")
    bk = sub.add_parser("backup-once", help="manual offline encrypted ledger backup on a separate mounted volume")
    bk.add_argument("ledger", help="Executor ledger database file; no keys or secrets.dat")
    bk.add_argument("destination", help="pre-existing independent-volume backup directory")
    bk.add_argument("--keep", type=int, default=7, help="retain 2..365 verified bundles, default 7")
    bk.add_argument("--stored-passphrase", action="store_true", help="use the passphrase sealed by `key set-backup` (scheduled runs)")
    rd = sub.add_parser("restore-drill", help="restore the newest backup into a temporary file, verify it, then delete it")
    rd.add_argument("folder", help="backup folder holding .tgbak bundles")
    rd.add_argument("--stored-passphrase", action="store_true", help="use the passphrase sealed by `key set-backup`")
    rb = sub.add_parser("restore-backup", help="decrypt and verify an offline backup into a NEW ledger file (no overwrite)")
    rb.add_argument("bundle", help="encrypted .tgbak bundle")
    rb.add_argument("destination", help="new ledger path; must not exist")
    uc = sub.add_parser("update-check", help="refuse an unsafe Executor update (verifies ledger; installs nothing)")
    uc.add_argument("ledger", help="quiescent Executor ledger snapshot to verify")
    uc.add_argument("--open-positions", type=int, required=True)
    uc.add_argument("--unknown-orders", type=int, required=True)
    uc.add_argument("--alternative-protection", action="store_true", help="independently verified venue-side protection exists")
    uc.add_argument("--accepted-outage", action="store_true", help="operator accepts unprotected positions during the update")
    ticket = sub.add_parser("ticket-preview", help="preview a quote-fee order ticket OFFLINE; no funded approval or POST")
    ticket.add_argument("path", help="safe market snapshot and bounds JSON; never credentials")
    tq = sub.add_parser("ticket-queue-add", help="persist a fully validated DRY_RUN preview; no live permission")
    tq.add_argument("path", help="JSON output from ticket-preview")
    tq.add_argument("--demo", action="store_true")
    tr = sub.add_parser("ticket-queue-review", help="ACKNOWLEDGE or REJECT an offline preview; not an operator approval")
    tr.add_argument("preview_sha256", help="immutable DRY_RUN preview hash")
    tr.add_argument("decision", help="ACKNOWLEDGE or REJECT, never APPROVE_LIVE")
    tr.add_argument("--at", required=True, help="zoned review timestamp within ticket validity")
    tr.add_argument("--demo", action="store_true")
    probe = sub.add_parser("probe-budget-stage", help="stage one manual probe within immutable OFFLINE full-loss budget; cannot place orders")
    probe.add_argument("--total-loss-limit", required=True, help="total amount operator accepts losing in full; not a venue credential")
    probe.add_argument("--quote-asset", choices=["USDT", "TMN"], required=True)
    probe.add_argument("path", help="bounded sanitized manual probe metadata")
    probe.add_argument("--demo", action="store_true")
    conversion = sub.add_parser("conversion-report", help="offline Fake Venue conversion and arrival-benchmark shortfall")
    conversion.add_argument("path", help="synthetic conversion instruction and fake fills JSON")
    vf = sub.add_parser("venue-fact-import", help="import strictly sanitized offline venue validation metadata")
    vf.add_argument("path", help="bounded VenueFacts JSON metadata (never raw API results or credentials)")
    vf.add_argument("--demo", action="store_true", help="record separately from real observations")
    bv = sub.add_parser("verify-backup-manifest",
                        help="verify detached signed archive against an operator-pinned Ed25519 public key")
    bv.add_argument("bundle", help="encrypted ciphertext .tgbak, never secrets.dat")
    bv.add_argument("manifest", help="canonical detached manifest JSON")
    bv.add_argument("signature", help="detached raw 64-byte Ed25519 signature")
    bv.add_argument("pinned_public_key", help="trusted out-of-band raw 32-byte Ed25519 public key")
    ky = sub.add_parser("key", help="store Wallex API keys encrypted for this Windows user (DPAPI)")
    kys = ky.add_subparsers(dest="op", required=True)
    kset = kys.add_parser("set")
    kset.add_argument("role", choices=["read"])
    kset.add_argument("--expires", help="the key's expiry date chosen on Wallex (YYYY-MM-DD, at most 90 days ahead)")
    kys.add_parser("show", help="masked key IDs only")
    kys.add_parser("set-backup", help="seal the offline-backup passphrase to this Windows user for scheduled backups")
    ac = sub.add_parser("account", help="read-only Wallex balances, fee and order status with the stored read key")
    ac.add_argument("--source", choices=("user", "service"), default="user",
                    help="user: stored read key; service: protected installed helper (administrator only)")
    ac.add_argument("--order", action="append", default=[], metavar="CLIENT_ID", help="order to look up (repeatable)")
    ac.add_argument("--open-orders-page", type=int, choices=range(1, 1001), metavar="1..1000", help="read one explicit open-order page")
    ac.add_argument("--history-page", type=int, choices=range(1, 1001), metavar="1..1000", help="read one explicit history page")
    ac.add_argument("--per-page", type=int, choices=range(1, 101), default=100, metavar="1..100", help="bounded page size; no automatic walk or absence inference")
    ac.add_argument("--record", action="store_true", help="append the observation to the local Journal")
    ext = sub.add_parser("external-observe", help="import read-only manual account observation JSON to the local Journal")
    ext.add_argument("path", help="local sanitized observation JSON file; no API keys")
    ext.add_argument("--demo", action="store_true")
    summary = sub.add_parser("summary", help="allowlisted portable paper summary, without private notes or account records")
    summary.add_argument("run_id")
    summary.add_argument("--format", choices=("json", "html"), default="json")
    summary.add_argument("--output", help="create a new report file; never overwrite")
    summary.add_argument("--demo", action="store_true")
    ev = sub.add_parser("evidence", help="economic report and optional immutable claim/capital decision (never arms trading)")
    ev.add_argument("run_id")
    ev.add_argument("--demo", action="store_true")
    ev.add_argument("--diagnostics", action="store_true", help="run repeatability, truncation, warmup and total-cost stress")
    ev.add_argument("--decide", choices=["NONE", "EXPERIMENTAL"])
    ev.add_argument("--cap", default="0")
    ev.add_argument("--ccy", choices=["USDT", "TMN"], default="USDT")
    ev.add_argument("--note", default="")
    se = sub.add_parser("session", help="live paper on the collector database; Ctrl+C preserves ABORTED cursor")
    se.add_argument("symbol")
    se.add_argument("--demo", action="store_true")
    se.add_argument("--seconds", type=int, default=3600, help="duration after warmup")
    se.add_argument("--res", default="15min", choices=list(RESOLUTIONS))
    se.add_argument("--subscribe", default="", help="comma-separated additional on-close resolutions")
    se.add_argument("--strategy", choices=[entry["id"] for entry in catalog()], default="ema-trend")
    se.add_argument("--params", help="strategy parameters as JSON; uses registry defaults when omitted")
    se.add_argument("--cash")
    se.add_argument("--fee", help=FEE_HELP + "; if omitted, use recent read-only fee snapshot if available")
    se.add_argument("--latency-ms", type=int, default=500)
    sub.add_parser("demo-seed", help="write synthetic DEMO history into data/demo").add_argument("--hours", type=int, default=72)
    cal = sub.add_parser("calibrate", help="feed latency and paper fill quality, to set --latency-ms and judge costs")
    cal.add_argument("--hours", type=int, default=24, choices=range(1, 24 * 31 + 1), metavar="1..744")
    cal.add_argument("--demo", action="store_true")
    rbk = sub.add_parser("backup-research", help="encrypted snapshot of market.db, other stores, runs and new raw segments")
    rbk.add_argument("destination", help="existing folder on another drive (or a cloud-synced folder with --allow-same-device)")
    rbk.add_argument("--keep", type=int, default=7, help="snapshots to keep (segments are never pruned)")
    rbk.add_argument("--allow-same-device", action="store_true", help="for a cloud-synced folder that leaves the machine by sync")
    rbk.add_argument("--stored-passphrase", action="store_true", help="use the passphrase sealed with `key set-backup`")
    rbk.add_argument("--demo", action="store_true")
    rrd = sub.add_parser("research-restore-drill", help="decrypt and verify the newest research snapshot in a temporary folder")
    rrd.add_argument("destination")
    rrd.add_argument("--segments", type=int, default=24, help="newest raw segments to decrypt and verify")
    rrd.add_argument("--stored-passphrase", action="store_true")
    rrs = sub.add_parser("restore-research", help="rebuild a data root from the newest research snapshot into an empty folder")
    rrs.add_argument("destination")
    rrs.add_argument("--to", required=True, help="new or empty folder; never overwrites")
    for restore_parser in (rrd, rrs):
        restore_parser.add_argument("--snapshot", help="retained snapshot ID; defaults to newest")
        restore_parser.add_argument("--expect-manifest-sha256", help="require the manifest digest from an independent receipt")
    rk = sub.add_parser("release-keygen", help="create the executor update signing key (keep the private key off the build host)")
    rk.add_argument("--private", required=True)
    rk.add_argument("--public", required=True)
    rsg = sub.add_parser("release-sign", help="sign an executor bundle hash manifest; writes <manifest>.sig")
    rsg.add_argument("manifest")
    rsg.add_argument("--key", required=True)
    rvf = sub.add_parser("release-verify", help="verify a signed manifest, as the update script does")
    rvf.add_argument("manifest")
    rvf.add_argument("--public-key", required=True)
    rvf.add_argument("--signature", help="defaults to <manifest>.sig")
    dft = sub.add_parser("drift", help="PSI drift of spread and 1-minute returns: recent window against a reference window")
    dft.add_argument("symbol")
    dft.add_argument("--reference-days", type=float, default=7)
    dft.add_argument("--recent-hours", type=float, default=24)
    dft.add_argument("--to", help="end of the recent window (zoned ISO); default the newest stored quote")
    dft.add_argument("--demo", action="store_true")
    rcv = sub.add_parser("recover-segments", help="register crash-tail raw segments missing from the manifest (stop the collector first)")
    rcv.add_argument("--apply", action="store_true", help="write the manifest rows; without it only report")
    rcv.add_argument("--demo", action="store_true")
    apo = sub.add_parser("arm-policy", help="list, show or install an owner arming policy option; never arms")
    apo.add_argument("action", choices=["list", "show", "set"])
    apo.add_argument("option", nargs="?", help="cost-probe, pilot or extended (see docs/arming-policy.md)")
    apo.add_argument("--demo", action="store_true")
    apf = sub.add_parser("arm-preflight", help="read-only READY/BLOCKED checklist for a future funded probe; never arms")
    apf.add_argument("--demo", action="store_true")
    qs = sub.add_parser("qualification", help="read-only frozen-design list, cohort sufficiency and qualification gate; authorizes nothing")
    qs.add_argument("mode", choices=("list", "cohort", "gate"))
    qs.add_argument("--design-id", help="frozen TRIAL_DESIGN id to judge in cohort mode")
    qs.add_argument("--cohort", type=Path, help="observed-cohort JSON for cohort mode")
    qs.add_argument("--claim", type=Path, help="qualification-claim JSON for gate mode")
    qs.add_argument("--demo", action="store_true", help="read the isolated DEMO store")
    dr = sub.add_parser("doctor", help="read-only workspace integrity check: stores, raw segments, journals, disk, backups, keys")
    dr.add_argument("--full", action="store_true", help="re-hash every raw segment, not only yesterday's and today's")
    dr.add_argument("--archive", action="append", default=[], help="also look in this archive folder (repeatable)")
    dr.add_argument("--json", action="store_true", help="print only the JSON receipt")
    dr.add_argument("--quick", action="store_true", help="feed freshness, disk and backups only; no integrity scan")
    dr.add_argument("--notify", action="store_true", help="toast (and --webhook) when the health state changes")
    dr.add_argument("--webhook", help="https URL that accepts a plain-text POST, e.g. an ntfy.sh topic")
    dr.add_argument("--demo", action="store_true")
    sw = sub.add_parser("paper-sweep", help="every strategy x resolution x market over one window, in parallel (PAPER ONLY)")
    sw.add_argument("--from", dest="start", required=True, help="UTC ISO time with zone")
    sw.add_argument("--to", dest="end", required=True, help="exclusive UTC ISO cut")
    sw.add_argument("--symbols", help="comma-separated markets (default: every market with quotes)")
    sw.add_argument("--res", help="comma-separated resolutions (default: all 12)")
    sw.add_argument("--strategies", help="comma-separated strategies (default: all registered)")
    sw.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 4))
    sw.add_argument("--fee", default="0.001", help="fee rate per side")
    sw.add_argument("--participation", default="1", help="maximum fraction of displayed top size per fill (default 1); 'legacy' reproduces uncapped sweeps")
    sw.add_argument("--out", help="results SQLite file (default: <data>/live/sweeps/<from>_<to>.sqlite3)")
    sw.add_argument("--report", action="store_true", help="print the best and worst rows of an existing sweep")
    tl = sub.add_parser("timeline", help="read-only operator activity timeline across the workspace journals")
    tl.add_argument("--limit", type=int, default=50)
    tl.add_argument("--source", action="append", help="restrict to a source (repeatable)")
    tl.add_argument("--json", action="store_true")
    ac = sub.add_parser("actions", help="every research action and whether the browser offers it")
    ac.add_argument("--json", action="store_true")
    vs = sub.add_parser("verify-segments", help="re-hash every closed raw segment against the manifest")
    vs.add_argument("--archive", action="append", default=[], help="also look in this archive folder (repeatable)")
    vs.add_argument("--demo", action="store_true")
    twin = sub.add_parser("account-twin", help="verify and project a simulated financial journal")
    twin.add_argument("journal", type=Path)
    twin.add_argument("--environment", choices=("backtest", "paper", "shadow", "digital_twin"), required=True)
    twin.add_argument("--venue", required=True)
    twin.add_argument("--account", required=True)
    twin_input = twin.add_mutually_exclusive_group()
    twin_input.add_argument("--valuation", type=Path, help="optional JSON scenario prices and valuation clock")
    twin_input.add_argument("--protective-replay", type=Path, help="replay protective deadlines and books on a journal copy")
    reconcile = sub.add_parser("account-reconcile", help="inspect or resolve simulated account reconciliation breaks")
    reconcile.add_argument("journal", type=Path)
    reconcile.add_argument("--environment", choices=("backtest", "paper", "shadow", "digital_twin"), required=True)
    reconcile.add_argument("--venue", required=True)
    reconcile.add_argument("--account", required=True)
    reconcile.add_argument("--resolution", type=Path, help="signed resolution JSON to apply")
    reconcile.add_argument("--trusted-public-key", type=Path, help="separately trusted raw 32-byte Ed25519 operator key")
    contingent = sub.add_parser("account-settlement-buy", help="queue and resume settlement-dependent simulated buys")
    contingent.add_argument("journal", type=Path)
    contingent.add_argument("--environment", choices=("backtest", "paper", "shadow", "digital_twin"), required=True)
    contingent.add_argument("--venue", required=True)
    contingent.add_argument("--account", required=True)
    contingent_event = contingent.add_mutually_exclusive_group(required=True)
    contingent_event.add_argument("--queue", type=Path, help="queue a contingent buy plan from JSON")
    contingent_event.add_argument("--book", type=Path, help="revalidate pending buys from a supplied book and instrument rules")
    workflows = sub.add_parser("account-workflows", help="observe committed market data and advance simulated workflows")
    workflows.add_argument("journal", type=Path)
    workflows.add_argument("market_db", type=Path)
    workflows.add_argument("--environment", choices=("backtest", "paper", "shadow", "digital_twin"), required=True)
    workflows.add_argument("--venue", required=True)
    workflows.add_argument("--account", required=True)
    workflows.add_argument("--account-tier", required=True, help="scope of recorded instrument execution terms")
    workflows.add_argument("--max-book-age-ms", type=int, default=5000)
    workflows.add_argument("--exit-lease", action="append", default=[], metavar="LOT=LEASE",
                           help="bind protection to a previously granted lease in the simulated journal")
    workflows.add_argument("--maker-lease", default=None, help="optional lease id override for maker replacement")
    workflows.add_argument("--follow", action="store_true", help="keep polling instead of processing one sample")
    paper_terms = sub.add_parser("market-paper-terms", help="declare a Wallex instrument model for local simulation")
    paper_terms.add_argument("market_db", type=Path)
    paper_terms.add_argument("symbol")
    paper_terms.add_argument("--account-tier", required=True)
    paper_terms.add_argument("--base", required=True, metavar="ASSET:PLACES")
    paper_terms.add_argument("--quote", required=True, metavar="ASSET:PLACES")
    paper_terms.add_argument("--denomination-epoch", required=True)
    paper_terms.add_argument("--market-status", choices=("ACTIVE", "HALTED", "CLOSED", "UNKNOWN"), required=True)
    paper_terms.add_argument("--fee-level", required=True, help="exact tier name on the public schedule")
    paper_terms.add_argument("--fee-mode", choices=("quote", "received"), required=True)
    pin_l2 = sub.add_parser("pin-l2-dataset", help="verify an L2 receipt window and pin its raw segment digests")
    pin_l2.add_argument("dataset_id")
    pin_l2.add_argument("symbol")
    pin_l2.add_argument("start")
    pin_l2.add_argument("end")
    pin_l2.add_argument("--fidelity", choices=("L2_DEPTH", "QUEUE_REACTIVE_L2"), default="L2_DEPTH")
    pin_l2.add_argument("--venue", choices=("wallex", "nobitex", "bybit", "bybit-linear"), default="wallex")
    pin_l2.add_argument("--demo", action="store_true")
    cq = sub.add_parser("compact", help="keep one quote row per market and second/minute before a cut (raw archive keeps all)")
    compact_mode = cq.add_mutually_exclusive_group(required=True)
    compact_mode.add_argument("--before", help="zoned ISO time; only older rows are compacted")
    compact_mode.add_argument("--wal-only", action="store_true",
                              help="checkpoint the existing SQLite write log during a collector maintenance window")
    cq.add_argument("--bucket", choices=["1s", "1min"], default="1s")
    cq.add_argument("--vacuum", action="store_true", help="return the freed space to the disk (slow; stop the collector first)")
    cq.add_argument("--demo", action="store_true")
    rm = sub.add_parser("raw-move", help="move finished raw archive day folders to another volume")
    rm.add_argument("--before", required=True, help="move days strictly before YYYYMMDD (UTC)")
    rm.add_argument("--to", required=True, help="destination directory, ideally on another drive")
    rm.add_argument("--register-archive", action="store_true", help="register the destination for pinned datasets")
    rm.add_argument("--demo", action="store_true")
    args = p.parse_args(argv)

    commands = {"summary": summary_cmd, "research": research_cmd, "paper-research": paper_research_cmd, "key": key_cmd, "account": account_cmd, "ticket-queue-add": ticket_queue_add_cmd, "ticket-queue-review": ticket_queue_review_cmd, "probe-budget-stage": probe_budget_stage_cmd, "conversion-report": conversion_report_cmd, "ticket-preview": ticket_preview_cmd, "venue-fact-import": venue_fact_import_cmd, "verify-backup-manifest": verify_backup_manifest_cmd, "backup-once": backup_once_cmd, "restore-backup": restore_backup_cmd, "restore-drill": restore_drill_cmd, "update-check": update_check_cmd, "external-observe": external_observe_cmd, "evidence": evidence_cmd, "session": session_cmd, "paper": replay_cmd, "compare": replay_cmd, "portfolio": replay_cmd,
                "demo-seed": demo_seed, "spreads": market_statistics_cmd, "trade-flow": market_statistics_cmd,
                "candles": candles_cmd, "history": history_cmd, "allocate": allocate_cmd, "convert-route": convert_route_cmd, "mix-journal": mix_journal_cmd, "breadth-journal": breadth_journal_cmd, "validate": replay_cmd, "technicals": technical_report_cmd, "raw-move": raw_move_cmd, "compact": compact_cmd, "verify-segments": verify_segments_cmd, "doctor": doctor_cmd, "arm-preflight": arm_preflight_cmd, "timeline": timeline_cmd, "paper-sweep": paper_sweep_cmd, "actions": actions_cmd, "arm-policy": arm_policy_cmd, "recover-segments": recover_segments_cmd, "drift": drift_cmd, "release-keygen": release_cmd, "release-sign": release_cmd, "release-verify": release_cmd, "backup-research": backup_research_cmd, "research-restore-drill": research_restore_drill_cmd, "restore-research": restore_research_cmd,
                "calibrate": calibrate_cmd}
    commands.update(dict.fromkeys(("reference-portfolio", "astra-paper"), reference_portfolio_cmd))
    commands["export-target-market"] = export_target_market_cmd
    commands["export-target-turnover"] = export_target_turnover_cmd
    commands["export-target-research"] = export_target_research_cmd
    commands["pin-l2-dataset"] = pin_l2_dataset_cmd
    commands["account-twin"] = account_twin_cmd
    commands["account-reconcile"] = account_reconcile_cmd
    commands["account-settlement-buy"] = account_settlement_buy_cmd
    commands["account-workflows"] = account_workflows_cmd
    commands["market-paper-terms"] = market_paper_terms_cmd
    commands["shadow-portfolio"] = shadow_portfolio_cmd
    commands["operator-review"] = operator_review_cmd
    commands["qualification"] = qualification_cmd
    if args.cmd in commands:
        try:
            return commands[args.cmd](args)
        except (ValueError, OSError, DecimalException, sqlite3.Error) as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    if args.cmd == "run":
        return _run_collector(args)

    svc, now = RuleService(open_db(args)), now_utc()
    def out(value):
        print(json.dumps(value, ensure_ascii=False, indent=2, default=str))
    try:
        if args.op == "list":
            version, rules, q = svc.load(parse_ts(args.at) if args.at else None)
            for x in rules:
                print(f"{'-' if x.disabled else '+'} {x.id:36} {x.cls:8} {x.family:14} {x.status:9} {x.action:11} "
                      f"{x.effective_from:%Y-%m-%d}..{x.effective_until and f'{x.effective_until:%Y-%m-%d}' or ''}")
            for x in q:
                print(f"! {x['id']:36} QUARANTINED: {x['error']}")
            print(f"ruleset version {version}")
        elif args.op in ("add", "edit"):
            out({"seq": svc.put(json.loads(Path(args.file).read_text("utf-8")), now, args.op)})
        elif args.op == "import":
            out(svc.import_(json.loads(Path(args.file).read_text("utf-8")), now))
        elif args.op == "export":
            text = json.dumps(svc.export(), ensure_ascii=False, indent=2)
            Path(args.file).write_text(text, "utf-8") if args.file else print(text)
        elif args.op == "disable":
            out({"seq": svc.disable(args.id, now)})
        elif args.op == "rollback":
            out({"seq": svc.rollback(args.id, args.seq, now)})
        elif args.op == "preset":
            out(svc.preset(args.name, now))
        elif args.op == "check":
            at = parse_ts(args.at) if args.at else now
            out(svc.check(InstrumentId.wallex(args.symbol.upper()), args.side, args.intent, at, used=Decimal(args.used)))
    except (ValueError, OSError, DecimalException) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
