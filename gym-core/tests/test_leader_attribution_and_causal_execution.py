"""Tests for causal execution quantile, mix journal deduplication, and cycle removal."""
from __future__ import annotations

import ast
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from gym.domain.execution_schedule import (
    causal_spread_quantile_bps,
    compare_execution_timing_arms,
)
from gym.domain.model import BookTop
from gym.domain.venue_contracts import wallex_l1_fee_schedule

T0 = datetime(2026, 6, 1, 0, 0, tzinfo=UTC)


def test_market_models_has_no_forecast_or_portfolio_imports() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "gym" / "domain" / "market_models.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert "forecast_evaluation" not in imported
    assert "portfolio" not in imported


def test_causal_spread_quantile_ignores_future_quotes_and_enforces_displayed_size() -> None:
    books = []
    # 25 prior wide-spread quotes (spread ~ 40 bps), followed by future tight quotes (spread ~ 2 bps)
    for i in range(25):
        books.append(BookTop("BTCUSDT", T0 + timedelta(seconds=i * 10), Decimal("100.00"), Decimal("100.40"), Decimal("1"), Decimal("1"), frozenset()))
    decided_at = T0 + timedelta(seconds=250)
    books.append(BookTop("BTCUSDT", decided_at, Decimal("100.00"), Decimal("100.40"), Decimal("0.5"), Decimal("0.5"), frozenset()))
    for i in range(1, 30):
        books.append(BookTop("BTCUSDT", decided_at + timedelta(seconds=i * 10), Decimal("100.00"), Decimal("100.02"), Decimal("10"), Decimal("10"), frozenset()))

    p35 = causal_spread_quantile_bps(books, decided_at)
    # Must reflect ONLY the ~40 bps prior quotes, NOT the 2 bps future quotes!
    assert p35 >= Decimal("35")

    sched = wallex_l1_fee_schedule("USDT")
    comp = compare_execution_timing_arms(
        "BTCUSDT", "BUY", Decimal("2.0"), decided_at, 60.0, books, [], sched,
        p35_spread_bps=None, enforce_displayed_size=True,
    )
    # Immediate arm only has 0.5 displayed ask_qty -> 1.5 remains unfilled!
    assert comp.immediate.filled_qty == Decimal("0.5")
    assert comp.immediate.unfilled_qty == Decimal("1.5")


def test_mix_journal_v2_skips_same_day_duplicate(tmp_path: Path) -> None:
    from gym.adapters.mix_journal_store import append_mix_journal_v2
    from gym.domain.signal_gatekeeper import build_mix_journal_v2_entry

    journal = tmp_path / "mix-journal-v2.jsonl"
    entry = build_mix_journal_v2_entry(
        as_of=T0,
        cohort_start=T0,
        symbol="BTCUSDT",
        intended_size_usdt=Decimal("250"),
        displayed_depth_usdt=Decimal("5000"),
        fee_vintage="wallex-l1-2026-11",
        missed_qty_usdt=Decimal("0"),
        tracking_error_bps=Decimal("1.5"),
    )
    assert append_mix_journal_v2(journal, entry) is True
    assert append_mix_journal_v2(journal, entry) is False
    lines = [ln for ln in journal.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1


def test_load_book_and_trades_respects_until_iso_and_reports_bad_depth() -> None:
    import sqlite3

    import pytest

    from gym.adapters.candle_reader import load_book_and_trades

    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE instruments (instrument_id INTEGER PRIMARY KEY, symbol TEXT)")
    con.execute(
        "CREATE TABLE book_top (instrument_id INTEGER, ts_avail TEXT, bid TEXT, ask TEXT, "
        "bid_qty TEXT, ask_qty TEXT, flags TEXT, depth TEXT)"
    )
    con.execute(
        "CREATE TABLE trades (instrument_id INTEGER, ts_event TEXT, ts_avail TEXT, "
        "price TEXT, qty TEXT, aggressor TEXT)"
    )
    con.execute("INSERT INTO instruments VALUES (1, 'BTCUSDT')")
    con.execute("INSERT INTO book_top VALUES (1, '2026-06-01T00:00:00Z', '100', '101', '1', '1', '', '[[],[]]')")
    con.execute("INSERT INTO book_top VALUES (1, '2026-06-01T01:00:00Z', '100', '101', '1', '1', '', '{bad-json')")

    books, _ = load_book_and_trades(con, "BTCUSDT", "2026-06-01T00:00:00Z", until_iso="2026-06-01T00:30:00Z")
    assert len(books) == 1

    with pytest.raises(ValueError, match="malformed depth JSON for BTCUSDT at 2026-06-01T01:00:00Z"):
        load_book_and_trades(con, "BTCUSDT", "2026-06-01T00:00:00Z")


def test_paper_ledger_scales_buys_proportionally_without_starving_late_alphabet_symbols() -> None:
    from gym.domain.paper_ledger import SelfFinancingLedger

    ledger = SelfFinancingLedger(Decimal("1000"), fee_rate=Decimal("0.0013"), fee_in_received_asset=True)
    # Target weights sum to 1.20 (> 1.0 cash): BTCUSDT and XAUTUSDT must both receive equal 50/50 cash!
    prices = {"BTCUSDT": Decimal("100"), "XAUTUSDT": Decimal("100")}
    ledger.rebalance_to_targets(T0, {"BTCUSDT": 0.60, "XAUTUSDT": 0.60}, prices)
    assert abs(ledger.units["BTCUSDT"] - ledger.units["XAUTUSDT"]) < Decimal("1e-9")
    assert ledger.units["XAUTUSDT"] > Decimal("4.9")
    assert ledger.cash >= Decimal(0)
