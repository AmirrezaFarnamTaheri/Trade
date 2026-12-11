# Independent policy mutant closure — recoverable checkpoint

Status: assigned and ownership transferred on 8 December 2026. Previous owner completed 193 exact policy mutations in `09-policy-pass-2/`; its nine independent scenarios in `tests/test_followthrough_policy_contracts.py` are now owned here. Production source remains unchanged.

Review the completed survivor set, add only meaningful accepted-input, exact economic/covariance or public-state oracles, then rerun actual patches. Preserve per-ID results and distinguish proven invariants from diagnostic, rounding/precision or bounded-iteration differences. No DISARMED blanket and no funded qualification. Parent must be told before any production fix.

## Oracle checkpoint

The completed prior pass contained149 kills and44 survivors. Added15 independent cases to the transferred nine-case file; all24 pass in0.16 seconds. New checks cover zero targets on unavailable model states, price-unit invariance and one-market histories, analytically computed Parkinson EWMA weights, HRP metadata, exact zero-correlation/group-budget behavior, zero joint variance, non-leveraging ES and squared-exposure risk contributions. One initial test expected a particular zero string; it now compares exact Decimal zero. No production source changed.

The next actual run applies all44 retained survivor patches to two isolated copies using the full prior policy cohort plus the expanded oracle file.

## Confirmed exact-budget defect and authorized bounded repair

During accepted-input equivalence review, a valid 64-character cash buffer made three published equal weights exceed the exact available budget by1e-62. Independent follow-up cases also demonstrated the same working-precision leak across a per-asset cap after unit volatility scaling and a correlation-group cap. Before repair the three new exact Fraction oracles failed, while24 existing oracle cases passed. Root explicitly authorized the source-freeze exception; remaining_ledger was notified.

The bounded repair preserves the statistically derived target and only reduces exposure at publication to exact rational cash, per-asset and existing correlation-group caps, followed by exact integer-floor quantization at the existing12-place format. It shares correlation-group membership between initial capping and final publication. It does not redistribute unused headroom, so the existing waterfilling allocator would not have been semantically compatible and was not substituted. No new public field or funded authority is added. All27 owned scenarios now pass. Original pre-repair source and before results are preserved separately.

The prior44-mutant original-source run completed with25 kills and19 passes. Any post-repair rerun records the new baseline hash and actual mutated hash, while verifying that each original single-edit delta is unchanged; context rebases are explicitly recorded.
