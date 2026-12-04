"""Checkpoint-evaluator regression fixtures for the two defects reproduced in the paper-pilot study.

H1: Candidate A charged the move ending at a bar's open to the position that existed AFTER the
transition at that open, so a new holding received the preceding move and a closed trade lost the
move it actually held. H2: Candidate B gated on the full-period DSR, never checked the placebo,
and scored observations past the registered holdout end date.

Registered criteria: docs/2027-02-08-checkpoint-protocol.md §1.
"""

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "instant_gate_check.py"


@pytest.fixture(scope="module")
def gate():
    spec = importlib.util.spec_from_file_location("instant_gate_check", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _bars(start: datetime, opens: list[float]) -> tuple[list[datetime], list[float]]:
    times = [start + timedelta(hours=i) for i in range(len(opens))]
    return times, opens


def test_interval_attribution_charges_the_owning_position(gate):
    """Gain-then-loss: the pre-entry move is not credited and the held move is not lost."""
    times, opens = _bars(datetime(2026, 1, 1, tzinfo=UTC), [100.0, 110.0, 99.0])
    replay = gate.replay_owned_intervals(times, opens, ["ENTER", "EXIT", None], round_trip_cost=0.0030)

    owned = [row["owned_position"] for row in replay["intervals"]]
    returns = [row["owned_return"] for row in replay["intervals"]]

    assert owned == [0.0, 0.0, 1.0], "an entry at bar 1's open cannot own the preceding interval"
    assert returns[1] == pytest.approx(0.10) and returns[2] == pytest.approx(-0.10)
    assert sum(pos * (r or 0.0) for pos, r in zip(owned, returns, strict=True)) == pytest.approx(-0.10)
    # The trade-level calculation and the interval series must agree, fee aside.
    trade = replay["trades"][0]
    assert trade["gross"] == pytest.approx(-0.10)
    assert trade["net_bps"] == pytest.approx((-0.10 - 0.0030) * 10_000.0)
    assert replay["reconcile_max_bps"] == pytest.approx(0.0)

    # The old attribution credited +10% for the move before entry and nothing afterwards.
    stale_daily = (1.0 * returns[1]) + (0.0 * returns[2])
    assert stale_daily == pytest.approx(0.10), "the reproduced defect reported +10% for a -10% trade"


@pytest.mark.parametrize(("entry_index", "exit_index"), [
    (1, 2), (1, 3), (1, 6), (2, 3), (2, 5), (3, 4), (3, 6), (4, 5), (5, 6),
])
def test_trade_returns_reconcile_with_the_interval_series(gate, entry_index, exit_index):
    """Each of these windows must reconcile; six of the nine failed before the repair."""
    opens = [100.0, 103.5, 101.0, 105.25, 104.0, 108.5, 107.25]
    times, opens = _bars(datetime(2026, 3, 1, tzinfo=UTC), opens)
    actions: list[str | None] = [None] * len(opens)
    actions[entry_index - 1] = "ENTER"
    actions[exit_index - 1] = "EXIT"

    replay = gate.replay_owned_intervals(times, opens, actions, round_trip_cost=0.0026)
    (trade,) = replay["trades"]

    assert trade["entry_index"] == entry_index and trade["exit_index"] == exit_index
    assert trade["interval_sum"] == pytest.approx(trade["gross"])
    assert replay["reconcile_max_bps"] == pytest.approx(0.0)
    # The owned intervals are exactly the ones between entry and exit; nothing else is charged.
    owned_bars = [i for i, row in enumerate(replay["intervals"]) if row["owned_position"]]
    assert owned_bars == list(range(entry_index + 1, exit_index + 1))


def test_an_open_position_at_the_end_of_the_sample_keeps_its_unrealized_move(gate):
    times, opens = _bars(datetime(2026, 5, 1, tzinfo=UTC), [100.0, 100.0, 120.0, 126.0])
    replay = gate.replay_owned_intervals(times, opens, [None, "ENTER", None, None], round_trip_cost=0.0)

    assert replay["trades"] == []
    assert replay["open_position_at_end"] is True
    # The entry executes at bar 2's open, so only the bar 2 -> bar 3 interval is owned.
    assert [row["owned_position"] for row in replay["intervals"]] == [0.0, 0.0, 0.0, 1.0]
    assert sum(row["owned_position"] * (row["owned_return"] or 0.0) for row in replay["intervals"]) == pytest.approx(0.05)


def test_registered_g2_criteria_reject_the_reproduced_false_passes(gate):
    passing = dict(holdout_dsr=0.97, holdout_sharpe=1.4, placebo_p=0.01, cpcv_pbo=0.20, causality_ok=True)
    assert gate.evaluate_g2_instant_criteria(**passing) == {"passed": True, "failures": []}

    # A 0.99 full-period probability cannot rescue a 0.91 held-out probability.
    held_out = gate.evaluate_g2_instant_criteria(**(passing | {"holdout_dsr": 0.91}))
    assert held_out["passed"] is False and "HOLDOUT_DSR_BELOW_0.95" in held_out["failures"]

    for placebo in (0.05, 0.20):
        rejected = gate.evaluate_g2_instant_criteria(**(passing | {"placebo_p": placebo}))
        assert rejected["passed"] is False and "PLACEBO_P_NOT_BELOW_0.05" in rejected["failures"]

    for pbo in (0.50, None):
        rejected = gate.evaluate_g2_instant_criteria(**(passing | {"cpcv_pbo": pbo}))
        assert rejected["passed"] is False and "CPCV_PBO_NOT_BELOW_0.50" in rejected["failures"]

    assert gate.evaluate_g2_instant_criteria(**(passing | {"causality_ok": False}))["passed"] is False
    assert gate.evaluate_g2_instant_criteria(**(passing | {"holdout_sharpe": 0.0}))["passed"] is False
    assert gate.evaluate_g2_instant_criteria(**(passing | {"placebo_p": None}))["passed"] is False


def test_registered_windows_enforce_both_holdout_bounds(gate):
    cases = {
        "2025-11-23": "dev",
        "2025-11-24": "holdout",
        "2026-11-23": "holdout",
        "2026-11-24": "post_holdout",
        "2026-12-31": "post_holdout",
    }
    dated = [(datetime.fromisoformat(f"{day}T00:00:00+00:00"), 0.001) for day in cases]
    windows = gate.slice_registered_windows(dated)

    assert [d.date().isoformat() for d, _ in windows["dev"]] == ["2025-11-23"]
    assert [d.date().isoformat() for d, _ in windows["holdout"]] == ["2025-11-24", "2026-11-23"]
    assert [d.date().isoformat() for d, _ in windows["post_holdout"]] == ["2026-11-24", "2026-12-31"]


def test_report_states_the_declared_sample_and_interval_attribution(gate, tmp_path):
    out_md = tmp_path / "gate.md"
    cand_a_h = {
        "hourly_passes": True,
        "reconcile_max_bps": 0.0,
        "sample": {"dev_days": 400, "holdout_days": 300, "dev_first": "2023-01-01", "dev_last": "2025-11-23",
                   "holdout_first": "2025-11-24", "holdout_last": "2026-11-23"},
    }
    gate.write_instant_report(
        out_md,
        {"passed": False, "collector_connected": False, "markets": 0, "shards": 0, "lag_s": None,
         "depth5_rows": 0, "nobitex_rows": 0},
        cand_a_h,
        {"orderbook_passes": True},
        {"status": "SKIP"},
    )
    text = out_md.read_text(encoding="utf-8")

    assert "Declared Sample" in text and "2026-11-23" in text
    assert "Interval attribution (H1)" in text
    assert "**UNKNOWN**" in text, "G3 stays unknown without a fresh typed receipt"
    assert "**NOT_MET**" in text and "BEAR_STRESS_REPLAY_SEEN" in text


def test_candidate_b_diagnostics_exclude_late_rows_and_reject_short_samples(gate, monkeypatch):
    sizes = []
    covariance = tuple(tuple(0.001 if i == j else 0 for j in range(4)) for i in range(4))
    monkeypatch.setattr(gate, "_metrics", lambda returns: {"n": len(returns), "dsr": 0.99, "ann_sharpe": 2})
    monkeypatch.setattr(gate, "coarse_bar_shrunk_covariance", lambda *a, **k: (gate.CRYPTO_4YR, covariance))
    monkeypatch.setattr(gate, "yang_zhang_volatility", lambda _: 0.1)
    monkeypatch.setattr(gate, "solve_convex_portfolio", lambda _: SimpleNamespace(weights=(0.15,) * 4))
    monkeypatch.setattr(gate, "check_causality_perturbation", lambda *a, **k: True)

    def pbo(series, **kwargs):
        sizes.append(len(next(iter(series.values()))))
        return {"pbo": 0.1}

    def placebo(market, position, **kwargs):
        sizes.append(len(market))
        return SimpleNamespace(p_value=0.01)

    monkeypatch.setattr(gate, "pbo_rank_logit", pbo)
    monkeypatch.setattr(gate, "run_path_preserving_placebo", placebo)

    def evaluate(days):
        candles = [(gate.HOLDOUT_CUTOFF + timedelta(days=i), 100.0, 100.0, 100.0, 100.0)
                   for i in range(-219, days)]
        monkeypatch.setattr(gate, "_load_candles", lambda *a, **k: candles)
        return gate.eval_candidate_b_sealed_holdout(None)

    assert evaluate(365)["passes_g2_instant"]
    late = evaluate(367)
    assert late["declared_window"]["post_holdout_excluded"] == 2
    assert sizes[0] == sizes[1] == sizes[2] == sizes[3]
    short = evaluate(8)
    assert not short["passes_g2_instant"]
    assert "INCOMPLETE_REGISTERED_WINDOW" in short["g2_failures"]
