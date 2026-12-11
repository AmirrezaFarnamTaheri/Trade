"""Pure domain quantitative v3.1 risk, microstructure, and fragility gates (zero I/O).

Implements descriptive microstructure, cost, and statistical fragility diagnostics:
  - compute_ofi_toxicity: trailing signed-volume order-flow imbalance (OFI/VPIN proxy)
  - pre_trade_implementation_shortfall_gate: net expected edge >= k * total execution costs
  - compute_leave_k_out_fragility: automated Leave-K-Out (K=1..max_k) episode-deletion curve
  - compute_local_fx_basis_stress: log local TMN/USDT vs global USDT basis dislocation
  - compute_pool_crowding_veto: Nobitex USDT pool APR & Wallex margin-ratio short-squeeze veto
"""
from __future__ import annotations

import math
from statistics import mean, stdev

from .performance import deflated_sharpe


def compute_ofi_toxicity(trades: list[tuple[str, float]]) -> tuple[float, float]:
    """Compute signed-volume imbalance in [-1, +1] and unsigned toxicity ratio |OFI| in [0, 1].

    Each item in `trades` is `(aggressor, qty)` where aggressor is 'BUY' or 'SELL'.
    """
    buy_vol = 0.0
    sell_vol = 0.0
    for side, qty in trades:
        if not math.isfinite(qty) or qty <= 0.0:
            continue
        s = side.upper()
        if s == "BUY":
            buy_vol += qty
        elif s == "SELL":
            sell_vol += qty
    total = buy_vol + sell_vol
    if total <= 0.0:
        return 0.0, 0.0
    ofi = (buy_vol - sell_vol) / total
    return round(ofi, 6), round(abs(ofi), 6)


def pre_trade_implementation_shortfall_gate(
    expected_edge_bps: float,
    *,
    spread_bps: float,
    l2_walk_bps: float = 0.0,
    fee_bps: float = 16.0,
    adverse_selection_bps: float = 0.0,
    borrow_bps: float = 0.0,
    margin_multiple: float = 1.5,
) -> tuple[bool, float | None, float | None]:
    """Admit trade only when expected gross edge clears margin_multiple * all-in execution cost."""
    if not all(math.isfinite(v) for v in (expected_edge_bps, spread_bps, l2_walk_bps, fee_bps,
                                         adverse_selection_bps, borrow_bps, margin_multiple)):
        return False, None, None
    total_cost = max(0.0, spread_bps) + max(0.0, l2_walk_bps) + max(0.0, fee_bps) + max(0.0, adverse_selection_bps) + max(0.0, borrow_bps)
    hurdle = max(1.0, margin_multiple) * total_cost
    net_edge = expected_edge_bps - total_cost
    if not all(math.isfinite(v) for v in (total_cost, hurdle, net_edge)):
        return False, None, None
    return (expected_edge_bps >= hurdle), round(net_edge, 4), round(hurdle, 4)


def compute_leave_k_out_fragility(
    episode_returns_bps: list[float],
    *,
    max_k: int = 5,
) -> list[dict]:
    """Drop the top K winning episodes (K=0..max_k) and report remaining mean, sum, and per-episode Sharpe."""
    cleaned = [float(x) for x in episode_returns_bps if math.isfinite(x)]
    ranked = sorted(cleaned, reverse=True)
    out: list[dict] = []
    for k in range(min(max_k, len(ranked)) + 1):
        rem = ranked[k:]
        if not rem:
            out.append({"k_removed": k, "remaining": 0, "sum_bps": 0.0, "mean_bps": 0.0, "ep_sharpe": 0.0})
            continue
        m = mean(rem)
        sd = stdev(rem) if len(rem) >= 2 else 0.0
        sh = (m / sd) if sd > 1e-9 else 0.0
        out.append({
            "k_removed": k,
            "remaining": len(rem),
            "sum_bps": round(sum(rem), 2),
            "mean_bps": round(m, 2),
            "ep_sharpe": round(sh, 4),
        })
    return out


def compute_local_fx_basis_stress(
    local_tmn_px: float,
    usdt_tmn_px: float,
    global_usdt_px: float,
) -> float | None:
    """Compute log basis ln((local_tmn_px / usdt_tmn_px) / global_usdt_px) in bps."""
    if any(not math.isfinite(v) or v <= 0.0 for v in (local_tmn_px, usdt_tmn_px, global_usdt_px)):
        return None
    implied_usdt = local_tmn_px / usdt_tmn_px
    return round(math.log(implied_usdt / global_usdt_px) * 10_000.0, 2)


def compute_pool_crowding_veto(
    pool_apr_pct: float | None,
    margin_ratio: float | None,
    *,
    max_apr_pct: float = 35.0,
    max_margin_ratio: float = 0.85,
) -> tuple[bool, list[str]]:
    """Return (veto_active, reasons) when Nobitex pool APR or Wallex margin ratio signals short-squeeze crowding."""
    reasons: list[str] = []
    if pool_apr_pct is not None and math.isfinite(pool_apr_pct) and pool_apr_pct >= max_apr_pct:
        reasons.append(f"pool_apr_high:{pool_apr_pct:.1f}%")
    if margin_ratio is not None and math.isfinite(margin_ratio) and margin_ratio >= max_margin_ratio:
        reasons.append(f"margin_ratio_high:{margin_ratio:.2f}")
    return bool(reasons), reasons


def decompose_dual_factor_fx_return(
    local_tmn_ret: float,
    usdt_tmn_ret: float,
    global_usdt_ret: float,
) -> tuple[float, float, float]:
    """Decompose local TMN log-return into (global_crypto_ret, fx_ret, venue_basis_ret)."""
    basis_ret = local_tmn_ret - global_usdt_ret - usdt_tmn_ret
    return round(global_usdt_ret, 8), round(usdt_tmn_ret, 8), round(basis_ret, 8)


def consensus_kalman_fx_rate(venue_quotes: list[tuple[float, float]]) -> float | None:
    """Inverse-spread-squared consensus USDT/TMN rate from (mid, spread_bps) tuples."""
    num = 0.0
    den = 0.0
    for mid, spread_bps in venue_quotes:
        if not (math.isfinite(mid) and math.isfinite(spread_bps)) or mid <= 0.0 or spread_bps <= 0.0:
            continue
        w = 1.0 / (spread_bps * spread_bps)
        num += w * mid
        den += w
    return round(num / den, 4) if den > 0.0 else None


def assert_irr_tmn_denomination_sane(
    price: float,
    reference_price: float,
    *,
    max_ratio: float = 2.5,
) -> None:
    """Reject 10x IRR/TMN denomination mismatches (or non-positive prices) against a reference mark."""
    if not (math.isfinite(price) and math.isfinite(reference_price)) or price <= 0.0 or reference_price <= 0.0:
        raise ValueError("prices must be finite and positive")
    ratio = price / reference_price
    if ratio > max_ratio or ratio < (1.0 / max_ratio):
        raise ValueError(f"denomination mismatch: price={price} vs reference={reference_price} (ratio={ratio:.3f})")


def compute_deflated_sharpe_ratio(
    observed_sharpe: float,
    n_obs: int,
    n_trials: int,
    *,
    skew: float = 0.0,
    kurtosis: float = 3.0,
    trial_sharpe_variance: float | None = None,
) -> float:
    """Canonical DSR for a per-period Sharpe and explicitly declared trial census.

    Multiple trials require their empirical Sharpe variance in the same units.
    Sample length is not a substitute for that cross-trial variance. A single
    trial has a zero luck threshold; insufficient observations return zero.
    """
    if type(n_obs) is not int or type(n_trials) is not int or n_obs < 0 or n_trials < 1:
        raise ValueError("observation and trial counts must be nonnegative/positive integers")
    if any(not math.isfinite(v) for v in (observed_sharpe, skew, kurtosis)) or kurtosis < 1 + skew * skew:
        raise ValueError("Sharpe and admissible return moments must be finite")
    if n_obs < 3:
        return 0.0
    variance = 0.0 if n_trials == 1 and trial_sharpe_variance is None else trial_sharpe_variance
    if variance is None or not math.isfinite(variance) or variance < 0 or (n_trials > 1 and variance == 0):
        raise ValueError("multiple-trial DSR requires a positive finite empirical trial Sharpe variance")
    result = deflated_sharpe(observed_sharpe, n_obs, skew, kurtosis, n_trials, variance)
    if result is None or not math.isfinite(result):
        raise ValueError("DSR is undefined for the supplied moments")
    return result


def bayesian_fractional_kelly_size(
    mu: float,
    var: float,
    mu_se: float,
    *,
    kappa: float = 0.25,
    max_fraction: float = 0.30,
    drawdown: float = 0.0,
    max_drawdown: float = 0.15,
) -> float:
    """Estimation-error-adjusted fractional Kelly with smooth CPPI drawdown cushion."""
    if mu <= 0.0 or var <= 0.0 or max_drawdown <= 0.0:
        return 0.0
    cushion = max(0.0, 1.0 - max(0.0, drawdown) / max_drawdown)
    raw = kappa * (mu / (var + mu_se * mu_se)) * cushion
    return round(max(0.0, min(max_fraction, raw)), 6)
