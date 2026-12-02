"""Unit tests for shared ADMM portfolio optimization, shrunk covariance, and breadth helpers."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from gym.domain.strategy_sleeves import SleeveSignal
from gym.domain.timeframe_panel import BarPoint
from gym.services.forward.admm_helpers import (
    build_dated_returns_index,
    build_shrunk_horizon_cov,
    extract_daily_breadth,
    solve_s1_s5_admm_weights,
)


def _bp(sym: str, i: int, close: float) -> BarPoint:
    t0 = datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=i)
    return BarPoint(
        symbol=sym, ts_start=t0, ts_avail=t0 + timedelta(days=1),
        open=close, high=close * 1.01, low=close * 0.99, close=close, volume=100.0,
        bar_source="test", clock_complete=True, nonzero_volume_fraction=1.0,
        last_trade_age_bars=0, entry_eligible=True, mark_status="LIVE",
    )


def test_admm_helpers_produce_valid_causal_weights_and_breadth() -> None:
    panel = {
        "BTCUSDT": [_bp("BTCUSDT", i, 100.0 * (1.004 ** i) * (1.01 if i % 2 == 0 else 0.99)) for i in range(40)],
        "ETHUSDT": [_bp("ETHUSDT", i, 50.0 * (0.998 ** i) * (1.01 if i % 3 == 0 else 0.99)) for i in range(40)],
    }
    idx = build_dated_returns_index(panel, ("BTCUSDT", "ETHUSDT"))
    t_last = panel["BTCUSDT"][-1].ts_avail
    cov_h = build_shrunk_horizon_cov(idx, ("BTCUSDT", "ETHUSDT"), t_last)
    assert len(cov_h) == 2 and cov_h[0][0] > 0

    sigs = {
        t_last: {
            "BTCUSDT": SleeveSignal("BTCUSDT", t_last, 0.85, None, None, 0.50, 2, 0.025, 1.0, True),
            "ETHUSDT": SleeveSignal("ETHUSDT", t_last, -0.40, None, None, 0.50, 2, 0.030, 1.0, True),
        }
    }
    br = extract_daily_breadth(sigs)
    assert br[t_last.date().isoformat()] == 0.50

    weights = solve_s1_s5_admm_weights(("BTCUSDT", "ETHUSDT"), sigs[t_last], (0.0, 0.0), cov_h)
    assert weights[0] > weights[1]
    assert sum(weights) <= 0.9501


def test_pairwise_covariance_preserves_variance_with_sparse_listing():
    import numpy as np

    from gym.services.forward.admm_helpers import build_pairwise_horizon_cov

    dates = list(range(30))
    returns = [0.04 * (-1) ** i for i in dates]
    panel = {"crypto": (dates, returns), "metal": (dates, [r / 5 for r in returns]),
             "new": ([29], [0.01])}
    matrix = np.array(build_pairwise_horizon_cov(panel, tuple(panel), 29))
    np.testing.assert_allclose(matrix[0, 0], 20 * np.var(returns, ddof=1))
    np.testing.assert_allclose(matrix[1, 1], matrix[0, 0] / 25)
    np.testing.assert_allclose(matrix[2, 2], matrix[0, 0])
    assert np.linalg.eigvalsh(matrix).min() >= 0


def test_daily_returns_skip_calendar_gap():
    bars = [_bp("BTCUSDT", i, c) for i, c in [(0, 100), (2, 150), (3, 165)]]
    dates, returns = build_dated_returns_index({"BTCUSDT": bars}, ("BTCUSDT",))["BTCUSDT"]
    assert dates == [bars[-1].ts_avail]
    assert returns == [0.1]


def test_sparse_crypto_inherits_peer_correlation_but_gold_does_not():
    from gym.services.forward.admm_helpers import build_pairwise_horizon_cov

    dates = list(range(30))
    history = (dates, [0.03 * (-1) ** i for i in dates])
    panel = {"BTCUSDT": history, "ETHUSDT": history, "SOLUSDT": ([29], [.01]),
             "XAUTUSDT": ([29], [.01])}
    result = build_pairwise_horizon_cov(panel, tuple(panel), 29)
    assert result[0][2] > 0
    assert abs(result[0][3]) < 1e-12

def test_pairwise_covariance_without_research_dependencies(monkeypatch):
    import builtins

    import numpy as np

    from gym.domain.covariance_models import build_pairwise_horizon_cov

    # Pairwise overlaps deliberately imply a non-PSD correlation matrix.
    values = [0.03 * (-1)**i for i in range(12)]
    a, b, c = list(range(12)), list(range(12, 24)), list(range(24, 36))
    panel = {"BTCUSDT": (a + b, values + values), "ETHUSDT": (a + c, values + values),
             "SOLUSDT": (b + c, values + [-v for v in values]), "XAUTUSDT": ([35], [.01])}
    raw = np.array([[1, .75, .75, 0], [.75, 1, -.75, 0], [.75, -.75, 1, 0], [0, 0, 0, 1]])
    eigenvalues, vectors = np.linalg.eigh(raw)
    repaired = (vectors * np.maximum(eigenvalues, 1e-9)) @ vectors.T
    scale = np.sqrt(np.diag(repaired))
    expected = repaired / np.outer(scale, scale) * 20 * np.var(values + values, ddof=1)

    original_import = builtins.__import__

    def core_only(name, *args, **kwargs):
        if name.split(".")[0] == "numpy":
            raise ModuleNotFoundError(name)
        return original_import(name, *args, **kwargs)

    with monkeypatch.context() as ctx:
        ctx.setattr(builtins, "__import__", core_only)
        result = build_pairwise_horizon_cov(panel, tuple(panel), 35)
    np.testing.assert_allclose(result, expected, rtol=1e-10, atol=1e-12)
    assert np.linalg.eigvalsh(result).min() >= -1e-12
