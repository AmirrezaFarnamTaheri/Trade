"""Causal Ledoit-Wolf covariance shrinkage toward a constant-correlation target."""
import math
from bisect import bisect_right
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from operator import mul
from statistics import StatisticsError, correlation, median, variance

from .async_covariance import coarse_bar_shrunk_covariance_aligned
from .convex_optimizer import (
    OptimizationProblem,
    forecast_to_expected_return_bps,
    solve_convex_portfolio,
)
from .strategy_sleeves import SleeveSignal
from .timeframe_panel import BarPoint


def ledoit_wolf_constant_correlation(observations):
    """Return sample, target, shrunk covariance and its plug-in shrinkage intensity.

    Input is a time-by-market matrix of synchronized, point-in-time Decimal returns.
    The Ledoit-Wolf pi/rho/gamma plug-in estimates use the MLE covariance; the
    reported matrix uses the unbiased sample covariance used by PortfolioPolicy.
    """
    if (type(observations) not in (tuple, list) or len(observations) < 3
            or type(observations[0]) not in (tuple, list) or len(observations[0]) < 2):
        raise ValueError("shrinkage requires at least three synchronized return rows for two markets")
    n, p = len(observations), len(observations[0])
    if (n * p * p > 1000000 or any(type(row) not in (tuple, list) or len(row) != p
                                  for row in observations)
            or any(type(value) is not Decimal or not value.is_finite()
                   for row in observations for value in row)):
        raise ValueError("invalid synchronized Decimal return matrix")
    with localcontext() as context:
        context.prec = 60
        means = [sum(row[i] for row in observations) / n for i in range(p)]
        centered = [[value - means[i] for i, value in enumerate(row)] for row in observations]
        columns = list(zip(*centered))
        mle = [[Decimal(0)] * p for _ in range(p)]
        for i in range(p):
            for j in range(i + 1):
                mle[i][j] = mle[j][i] = sum(map(mul, columns[i], columns[j])) / n
        if any(mle[i][i] <= 0 for i in range(p)):
            raise ValueError("shrinkage requires positive sample variances")
        sample = [[mle[i][j] * n / (n - 1) for j in range(p)] for i in range(p)]
        mean_corr = sum((mle[i][j] / (mle[i][i] * mle[j][j]).sqrt()
                         for i in range(p) for j in range(i + 1, p)), Decimal(0)) / (p * (p - 1) // 2)
        target = [[sample[i][i] if i == j else mean_corr * (sample[i][i] * sample[j][j]).sqrt()
                   for j in range(p)] for i in range(p)]
        pi = [[Decimal(0)] * p for _ in range(p)]
        for i in range(p):
            for j in range(i + 1):
                pi[i][j] = pi[j][i] = sum((value - mle[i][j]) ** 2
                                         for value in map(mul, columns[i], columns[j])) / n
        cubes = [[value ** 3 for value in column] for column in columns]
        theta = [[sum(map(mul, cubes[i], columns[j])) / n - mle[i][i] * mle[i][j]
                  for j in range(p)] for i in range(p)]
        phi = sum((v for row in pi for v in row), Decimal(0))
        rho = sum((pi[i][i] for i in range(p)), Decimal(0)) + mean_corr * sum(
            ((mle[j][j] / mle[i][i]).sqrt() * theta[i][j]
             for i in range(p) for j in range(p) if i != j), Decimal(0))
        gamma = sum(((mle[i][j] - target[i][j] * (n - 1) / n) ** 2
                     for i in range(p) for j in range(p)), Decimal(0))
        intensity = (min(Decimal(1), max(Decimal(0), (phi - rho) / (n * gamma)))
                     if gamma > 0 else Decimal(0))
        covariance = [[sample[i][j] if i == j else
                       (1 - intensity) * sample[i][j] + intensity * target[i][j]
                       for j in range(p)] for i in range(p)]
        return {"sample": sample, "target": target, "covariance": covariance, "intensity": +intensity}


def build_dated_returns_index(
    panel_1d: dict[str, list[BarPoint]],
    symbols: tuple[str, ...],
) -> dict[str, tuple[list[datetime], list[float]]]:
    """Build bisect-searchable (ts_avail_list, close_return_list) per symbol for O(log N) covariance windowing."""
    dated_rets: dict[str, tuple[list[datetime], list[float]]] = {}
    for sym in symbols:
        bars = panel_1d.get(sym, [])
        dts: list[datetime] = []
        rts: list[float] = []
        for i in range(1, len(bars)):
            c0 = bars[i - 1].close
            if bars[i].ts_start - bars[i - 1].ts_start != timedelta(days=1):
                continue
            if c0 > 0:
                dts.append(bars[i].ts_avail)
                rts.append((bars[i].close - c0) / c0)
        dated_rets[sym] = (dts, rts)
    return dated_rets


def extract_daily_breadth(sigs_1d: dict[datetime, dict[str, SleeveSignal]]) -> dict[str, float]:
    """Extract causal ISO-date -> crypto_breadth map from computed daily sleeve signals."""
    breadth: dict[str, float] = {}
    for ts, day_map in sigs_1d.items():
        br = next((s.crypto_breadth for s in day_map.values() if s.crypto_breadth is not None), None)
        if br is not None:
            breadth[ts.date().isoformat()] = br
    return breadth


def build_shrunk_horizon_cov(
    dated_rets: dict[str, tuple[list[datetime], list[float]]],
    active_syms: tuple[str, ...],
    t_avail: datetime,
    *,
    window: int = 60,
    holding_horizon_days: float = 20.0,
    shrinkage: float = 0.25,
) -> tuple[tuple[float, ...], ...]:
    """Compute strictly causal trailing shrunk covariance scaled to holding_horizon_days."""
    win: dict[str, dict[datetime, float]] = {}
    for sym in active_syms:
        dts, rts = dated_rets[sym]
        hi = bisect_right(dts, t_avail)
        lo = max(0, hi - window)
        win[sym] = dict(zip(dts[lo:hi], rts[lo:hi], strict=True))
    cov_d = coarse_bar_shrunk_covariance_aligned(win, active_syms, shrinkage=shrinkage)
    return tuple(tuple(v * holding_horizon_days for v in row) for row in cov_d)


def s1_s5_gross_return(signal, horizon_days, *, s1):
    parts = [value for value in (s1, signal.s5_defensive_gold) if value is not None]
    raw = sum(parts) / len(parts) if parts else 0.0
    horizon_vol_bps = signal.yang_zhang_vol * math.sqrt(horizon_days) * 10000.0
    return forecast_to_expected_return_bps(raw * 20.0, ic_prior=0.08, horizon_vol_bps=horizon_vol_bps) / 10000.0


def solve_s1_s5_admm_weights(
    active_syms: tuple[str, ...],
    day_sigs: dict[str, SleeveSignal],
    current_weights: tuple[float, ...],
    cov_h: tuple[tuple[float, ...], ...],
    *,
    fee_rate: float = 0.0013,
    l2_impact: float = 0.0020,
    risk_aversion: float = 2.0,
    max_weight: float = 0.30,
    cash_buffer: float = 0.05,
    holding_horizon_days: float = 20.0,
    s1_override: dict[str, float | None] | None = None,
    trade_weight_limits: tuple[float, ...] | None = None,
) -> tuple[float, ...]:
    """Solve canonical S1+S5 (DROP_S2) convex ADMM target weights for active symbols."""
    mu_gross: list[float] = []
    for sym in active_syms:
        sig = day_sigs[sym]
        s1_v = s1_override[sym] if (s1_override is not None and sym in s1_override) else sig.s1_trend
        mu_gross.append(s1_s5_gross_return(sig, holding_horizon_days, s1=s1_v))
    prob = OptimizationProblem(
        symbols=active_syms,
        expected_returns=tuple(mu_gross),
        current_weights=current_weights,
        covariance=cov_h,
        l1_fee_costs=(fee_rate,) * len(active_syms),
        l2_impact_costs=(l2_impact,) * len(active_syms),
        risk_aversion=risk_aversion,
        max_weight=max_weight,
        cash_buffer=cash_buffer,
        trade_weight_limits=trade_weight_limits,
    )
    return solve_convex_portfolio(prob).weights


def _jacobi_rotate(matrix, vectors, p, q):
    off = matrix[p][q]
    if abs(off) <= 1e-14:
        return
    tau = (matrix[q][q] - matrix[p][p]) / (2 * off)
    tangent = math.copysign(1.0, tau) / (abs(tau) + math.hypot(1.0, tau))
    cosine = 1 / math.sqrt(1 + tangent * tangent)
    sine = tangent * cosine
    matrix[p][p] -= tangent * off
    matrix[q][q] += tangent * off
    matrix[p][q] = matrix[q][p] = 0.0
    for k in range(len(matrix)):
        if k != p and k != q:
            x, y = matrix[k][p], matrix[k][q]
            matrix[k][p] = matrix[p][k] = cosine * x - sine * y
            matrix[k][q] = matrix[q][k] = sine * x + cosine * y
        x, y = vectors[k][p], vectors[k][q]
        vectors[k][p], vectors[k][q] = cosine * x - sine * y, sine * x + cosine * y


def _repair_correlation(correlation):
    """Clip eigenvalues of a small symmetric matrix with cyclic Jacobi rotations."""
    size = len(correlation)
    matrix = [row.copy() for row in correlation]
    vectors = [[float(i == j) for j in range(size)] for i in range(size)]
    pairs = [(i, j) for i in range(size) for j in range(i + 1, size)]
    for _ in range(64):
        if all(abs(matrix[i][j]) <= 1e-13 for i, j in pairs):
            break
        for i, j in pairs:
            _jacobi_rotate(matrix, vectors, i, j)
    else:
        raise ValueError("pairwise correlation eigensolver did not converge")
    eigenvalues = [max(matrix[i][i], 1e-9) for i in range(size)]
    return [[math.fsum(vectors[i][k] * eigenvalues[k] * vectors[j][k] for k in range(size))
             for j in range(size)] for i in range(size)]


def build_pairwise_horizon_cov(dated_returns, symbols, ts):
    """Shrink pairwise correlations, repair PSD, then restore marginal variances."""
    from .strategies.forward_signals import BASE_13_SYMBOLS

    series = []
    for symbol in symbols:
        dates, values = dated_returns[symbol]
        end = bisect_right(dates, ts)
        start = max(0, end - 60)
        series.append(dict(zip(dates[start:end], values[start:end], strict=True)))

    variances = [variance(list(history.values())) if len(history) >= 2 else math.nan for history in series]
    # A sparse listing inherits the largest observed variance, with a 1% daily volatility minimum.
    fallback = max([0.0001] + [v for v in variances if math.isfinite(v)])
    volatility = [math.sqrt(max(1e-6, v if math.isfinite(v) else fallback)) for v in variances]
    size = len(symbols)
    correlations = [[float(i == j) for j in range(size)] for i in range(size)]
    sparse = []
    crypto_correlations = []
    crypto = set(BASE_13_SYMBOLS) - {"XAUTUSDT"}
    for i, left in enumerate(series):
        for j, right in enumerate(series[:i]):
            shared = sorted(left.keys() & right.keys())
            crypto_pair = symbols[i] in crypto and symbols[j] in crypto
            if len(shared) < 10:
                if crypto_pair:
                    sparse.append((i, j))
                continue
            x = [left[t] for t in shared]
            y = [right[t] for t in shared]
            try:
                shrunk = 0.75 * correlation(x, y)
            except StatisticsError:  # A constant return series has no defined correlation.
                continue
            correlations[i][j] = correlations[j][i] = shrunk
            if crypto_pair:
                crypto_correlations.append(shrunk)

    prior = median(crypto_correlations) if crypto_correlations else 0.0
    for i, j in sparse:
        correlations[i][j] = correlations[j][i] = prior

    repaired = _repair_correlation(correlations)
    scale = [math.sqrt(repaired[i][i]) for i in range(size)]
    return tuple(tuple(repaired[i][j] / (scale[i] * scale[j]) * volatility[i] * volatility[j] * 20
                       for j in range(size)) for i in range(size))
