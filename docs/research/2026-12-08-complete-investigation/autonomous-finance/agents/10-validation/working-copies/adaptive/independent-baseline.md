# Frozen independent capability baseline — adaptive financial intelligence

Status: Phase A, formed before inspecting TradingGYM, prior investigations, or other specialists' conclusions. As of 2026-12-08. All project capability statements are **UNINSPECTED**. This document states design hypotheses and primary-source-supported methodological limits, not operational approval or evidence of investment performance.

## 1. Start with the decision, not an algorithm

A comprehensive financial system needs at least seven separable adaptive functions: research prioritization; forecasting and uncertainty estimation; selection of approved strategies; allocation of authorized risk and capital; constrained execution of an already authorized intent; hedge management; and degradation detection/abstention. Their observations, actions, time scales, objective functions, and information feedback differ. No presumption that one reinforcement-learning agent should unify them is justified.

An action's market impact, inventory carry, financing, settlement, expiry, and opportunity cost can make decisions sequential. Sequentiality alone does not establish an RL advantage: finite dynamic programming, convex multiperiod optimization, stochastic control, and model predictive control (MPC) directly solve many such problems when the model is sufficiently tractable. Boyd et al. explicitly treat returns, risk, transaction costs, holding costs, and first-action receding-horizon implementation in their multiperiod framework, while leaving forecasting to other components. [S07-01](https://web.stanford.edu/~boyd/papers/cvx_portfolio.html)

## 2. First-principles target architecture

1. A versioned financial decision contract specifies mandate, authorized instruments, ledger snapshot, reserved capital, admissible actions, observation cut-off, horizon, objective components, uncertainty, costs, and expiry.
2. Prediction and estimation components produce calibrated, time-stamped distributions or sufficient statistics. They cannot confer authority.
3. Multiple candidate decision methods propose actions and a no-action alternative. Method selection is task-specific; simple fixed and hysteresis rules are permanent reference policies.
4. An independent deterministic financial admission service enforces permissions, eligibility, capital reservations, leverage, concentration, liquidity and other hard limits. Learned penalties cannot replace it.
5. Execution realizes admitted intents; the authoritative ledger records actual fills, fees, cash, positions and obligations. Reward comes from reconciled economic outcomes, not a policy's self-reported score.
6. Monitoring can shrink admissible exposure, abstain, or request reassessment. Adaptive learners may propose changes only within already approved bounds.
7. Research training, candidate selection, protected confirmation, promotion, and ongoing monitoring have distinct owners and artifacts. The generator cannot revise its evaluation after seeing protected outcomes.

No learner may change mandates, eligibility, accounting, reservations, risk limits, custody, credentials, protected evaluation, or promotion authority. Online financial exploration is prohibited in this assignment and is not a proposed shortcut to learning.

## 3. Method-to-responsibility hypotheses

| Method | Strongest initial fit | Principal qualification |
|---|---|---|
| Supervised prediction | Return/cost/liquidity/default/event estimation | Forecast accuracy is not net decision value; temporal leakage and calibration matter. |
| Bayesian updating | Beliefs about parameters, regimes and thesis assumptions | Priors and likelihood misspecification can make confidence misleading. |
| Online learning/ensembles/MoE | Bounded forecast reweighting and approved-expert selection | Delayed outcomes, correlated experts, turnover and forgetting constrain speed. |
| Change detection | Data/forecast residual deterioration and conservative abstention | Detection is not economic regime identification; false alarms and recovery costs need accounting. |
| Contextual/nonstationary bandits | Bounded research-compute allocation; potentially strategy selection with logged feedback | Bandits omit state-changing consequences unless state is explicitly expanded. Portfolio impact and switching costs may invalidate this abstraction. |
| Classical portfolio optimization | Allocation with transparent constraints, risk budgets and costs | Forecast/uncertainty inputs remain uncertain; numerical feasibility does not prove desirability. |
| MPC/robust stochastic control | Turnover-aware allocation, inventory, execution, hedging | Model errors and tail/liquidity stress must be tested; robust uncertainty sets may be wrong. |
| Tabular RL | Small finite diagnostic environments with exact control oracles | An engineering/scientific test instrument, not evidence of real-market alpha. |
| Deep RL | Nonlinear, high-dimensional sequential control when classical approximations demonstrably lose value | Data hunger, seed variability, simulator error, partial observability and maintenance burden must be justified. |
| Offline RL | Learning bounded policies from sufficiently supported logged decisions | Unsupported actions and changing market dynamics defeat naive counterfactual claims. |
| Model-based RL | Learning decision-relevant dynamics, then controlled planning | The policy can exploit learned-model errors; uncertainty calibration is critical. |
| Hierarchical/distributional/constrained RL | Task decomposition, return-distribution modeling, and soft constraint optimization | Hierarchy adds interfaces; distributional modeling does not guarantee tail calibration; expected constraints do not enforce every action. |
| Meta-learning/evolutionary search | Experimental research on transfer and hypothesis discovery | Expands the hidden trial count; out-of-task transfer and protected-holdout contamination remain fundamental. |

## 4. Financial information and counterfactual limits

A price tape can support frictionless price-taking counterfactual holdings under a declared model. It does not show how a different real order would have filled, changed queues, affected prices, consumed collateral, or altered other participants' responses. Offline RL is not the same as repeatedly interacting with a historical backtest simulator. The former faces behavior-policy support and distribution shift; the latter adds simulator assumptions that need independent validation. Levine et al. describe these offline-learning limitations; CQL proposes pessimistic values but does not remove data-support or model-misspecification limits. [S07-02](https://arxiv.org/abs/2005.01643), [S07-03](https://arxiv.org/abs/2006.04779)

Off-policy evaluation requires an explicit estimand, supported actions, decision-time covariates, and assumptions about the data-generating behavior. Doubly robust estimators can reduce variance and bias under their assumptions but are not an identification device for unobserved, unsupported actions. Long-horizon weighting can have severe variance. [S07-04](https://proceedings.mlr.press/v48/jiang16.html)

The system must distinguish prediction horizon, observation interval, action frequency, execution horizon, holding period and rebalancing period. Time aggregation and latent liquidity/regime state often make an observed-feature process partially observable. Claiming a Markov state simply because a vector is named `state` is scientifically insufficient.

## 5. Stable adaptation and honest objectives

Adaptation has a total economic cost: trading/hedging turnover, switch liquidation, queue loss, financing, retraining compute, evaluation latency, temporary abstention, false-positive regime switches, and catastrophic forgetting. Evaluate net incremental utility after those costs, uncertainty, and maintenance. Penalize rapid weight motion, use minimum dwell/cooldown and bounded update rates where justified, preserve a fixed reference policy, and require rollback. Every such mechanism can delay response to a true structural break; responsiveness and false alarms must be measured jointly.

Reward must be causally available and derived from a correct ledger, including costs and terminal inventory/obligations. Risk penalties are objective preferences, not hard safeguards. Raw return, Sharpe ratio, marked-to-model value, turnover-free paper profit, and liquidation-free episode endings are each possible reward-hacking targets. Robustness requires deliberate simulator-abuse tests and economic ledgers independent of the learner.

## 6. Strongest defensible RL opportunities and exclusions

Conditional high-potential applications are bounded execution/inventory control and hedging where actions affect future state, delayed costs matter, the task repeats frequently, and a validated simulator plus classical controller creates credible comparison. Another plausible application is research-resource scheduling where controlled exploration consumes bounded compute rather than financial capital. Allocation among preapproved strategies is a conditional research question; a bandit or robust multiperiod optimizer may capture its useful structure more cheaply.

Deterministic mechanisms dominate permission checks, accounting, reservation arithmetic, order lifecycle reconciliation, emergency limits, and promotion authority. Classical optimization/control should lead when constraints and dynamics are known or convex. Deep RL is unjustified merely because the product ambition is broad or adaptive.

## 7. Frozen experimental intent

Use a small finite-horizon, finite-state, inventory/turnover-cost problem, with causal observable signals and an independent hard action gate. Compare a tabular learned policy with an exact DP oracle, no-action, fixed exposure, one-step and hysteresis/MPC-style baselines. Separate fitting, validation selection and protected final draws; fix multiple training seeds and stress cases. Preserve original trials including failed ones. Independently audit conservation of cash and inventory and verify the DP using a distinct enumeration/recursion. Include a structural shift and the cost of switching; do not infer real alpha, safety certification, market generalization, or real-capital authority from this toy.

## 8. Framework reuse hypotheses

Gymnasium is a useful standardized environment interface. Its documentation distinguishes true task termination from external truncation: only true termination removes bootstrap value, and remaining time belongs in a finite-horizon observation. SB3 offers reference RL implementations but explicitly warns about training instability, seed effects and evaluation wrappers. TorchRL offers modular TensorDict/collector components and similarly distinguishes reset flags from terminal bootstrap semantics. FinRL supplies financial environment examples including transaction costs and non-negative balances; such features do not validate real fill quality, impact, custody, eligibility, or portfolio accounting. [S07-05](https://gymnasium.farama.org/tutorials/gymnasium_basics/handling_time_limits/), [S07-06](https://stable-baselines3.readthedocs.io/en/master/guide/rl_tips.html), [S07-07](https://docs.pytorch.org/rl/stable/reference/envs_api.html), [S07-08](https://github.com/AI4Finance-Foundation/FinRL/blob/master/docs/source/finrl_meta/Environment_layer.rst)

## 9. Missing evidence and stopping principles

Realistic capacity, broker/venue access, owner jurisdiction, capital, instrument eligibility, data rights, account connectivity, cost calibration and staff are unknown. No real financial readiness claim is possible. Stop searching for more complex adaptive models when simpler methods meet the relevant objective or measured incremental benefit cannot cover added validation and maintenance. Stop a candidate immediately if evidence depends on leaked future information, fabricated fills, omitted terminal liabilities, or weakened hard authority boundaries. Project reconciliation follows only after freezing this document.
