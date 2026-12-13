"""Family 5 — Defensive Macro, 4-Factor Risk, Depeg Stress & Offline TMN Borrow Stress (v5.1 §5.2, §11)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from math import fsum, hypot, isfinite, sqrt

from ..forecasts.proposals import SignalProvenance, TargetExposure
from ..model import BookTop
from ..promoted_strategies import cap_portfolio_metals
from ..tmn_carry import TmnBorrowTerms, TmnCarryResult, simulate_tmn_borrow_carry


@dataclass(frozen=True, slots=True)
class FactorRiskSpec:
    """Research factor exposures, residual variance and legacy uncertainty proxy."""

    instrument_id: str
    beta_market: float
    beta_fx_tmn: float
    beta_liquidity: float
    beta_metals: float
    idio_var: float
    beta_se: float = 0.15


@dataclass(frozen=True, slots=True)
class OfflineMarginResearchResult:
    """Strictly offline TMN isolated-margin borrow simulation summary (ZERO live margin authority)."""

    carry_result: TmnCarryResult
    leverage: Decimal
    worst_4h_move_999_pct: Decimal
    post_shock_equity_ratio: Decimal
    maintenance_margin_ratio: Decimal
    passes_2x_maintenance_survival: bool
    funded_authority: bool = False
    mark_based_maintenance_survival: bool = False
    executable_exit_complete: bool = False

    def __post_init__(self) -> None:
        if self.funded_authority is not False:
            raise ValueError("Offline margin research cannot grant funded authority")


def _center_returns(values):
    # Center around an observed value first: a constant series must remain
    # exactly zero rather than acquire variance from rounding its mean.
    origin = float(values[0])
    shifted = [float(value) - origin for value in values]
    mean = fsum(shifted) / len(shifted)
    return [value - mean for value in shifted]


def _joint_factor_coefficients(columns, target):
    """Solve the standardized ridge normal equations (at most four factors)."""
    n, size = len(target), len(columns)
    # A small fixed penalty on standardized loadings keeps collinear systems
    # invertible without favoring a factor merely because of its return scale.
    matrix = [[fsum(a * b for a, b in zip(left, right)) / n + (1e-6 if i == j else 0.0)
               for j, right in enumerate(columns)]
              + [fsum(a * b for a, b in zip(left, target)) / n]
              for i, left in enumerate(columns)]
    for i in range(size):
        for j in range(i + 1, size):
            multiplier = matrix[j][i] / matrix[i][i]
            for k in range(i, size + 1):
                matrix[j][k] -= multiplier * matrix[i][k]
    result = [0.0] * size
    for i in reversed(range(size)):
        result[i] = (matrix[i][-1] - fsum(matrix[i][j] * result[j]
                                         for j in range(i + 1, size))) / matrix[i][i]
    return result


def estimate_four_factor_loadings(
    asset_rets: list[float],
    market_rets: list[float],
    fx_rets: list[float],
    liq_rets: list[float],
    metals_rets: list[float],
    *,
    instrument_id: str,
) -> FactorRiskSpec:
    """Joint centered ridge fit on an explicitly aligned, finite return panel.

    This is a research estimate, not authenticated or independently qualified
    factor evidence. The caller must establish the common observation clock.
    The legacy beta_se field remains a sample-size proxy, not a fitted error bar.
    """
    n = len(asset_rets)
    panels = (asset_rets, market_rets, fx_rets, liq_rets, metals_rets)
    if any(len(panel) != n for panel in panels):
        raise ValueError("factor estimation requires aligned return panels of equal length")
    try:
        if any(not isfinite(value) for panel in panels for value in panel):
            raise ValueError("factor estimation requires finite returns")
    except (TypeError, OverflowError) as error:
        raise ValueError("factor estimation requires finite numeric returns") from error
    if n < 10:
        return FactorRiskSpec(instrument_id, 1.0, 0.0, 0.0, 0.0, 0.04, 0.50)

    try:
        target = _center_returns(asset_rets)
        factors = [_center_returns(panel) for panel in panels[1:]]
        scales = [hypot(*factor) / sqrt(n) for factor in factors]
        if not all(isfinite(scale) for scale in scales):
            raise ValueError("factor return scale is not finite")
        columns = [[value / scale for value in factor] if scale else [0.0] * n
                   for factor, scale in zip(factors, scales)]
        coefficients = _joint_factor_coefficients(columns, target)
        if not all(isfinite(value) for value in coefficients):
            raise ValueError("factor estimate is not finite")
        betas = [max(-3.0, min(3.0, value / scale)) if scale else 0.0
                 for value, scale in zip(coefficients, scales)]
        residuals = [value - fsum(beta * factor for beta, factor in zip(betas, row))
                     for value, row in zip(target, zip(*factors))]
        residuals = _center_returns(residuals)
        idio_var = fsum(value * value for value in residuals) / (n - 1)
    except (OverflowError, ZeroDivisionError) as error:
        raise ValueError("factor estimate exceeds the finite numeric range") from error
    if not isfinite(idio_var):
        raise ValueError("factor residual variance is not finite")
    return FactorRiskSpec(instrument_id, *betas, max(1e-6, idio_var), beta_se=1.0 / sqrt(n))


class DefensiveMacroController:
    """Computes dual-issuer metals hedge allocations and stablecoin depeg risk budgets."""

    def __init__(self, *, depeg_haircut: float = 0.03):
        self.depeg_haircut = max(0.0, depeg_haircut)

    def propose_defensive_targets(
        self,
        *,
        provenance: SignalProvenance,
        venue_id: str,
        account_id: str,
        desired_weights: dict[str, float],
        current_weights: dict[str, float],
        sellable_weights: dict[str, float] | None = None,
        leg_fee_rate: float = 0.0016,
        min_trade_weight: float = 0.005,
        stablecoin_depeg_active: bool = False,
    ) -> tuple[TargetExposure, ...]:
        adjusted = dict(desired_weights)
        if stablecoin_depeg_active:
            # Shift risk-off headroom modestly into dual-issuer tokenized metals during stablecoin depeg stress
            adjusted["XAUTUSDT"] = max(adjusted.get("XAUTUSDT", 0.0), 0.12)
            adjusted["PAXGUSDT"] = max(adjusted.get("PAXGUSDT", 0.0), 0.08)
        capped = cap_portfolio_metals(
            adjusted,
            current_weights,
            fee_rate=leg_fee_rate,
            min_trade_weight=min_trade_weight,
            sellable=sellable_weights,
        )
        out: list[TargetExposure] = []
        for sym in sorted(capped):
            w = Decimal(str(round(max(0.0, capped[sym]), 6)))
            iid = f"{venue_id}:{sym}"
            out.append(
                TargetExposure(
                    provenance=provenance,
                    venue_id=venue_id,
                    account_id=account_id,
                    instrument_id=iid,
                    target_weight=w,
                    no_trade_band_width=Decimal("0.032"),
                    urgency="NORMAL",
                    allow_buffer_edge=True,
                    uncertainty_radius_bps=Decimal("35"),
                )
            )
        return tuple(out)


def evaluate_tmn_borrow_stress(
    *,
    terms: TmnBorrowTerms,
    books: list[BookTop],
    worst_4h_move_999_pct: Decimal = Decimal("0.18"),
    evaluated_at: datetime | None = None,
) -> OfflineMarginResearchResult:
    """Evaluate offline isolated-margin carry vs ADR 0009's 99.9th-pct 4h adverse shock survival."""
    _ = evaluated_at
    if worst_4h_move_999_pct <= 0 or worst_4h_move_999_pct >= 1:
        raise ValueError("99.9th percentile 4h move must lie strictly inside (0, 1)")
    carry = simulate_tmn_borrow_carry(terms, books)
    # After a k% adverse price drop on initial notional L*C, remaining equity / remaining position value:
    lev = terms.leverage
    equity_after = Decimal(1) - lev * worst_4h_move_999_pct
    value_after = lev * (Decimal(1) - worst_4h_move_999_pct)
    post_ratio = Decimal("-1") if value_after <= 0 else equity_after / value_after
    marked_survival = post_ratio >= Decimal(2) * terms.liquidation_margin_ratio
    complete_exit = carry.liquidation_status == "FULL" and carry.remaining_debt_tmn == 0
    passes = carry.exit_reason != "LIQUIDATED" and marked_survival and complete_exit
    return OfflineMarginResearchResult(
        carry_result=carry,
        leverage=lev,
        worst_4h_move_999_pct=worst_4h_move_999_pct,
        post_shock_equity_ratio=post_ratio,
        maintenance_margin_ratio=terms.liquidation_margin_ratio,
        passes_2x_maintenance_survival=passes,
        funded_authority=False,
        mark_based_maintenance_survival=marked_survival,
        executable_exit_complete=complete_exit,
    )
