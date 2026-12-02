"""Verify reproducible G57 SLO budgets across multi-feed ingestion, features, OMS, solver, API & memory."""

import sys
from pathlib import Path

SCRIPTS_DIR = str(Path(__file__).resolve().parents[1] / "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from benchmark_v51_slo import run_all_slo_checks  # noqa: E402


def test_g57_end_to_end_slo_and_memory_budgets():
    report = run_all_slo_checks()
    assert report["funded_authority"] is False
    assert report["all_budgets_passed"], report
    assert report["ingestion_multifeed"]["rate_fps"] >= 2000
    assert report["features"]["p99_ms"] < 25.0
    assert report["oms_runner"]["p99_ms"] < 25.0
    assert report["oms_runner"]["active_polls"] == report["oms_runner"]["polls"]
    assert report["solver"]["p95_ms"] < 250.0
    assert report["api_desk"]["p95_ms"] < 50.0
    assert 0 < report["peak_rss_mib"] < 1536.0
