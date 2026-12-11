# Frozen Independent Baseline — RL2

Date: 2026-12-08. Basis: both user briefs read in full. This document was written before reading repository code, prior audit, RL1 artifacts, or synthesis. The assignment supplied methodological questions about horizon alignment, shields, and support; those questions are acknowledged as framing, not accepted as findings. No project capability is asserted here. This is a first-principles target model and a set of falsifiable judgments; external corroboration and code reconciliation follow separately.

## 1. The underlying object is a controlled liability process

A capable adaptive financial system should select actions whose consequences can outlast the decision interval. Positions, unsettled fills, queued orders, reservations, borrowed inventory, collateral obligations, data-acquisition commitments, and compute jobs are state, not incidental implementation details. The first design question is whether an action changes the feasible actions, information, costs, or obligations available later. If it does not, and its utility is observed promptly, the problem may be supervised prediction, static optimization, or a contextual bandit. If its only effect is a known deterministic state update, mathematical optimization or model predictive control may deliver the desired adaptation without learning a value function.

A benchmark that merely gives a learner a sequence of prices has not established an MDP advantage. A sequence can supply autocorrelated covariates without action-dependent transitions. Inventory switching costs, capacity reservations, execution completion deadlines, experiment durations, information acquisition, and latent-regime inference can create genuine sequential structure. Each must be shown in the proposed use case and its comparator, not inferred from the phrase "dynamic allocation."

## 2. Compare policy classes on an identical decision contract

The contract specifies units, timing, available observations, admitted actions, transition and observation models, costs, episode termination, terminal obligations, initial distribution, and objective. Infinite-horizon discounted return, fixed-horizon cumulative cash flow, average reward, terminal utility, and drawdown-constrained wealth are distinct optimization problems. A method trained for one and scored on another can look inferior for mathematical reasons unrelated to its statistical quality. Finite-horizon baselines require remaining time in their state and an exact terminal condition.

The comparison ladder should be: feasible no-op/hold behavior; a documented fixed rule; myopic cost-aware control; classical dynamic programming where a small state permits it; receding-horizon robust or stochastic control; a contextual bandit where appropriate; then learned sequential policies. Include a controller plus regime/change detector and an uncertainty-triggered fallback among serious baselines. Do not equate static baselines with all non-RL methods. Record why a stronger baseline is unavailable if one is omitted.

## 3. Identification is a property of the evidence and assumptions

Logged-policy evaluation generally requires support for the decisions the target policy would make and sufficient observation of confounders. Knowing behavior probabilities helps evaluate supported actions; it does not identify rewards or transitions of never-observed actions without additional assumptions. Two worlds can generate identical logs while giving opposite value to an unsupported action. An estimator should abstain or return bounds in that case, not manufacture confidence.

Historical exogenous-price replay is a different evidence route. For sufficiently small price-taking positions, if prices do not depend on the evaluated action and action-specific wealth/cost transitions are explicitly specified, counterfactual wealth may be reconstructible even when no historical trader selected that position. This does not require propensities for a fictional logging policy. It requires defensible structural assumptions about impact, fill feasibility, fees, funding, price timing, available liquidity, and observing the relevant inputs. Counterfactual market fills and large-order impact usually violate the cheap version of those assumptions. The system should label which identification route supports each claim: logged behavior, structural replay, controlled simulation, prospective randomized trial, or a combination.

## 4. A shield changes the policy being evaluated

The raw proposal is not necessarily the action executed. A deterministic safety filter can map many proposals to one admitted action; a randomized or history-dependent filter creates a different transformation. The relevant behavior probability for admitted-action evaluation is the sum of raw probabilities over all proposals mapping to the same admitted action, conditional on all state used by the filter. Log raw proposal distribution, proposal, complete shield state/version, mapping or admission probabilities, admitted action, reason, and downstream execution outcomes. If the shield hides unobserved state or admission depends on future outcomes, a simplistic propensity correction is invalid.

Separate policy value conditional on present authority from value of the unconstrained proposal. A policy that frequently proposes forbidden actions may achieve acceptable admitted P&L by being constantly rescued. Measure proposal invalidity, intervention burden, concentration at constraint boundaries, fallback usage, and obligations retained after interventions. None of these metrics grants the policy authority to change the shield.

## 5. Partial observability and uncertainty require explicit representation

A state vector containing many indicators is not evidence that the process is Markov. Queue positions, latent liquidity, venue health, correlated strategy exposures, pending operational failures, and regime changes may be hidden. Distinguish aleatoric outcome variation from parameter/model uncertainty and ignorance of out-of-support regimes. Bayesian filtering, ensembles, robust optimization, change detection, conformal monitors under their actual assumptions, and carefully designed abstention can complement learning. Memory architectures are candidate estimators, not proofs that partial observability has been solved.

Simulation uncertainty must reach policy comparisons. Report sensitivity to spread/impact/latency/partial-fill models and the possibility that a policy wins only under a favorable simulator. A learner may discover useful policies or exploit a modeling defect; architecture should make both hypotheses testable. A worst-case robustness result only ranges over the uncertainty set actually specified.

## 6. Rewards must close the ledger

Use net wealth or cash-flow objectives with explicit valuation and liability accounting. Never let episode reset erase inventory loss, unfilled obligations, fees, financing, settlement exposure, or unfinished experiment costs. Terminal liquidation is one modeling choice; marking and carrying obligations is another. Liquidating can be infeasible, expensive, disallowed, or unsafe. The invariant is honest disposition of liabilities and authority, not universal flattening.

Hard limits on units, leverage, authorization, account ownership, data freshness, idempotency, and reconciliation are enforced independently. Penalties in reward do not establish hard safety. Risk-sensitive objectives should specify confidence, tail sample requirements, and time consistency. CVaR estimated from too few episodes is not tail protection. Potential-based reward shaping must preserve the chosen episodic boundary conditions before claims of policy invariance are accepted.

## 7. The most useful first trials may be nonfinancial, but not automatically RL

Research scheduling, resource allocation, and market-data acquisition offer low-capital-risk learning targets. Their scientific objective is harder than "more completed experiments": favoring easy studies or favorable results can corrupt discovery. Rewards need quality, novelty, negative-result value, uncertainty reduction, diversity, and compute cost, with frozen downstream scientific evaluation independent of the scheduler.

If each job is independent and its utility is promptly observed, a priority rule or contextual bandit is a serious contender. Genuine scheduling RL needs contention, heterogeneous durations, dependencies, deadlines, information coupling, or changing feasible sets. Before selecting a framework, collect a trace proving those features matter and formulate a small exact planning baseline. A scheduler can appear intelligent by exploiting arbitrary synthetic job distributions; this is mechanism evidence, not proof of project value.

## 8. Scientific selection is part of the controller

A credible trial freezes its contract, configuration, policy search budget, baselines, seeds, holdout schedule, acceptance threshold, and stopping rules. Record every failed run, tuning decision, and rejected policy. Evaluate paired differences where trajectories can share exogenous randomness, but do not pretend seeds are independent market regimes. Use regime-level uncertainty, prospective frozen policies, and meaningful cost/utility thresholds. The data used to choose the winner are not a clean confidence interval for that winner. Report scientific and empirical confidence separately.

Small exact problems are valuable for identifying conceptual errors and checking algorithm contracts. They cannot establish market alpha, safety of funded deployment, or superiority of PPO/SAC/offline deep RL. The next research budget should be earned by falsification performance and decision value, not by framework popularity.

## 9. Candidate disposition before repository reconciliation

Preserve deterministic authority and accounting. Adopt objective-matched baselines, evidence provenance, complete terminal liabilities, explicit policy and shield versioning, and supported evaluation contracts. Experiment with small finite-horizon control, shield-aware OPE, robust control plus learned forecasts, value-of-information acquisition, and contention-aware scheduling. Defer high-dimensional offline RL until admissible-action coverage and simulator assumptions are measurable. Defer multi-agent markets, world models, meta-RL, and autonomous policy evolution until they beat smaller comparators under frozen tests. Reject real-capital exploration, reward-only safety, opaque model-generated trades bypassing authority, and scientific claims derived solely from attractive backtests.

## 10. Bounded experiments proposed for this independent review

1. An objective-matched finite-horizon inventory/switching experiment: exact terminal boundary, uniform versus exploratory behavior data, finite-horizon empirical DP, the existing fixed Q reference if inspectable, and myopic/fixed controls. Separate a known-model oracle from estimated-model methods. Evaluate the same finite-horizon objective and account for terminal costs. The purpose is to isolate horizon/model/behavior effects, not tune a favorable DGP.
2. An exact shield pushforward/support counterexample: many-to-one proposal mapping, admitted-action propensities, analytically known policy value, wrong raw versus correct admitted weighting, an unsupported observational-equivalence pair, and a separate structurally reconstructible price-taking wealth example. Show which claims are identified under which assumptions. Report undefined ESS when every weight is zero.

This baseline is frozen after writing. Later corrections belong in the research report.
