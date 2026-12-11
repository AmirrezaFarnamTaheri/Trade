# TF-CAD-01 results and limitations

Evidence class: **synthetic mechanism demonstration only**. All 5,040 preregistered trials completed over 120 paths, with 118,438 nonzero trade events retained. No protocol amendments, selected path exclusions or parameter search. The one share maximum, USD 100 initial synthetic price and USD 1,000 initial cash apply to every policy; results cover 480 abstract minutes and are not annualized.

## Representative 5 bps one-way friction outcomes

Values are mean net P&L in USD across the 24 registered seeds. Cash is exactly zero in all scenarios. Different exposure paths mean these are not equal-risk dominance tests.

| Scenario | Buy-hold | Half buy-hold | Every minute | Every 6 minutes | Every 24 minutes | Hysteresis each minute |
|---|---:|---:|---:|---:|---:|---:|
| slow_edge | -0.113295 | -0.056648 | -0.862692 | +0.185860 | +0.368168 | +0.443698 |
| fast_edge | -0.000929 | -0.000464 | -9.502602 | -1.792555 | -0.411028 | +0.000000 |
| no_edge | +0.013306 | +0.006653 | -10.459341 | -1.995977 | -0.467832 | +0.000000 |
| wrong_sign | +0.139907 | +0.069954 | -2.556107 | -1.412692 | -0.976614 | -0.793090 |
| structural_break | +0.009089 | +0.004544 | -1.637855 | -0.544896 | -0.220666 | -0.089932 |

## Persistence, turnover and action count

The slow-edge sign rule evaluates 480 times and averages 34.4167 trades; its mean dollar turnover is $3,439.11. At 5 bps, the no-trade rule also evaluates 480 times but averages 2.9167 trades and $291.50 turnover. Observation and evaluation opportunity do not force exposure turnover. In the fast-edge case the naive minute rule averages 209.5 trades and $20,945.38 turnover. Linear friction therefore removes a much larger sum from the same one-share capacity.

At zero cost, the fast-edge minute rule averages +$0.970087 versus +$0.285946 for six-minute and +$0.109696 for 24-minute decisions: frequency can capture useful short-lived information in this deliberately favorable generator. At 1 bp, their means become -$1.124451, -$0.129755 and +$0.005551 respectively. Hysteresis remains flat at 1 bp and above in all fast-edge seeds. This result is driven by the frozen clipping, assumed forecast and threshold; it is not evidence that any real market has these break-even costs.

## Fixed-path break-even friction

The table reports 10,000 x mean zero-cost P&L / mean absolute dollar turnover, in one-way bps, only for positive sample-mean gross P&L. These are sample accounting intersections, not estimated market transaction-cost limits. Hysteresis is excluded because its path changes with the cost input.

| Scenario | Every minute | Every 6 minutes | Every 24 minutes |
|---|---:|---:|---:|
| slow_edge | 2.491525 | 6.421053 | 10.258685 |
| fast_edge | 0.463151 | 0.687865 | 1.053301 |
| no_edge | 0.007053 | 0.199022 | 0.508449 |
| structural_break | 0.240564 | 0.836136 | 1.848013 |

## Negative outcomes retained

- Hysteresis does not repair a wrong directional model: at 5 bps the wrong-sign mean is -$0.793090, worse than cash and buy-hold (+$0.139907). At 1 bp it also loses to both six-minute and 24-minute fixed rules in that scenario.
- Under the unannounced sign reversal, hysteresis loses $0.089932 on average at 5 bps; cash is zero and buy-hold is +$0.009089. At 1 bp, 24-minute trading is +$0.059368 while hysteresis is -$0.026403.
- In the fast-edge sample at 1 bp, abstention is $0 but buy-hold is +$0.079111; eliminating trades can forgo realized gains. The no-edge buy-hold sample is also positive at several costs despite zero designed expected drift, illustrating finite-sample luck.
- At zero cost, hysteresis equals the naive minute policy, including negative wrong-sign outcomes; its benefit is not a new source of information.
- Cost-aware performance need not decline monotonically when changing costs also changes the chosen positions. All cost levels are retained, including the structural-break 10 bp positive mean of only $0.007635.

## Paired differences and Monte Carlo uncertainty

Representative paired differences use the same path for both policies. MCSE describes repeated draws from this synthetic generator, not financial-model uncertainty.

| Scenario | Cost bps | Comparison | Mean difference USD | MCSE USD | Strict-win fraction |
|---|---:|---|---:|---:|---:|
| slow_edge | 5 | sign_1 minus sign_24 | -1.230860 | 0.104182 | 0.000 |
| slow_edge | 5 | hysteresis_1 minus sign_1 | +1.306391 | 0.110709 | 1.000 |
| slow_edge | 5 | hysteresis_1 minus cash | +0.443698 | 0.141591 | 0.708 |
| slow_edge | 5 | hysteresis_1 minus buy_hold | +0.556993 | 0.125027 | 0.833 |
| fast_edge | 5 | sign_1 minus sign_24 | -9.091574 | 0.160836 | 0.000 |
| fast_edge | 5 | hysteresis_1 minus sign_1 | +9.502602 | 0.154206 | 1.000 |
| fast_edge | 5 | hysteresis_1 minus cash | +0.000000 | 0.000000 | 0.000 |
| fast_edge | 5 | hysteresis_1 minus buy_hold | +0.000929 | 0.132629 | 0.500 |
| no_edge | 5 | sign_1 minus sign_24 | -9.991509 | 0.159395 | 0.000 |
| no_edge | 5 | hysteresis_1 minus sign_1 | +10.459341 | 0.155358 | 1.000 |
| no_edge | 5 | hysteresis_1 minus cash | +0.000000 | 0.000000 | 0.000 |
| no_edge | 5 | hysteresis_1 minus buy_hold | -0.013306 | 0.139516 | 0.500 |
| wrong_sign | 5 | sign_1 minus sign_24 | -1.579493 | 0.110961 | 0.000 |
| wrong_sign | 5 | hysteresis_1 minus sign_1 | +1.763017 | 0.124464 | 1.000 |
| wrong_sign | 5 | hysteresis_1 minus cash | -0.793090 | 0.147743 | 0.125 |
| wrong_sign | 5 | hysteresis_1 minus buy_hold | -0.932997 | 0.219557 | 0.250 |
| structural_break | 5 | sign_1 minus sign_24 | -1.417189 | 0.100802 | 0.000 |
| structural_break | 5 | hysteresis_1 minus sign_1 | +1.547924 | 0.113700 | 1.000 |
| structural_break | 5 | hysteresis_1 minus cash | -0.089932 | 0.113483 | 0.417 |
| structural_break | 5 | hysteresis_1 minus buy_hold | -0.099020 | 0.148790 | 0.458 |

## Verification

The main simulator updates cash and marks inventory. The separate oracle imports no simulator code: it reconstructs holdings from the persisted tape, sums holding times price changes, subtracts independently recomputed friction, and verifies a 50-digit Decimal cash-flow sum. All 5,040 trials pass with $1e-8 tolerance. Maximum net-P&L reconciliation error is $1.7586e-12; maximum Decimal terminal-cash discrepancy is $1.8190e-12. Closed-form cash/buy-hold/half-hold identities, fixed-policy linear cost slopes and zero-cost hysteresis/sign equality pass. The largest turnover discrepancy is $2.1828e-11, also below tolerance.

Independent expression was written by the same specialist. Independent agent review remains a separate evidentiary step; this arithmetic oracle does not validate strategy optimality, economic assumptions or real execution.

## Limits and permissible conclusion

All policies observe the same minute signal stream. This experiment isolates decision cadence and a cost-aware action threshold; it does not experimentally measure the value of more frequent observation, realistic sampling noise, market impact/capacity, latency, market making, settlement, risk budgeting, learning or asset-specific returns. Positions are fixed shares with no reinvestment, not equal-volatility allocations. Immediate perfect fills, exogenous prices, zero cash yield, no financing and known persistence metadata are substantial simplifications. The cost-aware forecast is deliberately misspecified in three cases and is approximate under clipping.

The supported conclusion is that a system must compare cadence, signal decay, turnover and inaction jointly under explicit net accounting. It cannot infer an optimal real-market frequency from these numbers. Complete path and trade records, costs and every trial permit independent reconstruction.
