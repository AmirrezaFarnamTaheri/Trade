use exec_core::margin::{
    admit_margin_order, advance_liquidation_step, evaluate_margin_watchdog, irr_to_tmn_exact,
    tmn_to_irr, IrrQuanta, LiabilityLedger, MarginAccount, MarginError, MarginLiquidationStep,
    MarginStressScenario, TmnQuanta, UsdtQuanta, MARGIN_AUTHORITY_ENABLED,
};

#[test]
fn margin_is_disabled_by_default_and_tmn_irr_are_type_safe() {
    const { assert!(!MARGIN_AUTHORITY_ENABLED) };

    let tmn = TmnQuanta(50_000);
    let irr = tmn_to_irr(tmn).unwrap();
    assert_eq!(irr, IrrQuanta(500_000));
    assert_eq!(irr_to_tmn_exact(irr), Ok(tmn));
    assert_eq!(
        irr_to_tmn_exact(IrrQuanta(500_005)),
        Err(MarginError::NonExactTmnConversion)
    );

    let acct = MarginAccount {
        isolated_collateral_usdt: UsdtQuanta(200_000_000),
        short_notional_usdt: UsdtQuanta(200_000_000),
        liabilities: LiabilityLedger {
            principal_usdt: UsdtQuanta(100_000_000),
            accrued_interest_usdt: UsdtQuanta(0),
            borrow_cap_usdt: UsdtQuanta(150_000_000),
        },
        maintenance_ratio_bps: 1500,
        shock_999_4h_move_bps: 2500, // ADR 0009 floor = max(1500, 5000) = 5000 bps (50%)
    };

    assert_eq!(
        admit_margin_order(&acct, true, true, true),
        Err(MarginError::AuthorityDisabled)
    );
}

#[test]
fn adr0009_watchdog_and_non_atomic_liquidation_state_machine() {
    let mut liabilities = LiabilityLedger {
        principal_usdt: UsdtQuanta(100_000_000),
        accrued_interest_usdt: UsdtQuanta(0),
        borrow_cap_usdt: UsdtQuanta(150_000_000),
    };
    let debt_after_interest = liabilities.accrue_hourly_interest(1000, 24).unwrap();
    assert!(debt_after_interest.0 > 100_000_000);
    liabilities
        .apply_repayment(UsdtQuanta(debt_after_interest.0 - 100_000_000))
        .unwrap();
    assert_eq!(liabilities.total_debt().unwrap(), UsdtQuanta(100_000_000));

    let acct = MarginAccount {
        isolated_collateral_usdt: UsdtQuanta(120_000_000), // 120 USDT
        short_notional_usdt: UsdtQuanta(200_000_000),      // 200 USDT notional
        liabilities,
        maintenance_ratio_bps: 1500,
        shock_999_4h_move_bps: 2500, // 2x = 5000 bps (100 USDT floor)
    };

    // 5% adverse rally leaves 110 USDT >= 100 USDT floor -> Healthy
    let calm = evaluate_margin_watchdog(
        &acct,
        MarginStressScenario {
            adverse_move_bps: 500,
            usdt_tmn_depeg_bps: 0,
            borrow_spike_bps: 0,
        },
    )
    .unwrap();
    assert!(!calm.triggered);
    assert_eq!(calm.step, MarginLiquidationStep::Healthy);
    assert_eq!(calm.adr0009_required_buffer_bps, 5000);

    // 70% rally wipes out equity to negative deficit -> CancelOpenEntries -> ReduceOnlyClose -> ClosedReconcile
    let crash = evaluate_margin_watchdog(
        &acct,
        MarginStressScenario {
            adverse_move_bps: 7000,
            usdt_tmn_depeg_bps: -500,
            borrow_spike_bps: 200,
        },
    )
    .unwrap();
    assert!(crash.triggered);
    assert!(crash.deficit_usdt.0 > 0);
    assert_eq!(crash.step, MarginLiquidationStep::CancelOpenEntriesPending);

    let s2 = advance_liquidation_step(crash.step, false, false);
    assert_eq!(s2, MarginLiquidationStep::CancelOpenEntriesPending);
    let s3 = advance_liquidation_step(s2, true, false);
    assert_eq!(s3, MarginLiquidationStep::ReduceOnlyClosePending);
    let s4 = advance_liquidation_step(s3, true, true);
    assert_eq!(s4, MarginLiquidationStep::ClosedReconcileVerify);
}
