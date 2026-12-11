# TradingGYM — reinforcement learning and adaptive decision systems

**Final integrated assessment — both dedicated RL reviews and their experimental reconciliation complete.** Research date: 8 December 2026, Asia/Tehran. Repository commit: `3459570ee606ccaf9a794bd7588503891012242f`.

## Decision

RL is a plausible research tool where actions materially change future feasible decisions, costs, information or obligations. TradingGYM should first make that sequential problem explicit and compare it with a strong objective-matched controller. An RL feature is justified by a useful measured advantage within a credible environment and evaluation design. The present investigation establishes mechanisms and prerequisites, rather than a project-specific profitable learned policy.

The recommended architecture is a bounded research adapter: a policy proposes targets or parameters; exact accounting, feasibility and independently owned authority remain separate. The first useful experiment could be a low-dimensional execution/controller comparison or a genuinely constrained research/data allocation task. Actual queue contention, usable intervention data and the task's economic threshold must determine the choice. A bandit is a simpler comparator when there is no relevant carryover; dynamic programming or MPC is a stronger comparator when a small transition model captures it.

Two dedicated agents supplied separate fresh-context reviews. RL1 covers the full algorithm/framework taxonomy, project mapping, six environments and three executed structural experiments. RL2 independently challenges objective alignment, behavior collection, policy support, shielded action evaluation and simpler control alternatives. Frozen baseline hashes and source read depths are retained. The agents share model capabilities; their agreement is not independent market replication.

## 1. What the current project already provides

The inspected `src`, dependency file and README did not reveal an existing general RL/Gymnasium training implementation. This is a scoped search, not a claim about every branch or private artifact. More useful than the absence of an RL label is the presence of reusable mechanics:

- Conservative paper execution, queue/depth replay, parent-like scheduling and explicit uncertain fills.
- Spot allocation/planning, exact monetary values, scoped reservations and protected financial boundaries.
- Deterministic adaptive combinations, cash candidates, forward research records and trial governance.
- A bounded research queue whose actual contention/value heterogeneity remains unmeasured.
- Separate research dependencies and a Rust financial/custody boundary that should not be absorbed into a trainer.

These foundations can support environments and comparators. Their presence does not establish that the real transition process is identifiable, the current host is qualified, or any policy has execution permission. Relevant source observations and limitations are in `02-rl-code-evidence.json`, `02-rl-research.md`, and the G2/G3/G5 reports.

## 2. Opportunity map: where adaptation may be useful

| Subsystem | Meaningful sequential structure | Strongest initial comparator | Conditional role for learning |
|---|---|---|---|
| Research/data collection | Resource contention, deadlines, complementary studies, delayed information and changing usefulness | FIFO/deadline/priority; explicit value-of-information rule with bounded bundle lookahead | Contextual bandit if actions are locally separable; SMDP only if carryover materially matters |
| Spot allocation/rebalancing | Turnover costs, reservations, risk limits and future opportunities | Cash/passive, fixed rule, no-trade region, constrained optimizer/MPC | Bounded residual or schedule selector after exact transition and cost parity |
| Fixed-parent execution | Remaining quantity, queue position uncertainty, cancellation, latency and deadline | IOC/TWAP/catch-up/depth-limited rules; simple recalculating controller | Discrete action menu or bounded continuous residual; no change to the parent mandate |
| Inventory/hedging | Position-dependent risk, nonlinear exposure and terminal liabilities | Inventory skew, delta/other valid analytical hedge, constrained control | Risk-sensitive policy where permitted instruments and credible dynamics exist |
| Treasury/cross-venue resources | Capital locked in transit, settlement delays, borrowing/collateral and blocked routes | Deterministic prefunded flow, scenario buffer rule, stochastic optimization | SMDP or hybrid planner for large state spaces after access and delay evidence |
| Operational diagnostics | Costly measurements and delayed incident knowledge | Deterministic checks, explicit incident protocol, simple anomaly ranking | Advisory prioritization within a bounded task; no uncertain-order retries or inferred permission |

The map is deliberately broader than directional alpha. A cost/fill predictor or collection policy can be useful without forecasting market returns. Conversely, making a parameter adaptive creates a new evaluated policy; it does not inherit the validity of the old fixed rule. [RL-P03–P16; G3-R2/R4/R6/R8; G4-05/G4-06; ROOT02/07/08]

## 3. Algorithm choices and their prerequisites

The complete matrix in `02-rl-algorithms.md` explicitly dispositions every family in the dedicated brief, including tabular, value-based, policy-gradient, actor-critic, distributional, hierarchical, multi-agent, offline, model-based, Bayesian, robust, risk-sensitive, continual, transfer, imitation and neuro-symbolic approaches. These categories overlap; representation, data regime, objective and decision structure are different design axes.

| Stage or problem | Suitable comparison set | What must be established first |
|---|---|---|
| Small known/estimable dynamics | Exact DP; estimated-model DP/MPC; tabular Q/SARSA | Same horizon, discounting, terminal state and information; model-identification assumptions |
| Immediate contextual choice | Fixed contextual rule; contextual/nonstationary bandit | No material ignored carryover; measurable costed outcome; logged randomization where used |
| Discrete sequential menu | Fitted linear/tree Q; tabular references; Double DQN as later neural challenger | Credible transitions and enough data; fixed search budget and support |
| Larger continuous control | Constrained optimization/MPC; PPO; bounded SAC/TD3 comparison | Action feasibility, reward scale, sufficient simulation and conservative stress evaluation |
| Fixed logged trajectories | Behavior cloning; supported rule; IQL/CQL | Identification, state/action coverage, policy-plus-filter definition and independent evaluation |
| Tail-sensitive control | Scenario/CVaR optimization; utility-based control; distributional/risk-sensitive RL | Sufficient tail evidence, horizon-consistent risk measure and calibration |
| Hierarchical or multi-agent setting | Explicit fixed hierarchy; independent controllers; validated interactive simulator | Demonstrated interaction need, opponent/transfer uncertainty and tractable evaluation |
| World models/transfer/foundation policies | Simple transition/forecast model plus planner; frozen representations | Intervention fidelity, temporal provenance, uncertainty and cross-task validation |

PPO is a practical reference implementation choice, not a financial guarantee. CQL/IQL address aspects of offline distribution shift, while leaving data identification and environmental validity as prerequisites. Decision Transformers can condition on lucky trajectories or infeasible desired returns; they need matched behavior-cloning and value-learning comparisons. A distributional critic describes a fitted return distribution and does not automatically quantify epistemic uncertainty or enforce a pathwise limit. [RL002–RL010, RL018; selected source/read-depth records]

Deep, hierarchical and multi-agent methods should remain explicit research options. Deferring them until their prerequisites hold is compatible with an ambitious program. The user should be able to see the hypothesis, data need and simpler comparator that would cause each option to become relevant.

## 4. Six environment specifications

`02-rl-environments.md` contains the complete state, observation, action, transition, reward, episode, constraint, fallback and evaluation specifications for six separate environments. They should share semantic interfaces while retaining different decision clocks and terminal obligations.

| Environment | Required observed state/history | Admitted action and transition | Reward/terminal treatment |
|---|---|---|---|
| Research/data SMDP | Queue, remaining budget, deadlines, available evidence, task dependencies and unresolved outcomes | Select a bounded job/measurement or stop; duration and resulting evidence advance time | Costed decision improvement when resolved; unfinished work and expired value remain explicit |
| Spot allocation POMDP/CMDP | As-known features, prices/rules, holdings, reserved resources, prior target and data quality | Target weights/lots within an allowed menu; exact feasibility, fills and fees determine next state | Incremental utility after costs/risk; mark and liquidation assumptions separated; terminal holdings recorded |
| Parent execution SMDP | Side, remaining quantity, deadline, order/fill/cancel states, book/queue evidence and latency | Submit/cancel/replace/hold within fixed authority; partial fills and uncertain effects persist | Completed-parent cost/risk; residual quantity cannot disappear through episode termination |
| Hedging/inventory | Exposure, inventory, allowed hedges, collateral, rules and market uncertainty | Bounded hedge/quote/inventory target; independent limits govern admission | Utility or risk measure matched to horizon; financing, fees and remaining liability retained |
| Treasury/network flow | Balances by availability state, issuer/venue exposure, routes, funding and settlement history | Reserve/route/hold within an explicitly permitted model | Accessible wealth/resource use; transit and debt remain state at termination |
| Operational diagnostics | Incident history, observation freshness, uncertainty, budget and permissions | Select a bounded diagnostic or recommend a restricted response | Useful information/incident resolution less cost; no learned definition of authorization or truth |

Finite-horizon environments must include remaining time in the decision state when the optimal action depends on it. Administrative truncation and actual task termination require distinct treatment. A fixed-parent execution task also differs from discretionary trade admission: no action can be optimal before accepting an obligation and incomplete afterward. [RL environments; G3 completed-parent experiment; RL2 primary time-limit review]

## 5. Financial objective and reward design

A reward is an accounting and mandate specification before it is a learning signal. It needs a unit, time basis, comparator and terminal convention. Gross marked P&L, realized proceeds, incremental wealth, log utility, risk-adjusted surplus and implementation shortfall answer different questions. Financing, fee asset, slippage/impact, inventory and unfinished quantity should be represented explicitly rather than hidden in a convenient scalar.

For a fixed execution task, the report should show filled cost, residual obligation, deadline completion and remaining order exposure together. A shadow penalty can explore preference sensitivity; it is not an executed closeout cost. For portfolio control, entry, switching and terminal treatment must match the benchmark. For treasury, inaccessible collateral and unsettled assets cannot be treated as immediately spendable cash.

Expected-cost CMDP restrictions and reward penalties may guide optimization but do not replace independent monetary, permission or pathwise constraints. A finite penalty can be dominated by a sufficiently large modeled reward. Risk-sensitive objectives also require a stated horizon and interpretation: tail optimization on limited stress data is uncertain even if the solver converges. [RL1 E3; G3 experiment; FIN-R05/R06; SAF-R02/R03]

This is an operational separation argument, not a theorem that penalties can never express constraints. With known bounded rewards and exact optimization, a suitable penalty can sometimes reproduce a constrained mathematical optimum. An approximate learned policy still does not authenticate authority, establish current resources or repair an omitted liability. RL2 makes that qualification explicit.

## 6. Safe research integration

The proposed boundary has five responsibilities:

1. **Observation:** construct as-known inputs, allowed actions, model/rule versions and explicit missingness.
2. **Proposal:** produce a raw bounded action or target under a pinned policy.
3. **Admission:** independently check resources, exact units, constraints, permissions and unresolved effects.
4. **Transition:** apply the modeled admitted action through exact financial/lifecycle mechanics and retain outcomes/obligations.
5. **Evaluation:** an independently owned evaluator reconstructs policy value, failures, support, trial selection and uncertainty.

Record both raw and admitted actions, the mask/filter version, rejection reasons and probability information appropriate to the chosen evaluation representation. A favorable result may inform research review; it does not enter the protected financial authority path automatically. Separate research and funded stores remain separate.

The fallback is task-specific. Blocking new orders can preserve admission safety while leaving existing exposure. Automatically flattening can introduce slippage, duplication or an unauthorized action. A controller needs an explicit restricted behavior, retained obligations and permitted recovery. The existing owner's recovery exceptions remain unchanged. [RL-P01/P02/P12; SAF sections 3–6]

## 7. Offline identification and the probability contract

Historical prices and historical interventions are different evidence. Under an explicit small-price-taking assumption with exogenous returns and known accounting/cost rules, alternative portfolio wealth can be reconstructed without logged behavior propensities. That is a structural replay model. It must be stress-tested at the size, liquidity and impact boundary where exogeneity ceases to be credible.

Queue priority, market impact, venue response and action-dependent measurement usually need stronger intervention evidence or defensible model assumptions. More OHLCV rows cannot identify an unsupported action's consequence. RL1's two-world experiment makes the distinction exact: identical logged observations can coexist with opposite target-policy values. Zero importance weights do not supply a meaningful effective sample size or a value estimate. [RL1 E2; RL002/003/007; G3 replay limits]

RL2 supplies an important refinement for action filters. Let a raw proposal be \(u\), an admitted action be \(a=S(s,u)\), behavior probabilities be \(b(u\mid s)\), and target probabilities be \(\pi(u\mid s)\). For a fixed deterministic filter, admitted probabilities are the sums over all proposals mapping to the same action:

\[
b_A(a\mid s)=\sum_{u:S(s,u)=a}b(u\mid s),\qquad
\pi_A(a\mid s)=\sum_{u:S(s,u)=a}\pi(u\mid s).
\]

Two evaluation representations can be valid. Raw-proposal importance sampling uses the probability of the **actually sampled raw proposal** and evaluates the fixed policy-plus-filter composite. Admitted-action importance sampling uses \(\pi_A/b_A\), under the corresponding history and outcome assumptions. Treating an admitted action label as if it were the sampled raw proposal mixes representations and can bias the answer. Changed filters, hidden internal state and continuous densities require additional care. The final RL2 report contains exact calculations and support limitations.

Importance sampling, doubly robust estimators, fitted-Q evaluation and model-based evaluation each have distinct variance, modeling and identification requirements. Agreement among estimators that share a wrong structural model is not independent validation. Effective sample size is a diagnostic rather than a certificate of no confounding. [RL1 OPE matrix; RL2 independent report; Jiang and Li primary source]

## 8. Executed independent structural benchmarks

### RL1: useful carryover, shift failure and unidentified actions

The switching experiment has 32 seeds, four switching costs, two evaluation persistence settings, 128 training runs and 256 evaluation cells. It compares fixed tabular Q, estimated-model control, a myopic bandit and flat. At switching cost 0.12 and stable persistence 0.90, the reported mean arbitrary reward per step is 0.013021 for Q and 0.016296 for estimated-model control, while the myopic policy is zero. At shifted persistence 0.55 the respective means are −0.047102 and −0.067952; flat remains zero.

This establishes a particular mechanism: carryover can make a myopic decision inadequate, and a frozen sequential policy can fail after a change. It does not rank RL against all control methods or establish a financial signal. The original DP optimizes a discounted infinite horizon while reporting finite mean reward; its result is not an exact finite-horizon upper bound. Behavior collection also used a Q-exploratory stream. Those limitations motivated RL2's independent follow-up rather than post hoc replacement of the original results.

RL1's other executed tests show unsupported-action nonidentifiability and a counterexample in which increasing modeled upside defeats the tested fixed penalty. They also preserve terminal obligations that a naive reward can omit. Root independently read and reran the implementations; substantive results matched, with runtime-only JSON differences. [02-rl-experiment-results.json; 10-root-reproduction-results.json]

![RL1 compares every preregistered cost and persistence cell. Rewards are synthetic arbitrary units; the original DP objective limitation remains explicit.](12-rl-regime-figure.png)

### RL2: independent objective alignment and action-filter evaluation

RL2 retained the original policies and added 32 policy-independent uniform-action datasets, 64 new Q fits, 384 seed/cost/horizon/regime evaluation cells and 12 policies per cell. The matched objective includes an initially flat position, undiscounted finite rewards and a costed terminal close. Stationary policies use a matrix-power expectation; finite policies use a separate backward recursion. Forty-eight short-horizon mathematical checks agree within `2.22e-16`, and the true-model finite oracle weakly dominates every evaluated policy for its matching known model.

At switching cost 0.12, persistence 0.90 and horizon 5,000, fitted finite-horizon control scores approximately **0.01597219** arbitrary reward units per step, compared with **0.01302474** for the original fixed Q policy and **0.00908165** for the uniform-stream Q policy. The original controller's horizon correction is only about **0.00001539** per step there, while it is about **0.00385** at horizon 20. The long-horizon control advantage therefore survives the objective correction. This is a comparison of specified fitted procedures; Q was not retrained as an optimal time-aware finite-horizon learner.

The negative high-cost result matters equally. At cost 0.30 and stable persistence, the true-model oracle, flat and discounted control score zero. Uniform-data fitted finite DP loses about **0.00003995** per step at horizon 5,000. Small spurious fitted long-run drift induces unnecessary positions. Matching the objective fixes one source of error while leaving parameter/model uncertainty. The report proposes shrinkage or robust control as a later comparison; it does not retune the result away.

The registered CUSUM-plus-fixed-controller experiment adds a transparent adaptation alternative. It knows the alternative persistence distribution, but not the change time, and moves to flat after detection in this fully liquid toy. In the chosen shift episodes it scores **0.007624**, versus **−0.016732** for frozen Q and **−0.025485** for frozen control. Under stationarity it loses **0.001675** per step relative to fixed control and raises **9 false alarms in 32 episodes**. Adaptation has an observable cost. The known alternative, irreversible fallback, two selected scenarios and toy exit permissions limit transfer.

The exact action-filter example yields:

| Evaluation representation | Expected estimate | Variance per hypothetical IID draw | Meaning |
|---|---:|---:|---|
| Correct raw-proposal importance sampling | 1.8 | 3.893333 | Evaluates the fixed policy-plus-filter composite using the proposal actually sampled |
| Correct admitted-action importance sampling | 1.8 | 3.24 | Aggregates probability over proposals producing the same admitted action, under outcome sufficiency |
| Admitted label with a raw-label probability | 2.5 | 6.25 | Mixes representations and is biased in the constructed example |

The variances are exact theoretical per-draw quantities, not empirical market uncertainty. Normalizing the incorrect weights still gives the wrong value, approximately 1.85185. A separate unsupported two-world example remains unidentified; a separate structural price-taking example computes net 2.6 under explicit exogenous-price/full-fill/known-fee assumptions and −1.4 under a declared additional impact charge. These values establish conditional mechanisms and do not estimate real policy performance.

Root read the entire frozen design and 372-line implementation, then reran an isolated copy. The result JSON matches after excluding runtime; all **162 raw files** and all saved arrays are identical. An unused alarm-label boundary was disclosed: a hypothetical alarm exactly after step 2,000 would be misclassified as post-change; none occurred in the saved experiment, so values/counts are unaffected. The frozen results are preserved. [09-rl-independent-research.md; 09-rl-independent-experiment-results.json; 10-root-rl2-reproduction.json]

The exact E1 intervals describe training-seed variation conditional on known synthetic dynamics. Detector intervals additionally include the generated episode paths. Neither represents independent market regimes, a multiple-testing-adjusted discovery or sustainable profitability.

### Adjacent evidence that affects RL design

The general reviewers supply relevant counterexamples: incomplete execution can appear cheap; improved forecasts can cause excessive turnover; local receipt freshness can fail to identify current resources; and individually unhelpful studies can be jointly valuable. These justify better environment and evaluator design. They do not prove that a neural policy solves the resulting task. [G3/G4/G5/G6 experiments]

## 9. Framework selection and build/adopt decisions

The framework matrix has 16 entries: Gymnasium, Stable-Baselines3, CleanRL, Ray RLlib, TorchRL, FinRL, FinRL-Meta, TensorTrade, Qlib, ABIDES, PettingZoo, JAX/PureJaxRL, d3rlpy, Acme, Dopamine and RL4CO. FinRL-Trading appears as a successor-project reference, not a separately reviewed entry. Source/read depth and maintenance/version caveats are explicit; no broad framework performance bake-off was executed.

Preserve local instrument/venue semantics, exact accounting, temporal contracts, trial identity and custody. Adopt a standard research environment interface and one well-understood trainer only when the environment is meaningful. Integrate mathematical optimizers and offline learners as optional, replaceable components. Keep the existing lean installed dependency boundary.

A finance-branded RL environment can supply examples, but its default price-taking, cost, shorting, timing or terminal conventions must be checked. A whole-platform migration is unsupported. Distributed rollout infrastructure requires measured scale and operating capacity. Current licenses and exact checkpoint/data rights must be reviewed at the component and intended-use level. [02-rl-frameworks.md; ENG framework matrix; RL-P18]

## 10. Research sequence, resources and stopping rules

| Stage | Reviewable output | Decision gate |
|---|---|---|
| Formulate | One precise task, timing, action set, exact obligations and minimum practical benefit | Stop if the real problem has no meaningful sequential structure or valuable outcome |
| Establish comparators | Simple rule, objective-matched DP/MPC where possible, fixed adaptation, complete accounting trace | Resolve objective/terminal mismatch before learning |
| Qualify data/simulation | Availability/support/fidelity record and stress fixtures | Stop value claims where required interventions are unidentifiable |
| Run one bounded learner | Fixed seeds/search budget, complete trials and unchanged independent evaluator | Require practical gain after uncertainty, costs and maintenance |
| Confirm prospectively in research | Frozen policy, immutable data/rule/filter tuple, all abstentions and failures | Stop when gain disappears or assumptions become stale |
| Consider another scope | Named owner, data/resources, operating case and separately authorized actions | Research success supplies evidence, not execution permission |

Small analytical/finite-state studies and interface work are CPU-scale. A first optional deep reference should fit within a single modest compute budget chosen for the task; there is no evidence here requiring a cluster. RL1's planning estimates place an offline IQL/CQL comparison at roughly two to six researcher weeks **after suitable logs exist**, with replay memory and data quality often more limiting than model size. These are estimates, not measured delivery quotations.

The integrated backlog items X12–X14 specify the scheduler, matched-control and supported-offline branches. Related X01–X03, X08–X10 and X17 are prerequisites or adjacent tests. The scientific value of an experiment may be the decision to retain a simpler controller or to collect better observations. [02-rl-proposals.json; 16-experiment-backlog.json]

## 11. Ambitious hybrid hypotheses and rejection conditions

**A residual controller can exploit useful state without owning financial truth.** Test it against the complete fixed controller under identical state, constraints and costs. Reject adoption if gain is a simulator artifact, concentrated in unsupported conditions or smaller than the uncertainty and maintenance burden.

**A controller can use uncertainty about dynamics to decide when to abstain or collect evidence.** Compare a fixed conservative envelope and an explicit value-of-information rule before learning that decision. Test model misspecification, complementary observations, delayed labels and expired opportunities. Reject a policy whose benefit depends on its own model declaring itself confident.

**Hierarchical decisions can respect distinct clocks and obligations.** A slow research/capital budget and faster execution controller can share an explicit contract. Compare a fixed hierarchy first. Reject implicit propagation of authority or retraining one layer without reevaluating the dependent layer.

**A calibrated scenario ensemble can improve robustness.** Compare simple empirical/structural stress scenarios before a learned world model. Report which intervention properties are observed, assumed or unknown. Reject treating generated data as independent evidence of real policy profitability.

These are adaptation/combination hypotheses with substantial prior art. No general scientific originality or local economic benefit has been demonstrated. [RL1 hybrid register; ROOT01/02/07/08; G3-R8; G6 strategy study]

## 12. Failure register and deliberate exclusions

Major failure modes are leakage; mismatched horizons/reward units; underestimated trading/financing/terminal costs; unsupported actions; hidden confounding; wrong filtered-action probabilities; narrow regime coverage; weak comparators; simulator exploitation; repeated holdout use; excessive tuning; unstable updates; correlated ensemble errors; and confusing a learner's expected constraint with independent admission.

The rejected uses are learned authentication/accounting/reconciliation truth, autonomous expansion of permissions, uncertain-order retry agents, self-approved promotion, unrestricted funded exploration, and an unqualified financial world model treated as market truth. Deep and offline algorithms remain conditional options for legitimate research tasks; their names do not resolve missing evidence.

The consequential unknowns are actual point-in-time/action data, support and intervention fidelity, resource capacity, queue contention, user value, the economic threshold, and the intended operating responsibility. No new funded authority or production-readiness conclusion follows from this report.

## 13. Navigation and required-deliverable coverage

The complete 16-item RL requirement map appears in `17-requirement-coverage.md`/JSON/CSV. Start with this synthesis, then read `02-rl-research.md` and `09-rl-independent-research.md` for the two reviewers' reasoning. Use `02-rl-algorithms.md`, `02-rl-frameworks.md` and `02-rl-environments.md` for full comparison/specification tables. All proposal, experiment, source, code-evidence and raw synthetic-result registers remain in the package.

The evidence package distinguishes exact finite calculations, synthetic Monte Carlo results, source observations, externally supported methods, untested proposals and unknowns. Read depth is explicit, and original results are preserved when an independent reviewer identifies a limitation or a better comparison.
