"""Reproducible end-to-end G57 SLO benchmark: multi-feed ingestion, features, OMS, solver, API & memory."""

from __future__ import annotations

import asyncio
import json
import os
import tracemalloc
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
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
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.templates import opening_balance_postings
from gym.domain.bars import Bar, BarSpec
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.model import BookTop, now_utc
from gym.domain.portfolio import (
    AllocationParadigm,
    MetaAllocator,
    SpecialistStreamRecord,
    evaluate_multiperiod_challenger,
)
from gym.domain.streaming_features import StreamingTechnicalFeatures
from gym.services.collector import Collector
from gym.services.replay_input_audit import audit_replay_inputs
from gym.services.rules import RuleService
from gym.services.trading.market_workflows import MarketWorkflowRunner
from gym.services.trading.workflow_oms import WorkflowOMS


def _p99(samples_ms: list[float]) -> float:
    ordered = sorted(samples_ms)
    idx = min(len(ordered) - 1, int(0.99 * (len(ordered) - 1)))
    return round(ordered[idx], 3)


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
    return 0.0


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
    return {"updates": len(times_ms), "p99_ms": _p99(times_ms)}


def _bench_oms_runner(root: Path, polls: int = 25) -> dict:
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
    runner = MarketWorkflowRunner(oms, col.db_path, "paper-tier", start_at=t0)
    times_ms: list[float] = []
    try:
        for i in range(polls):
            tick = t0 + timedelta(milliseconds=100 * i)
            col.on_depth("BTCUSDT", "bid", [(Decimal("100"), Decimal("5"))], tick, "s:b")
            col.on_depth("BTCUSDT", "ask", [(Decimal("101"), Decimal("5"))], tick, "s:a")
            asyncio.run(col.publish_tick(tick))
            t_s = perf_counter()
            runner.poll(tick)
            times_ms.append((perf_counter() - t_s) * 1000.0)
    finally:
        col.seg.close()
        mkt.c.close()
    return {"polls": polls, "p99_ms": _p99(times_ms)}


def _bench_solver(iterations: int = 25) -> dict:
    streams = tuple(
        SpecialistStreamRecord(f"eng-{i}", (0.002 + i * 0.0001, -0.001, 0.003, 0.0015, 0.0025), opportunity_score=1.0 + i * 0.1)
        for i in range(10)
    )
    names = tuple(s.engine_id for s in streams)
    alloc = MetaAllocator(names, min_weight=Fraction(0), max_weight=Fraction(1, 3))
    qualified = set(names)
    times_ms: list[float] = []
    for _ in range(iterations):
        t_s = perf_counter()
        alloc.allocate(streams=streams, qualified_engines=qualified, available_engines=qualified, paradigm=AllocationParadigm.EQUAL_RISK_CONTRIBUTION)
        evaluate_multiperiod_challenger(
            current_weights=(0.05,) * 20,
            forecast_returns=tuple(0.01 + 0.001 * i for i in range(20)),
            forecast_decay_per_step=(0.8,) * 20,
            covariance_diag=(0.0004,) * 20,
            linear_cost_bps=(16.0,) * 20,
            impact_coeffs=(0.5,) * 20,
            nav_quote=10_000.0,
            volume_quote=(500_000.0,) * 20,
        )
        times_ms.append((perf_counter() - t_s) * 1000.0)
    return {"solves": iterations, "p99_ms": _p99(times_ms)}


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
                    times_ms.append((perf_counter() - t_s) * 1000.0)
    finally:
        seg.close()
        db.c.close()
    return {"requests": len(times_ms), "p99_ms": _p99(times_ms)}


def run_all_slo_checks() -> dict:
    tracemalloc.start()
    with TemporaryDirectory(prefix="gym-v51-slo-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        ingestion = asyncio.run(_bench_multifeed_ingestion(root))
        features = _bench_features()
        oms = _bench_oms_runner(root)
        solver = _bench_solver()
        api = asyncio.run(_bench_api(root))
    _, peak_heap_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    peak_heap_mib = round(peak_heap_bytes / (1024 * 1024), 2)
    peak_rss_mib = _peak_rss_mib()
    ok = (
        ingestion["rate_fps"] >= 2000
        and features["p99_ms"] <= 50.0
        and oms["p99_ms"] <= 100.0
        and solver["p99_ms"] <= 200.0
        and api["p99_ms"] <= 100.0
        and peak_heap_mib <= 128.0
        and (peak_rss_mib == 0.0 or peak_rss_mib <= 512.0)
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
        "peak_heap_mib": peak_heap_mib,
        "peak_rss_mib": peak_rss_mib,
    }


def main() -> int:
    result = run_all_slo_checks()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["all_budgets_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
