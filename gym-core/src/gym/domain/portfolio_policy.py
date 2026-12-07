"""Exact, causal paper allocation targets and entry-blocking loss latches."""
import itertools
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from math import isfinite
from operator import mul

from .covariance_models import (
    build_dated_returns_index,
    build_shrunk_horizon_cov,
    extract_daily_breadth,
    ledoit_wolf_constant_correlation,
    solve_s1_s5_admm_weights,
)
from .hrp import hierarchical_risk_parity
from .market_models import decimal
from .model import TEHRAN
from .strategies.forward_signals import BASE_13_SYMBOLS
from .strategy_sleeves import compute_slow_sleeves
from .timeframe_panel import BarPoint
from .volatility import parkinson_ewma


class _Status(Exception):
    """An allocation that cannot be READY yet; args[0] is the published status."""

class PortfolioPolicy:
    def __init__(self, value, symbols):
        """Validate a bounded, paper-only allocation policy and risk limits."""
        defaults = {"method": "equal", "lookback": 20, "rebalance_seconds": 60, "max_weight": "1",
                    "cash_buffer": "0", "correlation_limit": None, "correlation_cap": "1",
                    "max_drawdown": None, "daily_loss_limit": None, "rebalance": False, "rebalance_threshold": "0.01"}
        if type(value) is not dict or value.keys() - defaults.keys() - {"volatility_model", "covariance_shrinkage", "portfolio_volatility_target", "usdt_fx_risk", "expected_shortfall_limit", "cost_aware_rebalance"}:
            raise ValueError("invalid portfolio policy fields")
        self.description = {**defaults, **value}
        self.symbols = symbols
        self.cost_aware_rebalance = self.description.get("cost_aware_rebalance", False)
        if type(self.cost_aware_rebalance) is not bool or (self.cost_aware_rebalance and
                                                           self.description["rebalance"] is not True):
            raise ValueError("cost_aware_rebalance requires true rebalancing and a boolean flag")
        self.expected_shortfall_limit = (
            decimal(value["expected_shortfall_limit"], "expected_shortfall_limit", positive=True)
            if "expected_shortfall_limit" in value else None)
        if (self.expected_shortfall_limit is not None
                and (self.expected_shortfall_limit > 1 or type(self.description["lookback"]) is not int
                     or self.description["lookback"] < 20 or self.description["rebalance"] is not True)):
            raise ValueError("expected shortfall requires limit <= 1, lookback >= 20 and rebalancing")
        self.usdt_fx_risk = self.description.get("usdt_fx_risk", False)
        if type(self.usdt_fx_risk) is not bool:
            raise ValueError("usdt_fx_risk must be boolean")
        self.portfolio_volatility_target = (decimal(value["portfolio_volatility_target"], "portfolio_volatility_target", positive=True)
                                            if "portfolio_volatility_target" in value else None)
        if self.portfolio_volatility_target is not None and self.portfolio_volatility_target > 1:
            raise ValueError("portfolio_volatility_target exceeds one per closed bar")
        self.volatility_model = self.description.get("volatility_model", "close-std")
        self.covariance_shrinkage = self.description.get("covariance_shrinkage", "none")
        if self.covariance_shrinkage not in ("none", "ledoit-wolf-constant-correlation"):
            raise ValueError("unsupported covariance shrinkage model")
        if self.volatility_model not in ("close-std", "parkinson-ewma"):
            raise ValueError("unsupported portfolio volatility model")
        if type(self.description["rebalance"]) is not bool:
            raise ValueError("rebalance must be boolean")
        if self.description["method"] not in ("equal", "inverse-volatility", "risk-parity", "hierarchical-risk-parity"):
            raise ValueError("invalid portfolio weighting method")
        if self.description["method"] == "hierarchical-risk-parity" and len(symbols) > 100:
            raise ValueError("HRP target allocator supports at most 100 markets")
        for key, low, high in (("lookback", 3, 500), ("rebalance_seconds", 60, 604800)):
            if type(self.description[key]) is not int or not low <= self.description[key] <= high:
                raise ValueError(f"invalid portfolio {key}")
        if (self.description["method"] != "equal" or self.description["correlation_limit"] is not None or self.portfolio_volatility_target is not None or self.usdt_fx_risk
            or self.expected_shortfall_limit is not None) and len(symbols) ** 2 * self.description["lookback"] > 1000000:
            raise ValueError("covariance calculation budget exceeded; reduce lookback or use equal weights without correlation grouping")
        self.rates = {}
        for key in ("max_weight", "cash_buffer", "correlation_limit", "correlation_cap", "max_drawdown", "daily_loss_limit", "rebalance_threshold"):
            raw = self.description[key]
            if raw is not None:
                number = decimal(raw, key)
                if (number > 1 or (number == 1 and key not in ("max_weight", "correlation_cap"))
                        or (not number and key not in ("cash_buffer", "correlation_limit", "rebalance_threshold"))):
                    raise ValueError(f"invalid portfolio {key}")
                self.rates[key] = number
        self.peak = self.daily_start = self.day = self.previous_at = None
        self.drawdown_latched = self.daily_latched = False

    def observe(self, at, equity):
        """Update local drawdown and Tehran trading-day loss latches."""
        if at.tzinfo is None or not equity.is_finite() or equity < 0 or self.previous_at and at < self.previous_at:
            raise ValueError("portfolio risk requires chronological finite equity observations")
        self.previous_at = at
        day = at.astimezone(TEHRAN).date()
        if day != self.day:
            self.day, self.daily_start, self.daily_latched = day, equity, False
        self.peak = equity if self.peak is None else max(self.peak, equity)
        if self.rates.get("max_drawdown") is not None and self.peak > 0:
            self.drawdown_latched |= (self.peak - equity) / self.peak >= self.rates["max_drawdown"]
        if self.rates.get("daily_loss_limit") is not None and self.daily_start > 0:
            self.daily_latched |= (self.daily_start - equity) / self.daily_start >= self.rates["daily_loss_limit"]
        return "DRAWDOWN" if self.drawdown_latched else "DAILY_LOSS" if self.daily_latched else None

    def weights(self, observations):
        """Produce a causal target allocation with optional shrinkage receipts."""
        n, count = len(self.symbols), self.description["lookback"]
        zero = {s: "0" for s in self.symbols}
        result = {"status": "READY", "weights": zero, "risk_contribution_error": None}
        if self.usdt_fx_risk:
            result["risk_currency"] = "USDT"
            result["risk_price_basis"] = "TMN closed price divided by prior qualified USDT/TMN midpoint"
        need_history = (self.description["method"] != "equal" or self.description["correlation_limit"] is not None
                        or self.portfolio_volatility_target is not None or self.usdt_fx_risk
                        or self.expected_shortfall_limit is not None)
        with localcontext() as context:
            context.prec = 60
            try:
                returns = covariance = shrinkage = None
                if need_history:
                    returns, covariance, shrinkage = self._history(observations, result, n, count)
                weights = self._base_weights(covariance, result, n)
                weights = self._capped(weights, covariance, n)
                if self.portfolio_volatility_target is not None:
                    weights = self._volatility_scaled(weights, covariance, result, n)
                if self.expected_shortfall_limit is not None:
                    weights = self._shortfall_scaled(weights, returns, result, n, count)
            except _Status as status:
                return {**result, "status": status.args[0]}
            self._publish(weights, covariance, result, n)
            if shrinkage is not None:
                self._shrinkage_receipt(observations, shrinkage, result)
            return result

    def _history(self, observations, result, n, count):
        """Aligned prior returns, their covariance and optional shrinkage; raises _Status when not ready."""
        covariance = shrinkage = None
        series = [observations.get(s, [])[-(count + 1):] for s in self.symbols]
        if (any(len(row) < count + 1 for row in series)
                or any([item[0] for item in row] != [item[0] for item in series[0]]
                       for row in series[1:])):
            raise _Status("WARMING_UP")
        if any(any(not item[1].is_finite() or item[1] <= 0 for item in row) for row in series):
            raise ValueError("allocation requires positive finite closed prices")
        if any(b[0] <= a[0] for a, b in zip(series[0], series[0][1:])):
            raise ValueError("allocation prices must be chronological")
        if len({b[0] - a[0] for a, b in itertools.pairwise(series[0])}) != 1:
            raise _Status("GAPPED_HISTORY")
        returns = [[b[1] / a[1] - 1 for a, b in itertools.pairwise(row)] for row in series]
        means = [sum(row) / count for row in returns]
        centered = [[value - mean for value in row] for row, mean in zip(returns, means)]
        covariance = [[Decimal(0)] * n for _ in range(n)]
        for i in range(n):
            for j in range(i + 1):
                covariance[i][j] = covariance[j][i] = sum(map(mul, centered[i], centered[j])) / (count - 1)
        if any(covariance[i][i] <= 0 for i in range(n)):
            raise _Status("ZERO_VARIANCE")
        if self.covariance_shrinkage != "none":
            shrinkage = ledoit_wolf_constant_correlation(list(zip(*returns)))
            covariance = shrinkage["covariance"]
        if self.volatility_model == "parkinson-ewma":
            if any(any(len(item) != 4 for item in row) for row in series):
                raise _Status("WARMING_UP")
            # Preserve observed co-movement while using the shared bar
            # volatility scale for every paper allocation target.
            sigma = [parkinson_ewma([(item[2], item[3]) for item in row[1:]])
                     for row in series]
            if any(value is None or value <= 0 for value in sigma):
                raise _Status("ZERO_VARIANCE")
            raw_stdev = [covariance[i][i].sqrt() for i in range(n)]
            covariance = [[covariance[i][j] * sigma[i] * sigma[j]
                           / (raw_stdev[i] * raw_stdev[j]) for j in range(n)]
                          for i in range(n)]
            if self.description["method"] == "hierarchical-risk-parity":
                # Decimal multiplication order may differ at the last
                # digit. Mirror exactly before HRP symmetry checks.
                for i in range(n):
                    for j in range(i):
                        covariance[j][i] = covariance[i][j]
            result["volatility_model"] = "parkinson-ewma/1"
        return returns, covariance, shrinkage

    def _base_weights(self, covariance, result, n):
        """Equal, inverse-volatility, hierarchical or risk-parity weights before caps."""
        weights = [Decimal(1) / n] * n
        if self.description["method"] == "hierarchical-risk-parity":
            try:
                weights, order = hierarchical_risk_parity(covariance)
            except ValueError:
                raise _Status("DEGENERATE_COVARIANCE") from None
            result["hierarchical_risk_parity"] = {
                "method": "single-linkage-inverse-variance-bisect/1",
                "leaf_order": [self.symbols[i] for i in order],
                "basis": "prior aligned closed-bar covariance, paper target weights only"}
        elif self.description["method"] != "equal":
            weights = [1 / covariance[i][i].sqrt() for i in range(n)]
        if self.description["method"] == "risk-parity":
            for _ in range(100):
                for i in range(n):
                    a = covariance[i][i]
                    b = sum(covariance[i][j] * weights[j] for j in range(n) if j != i)
                    weights[i] = (-b + (b * b + 4 * a / n).sqrt()) / (2 * a)
                contributions = [weights[i] * sum(covariance[i][j] * weights[j] for j in range(n)) for i in range(n)]
                total_risk = sum(contributions)
                if total_risk <= 0:
                    raise _Status("DEGENERATE_COVARIANCE")
                error = max(abs(value / total_risk - Decimal(1) / n) for value in contributions)
                if error <= Decimal("0.0001"):
                    break
            else:
                raise _Status("NO_CONVERGENCE")
            result["risk_contribution_error"] = str(error)
        return weights

    def _capped(self, weights, covariance, n):
        """Cash buffer, per-market maximum and correlated-group caps."""
        total = sum(weights)
        weights = [min(self.rates["max_weight"], value / total * (1 - self.rates["cash_buffer"])) for value in weights]
        if self.description["correlation_limit"] is not None:
            groups = [{i} for i in range(n)]
            for i in range(n):
                for j in range(i):
                    corr = covariance[i][j] / (covariance[i][i] * covariance[j][j]).sqrt()
                    if corr >= self.rates["correlation_limit"]:
                        joined = groups[i] | groups[j]
                        for k in joined:
                            groups[k] = joined
            for group in {frozenset(group) for group in groups}:
                total = sum(weights[i] for i in group)
                if total > self.rates["correlation_cap"]:
                    for i in group:
                        weights[i] *= self.rates["correlation_cap"] / total
        return weights

    def _volatility_scaled(self, weights, covariance, result, n):
        """Scale down (never up) to the per-bar portfolio volatility target."""
        # The policy's target is a per-closed-bar standard deviation.
        # This never leverages or reallocates spare cash to hit an
        # unreachable target; every factor uses strictly prior bars.
        variance = sum((weights[i] * covariance[i][j] * weights[j]
                        for i in range(n) for j in range(n)), Decimal(0))
        if variance <= 0:
            raise _Status("DEGENERATE_COVARIANCE")
        before = variance.sqrt()
        scale = min(Decimal(1), self.portfolio_volatility_target / before)
        weights = [weight * scale for weight in weights]
        projected = sum((weights[i] * covariance[i][j] * weights[j]
                         for i in range(n) for j in range(n)), Decimal(0)).sqrt()
        result["portfolio_volatility"] = {
            "model": "joint-prior-covariance/1",
            "unit": "standard-deviation-per-closed-bar",
            "target_per_bar": str(self.portfolio_volatility_target),
            "unscaled_per_bar": str(+before), "scale": str(+scale),
            "projected_per_bar": str(+projected),
            "leverage_allowed": False}
        return weights

    def _shortfall_scaled(self, weights, returns, result, n, count):
        """Scale down (never up) to the historical expected-shortfall limit."""
        # Historical constant-target stress uses only completed returns
        # strictly before the target event; a future bar never enters
        # its own cap estimate. Downscaling never adds leverage.
        losses = sorted((-sum((weights[i] * returns[i][k] for i in range(n)), Decimal(0))
                         for k in range(count)), reverse=True)
        worst = max(1, (count + 19) // 20)
        unscaled = max(Decimal(0), sum(losses[:worst], Decimal(0)) / worst)
        scale = (min(Decimal(1), self.expected_shortfall_limit / unscaled)
                 if unscaled > 0 else Decimal(1))
        # Always round down: the published scale cannot exceed the
        # modeled ES bound through finite-precision division.
        scale = scale.quantize(Decimal("0.000000000001"), rounding=ROUND_DOWN)
        weights = [weight * scale for weight in weights]
        result["expected_shortfall"] = {
            "model": "historical-constant-target-es95/1",
            "confidence": "0.95",
            "history": count,
            "worst_observations": worst,
            "unit": "loss-fraction-per-closed-bar",
            "limit_per_bar": str(self.expected_shortfall_limit),
            "unscaled_per_bar": str(+unscaled),
            "scale": str(+scale),
            "scaled_per_bar": str(+(unscaled * scale)),
            "stress_losses_per_bar": [str(+value) for value in losses[:min(5, len(losses))]],
            "realized_stress_replay": False,
            "scope": "Prior correlated bar returns with frozen current target weights, not executed margin or forced liquidation"}
        return weights

    def _publish(self, weights, covariance, result, n):
        """Rounded published weights and, for risk parity, the realised risk contributions."""
        result["weights"] = {s: str(value.quantize(Decimal("0.000000000001"), rounding=ROUND_DOWN)) for s, value in zip(self.symbols, weights)}
        if self.description["method"] == "risk-parity":
            actual = [Decimal(result["weights"][s]) for s in self.symbols]
            contributions = [actual[i] * sum(covariance[i][j] * actual[j] for j in range(n)) for i in range(n)]
            total_risk = sum(contributions)
            result["risk_contribution_error"] = str(max(abs(value / total_risk - Decimal(1) / n) for value in contributions)) if total_risk > 0 else None
            result["risk_basis"] = "Realized target risk contributions after weight/correlation caps and rounding; constraints can prevent equal risk."

    def _shrinkage_receipt(self, observations, shrinkage, result):
        """Compare shrunk targets with the unshrunk baseline on the same bars."""
        # Compare consecutive target *weights* under the same bars/limits.
        # This is not execution turnover; realized fills may differ.
        baseline = PortfolioPolicy(
            {k: v for k, v in self.description.items() if k != "covariance_shrinkage"},
            self.symbols).weights(observations)
        def turnover(previous, current):
            """Measure half-L1 change in successive allocation targets."""
            if previous is None:
                return None
            return str(sum((abs(Decimal(current[s]) - Decimal(previous[s]))
                            for s in self.symbols), Decimal(0)) / 2)

        raw = baseline["weights"] if baseline["status"] == "READY" else None
        chosen = result["weights"]
        result["covariance_shrinkage"] = {
            "method": "ledoit-wolf-constant-correlation/1",
            "target": "constant-correlation",
            "intensity": str(shrinkage["intensity"]),
            "raw_status": baseline["status"],
            "turnover_raw": (turnover(getattr(self, "_last_raw_weights", None), raw)
                             if raw is not None else None),
            "turnover_shrunk": turnover(getattr(self, "_last_shrunk_weights", None), chosen),
            "turnover_basis": "half L1 change of successive target weights, not executed fills"}
        self._last_raw_weights, self._last_shrunk_weights = raw, chosen


def conditional_gold_targets(panel, proposals, max_gross):
    """Allocate one fifth of the risk budget to gold on confirmed defensive dates."""
    gold = "XAUTUSDT"
    crypto = [symbol for symbol in BASE_13_SYMBOLS if symbol != gold]
    bars = {symbol: {bar.ts_start: bar for bar in series} for symbol, series in panel.items()}
    adjusted = {}
    active = set()
    for ts, weights in proposals.items():
        momentum = {}
        for symbol, series in bars.items():
            last = series.get(ts - timedelta(days=1))
            first = series.get(ts - timedelta(days=22))
            if not all(bar and bar.clock_complete and bar.ts_avail <= ts
                       and isfinite(bar.close) and bar.close > 0 for bar in (first, last)):
                continue
            momentum[symbol] = last.close / first.close - 1
        observed = [momentum[s] for s in crypto if s in momentum]
        if len(observed) >= 10 and sum(v > 0 for v in observed) < len(observed) / 2:
            target = {symbol: weight * 0.8 for symbol, weight in weights.items()}
            target[gold] = min(0.30, weights.get(gold, 0.0) + (0.2 * max_gross if momentum.get(gold, 0) > 0 else 0.0),
                               max(0.0, max_gross - sum(v for s, v in target.items() if s != gold)))
            adjusted[ts] = target
            active.add(ts)
        else:
            adjusted[ts] = weights
    return adjusted, active


def build_target_provider(panel, timestamps, policy, *, trade_limits=None):
    """Freeze daily features and return the closed-loop portfolio target function."""
    from .covariance_models import (
        build_dated_returns_index,
        build_pairwise_horizon_cov,
        solve_s1_s5_admm_weights,
    )
    from .strategy_sleeves import compute_slow_sleeves

    signals = compute_slow_sleeves(panel, BASE_13_SYMBOLS)
    returns = build_dated_returns_index(panel, BASE_13_SYMBOLS)
    defensive, weak_dates = conditional_gold_targets(
        panel, dict.fromkeys(timestamps, {}), policy.max_gross_weight
    )

    def propose(ts, current):
        day = dict(signals[ts])
        names = tuple(s for s in BASE_13_SYMBOLS if s in day)
        caps = trade_limits(ts, names) if trade_limits else None
        weights = solve_s1_s5_admm_weights(
            names, day, tuple(current[s] for s in names),
            build_pairwise_horizon_cov(returns, names, ts),
            fee_rate=policy.leg_fee_rate * (policy.opt_horizon_days / policy.expected_hold_days), cash_buffer=1 - policy.max_gross_weight,
            **({"trade_weight_limits": caps} if caps is not None else {}),
        )
        target = dict(zip(names, weights, strict=True))
        if ts in weak_dates:
            crypto = {s: w * 0.8 for s, w in target.items() if s != "XAUTUSDT"}
            crypto["XAUTUSDT"] = min(
                0.30, target.get("XAUTUSDT", 0) + defensive[ts].get("XAUTUSDT", 0),
                max(0, policy.max_gross_weight - sum(crypto.values())),
            )
            return crypto
        return target

    return propose


def reference_allocation(propose, cutoff, current, policy, min_trade_weight, limits=None):
    """Resolve the reference forecast against holdings and apply the canonical risk policy."""
    from .promoted_strategies import apply_portfolio_band

    banded = apply_portfolio_band(propose(cutoff, current), current, policy, min_trade_weight)
    # B3: both callers now terminate at the same verification. A book outside its limits is resized
    # deterministically or abstained, so a rejected quantity can never become an order.
    book = verify_combined_book(banded, limits or book_limits(policy))
    return dict(book.weights) if book.accepted else {}


def build_frozen_slow_targets(
    panel_1d: dict[str, list[BarPoint]],
) -> tuple[dict[datetime, dict[str, float]], dict[str, float], dict[datetime, dict[str, float]]]:
    """Compute frozen canonical S1+S5 ADMM daily targets, daily breadth, and causal S1 acceleration."""
    sigs_1d = compute_slow_sleeves(panel_1d, BASE_13_SYMBOLS)
    breadth = extract_daily_breadth(sigs_1d)
    dated_rets = build_dated_returns_index(panel_1d, BASE_13_SYMBOLS)
    targets: dict[datetime, dict[str, float]] = {}
    accel_by_ts: dict[datetime, dict[str, float]] = {}
    prev_w: dict[str, float] = {}
    prev_s1: dict[str, float] = {}

    for ts in sorted(sigs_1d):
        day_sigs = sigs_1d[ts]
        active = tuple(s for s in BASE_13_SYMBOLS if s in day_sigs)
        if not active:
            continue
        cur_w = tuple(prev_w.get(s, 0.0) for s in active)
        cov_h = build_shrunk_horizon_cov(dated_rets, active, ts)
        sol = solve_s1_s5_admm_weights(active, day_sigs, cur_w, cov_h)
        t_map = {s: w for s, w in zip(active, sol, strict=True) if w > 1e-6}
        targets[ts] = t_map
        prev_w = dict(t_map)
        acc: dict[str, float] = {}
        for s in active:
            s1_now = day_sigs[s].s1_trend or 0.0
            acc[s] = s1_now - prev_s1.get(s, s1_now)
            prev_s1[s] = s1_now
        accel_by_ts[ts] = acc
    return targets, breadth, accel_by_ts


# --- B3: one deterministic verification for the combined slow+fast book -------------------------
#
# The solver applies per-asset, gross and related-asset caps to the *slow* book. The slow/fast blend
# happened afterwards, so a book whose two halves each respected a cap could still breach one once
# combined. This is the single place that re-checks the combined book before any order is formed.

RESIZE_PER_ASSET = "PER_ASSET_CAP"
RESIZE_GROSS = "GROSS_CAP"
RESIZE_GROUP = "GROUP_CAP"
ABSTAIN_INFEASIBLE = "COMBINED_BOOK_INFEASIBLE"
ABSTAIN_INVALID_WEIGHT = "INVALID_WEIGHT"


@dataclass(frozen=True, slots=True)
class BookLimits:
    """Hard limits the combined book must satisfy before any order is formed."""

    max_weight: float = 0.40
    max_gross: float = 0.95
    cash_buffer: float = 0.05
    dust: float = 0.0005
    weight_decimals: int = 4
    group_caps: Mapping[str, tuple[tuple[str, ...], float]] | None = None

    def __post_init__(self):
        for name in ("max_weight", "max_gross", "cash_buffer", "dust"):
            value = getattr(self, name)
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite nonnegative limit")
        if self.max_weight <= 0 or self.max_gross <= 0:
            raise ValueError("a positive per-asset and gross limit is required")
        if self.max_gross + self.cash_buffer > 1.0 + 1e-12:
            raise ValueError("the gross limit leaves less cash than the declared buffer")
        if type(self.weight_decimals) is not int or not 0 <= self.weight_decimals <= 12:
            raise ValueError("weight_decimals must be a small nonnegative integer")
        if self.group_caps is not None:
            for name, spec in self.group_caps.items():
                members, cap = spec
                if not name or not members or not isfinite(cap) or cap <= 0:
                    raise ValueError(f"invalid group cap {name!r}")

    @property
    def tolerance(self) -> float:
        return 10.0 ** -self.weight_decimals


@dataclass(frozen=True, slots=True)
class CombinedBook:
    """The verified book: inside its limits, deterministically resized, or abstained."""

    weights: Mapping[str, float]
    gross: float
    cash_weight: float
    resize_reasons: tuple[str, ...]
    abstain_reason: str | None

    @property
    def accepted(self) -> bool:
        return self.abstain_reason is None


def verify_combined_book(weights: Mapping[str, float], limits: BookLimits) -> CombinedBook:
    """Cap, scale and re-check the combined book once, deterministically.

    For a book already inside its limits this reproduces the historical blend exactly — per-asset cap,
    dust removal, fixed-decimal rounding, then a single gross rescale — and adds the related-asset
    caps the solver applied internally but the blend did not. Every resized book reports why.
    """
    quantum = limits.tolerance
    reasons: list[str] = []
    sized: dict[str, float] = {}
    for symbol in sorted(weights):
        raw = float(weights[symbol])
        if not isfinite(raw):
            return CombinedBook({}, 0.0, 1.0, tuple(reasons), ABSTAIN_INVALID_WEIGHT)
        if raw <= limits.dust:
            continue
        capped = min(limits.max_weight, raw)
        if capped < raw - quantum:
            reasons.append(RESIZE_PER_ASSET)
        sized[symbol] = round(capped, limits.weight_decimals)

    gross = sum(sized.values())
    if gross > limits.max_gross:
        scale = limits.max_gross / gross
        sized = {symbol: round(value * scale, limits.weight_decimals) for symbol, value in sized.items()}
        gross = sum(sized.values())
        reasons.append(RESIZE_GROSS)

    for name in sorted(limits.group_caps or {}):
        members, cap = limits.group_caps[name]
        group_gross = sum(sized.get(symbol, 0.0) for symbol in members)
        if group_gross <= cap + quantum:
            continue
        share = cap / group_gross
        for symbol in members:
            if symbol in sized:
                sized[symbol] = round(sized[symbol] * share, limits.weight_decimals)
        reasons.append(f"{RESIZE_GROUP}:{name}")

    gross = sum(sized.values())
    cash = 1.0 - gross
    abstain = ABSTAIN_INFEASIBLE if (gross > limits.max_gross + quantum
                                     or cash + quantum < limits.cash_buffer) else None
    return CombinedBook(dict(sorted(sized.items())), gross, max(0.0, cash),
                        tuple(dict.fromkeys(reasons)), abstain)


def book_limits(policy, *, max_weight: float | None = None, weight_decimals: int = 6) -> BookLimits:
    """Translate a reference policy's declared limits into the verifier's contract.

    The per-asset ceiling defaults to the gross limit, so no cap is invented that the policy never
    declared. ``weight_decimals`` defaults to 6 to preserve the reference band's existing precision;
    callers that want the journal's 4-decimal book pass it explicitly.
    """
    gross = float(policy.max_gross_weight)
    declared = getattr(policy, "max_weight", None)
    ceiling = max_weight if max_weight is not None else (declared if declared is not None else gross)
    return BookLimits(
        max_weight=float(ceiling),
        max_gross=gross,
        cash_buffer=max(0.0, 1.0 - gross),
        weight_decimals=weight_decimals,
    )
