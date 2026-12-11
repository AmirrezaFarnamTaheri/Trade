# Frozen synthetic thesis mechanism protocol — INV-EXP-01

This is a finite deterministic mechanism demonstration, not a financial backtest, statistical study, price forecast, or validation of a live instrument. No project modules are imported. All entities, prices, dates and statements in the fixture are fictional. No credentials, account state, network data or orders are used.

## Freeze and endpoints

Freeze this protocol and cases.json before implementing/running the experiment; retain code, inputs, all output rows, hashes and failed cases. Do not select or tune cases after observing results. An implementation defect may be repaired with separate run/amendment records; the frozen inputs remain unchanged.

1. Point-in-time selection: use original period-end, publication and first ingestion separately. An observation is eligible only when publication and ingestion are at or before decision time, and period-end does not exceed publication. A restatement becomes eligible only at its own knowledge time. Fixed cases cover prepublication, ingestion delay, original vintage, prerevision, postrevision, and conflicting same-time reports. Compare with the intentionally wrong latest-known-now baseline.
2. Claim classification: test five distinct fictional claims against naive capitalization of business/protocol fee revenue: residual equity, governance-only token, token with a burn mechanism, unresolved conditional distribution, and stablecoin with no reserve-interest entitlement. Only a verified claimant-consistent equity/cash-distribution model may enter direct holder-cash-flow valuation; a burn can support separate mechanism scenarios but is not automatically a dividend. Unsupported direct DCF returns UNVALUED, never zero intrinsic value.
3. DCF arithmetic/sensitivity: five annual FCFF values 100,110,120,130,140 million currency units; debt 300 million, cash 100 million, 50 million fully diluted shares. Nine rate/growth pairs (discount 8%,10%,12%; terminal growth 0%,2.5%,4%). Compare Decimal arithmetic with an independently formulated Fraction rational identity. Also test a constant 100 annual FCFF perpetuity, 10% discount, zero growth: enterprise 1,000, common equity 800, value per diluted share 16 exactly. Reject r <= g. Record terminal-value share; no central estimate is called correct economic value.
4. Thesis monitoring: normal/current, restated revenue below a frozen threshold, stale evidence, contradictory observations, and expired thesis. Every case issues only research/block/review consequences; zero orders and zero funded authority. Stale or invalidated theses must block new allocation proposals; they do not automatically sell positions.
5. Probability semantics: accept an explicitly judgmental scenario set summing to one; reject a malformed sum. A syntactically valid sum is not evidence of calibration.

## Acceptance and stopping

All finite predefined arithmetic/state results must match; all invalid inputs must fail closed; immutable hashes must match. Full raw results and intentionally wrong comparator results remain visible. Stop after this finite suite and independent arithmetic check; do not broaden into empirical performance claims. Economic suitability, forecast calibration, accounting extraction accuracy, chain/security verification and real costs remain untested.

## Independence limits

The same specialist designs and implements the suite; the arithmetic oracle uses separate exact rational algebra but is not an independent investigator. Root is asked to arrange cross-review. The frozen independent capability baseline predates all repository inspection; this experiment is designed after authorized read-only reconciliation and therefore is not independent of seeing project code.
