# Frozen independent validation baseline

Prepared from the complete user brief and primary evidence, before inspecting any project source, previous investigation, root conclusion, or other specialist result. Date: 2026-12-08. Project capabilities and gaps: **UNINSPECTED**.

## 1. What must be established

An autonomous financial intelligence system should support research, information acquisition, analysis, allocation, execution and reconciliation as distinct responsibilities. Their shared objective is an explicitly chosen investor mandate, subject to feasibility, uncertainty and survival constraints. Maximizing a simulation score is not a sufficient objective. A system can deliver useful intelligence and research without proving trading alpha; neither research usefulness nor statistically significant returns establishes financial authority.

I will classify each consequential claim by its actual evidence: (A) mathematical identity or solver certificate; (B) synthetic mechanism demonstration; (C) calibrated structural simulation; (D) historical backtest; (E) prospective paper/shadow observation; (F) independently confirmed real-market outcome; (G) operational readiness; (H) explicit financial authority. These are different dimensions, not a ladder automatically climbed by running more episodes. A/B can support architecture or falsify an implementation but cannot independently establish D–H.

Validation should test conceptual soundness, the relevance of outcomes, implementation, and ongoing monitoring. The Federal Reserve's current SR 26-2 (17 April 2026) supersedes SR 11-7 and is a useful institutional analogy, not a rule assumed applicable to the owner. Its stated scope primarily concerns regulated banking organizations over $30 billion; no jurisdiction or size is assumed here. [VAL-S01]

## 2. First-principles financial state

State must include account/venue, instrument, currency, beneficial owner/mandate, settled and unsettled cash, inventory, reserved cash and inventory, debt, collateral, accrued fees/funding, transfers, pending/unknown orders, and valuation knowledge time. A policy's position variable cannot substitute for the financial ledger. Available purchasing power is a derived constraint using settlement and collateral rules, not simply the last observed account balance.

No action is economically empty when prior obligations remain. A stop command can cease new risk while unresolved orders fill, debt accrues, collateral varies, or assets cannot be liquidated. 'Safe', 'cash', and 'flat' require explicit, separate postconditions. A cancellation request is not a cancellation confirmation. Unknown external effects require reconciliation and conservative retained reservations. Do not equate rejecting a new proposal with removing existing exposure.

Shared capital demands atomic reservations and consistent exposure aggregation across strategies. Netting opposing positions may reduce external orders but does not erase the ownership or funding obligations of underlying mandates. Gross and net exposures, committed cash and mark-to-market wealth must be distinguished. A certificate of optimality is conditional on a correct feasible set and units; its validity cannot repair omitted fees, indivisibility, settlement lags, FX conversions, illiquidity or correlated stress.

## 3. Decision and reward semantics

Every comparison should explicitly identify observation cadence, information release time, feature lookback, prediction horizon, decision cadence, execution horizon, expected holding period, and rebalance period. No strategy receives future prices or same-period realized returns unless those are labeled an unattainable oracle. Cross-horizon policies must use the same available state when compared on capability.

For spot-like accounting, a basic independent check is cash plus marked inventory plus receivables minus debt and payables, with transfers and income separately reconciled. Wealth changes should agree with marked holdings, cash flows, fees and financing. A reward defined on position times return can be useful but may omit reserve constraints, wealth compounding, volume feasibility or terminal liquidation. Report it as the defined utility, not necessarily realized account return. Discounted rewards are not automatically investor returns, and penalties do not enforce a hard constraint unless a separate guard prevents violations.

Cost units must be explicit. Basis points of traded notional, basis points of account value, dollar costs, return units and utility units cannot be silently interchanged. Entry, exit and reversals should be tested separately. A +1 to -1 change generally trades two units, and terminal liquidation is another trade when modeled. One-way cost versus round-trip break-even thresholds are a priority boundary. Policies compared under different liquidation conventions do not have a fair economic comparison.

## 4. Experimental evidence and independence

The unit of replication matters more than the number of CSV rows. Repeating many policies over the same generated market paths creates paired outcomes, not independent markets. Multiple random seeds help quantify stochastic training variation but do not cover structural uncertainty. RL evaluation literature documents sensitivity and uncertainty in reported results; this calls for seed distributions, paired comparisons where justified, and confidence statements tied to the actual experimental unit. [VAL-S02, VAL-S03]

A complete trial census should include all candidate policies, hyperparameters, selection steps, failed runs, discarded designs, and post-result repairs. Synthetic test seeds held out from fitting are useful implementation checks; they are not independently escrowed confirmation data when the same authors know the generator, can inspect its parameters, and can redesign the experiment after results. A separately implemented evaluator within the same author is an arithmetic cross-check, not independent institutional validation. This reviewer has separate authorship and fresh task context but shares the same model family, workspace and tools.

Backtest selection can overfit even when individual computations are correct. Chronological training/validation/confirmation separation is necessary for temporal problems; purging overlap and respecting publication vintages matters. Adaptive reuse requires explicit accounting and suitable statistical procedures; ordinary holdout labeling does not restore independence after repeated feedback. [VAL-S04, VAL-S05]

Confidence intervals must match the claim. An interval over iid simulator replications addresses Monte Carlo uncertainty conditional on that simulator. It does not quantify error from misspecified returns, liquidity, costs, or investor eligibility. Stress testing is a counterexample search, not a calibrated probability forecast unless justified externally. Failure to find a counterexample is not proof of safety.

## 5. RL and classical control challenge priorities

Before endorsing RL, state the decision where sequential learning adds value. Compare cash/no action, static feasible policies, transparent rules, estimated-model dynamic programming or model predictive control, and a correctly scoped oracle. Ensure policies see the same state and costs; give conventional baselines competitive estimation and tuning budgets. Distinguish algorithm quality from privileged simulator knowledge.

A true-model dynamic program can bound expected attainable utility within a fully specified finite MDP if its transition law, reward, action feasibility and terminal condition match the evaluator. It does not generally bound each realized sample path. A pathwise oracle that sees future outcomes is an upper bound on information, not an implementable policy. Estimated-model DP is a fair learned baseline only if estimation data and selection rules match the learning system. RL failures in a small MDP can falsify broad claims of necessary superiority but cannot show RL never helps in other problems.

Inspect Bellman timing, action effects, transition dependence, reward observation, discounting, exploration, state sufficiency, nonstationarity and bootstrap termination. In a partially observed problem, compare belief-state or explicit-memory alternatives rather than claiming a Markov proof from the observed variables alone. A risk-aware reward is not equivalent to a hard risk limit. A 'guard' must bind on some adversarial inputs and still account for existing exposure after rejecting a new action.

## 6. Monitoring and adaptation

Repeated 5% tests are not a 5% lifetime alarm policy. Under independent null tests, the probability of at least one false alarm after m tests is 1−0.95^m. Dependence alters the exact expression, but the union-bound family budget remains valid for valid marginal p-values. Monitoring should specify a family or sequential error budget, stopping/restart rules, distribution assumptions, detection power and delay, and research/switching costs. Time-uniform confidence sequences provide a primary methodological alternative under their own assumptions; they are not automatic immunity to nonstationarity or model misspecification. [VAL-S06]

Continual learning must preserve a fixed evaluation authority and reproducible model versions. An alarm may trigger investigation or demotion; it should not automatically authorize a more aggressive model. A study with genuine regime change should report both delay/power and false alarms; a null-only alarm study cannot establish adaptation value. A bounded optional experiment will compare naive per-test thresholds with explicit budgets under a known null/change process, measured in abstract monitoring-cost units rather than financial returns.

## 7. Predeclared review procedures

1. Inventory source/config/result hashes, author, trial count, data generation, information access and selection steps before running code.
2. Read code and protocol before executing in a reviewer-owned copy or isolated output path; preserve authors' original results.
3. Independently derive or enumerate small cases at consequential boundaries: conservation, exact budget, one-step Bellman value, round-trip costs, terminal inventories and reservation release.
4. Challenge at least one semantic boundary per study beyond rerunning author's assertions. Distinguish original study failures from reviewer test defects and corrected isolated scripts.
5. State result as supported, supported with limitation, contradicted, or unresolved. 'Review completed with limitation' is not financial readiness.
6. Publish exact reviewed artifacts, limitations, negative results, and corrections; do not silently repair original research history.

## 8. Acceptance and stopping rules

Synthetic studies may be accepted as mechanism evidence when code/result correspondence, applicable identities, relevant adversarial cases and scope labels hold. A policy performance claim needs a declared estimand, fair baseline, complete selection history and uncertainty commensurate with the design. Neither accepts a claim of market profitability without market evidence.

Financial authority remains outside all learned policies and this review. No experiment here authorizes trading, fund transfers, account access, deployment or relaxed safeguards. Missing owner mandate, jurisdiction, capital, instrument access and operational funding are unresolved prerequisites, not presumed positive facts.

Stop optional checking once material residual risks are documented and essential claims are either challenged or explicitly unresolved. Do not expand simulation counts to disguise missing empirical evidence. Prioritize a truthful narrower conclusion over a broad unsupported architecture claim.

## Primary evidence considered before freeze

- VAL-S01: Federal Reserve, SR 26-2 and revised model risk guidance, 17 April 2026; scope, supersession, conceptual soundness/outcomes/monitoring. https://www.federalreserve.gov/supervisionreg/srletters/SR2602.htm
- VAL-S02: Henderson et al., *Deep Reinforcement Learning that Matters*, arXiv:1709.06560, 2017 / AAAI 2018; stochastic variability, reproducibility and experimental reporting. https://arxiv.org/abs/1709.06560
- VAL-S03: Agarwal et al., *Deep Reinforcement Learning at the Edge of the Statistical Precipice*, NeurIPS 2021; uncertainty in few-run evaluations. https://proceedings.neurips.cc/paper_files/paper/2021/hash/f514cec81cb148559cf475e7426eed5e-Abstract.html
- VAL-S04: Bailey et al., *The Probability of Backtest Overfitting*, Journal of Computational Finance 2016, authors' manuscript; strategy-selection overfitting. https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf
- VAL-S05: Dwork et al., *The reusable holdout: Preserving validity in adaptive data analysis*, Science 2015, author institution record; adaptive feedback and holdout validity. https://research.ibm.com/publications/the-reusable-holdout-preserving-validity-in-adaptive-data-analysis
- VAL-S06: Howard et al., *Time-uniform, nonparametric, nonasymptotic confidence sequences*, Annals of Statistics 2021; arXiv v10 dated 23 November 2026 retrieved as of this study. https://arxiv.org/abs/1810.08240

These sources motivate validation design. They do not establish TradingGYM capability, applicable legal requirements, or prospective investment performance.
