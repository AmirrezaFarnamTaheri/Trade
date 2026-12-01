//! Gated Stage I (WS8B) Isolated Margin Custody & ADR 0009 Liquidation Watchdog.
//! Explicitly initialized DISARMED / DISABLED (`MARGIN_AUTHORITY_ENABLED = false`).

use serde::{Deserialize, Serialize};

/// Hard compile-time custody gate: must remain false until Stage H Spot is certified
/// and explicit owner sign-off enables isolated short/hedge margin on a host.
pub const MARGIN_AUTHORITY_ENABLED: bool = false;

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct IrrQuanta(pub u64);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct SignedIrrDelta(pub i128);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct TmnQuanta(pub u64);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct SignedTmnDelta(pub i128);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct UsdtQuanta(pub u64);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct SignedUsdtDelta(pub i128);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MarginError {
    Overflow,
    AuthorityDisabled,
    StageHNotCertified,
    OwnerNotAuthorized,
    NonExactTmnConversion,
    BorrowCapExceeded,
    Adr0009ShockBufferInsufficient,
}

/// Explicit checked 10x conversion (1 TMN == 10 IRR), never aliasing the units.
pub fn tmn_to_irr(tmn: TmnQuanta) -> Result<IrrQuanta, MarginError> {
    tmn.0
        .checked_mul(10)
        .map(IrrQuanta)
        .ok_or(MarginError::Overflow)
}

pub fn irr_to_tmn_exact(irr: IrrQuanta) -> Result<TmnQuanta, MarginError> {
    if !irr.0.is_multiple_of(10) {
        return Err(MarginError::NonExactTmnConversion);
    }
    Ok(TmnQuanta(irr.0 / 10))
}

impl UsdtQuanta {
    pub fn checked_add(self, rhs: Self) -> Result<Self, MarginError> {
        self.0
            .checked_add(rhs.0)
            .map(Self)
            .ok_or(MarginError::Overflow)
    }

    pub fn signed(self) -> SignedUsdtDelta {
        SignedUsdtDelta(i128::from(self.0))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct LiabilityLedger {
    pub principal_usdt: UsdtQuanta,
    pub accrued_interest_usdt: UsdtQuanta,
    pub borrow_cap_usdt: UsdtQuanta,
}

impl LiabilityLedger {
    pub fn total_debt(&self) -> Result<UsdtQuanta, MarginError> {
        self.principal_usdt.checked_add(self.accrued_interest_usdt)
    }

    pub fn accrue_hourly_interest(
        &mut self,
        annual_rate_bps: u32,
        hours: u32,
    ) -> Result<UsdtQuanta, MarginError> {
        let base = u128::from(self.principal_usdt.0);
        // ceil division so small borrow accrued interest never rounds down to zero unfairly
        let numerator = base
            .checked_mul(u128::from(annual_rate_bps))
            .and_then(|v| v.checked_mul(u128::from(hours)))
            .ok_or(MarginError::Overflow)?;
        let denom = 10_000_u128 * 8_760_u128;
        let interest = numerator.div_ceil(denom);
        let add_q = u64::try_from(interest).map_err(|_| MarginError::Overflow)?;
        self.accrued_interest_usdt = self.accrued_interest_usdt.checked_add(UsdtQuanta(add_q))?;
        self.total_debt()
    }

    pub fn apply_repayment(&mut self, pay: UsdtQuanta) -> Result<UsdtQuanta, MarginError> {
        let pay_interest = pay.0.min(self.accrued_interest_usdt.0);
        self.accrued_interest_usdt.0 -= pay_interest;
        let rem = pay.0 - pay_interest;
        let pay_principal = rem.min(self.principal_usdt.0);
        self.principal_usdt.0 -= pay_principal;
        self.total_debt()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct MarginAccount {
    pub isolated_collateral_usdt: UsdtQuanta,
    pub short_notional_usdt: UsdtQuanta,
    pub liabilities: LiabilityLedger,
    pub maintenance_ratio_bps: u32,
    pub shock_999_4h_move_bps: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct MarginStressScenario {
    pub adverse_move_bps: u32,
    pub usdt_tmn_depeg_bps: i32,
    pub borrow_spike_bps: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum MarginLiquidationStep {
    Healthy,
    CancelOpenEntriesPending,
    ReduceOnlyClosePending,
    ClosedReconcileVerify,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct MarginWatchdogDecision {
    pub adr0009_required_buffer_bps: u32,
    pub stressed_equity_usdt: SignedUsdtDelta,
    pub deficit_usdt: UsdtQuanta,
    pub triggered: bool,
    pub step: MarginLiquidationStep,
}

/// Evaluate ADR 0009: maintenance & recovery floor >= max(maintenance, 2 * 99.9th 4h shock).
pub fn evaluate_margin_watchdog(
    account: &MarginAccount,
    stress: MarginStressScenario,
) -> Result<MarginWatchdogDecision, MarginError> {
    let two_x_shock = account
        .shock_999_4h_move_bps
        .checked_mul(2)
        .ok_or(MarginError::Overflow)?;
    let adr0009_floor_bps = account.maintenance_ratio_bps.max(two_x_shock);

    let debt = account.liabilities.total_debt()?;
    let notional = i128::from(account.short_notional_usdt.0);
    let adverse_loss = (notional * i128::from(stress.adverse_move_bps)) / 10_000;
    let borrow_drag = (i128::from(debt.0) * i128::from(stress.borrow_spike_bps)) / 10_000;
    let depeg_drag = if stress.usdt_tmn_depeg_bps < 0 {
        (i128::from(account.isolated_collateral_usdt.0) * i128::from(-stress.usdt_tmn_depeg_bps))
            / 10_000
    } else {
        0
    };
    let stressed_equity =
        i128::from(account.isolated_collateral_usdt.0) - adverse_loss - borrow_drag - depeg_drag;
    let min_equity = (notional * i128::from(adr0009_floor_bps)) / 10_000;
    let triggered = stressed_equity < min_equity;
    let deficit = if stressed_equity < 0 {
        UsdtQuanta(u64::try_from(-stressed_equity).unwrap_or(u64::MAX))
    } else {
        UsdtQuanta(0)
    };
    let step = if triggered {
        MarginLiquidationStep::CancelOpenEntriesPending
    } else {
        MarginLiquidationStep::Healthy
    };
    Ok(MarginWatchdogDecision {
        adr0009_required_buffer_bps: adr0009_floor_bps,
        stressed_equity_usdt: SignedUsdtDelta(stressed_equity),
        deficit_usdt: deficit,
        triggered,
        step,
    })
}

/// Non-atomic liquidation transition: CancelOpenEntriesPending -> ReduceOnlyClosePending -> ClosedReconcileVerify.
pub fn advance_liquidation_step(
    current: MarginLiquidationStep,
    open_entries_cancelled: bool,
    position_closed_and_reconciled: bool,
) -> MarginLiquidationStep {
    match current {
        MarginLiquidationStep::Healthy => MarginLiquidationStep::Healthy,
        MarginLiquidationStep::CancelOpenEntriesPending => {
            if open_entries_cancelled {
                MarginLiquidationStep::ReduceOnlyClosePending
            } else {
                MarginLiquidationStep::CancelOpenEntriesPending
            }
        }
        MarginLiquidationStep::ReduceOnlyClosePending => {
            if position_closed_and_reconciled {
                MarginLiquidationStep::ClosedReconcileVerify
            } else {
                MarginLiquidationStep::ReduceOnlyClosePending
            }
        }
        MarginLiquidationStep::ClosedReconcileVerify => {
            MarginLiquidationStep::ClosedReconcileVerify
        }
    }
}

/// Gated Stage I margin submission check: permanently blocked until hardware/owner/Stage-H flags enable.
pub fn admit_margin_order(
    account: &MarginAccount,
    authority_flag: bool,
    spot_stage_h_certified: bool,
    owner_margin_authorized: bool,
) -> Result<(), MarginError> {
    if !MARGIN_AUTHORITY_ENABLED || !authority_flag {
        return Err(MarginError::AuthorityDisabled);
    }
    if !spot_stage_h_certified {
        return Err(MarginError::StageHNotCertified);
    }
    if !owner_margin_authorized {
        return Err(MarginError::OwnerNotAuthorized);
    }
    let debt = account.liabilities.total_debt()?;
    if debt > account.liabilities.borrow_cap_usdt {
        return Err(MarginError::BorrowCapExceeded);
    }
    let health = evaluate_margin_watchdog(
        account,
        MarginStressScenario {
            adverse_move_bps: account.shock_999_4h_move_bps,
            usdt_tmn_depeg_bps: 0,
            borrow_spike_bps: 0,
        },
    )?;
    if health.triggered {
        return Err(MarginError::Adr0009ShockBufferInsufficient);
    }
    Ok(())
}
