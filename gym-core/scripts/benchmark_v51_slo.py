"""Reproducible end-to-end G57 SLO benchmark: multi-feed ingestion, features, OMS, solver, API & memory."""

from __future__ import annotations

import asyncio
import json
import os
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace

from aiohttp import WSMsgType
from aiohttp.test_utils import TestClient, TestServer

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.adapters.store import MarketDB, SegmentWriter
from gym.api.server import make_app
from gym.domain.accounting.capital import RankedCapitalRequest
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.order_attempt import OrderEvent, OrderEventKind
from gym.domain.accounting.templates import opening_balance_postings
from gym.domain.bars import Bar, BarSpec
from gym.domain.execution.feasibility import (
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from gym.domain.execution.maker_quote_planner import MakerEpisode, MakerQueueSensitivity
from gym.domain.forecasts.proposals import (
    CapitalBudgetRequest,
    MakerQuoteProposal,
    QuoteLevelSpec,
    SignalProvenance,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.model import BookTop, now_utc
from gym.domain.strategy import digest
from gym.domain.streaming_features import StreamingTechnicalFeatures
from gym.domain.target_portfolio import NormalizedTargetProblem, TargetAsset
from gym.domain.target_portfolio_planner import TargetPortfolioPlanner
from gym.services.collector import Collector
from gym.services.replay_input_audit import audit_replay_inputs
from gym.services.rules import RuleService
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.maker_queue_archive import (
    MakerScenarioArchive,
    _decision_digest,
)
from gym.services.trading.market_workflows import MarketWorkflowRunner
from gym.services.trading.workflow_oms import WorkflowOMS


def _percentile(samples_ms: list[float], quantile: float) -> float:
    ordered = sorted(samples_ms)
    return ordered[ceil(quantile * len(ordered)) - 1]


def _peak_rss_mib() -> float:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class _MemCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = _MemCounters()
        counters.cb = ctypes.sizeof(_MemCounters)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32_fn = k32.K32GetProcessMemoryInfo
        k32_fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MemCounters), wintypes.DWORD]
        k32_fn.restype = wintypes.BOOL
        if k32_fn(k32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return round(counters.PeakWorkingSetSize / (1024 * 1024), 2)
    else:
        import resource
        import sys

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / (1024**2 if sys.platform == "darwin" else 1024)
    raise RuntimeError("cannot measure process peak RSS")


async def _bench_multifeed_ingestion(root: Path, frames: int = 1000) -> dict:
    db = MarketDB(root / "market.db")
    with closing(db.c), closing(SegmentWriter(root / "raw", db)) as segments:
        collector = Collector(db, segments, ["BTCUSDT", "ETHUSDT"])
        began = now_utc()
        raw = json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": {
            "timestamp": began.isoformat(), "price": "99", "quantity": "1", "isBuyOrder": False,
        }}}})

        async def arriving():
            for i in range(frames):
                if i % 50 == 0:
                    top = BookTop("ETHUSDT", began, Decimal("2500"), Decimal("2502"), Decimal("5"), Decimal("5"), frozenset())
                    db.add_book_top(top, "nobitex:eth")
                yield SimpleNamespace(type=WSMsgType.TEXT, data=raw)

        started = perf_counter()
        await collector._stream_ws(None, arriving(), {})
        elapsed = perf_counter() - started
        segments.close()
        audit = audit_replay_inputs(db, [segments.root], "BTCUSDT", began, now_utc(), max_rows=frames)
        if not audit["verified"] or audit["trade_rows_matched"] != frames:
            raise RuntimeError("multi-feed ingestion lost primary trade frames")
        return {"primary_frames": frames, "rate_fps": round(frames / max(elapsed, 1e-6)), "verified": True}


def _bench_features(symbols: int = 20, bars_per_sym: int = 64) -> dict:
    spec = BarSpec("1h")
    t0 = datetime(2026, 11, 1, tzinfo=UTC)
    times_ms: list[float] = []
    for s in range(symbols):
        engine = StreamingTechnicalFeatures()
        sym = f"SYM{s}USDT"
        for i in range(bars_per_sym):
            start = t0 + timedelta(hours=i)
            end = start + timedelta(hours=1)
            px = Decimal("100") + Decimal(str((i % 7) * 0.5))
            bar = Bar(sym, spec, start, end, end, px, px + Decimal("1"), px - Decimal("1"), px + Decimal("0.2"), Decimal("100"), 10)
            t_s = perf_counter()
            engine.update(bar, as_of=end)
            times_ms.append((perf_counter() - t_s) * 1000.0)
    return {"updates": len(times_ms), "p99_ms": _percentile(times_ms, .99)}


def _seed_active_maker(oms, at):
    scope = oms.scope
    scope_seq = oms.store.scope_sequence(scope)
    quote = AssetScaleSpec("USDT", 2)
    request = CapitalBudgetRequest("slo-maker", "maker", scope.venue_id, scope.account_id,
                                   quote.asset, 10_000, 30, Decimal(1), 60)
    provenance = SignalProvenance("slo-maker", "slo-maker", "1", *(("a" * 64,) * 4))
    CapitalLeaseService(oms.store, scope).grant(
        RankedCapitalRequest("slo-lease", 5, request, Decimal(1)), quote,
        provenance.frame_id, scope_seq, at=at,
    )
    instrument = "wallex:BTCUSDT"
    rules = VenueInstrumentRules("wallex", instrument, "BTC", "USDT", 0, 2, 1,
                                 Decimal(1), 1, None, Decimal(1), None, None, None,
                                 "quote", None, None, Decimal(0), Decimal(0), True)
    proposal = MakerQuoteProposal(
        provenance, scope.venue_id, scope.account_id, instrument,
        (QuoteLevelSpec(OrderSide.BUY, Decimal(99), 1),), True, 250, Decimal(5),
        "STP_CANCEL_OLDEST", 0, Decimal(1),
    )
    book = FeasibilityBook(((Decimal(99), Decimal(5)),), ((Decimal(101), Decimal(5)),), 0)
    episode = MakerEpisode(1, (1,), (Decimal(100),))
    sensitivities = tuple(MakerQueueSensitivity(name, (episode,)) for name in ("OPTIMISTIC", "CENTRAL", "CONSERVATIVE"))
    binding = _decision_digest(proposal, rules, {OrderSide.BUY: Decimal(99), OrderSide.SELL: Decimal(101)})
    preview = oms.plan_maker_ladder(
        proposal, "slo-lease", rules, book, at=at, max_book_age_ms=5000,
        archive=MakerScenarioArchive(sensitivities, (("slo", digest("fixture")),), at, binding),
        target_inventory_quanta=0, inventory_penalty=Decimal(0), operating_cost_quote=Decimal(0),
    )
    oms.admit_maker_ladder("slo", preview, at=at)
    oms.observe("slo-send", OrderEvent("maker:slo:0", OrderEventKind.BEGIN_SEND), at=at)
    oms.observe("slo-working", OrderEvent("maker:slo:0", OrderEventKind.WORKING), at=at)


def _bench_oms_runner(root: Path, polls: int = 100) -> dict:
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    scope = LedgerScope(FinancialEnvironment.PAPER, "wallex", "slo")
    store = FinancialStore(root / "slo_fin.sqlite3")
    usdt = AssetScaleSpec("USDT", 2)
    store.commit_transaction(
        ProposalAdmissionCommand(AccountingTransaction(scope, "init", "OPEN", opening_balance_postings(usdt, 1_000_000), origin_frame_id="a" * 64), 0),
        committed_at=t0,
    )
    mkt = MarketDB(root / "slo_mkt.db")
    col = Collector(mkt, SegmentWriter(root / "slo_raw", mkt), ["BTCUSDT"])
    oms = WorkflowOMS(store, scope)
    _seed_active_maker(oms, t0)
    runner = MarketWorkflowRunner(oms, col.db_path, "paper-tier", start_at=t0)
    times_ms: list[float] = []
    active_polls = 0
    try:
        with runner:
            for i in range(polls):
                tick = t0 + timedelta(milliseconds=100 * i)
                col.on_depth("BTCUSDT", "bid", [(Decimal("100"), Decimal(5 + i % 2))], tick, "s:b")
                col.on_depth("BTCUSDT", "ask", [(Decimal("101"), Decimal("5"))], tick, "s:a")
                asyncio.run(col.publish_tick(tick))
                t_s = perf_counter()
                report = runner.poll(tick)
                times_ms.append((perf_counter() - t_s) * 1000.0)
                active_polls += bool(report["makers"])
    finally:
        col.seg.close()
        mkt.c.close()
    if active_polls != polls or oms.store.attempt(scope, "maker:slo:0").cancel_attempts != 1:
        raise RuntimeError(f"OMS fixture monitored {active_polls}/{polls} polls and recorded {oms.store.attempt(scope, 'maker:slo:0').cancel_attempts} cancellations")
    return {"polls": polls, "active_polls": active_polls, "p99_ms": _percentile(times_ms, .99)}


def _bench_solver(iterations: int = 25) -> dict:
    assets = tuple(TargetAsset(str(i), "venue", "crypto", .2 / 12, .03 + i * .001,
                               .10, 0, .002, .003, .001, .2, .05, 200_000) for i in range(12))
    problem = NormalizedTargetProblem(
        assets, 10_000, .1, 1, .9, (("venue", 7000),), (("crypto", .8),), (), (), (), (), 0, 0, 0,
    )
    planner = TargetPortfolioPlanner()
    times_ms: list[float] = []
    for _ in range(iterations):
        t_s = perf_counter()
        result = planner.plan(problem)
        times_ms.append((perf_counter() - t_s) * 1000.0)
        if result.status != "CERTIFIED_TARGET" or not result.certificate.accepted:
            raise RuntimeError("solver workload must produce a certified target")
    return {"solves": iterations, "assets": len(assets), "p95_ms": _percentile(times_ms, .95)}


async def _bench_api(root: Path, calls: int = 20) -> dict:
    db = MarketDB(root / "api_mkt.db")
    seg = SegmentWriter(root / "api_raw", db)
    col = Collector(db, seg, ["BTCUSDT"], demo=True)
    headers = {"X-Gym-Token": "slo-tok"}
    times_ms: list[float] = []
    try:
        async with TestClient(TestServer(make_app(col, RuleService(db), "slo-tok", root / "runs"))) as client:
            for _ in range(calls):
                for route in ("/api/desk/overview", "/api/desk/strategies", "/api/desk/operations"):
                    t_s = perf_counter()
                    resp = await client.get(route, headers=headers)
                    if resp.status != 200:
                        raise RuntimeError(f"SLO API check failed on {route}")
                    await resp.read()
                    times_ms.append((perf_counter() - t_s) * 1000.0)
    finally:
        seg.close()
        db.c.close()
    return {"requests": len(times_ms), "p95_ms": _percentile(times_ms, .95)}


def run_all_slo_checks() -> dict:
    with TemporaryDirectory(prefix="gym-v51-slo-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        ingestion = asyncio.run(_bench_multifeed_ingestion(root))
        features = _bench_features()
        oms = _bench_oms_runner(root)
        solver = _bench_solver()
        api = asyncio.run(_bench_api(root))
    peak_rss_mib = _peak_rss_mib()
    ok = (
        ingestion["rate_fps"] >= 2000
        and features["p99_ms"] < 25.0
        and oms["p99_ms"] < 25.0
        and solver["p95_ms"] < 250.0
        and api["p95_ms"] < 50.0
        and 0 < peak_rss_mib < 1536.0
    )
    return {
        "schema": "v51-slo-benchmark/1",
        "funded_authority": False,
        "all_budgets_passed": ok,
        "ingestion_multifeed": ingestion,
        "features": features,
        "oms_runner": oms,
        "solver": solver,
        "api_desk": api,
        "peak_rss_mib": peak_rss_mib,
    }


def main() -> int:
    result = run_all_slo_checks()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["all_budgets_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
