"""Family 5 — Defensive Macro, 4-Factor Risk, Depeg Stress & Offline TMN Borrow Stress (v5.1 §5.2, §11)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ..forecasts.proposals import SignalProvenance, TargetExposure
from ..model import BookTop
from ..promoted_strategies import cap_portfolio_metals
from ..tmn_carry import TmnBorrowTerms, TmnCarryResult, simulate_tmn_borrow_carry


@dataclass(frozen=True, slots=True)
class FactorRiskSpec:
    """Effective-dated 4-factor exposures + estimation-error variance."""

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


def estimate_four_factor_loadings(
    asset_rets: list[float],
    market_rets: list[float],
    fx_rets: list[float],
    liq_rets: list[float],
    metals_rets: list[float],
    *,
    instrument_id: str,
) -> FactorRiskSpec:
    """Closed-form single-factor-at-a-time shrunk projection (pure Python, zero numpy)."""
    n = min(len(asset_rets), len(market_rets), len(fx_rets), len(liq_rets), len(metals_rets))
    if n < 10:
        return FactorRiskSpec(instrument_id, 1.0, 0.0, 0.0, 0.0, 0.04, 0.50)

    def _beta(f: list[float]) -> float:
        mf = sum(f[:n]) / n
        ma = sum(asset_rets[:n]) / n
        var = sum((f[i] - mf) ** 2 for i in range(n))
        if var <= 1e-12:
            return 0.0
        cov = sum((f[i] - mf) * (asset_rets[i] - ma) for i in range(n))
        return max(-3.0, min(3.0, cov / var))

    bm = _beta(market_rets)
    bfx = _beta(fx_rets)
    bl = _beta(liq_rets)
    bg = _beta(metals_rets)
    resids = [
        asset_rets[i] - (bm * market_rets[i] + bfx * fx_rets[i] + bl * liq_rets[i] + bg * metals_rets[i])
        for i in range(n)
    ]
    mres = sum(resids) / n
    idio_var = max(1e-6, sum((r - mres) ** 2 for r in resids) / max(1, n - 1))
    return FactorRiskSpec(instrument_id, bm, bfx, bl, bg, idio_var, beta_se=1.0 / max(1.0, n**0.5))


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
