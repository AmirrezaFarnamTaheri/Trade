# Synthetic experiment results and interpretation

Completed 8 December 2026. **No RL advantage was established.** All results below are toy-currency PnL over 32 synthetic decision intervals, with one-share capacity, zero financing/tax and guaranteed ability to sell. They are not annualized investment returns.

## Frozen design and actual trial census

The original protocol, config and full v1 code were frozen before any scores. V1 structural verification hit a scalar NumPy integer-promotion error. Its source and freeze remain unchanged. The explicit v2 amendment converts cash/price inputs to float arrays; no economic parameter, seed or selection rule changed. V2 was separately frozen before fitting and passed structural checks. There was one completed training/validation/final experiment, with no tuning after final evaluation.

- Five fixed training seeds × 5,000 episodes × 32 intervals = 800,000 logged synthetic transitions. The same dataset per seed fed Q-learning and the empirical-model controllers.
- Three fixed learning rates × five training seeds = 15 original Q fits, all retained. Validation used 1,024 separate nominal paths; the single selected rate was 0.05. Rates 0.15 and 0.4 were retained as nonselected trials.
- Four final cases × 4,096 new exogenous paths × 35 policy realizations = 573,440 per-episode policy records. These are **not 573,440 independent learned models**. Training variation is five seeds; policies within a case share paths.
- Five training-seed variants exist for Q, empirical DP, horizon-three MPC, one-step myopic, slow EWMA and fast EWMA. Cash, fixed long, signal hysteresis, nominal known-model DP and case-specific known-model DP complete 35.

## Net PnL

Each learned method is averaged across its five fixed training seeds. Deterministic reference methods have one realization per case. Scenario DP knows the true dynamics and regime-shift schedule; it is an information-advantaged reference. Empirical DP estimates its model from the same raw data as Q, while exploiting the declared action-independent process structure.

| Method | Nominal | Fee shock | Edge reversal | Liquidity/transition shift |
|---|---:|---:|---:|---:|
| cash | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| fixed_long | 0.052900 | -0.188508 | -0.146375 | 0.022981 |
| signal_hysteresis | 0.828960 | 0.375195 | -0.292839 | 0.389763 |
| q | 0.812059 | 0.305346 | -0.326847 | 0.372524 |
| empirical_dp | 0.828960 | 0.375195 | -0.292839 | 0.389763 |
| mpc | 0.828960 | 0.375195 | -0.292839 | 0.389763 |
| myopic | 0.828960 | 0.375195 | -0.292839 | 0.389763 |
| ewma0.05 | 0.798930 | 0.360533 | -0.152240 | 0.390170 |
| ewma0.4 | 0.651541 | 0.107578 | 0.175404 | 0.330784 |
| scenario_oracle_dp | 0.828960 | 0.402263 | 0.689934 | 0.468857 |

## Negative RL result and the limits of this task

The learned Q policy was inferior to empirical-model DP in all four cases for all five training seeds in this run. Every descriptive, path-paired 95% normal interval for Q minus empirical DP was below zero. This statement is conditional on the frozen finite models and scenarios; it is not a familywise-adjusted general claim about RL algorithms.

The nominal empirical DP, horizon-three MPC, one-step myopic rule and signal hysteresis all produced the same actions as the true-model optimum on this problem. This is a material limitation: the chosen parameters make the action problem simple enough that myopic/hysteresis behavior is optimal. The experiment therefore cannot demonstrate that long-horizon learning helps. It falsifies the presumption that adding tabular RL is useful here. The parameters were not changed to create a favorable RL result.

The empirical model uses explicit structural pooling across times and actions; Q is model-free and does not exploit all counterfactual reward structure available in the recorded price process. Both receive the same observations, but they have different inductive biases and sample efficiency. The comparison tests whether that RL approach earns its extra complexity, not an impossibility theorem for RL.

| Case | Mean Q minus empirical DP | Training-seed range |
|---|---:|---:|
| nominal | -0.016901 | -0.031238 to -0.004958 |
| fee_shock | -0.069850 | -0.089341 to -0.044011 |
| edge_reversal | -0.034008 | -0.053892 to -0.020110 |
| liquidity_transition_shift | -0.017239 | -0.036545 to -0.006406 |

## Adaptation speed has a measurable tradeoff

Fast EWMA (rate 0.4) improved mean PnL after the edge reversed, but it harmed stationary performance and increased modeled switching costs. Slow EWMA (rate 0.05) preserved more stationary performance and failed to recover as quickly after the reversal. Neither rate was selected from final data. These are causal full-feedback belief updates, not market-capital exploration.

| Case / controller | Net PnL | Turnover | Fee drag | Mean sign-error steps | Post-reversal sign-error steps |
|---|---:|---:|---:|---:|---:|
| nominal / empirical_dp | 0.828960 | 3.706 | 0.296484 | not measured | not applicable |
| nominal / ewma0.05 | 0.798930 | 3.570 | 0.285602 | 1.005 | not applicable |
| nominal / ewma0.4 | 0.651541 | 4.371 | 0.349719 | 5.792 | not applicable |
| edge_reversal / empirical_dp | -0.292839 | 3.680 | 0.294414 | not measured | not applicable |
| edge_reversal / ewma0.05 | -0.152240 | 3.252 | 0.260164 | 14.979 | 14.693 |
| edge_reversal / ewma0.4 | 0.175404 | 4.383 | 0.350633 | 9.253 | 6.695 |

Sign-error steps compare the estimated mean for the currently observed signal with the true synthetic conditional mean. They are **not a calibrated change-detector false-alarm probability** or a detection-delay estimate. No explicit changepoint detector was evaluated. Fast adaptation has about 5.79 sign-error steps under the nominal process versus 1.01 for slow adaptation, illustrating noise sensitivity without claiming an alarm-rate result.

## Tail loss, drawdown and objective mismatch

| Nominal controller | Mean maximum drawdown | Worst-5% mean PnL | Probability of loss |
|---|---:|---:|---:|
| q | 0.398395 | -0.598468 | 15.840% |
| empirical_dp | 0.354895 | -0.495122 | 13.647% |
| ewma0.05 | 0.366202 | -0.571620 | 15.449% |
| ewma0.4 | 0.479679 | -0.793698 | 25.063% |

An expected-PnL oracle need not dominate tail risk. In the liquidity/transition shift, scenario DP has higher mean PnL but worse average maximum drawdown and worst-5% PnL than empirical DP. This is consistent with the chosen objective: the oracle is optimal for expected net PnL, not every risk preference. Adding a risk metric to a report does not mean the optimizer optimized it.

## Oracle, accounting and gate verification

- Backward dynamic programming was checked against a separately formulated SciPy linear program enforcing Bellman inequalities for every state in each of the four cases. Twelve one-step analytic states and eight hard-gate probes passed. Same author wrote both formulations, so this is mathematical/formulation independence, not independent human review.
- Every static policy's exact expected value was no greater than the true-model scenario DP value. Monte Carlo sample means can exceed an oracle's exact expectation without violating optimality; all policies share noisy paths.
- Cash/share trading and direct increment-minus-cost reward accounting reconciled at every evaluated step. Maximum absolute discrepancy was 4.05e-13. Every terminal position was liquidated and its fee charged.
- Zero realized hard-limit violations occurred. The cash-reserve bound is slack on the routine synthetic paths; adversarial probes, rather than routine performance, establish the reserve check's refusal behavior. Admission closures block purchases, not exits. Guaranteed exit availability is a simplifying assumption, not a financial safety claim.

| Case | Exact scenario-oracle expected net PnL |
|---|---:|
| nominal | 0.821391640 |
| fee_shock | 0.403355730 |
| edge_reversal | 0.685677335 |
| liquidity_transition_shift | 0.451177326 |

## Reproduction and immutable evidence

Use a fresh output directory or copy the complete package to an empty run directory. Frozen source refuses overwrite and detects changed code/config/protocol. Commands for the accepted version are `python experiment-v2.py freeze`, `python experiment-v2.py verify`, `python experiment-v2.py train`, and `python experiment-v2.py evaluate`. A clean rerun must preserve the original frozen files and original output; removing accepted artifacts is not the reproduction procedure.

The accepted runtime versions are in experiment-freeze-v2.json. Training arrays, original Q candidates, empirical models, validation paths and selection hashes are in experiment-output-v2/training and selection-freeze.json. Final exogenous paths, episode-results.csv.gz, ledger-traces.csv.gz, summary.json and SHA256 result-manifest.json are in experiment-output-v2/final. Every policy path can be reconstructed from its frozen table/belief rule and raw exogenous paths. Only the first 16 full ledger traces per policy/case are materialized as CSV; all per-episode outputs are retained.

## What remains unestablished

No real financial data, market impact, queue model, unfilled exits, liabilities, leverage, short positions, partial fills, settlement, funding, taxes, price jumps, nonstationary volatility, hidden regime inference, learned simulator, or portfolio coupling was evaluated. Constant cost assumptions remain frozen under fee shock except for the information-advantaged oracle. There is no counterfactual support problem in the fully specified synthetic generator comparable to real offline logs. The price process is exogenous, the signal state is fully observed, and one asset with two positions omits most multi-market complexity. Five fitted seeds do not characterize all training instability. The protocol is a local scientific diagnostic; it confers no operational authority.
