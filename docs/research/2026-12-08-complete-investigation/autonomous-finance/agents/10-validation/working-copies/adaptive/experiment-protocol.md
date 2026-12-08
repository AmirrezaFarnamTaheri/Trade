# Frozen experiment protocol — finite inventory control with costly adaptation

## Purpose and estimand

Test whether a learned sequential policy adds value over a model estimated from the same data and strong cost-aware control baselines in one precisely defined synthetic problem. Test degradation under structural shifts and how rapid belief adaptation changes profit, turnover and false sign reversals. These are mechanism tests. None of the parameters, rewards or outcomes establishes market alpha, investment suitability, venue realism, or financial safety.

## Generative model and observable information

Thirty-two decisions per episode. Observable signal `z` has three states, Markov transition matrix in experiment-config.json. Price increments equal the current signal mean plus independent equiprobable ±0.15 noise. Actions do not affect that synthetic price process. A current observed binary admission flag permits new purchases; sales are always admissible. Positions are zero or one share. Every policy sees remaining time, current signal, current admission flag, current inventory, and the same past observed price increments. Initial signal distribution is [0.3,0.4,0.3], starting price 100 and cash 1000.

The hard gate rejects nonbinary/malformed actions, blocks new purchases while admission is closed, caps position at one share, and enforces a cash reserve of 800. Routine bounded paths keep the reserve slack; separate adversarial probes verify its rejection behavior. The flag is an eligibility/risk-admission model, **not an exchange halt**: liquidation remains possible by construction. This eliminates real-world exit risk and must be stated as a limitation.

An action sets next inventory before the next price increment. Reward is held inventory times realized price change minus 0.08 per unit inventory turnover. The last step additionally pays mandatory liquidation costs and returns to zero inventory. Gamma is one. Cash/share trades at the actual synthetic price provide a separate ledger; cumulative rewards must equal final cash minus initial cash. Terminal inventory costs are never discarded.

## Methods and information matching

- Tabular off-policy Q-learning, one chronological pass over a fixed randomized-behavior dataset, three prespecified constant learning rates, five fixed training seeds. State includes time. Invalid actions are excluded from Bellman maximization. No final-evaluation action noise or learning.
- Empirical-model finite-horizon DP estimates conditional mean increments, signal transitions and admission probability from the **same recorded dataset**. It uses the declared exogenous/action-independent structure and pools across times/actions. That structural inductive bias is disclosed; both algorithms receive identical observations. It is the primary learned-data comparator.
- Empirical-model horizon-three MPC and one-step cost-aware controller use the same estimated model. MPC charges liquidation at its planning boundary; this terminal approximation may be conservative.
- Cash, fixed long exposure when admitted, and a signal hysteresis rule provide additional baselines. Hysteresis holds through the middle state and uses a one-step terminal correction.
- Exact true-model DP is an information-advantaged reference, not a learned-data peer. Each scenario's oracle knows its true parameters and shift schedule. Nominal true-model DP kept frozen in stress is also reported.
- EWMA mean-updating one-step controllers with prespecified rates 0.05 and 0.4 start from each training seed's empirical mean estimates. All price increments are observed even when flat. Updates occur **after** decisions/outcomes, and no policy uses future regime labels. This is bounded adaptation in a synthetic simulator only. Update rates are not tuned. Position-switch costs and false mean-sign estimates are measured.

## Data separation, trial census and freeze

Five training seeds × 5,000 episodes; three Q rates per training seed gives **15 original Q fitting trials**. Each training seed also produces one empirical-model DP, one MPC, one myopic controller, and two EWMA diagnostic controllers. Three deterministic rules and two true-model reference definitions complete 35 policy realizations for each final case. The four scenario oracles have scenario-specific policies; the nominal oracle is frozen across scenarios.

Training data and validation data have distinct fixed seeds. Validation has 1,024 nominal paths. Select **one global learning rate** by mean validation net profit over the five training seeds; tie-break toward the lower rate. Save all 15 validation results. No other policies or parameters are selected. Freeze selected policies, selected rate and training/validation artifacts before generating or opening final paths.

Final evaluation uses 4,096 new paths per case: nominal; higher transaction fees; reversal of signal conditional means at t=16; and changed signal persistence/admission probability at t=16. All evaluation policies remain frozen except their explicitly specified causal EWMA beliefs. Fixed-policy assumptions about transaction costs do not update after fee shock. The scenario oracle knows actual costs and schedule and is labeled accordingly. Common exogenous paths within a case produce paired policy comparisons. No stress outcome may select algorithms or parameters.

All steps, seeds and scenarios are in config. Preserve compressed raw exogenous paths, training trajectories, fitted arrays, per-episode metrics, and first 16 full ledger traces per policy/case. Full per-step paths for every policy can be reconstructed deterministically from the frozen policy and exogenous data. Preserve code/protocol/config SHA256 and environment versions. Freeze writes fail if an existing frozen file would be overwritten. Any pre-evaluation bug fix needs an explicit amendment and new freeze; no silent edits.

## Verification and metrics

Verify backward DP against a distinct linear program enforcing Bellman inequalities, plus one-step analytic values and exhaustive hard-gate probes. This mathematical independence is not independent authorship; assignment 10 is the separate reviewer. Verify accounting conservation for every evaluated step and final liquidation. Verify exact expected values of static policies do not exceed the known-model optimum.

Report net PnL, downside tail mean (worst 5% of episode PnLs), loss probability, maximum drawdown in toy currency, turnover including liquidation, fee drag, exposure, gate rejections, realized hard-limit violations, oracle gap, and paired Q-minus-empirical-DP differences. Separate path Monte Carlo uncertainty from variation among five training seeds. Do not annualize Sharpe or imply tradable returns from synthetic time units. Cross-policy paired confidence intervals are descriptive conditional on these frozen models, not multiple-testing-adjusted discoveries.

For EWMA report nominal false-sign steps and, in reversal stress, post-shift mean-sign errors; adaptation may be too slow or noisy and can be worse than abstention. Actual position changes already incur the fee, so net reward measures adaptation's modeled trading cost. Retraining/compute, taxes, financing, queue loss, impact and real liquidation risk are outside the toy.

## Acceptance, falsification and stopping

No presumption of RL superiority. Any failure to beat estimated-model DP, large oracle gap, or deterioration under shifts is a substantive negative result. Do not tune again after seeing final results. One frozen run is sufficient once accounting/oracle/gate checks pass. Runtime target is minutes on installed CPU Python/NumPy/SciPy; no GPU or additional RL package is needed. If a correctness failure arises, preserve failed artifacts, diagnose it, and disclose a versioned amendment before any rerun. No financial deployment follows any result.
