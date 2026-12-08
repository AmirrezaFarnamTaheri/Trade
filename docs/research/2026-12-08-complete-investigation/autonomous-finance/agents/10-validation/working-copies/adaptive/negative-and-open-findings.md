# Negative results, rejected ideas and unresolved questions

## Actual negative or failed findings

| ID | Finding | Evidence and consequence |
|---|---|---|
| NEG-07-01 | Tabular Q does not beat the same-data empirical DP controller in any registered case/seed. | Frozen final summary and paired/exact values. Keep the negative result; no post-test tuning. This is not a theorem about all RL. |
| NEG-07-02 | The nominal problem does not require sophisticated sequential planning. | Myopic, hysteresis, MPC and empirical DP coincide with the true-model optimum. This limits evidence for RL's delayed-control advantage and makes the simple methods strong baselines. Do not tune the toy until RL wins. |
| NEG-07-03 | Faster adaptation harms nominal performance. | Fast EWMA net PnL 0.65154 versus slow 0.79893 and empirical DP 0.82896; more sign errors and turnover. Fast adaptation helps reversal but cannot be called universally better. |
| NEG-07-04 | Cash dominates frozen learned/control policies in the edge-reversal stress. | Cash 0; Q −0.32685; empirical DP −0.29284. Abstention is a real economic alternative. Fast EWMA improves this case but remains model-specific evidence. |
| NEG-07-05 | Expected-return optimality does not imply preferred tail risk. | Under liquidity/transition shift, scenario DP has higher mean PnL but worse drawdown and worst-5% PnL than empirical DP. Specify mandate utility explicitly. |
| NEG-07-06 | Frozen v1 structural verification failed. | Scalar NumPy 2.3.5 int8 promotion raised OverflowError for integer cash. Failure occurred before fitting/validation; original source/freeze retained. Explicit v2 amendment fixed cash/price coercion and was frozen before results. |
| NEG-07-07 | The synthetic reserve does not bind in routine evaluation. | With increments bounded by 0.25, horizon 32, maximum fee 0.20 and one-share position, a conservative bound is cash ≥ 1000 − 32×0.25 − 33×0.20 − (100+32×0.25) = 877.4, above the 800 reserve. Adversarial probes test refusal; routine success does not establish recovery from financial distress. |
| NEG-07-08 | “Liquidity” in this toy does not mean inability to exit. | The observed flag blocks new purchases. Sales and forced terminal liquidation are available in registered feasible states. No partial-fill, queue, liquidation failure or liability risk is modeled. |
| NEG-07-09 | More paths do not mean more independent fitted models or market data. | 573,440 episode-policy records reuse 16,384 case paths and five fitted-seed families. They are entirely synthetic. |
| NEG-07-10 | No real-world RL advantage or financial safety was reproduced. | No real financial data, action-sensitive simulator calibration or prospective policy deployment exists in this assignment. All stronger claims remain unestablished. |
| NEG-07-11 | Main's multiperiod challenger name overstates its algorithm. | Source builds a target/glide and calculates costs afterward. Unmerged repair makes cost-aware finite candidate comparison explicit, with no optimality certificate. |
| NEG-07-12 | Several labels imply more than the inspected data structures establish. | OOS-named return tuples do not enforce nested OOS provenance; the Black–Litterman-named branch is a confidence tilt; one “decayed” gateway accumulates lifetime moments; a breadth multiplier has no shown probability calibration. Source-level scope only. |
| NEG-07-13 | Framework compliance and permissive code licenses do not validate financial economics. | Official API/README/license inspection only; no installed four-framework compatibility or full financial audit. FinRL terminal reward behavior requires executable conformance before reuse. |
| NEG-07-14 | Recent nonstationary safety preprints do not validate financial safety. | 2026 raw primary pages concern driving simulations and conditional assumptions. No independent replication or financial transfer demonstrated. |

## Ideas rejected now and conditions for reconsideration

| Idea | Disposition | What would have to change |
|---|---|---|
| Online exploration with real financial capital | Rejected under this assignment | No research score changes this boundary; any future operational scope requires separate legitimate authorization and independently justified controls. |
| Universal agent controlling mandates, ledger, limits and promotion | Rejected | These remain independently enforced even if decision models improve. |
| CQL/offline RL as a cure for missing counterfactual data | Rejected | Supported causal action/outcome evidence or an explicitly qualified structural model is necessary; pessimism alone is insufficient. |
| Deep RL because the product vision is ambitious | Rejected | Demonstrated unresolved nonlinear/sequential control gap, strong classical baselines and net economic value after maintenance. |
| “Safe RL” replacing deterministic financial admission | Rejected | Expected constraints and uncertain risk proxies cannot replace exact authority/accounting boundaries. |
| Unrestricted transfer from liquid crypto to thin tokens, options or stablecoin redemption | Rejected | Task-specific semantics, rights, eligibility, costs, support and held-out transfer evidence. |
| General TorchRL + SB3 + FinRL runtime integration | Deferred | A narrow task justifying particular components and a pinned compatibility/conformance contract. |
| Meta-learning/evolutionary strategy factory with self-evaluation | Rejected | Protected evaluator and complete search/trial provenance independent of generator; no self-promotion. |

## Open questions and required evidence

1. Which actual decisions have material action-dependent future consequences that simple MPC/optimization fails to capture?
2. Are logged order/cancel/fill data sufficient to identify alternative execution actions, or only price-taking hypothetical holdings?
3. What behavior probabilities, unobserved selection variables and censoring mechanisms exist in available decision logs?
4. What mandate utility, liability risk and liquidity needs should govern allocation? Owner jurisdiction, capital, accounts and eligibility remain unknown.
5. What is the economic cost of a false regime alarm, missed break, model rollback and temporary abstention for a specific authorized task?
6. Which labels mature quickly enough for useful online updates, and how should overlapping/late outcomes enter learning?
7. Does an adaptive ensemble improve untouched net utility after actual switching and capacity constraints, rather than only forecast scores?
8. Can posterior/model uncertainty remain calibrated under regime shifts and return to old regimes?
9. Can change-triggered abstention outperform a fixed health threshold after alarm, review and opportunity costs?
10. Is research-job utility measurable independently enough for a bandit, including the value of valid negative findings and long delayed studies?
11. Is there a meaningful related-task distribution for meta-learning, or does cross-market transfer produce negative transfer?
12. What financial events make the admissible action set empty or force unresolved liabilities despite all new orders being blocked?
13. Can a new policy beat estimated-model control under a properly risk-sensitive objective, and is the extra burden worth its benefit?
14. Will the independent reviewer reproduce the accounting/oracle/gate findings and identify hidden assumptions? Same-author DP/LP is not independent authorship.

Routine external searching stops here because these material gaps require data, task definition or independent experiments, not more paper titles. Recent-paper author claims remain leads rather than reproduced evidence.
