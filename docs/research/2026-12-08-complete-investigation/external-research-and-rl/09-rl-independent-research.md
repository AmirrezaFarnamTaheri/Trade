# Independent RL and Adaptive-Control Review — RL2

**Status:** complete independent research snapshot and reproducibility package. **Date:** 2026-12-08. **Repository:** `3459570ee606ccaf9a794bd7588503891012242f`. This is the second dedicated RL review, independent of RL1 and separate from the six general reviewers. No main-repository files were modified, no credentials inspected, no funded actions taken, and no authority or safeguards changed.

## 1. Independent conclusion

The strongest defensible direction is a laboratory for comparing **complete decision systems**: causal observation, policy proposal, independent admission, actual transition, terminal liability and evidence about the result. A learned policy is one interchangeable component. TradingGYM has useful deterministic research and financial contracts, but implementation and static entry-path evidence do not establish operational availability, valid counterfactual fills or financial benefit. [RL2-C01–C10]

The independent follow-up substantially supports RL1's ordering of work: establish the decision contract, compare serious control and simple adaptive methods, and reserve neural RL for a demonstrated residual problem. It also sharpens five points:

1. **The horizon mismatch is real but does not explain away the long-horizon controller advantage.** At switching cost 0.12, persistence 0.90 and horizon 5,000, exact finite-horizon fitted control scores 0.01597219 reward units per step, versus 0.01302474 for RL1's fixed Q policy. Correcting the controller's horizon adds only about 0.00001539 per step at that horizon, but about 0.00385 at horizon 20. [RL2-E1]
2. **Matching the objective is necessary and insufficient.** At cost 0.30, exact-model finite DP and flat score zero; fitted finite DP trades on a small spurious estimated long-run drift and loses about 0.00003995 per step over 5,000 steps. The deliberately retained negative result motivates shrinkage, model uncertainty and conservative controls. [RL2-E1]
3. **A simple detector can beat frozen policies after a specified change, with a measurable price for false alarms.** In the registered shift scenario, detector plus fixed controller scores 0.007624 versus −0.016732 for frozen Q and −0.025485 for frozen control. Under stationarity, the detector loses 0.001675 per step versus the fixed controller and alarms in 9 of 32 episodes. The alternative distribution is known to the detector; this is favorable information and no general robustness result. [RL2-E1]
4. **Raw proposal probabilities are not inherently invalid after shielding.** Proposal-level importance sampling is valid when the likelihood ratio is defined for the sampled proposal and the target includes the same shield. Admitted-action evaluation uses the pushforward probability mass. Mixing the admitted action label with a raw-action denominator is wrong. The exact example gives 1.8 for both valid estimators and 2.5 for the mismatched estimator. [RL2-E2; RL2-S02, S06]
5. **The research queue does not yet justify a learning pilot.** Its capacity of 16 counts queued plus running jobs; the supervisor launches two workers. Static API wiring exists, but no actual workload trace establishes frequent heterogeneous contention, a reliable scientific utility signal or advantage over a simple scheduler. [RL2-C01–C03]

These are synthetic mechanism and inference findings, not market alpha, safety certification or evidence that Q-learning, PPO, SAC, CQL or IQL are universally inferior or superior. No deep RL framework was installed or trained. The original Q policy still optimizes its fixed discounted objective; this review does not pretend to have retrained an optimal time-aware Q learner.

## 2. Independence, scope and evidence quality

Both briefs were read in full before repository, audit or RL1 inspection. The first-principles baseline is frozen in `09-rl-independent-baseline.md`, SHA256 `e1ea401ba8f74c778671531783aee89551ee13235ad9ebb05700e77ba3d66a55`. The assignment supplied questions about horizons, support and shields; that framing is disclosed in the baseline. No prior audit or root synthesis was used to derive it.

After freezing, I read RL1's report, algorithm and framework matrices, environment designs, experiment source/configuration/results, experiment and proposal registers, code-evidence entries, and source/read-depth register. I independently inspected the relevant project paths and their callers. My external research concentrates on the specific disputes: finite horizons, OPE, resource-coupled bandits, model predictive trading, nonstationarity criticism and formal shielding. Six primary sources were read at documented selected depths; their published empirical results were not replicated. [RL2-S01–S06]

Evidence labels used here are deliberately distinct:

| Evidence | What it supports | What it does not support |
|---|---|---|
| Exact E2 algebra and rational implementation | Correctness of the stated probability/support examples | General financial identification or an arbitrary shield implementation |
| Exact E1 policy evaluation under a known DGP | Conditional expected policy value and finite-horizon oracle comparison | The existence of such signal/dynamics in any market |
| Seed-based E1 fitting comparisons | Variation from these fixed training procedures | Independent economic regimes, tuned algorithm-family superiority |
| Sampled change-detector episodes | Conditional finite-sample behavior under two registered scenarios | General adaptation, calibrated real-world alarm rates or safe flattening |
| Primary theory and selected methods | Conditional principles and established prior art | Unconditional deployment guarantees |
| Source inspection plus caller tracing | Implemented mechanics and a possible static path | Successful runtime reachability, authenticated session, calibrated economics or end-to-end safety |

The root independently reran the frozen experiment in an isolated directory: substantive results match after excluding runtime; all 162 raw files are byte-identical and all NPZ arrays match. See `10-root-rl2-reproduction.json`. This verifies repeatability and supports code review; it is not an independent replication of market performance or of the cited papers.

## 3. When sequential learning is justified

The presence of sequential timestamps does not establish a need for RL. The question is whether decisions change later obligations, feasible actions, information or resource availability enough to alter the best present action.

| Decision structure | Strong initial method | When a richer learning formulation earns a trial |
|---|---|---|
| Forecast a quantity from past observations | Calibrated statistics or supervised learning | A decision objective may improve training, but pure forecast accuracy is not an RL problem |
| Independent immediate action reward with unknown arm value | Contextual rule, supervised cost estimate, contextual bandit | Exploration has information value; physical transition modeling may be unnecessary |
| Known holdings update with switching/transaction cost | No-trade rule, small DP, robust optimizer/MPC | A complex persistent uncertainty or state interaction leaves a reproducible residual after those controls |
| Resource consumption couples otherwise independent actions | Budgeted/constrained bandit, primal-dual allocation | Delayed resource release, dependencies, busy workers and variable duration need an SMDP or scheduling model |
| Parent execution changes remaining quantity, queue and deadline | Causal cost/fill model plus TWAP/participation/MPC | A validated action-dependent simulator or supported data supports learned continuation/residual value |
| Action changes information as well as portfolio/resource state | Bayesian experimental design, value-of-information rule, dual control | Approximate belief-state RL can beat those baselines at a justified computational cost |
| Recovery, authorization and accounting | Deterministic state machine, invariant checks, authenticated capabilities | Learning may rank permitted diagnostics; it does not replace truth or authority |

Bandits are themselves sequential learning problems because actions reveal information. Therefore, "no physical action-dependent transition" does not mean learning or sequential exploration is irrelevant. It means the problem may admit a much smaller formulation. Conversely, observing switching costs establishes sequential control but does not establish that model-free RL is needed. The E1 state is just observed signal and previous holding; dynamics and reward parameters can be estimated cheaply, making small-model planning a particularly strong comparator.

Resource-bandit theory is useful prior art, but its assumptions matter: the inspected base formulation has fixed arm distributions, observed consumption and nonreplenishing budgets. Two parallel workers with jobs that release resources, unlock dependencies and return delayed scientific judgments do not automatically satisfy it. A known scheduling problem can remain an operations-research problem even when it is sequential. [RL2-S03]

## 4. Independent repository reconciliation

The exact file hashes and read depths are recorded in `09-rl-independent-code-evidence.json`. The table below describes selected static evidence, not a general audit.

| Project seam | Independently observed mechanics | Reachability and recommendation |
|---|---|---|
| `services/research_jobs.py` | Durable FIFO claim; queued+running bound 16; two worker loops; timestamps; uncertain interrupted work keeps its identity and disallows automatic retry | `api/server.py` installs research routes, which install the job supervisor conditionally on a configured root. No service was invoked and no production arrival trace inspected. Instrument before learning. [C01–C03] |
| `services/adaptive_twap.py` | Plans using earlier quotes/prints; unknown passive queue produces nonfill; equal full completion required for modeled cost comparison; paper-only report | `actions/execution_handlers.py` calls it for observed past windows. The action catalog says no browser form yet. Preserve it as a causal baseline; it is not a calibrated RL environment. [C04] |
| `domain/meta_combiner.py`, `domain/portfolio/meta_allocator.py` | Realized-outcome decay/shrinkage, bounded allocations and cash abstention; allocator calls combiner | Scoped search of production source found no `MetaAllocator` caller beyond its class/import/export. Do not call it the operational adaptive allocator. Use it as an inspectable research comparator after entry-path verification. [C05] |
| `domain/rebalance_planner.py` | Immutable spot holdings/quotes/constraints; precision, freshness, executable quote and no-leverage/no-short checks | Call sites appear in portfolio/reference/shadow research paths. Whole-path behavior and cost parity were not executed here. Preserve exact constraints around proposed targets. [C06] |
| `services/trading/capital_arbiter.py` | Scoped simulated lease grants post available-to-reservation transfers through an admission command; release requires residual quantity by asset | A reference-engine caller exists. This is not a second learner-owned capital ledger or native execution permission. Pending leases are sequential state. [C07] |
| `services/trial_governance.py` | Active trial checks, passive-forward exceptions, family-attempt and release fields; registration callers in research protocol and prospective comparisons | Fields and call sites do not prove that every adaptive policy/seed/checkpoint search is counted. Extend one existing governance path rather than creating a parallel uncounted trial registry. [C08] |
| `executor/exec-core/src/execution_admission.rs` | Pure advisory checks explicitly grant no funded authority | A favorable advisory result cannot become a capability. This is separate from the native path. [C09] |
| `executor/exec-svc/src/native_admission.rs` | Current reviewed ticket/context, fees/market, available/reserved units, inventory and ceiling checks; lease and durable hold retained before admitted order | `vault_submit.rs` calls admission and then the effect boundary. This establishes a static chain only; native runtime, authentication and end-to-end security were not tested. No learner gets access. [C10] |

An important environment-design issue appears in the paper TWAP semantics: missing quantity can expire at a retrospective window end, and the report labels unequal completion as not comparable. That can be appropriate for a preview. An RL fixed-parent mandate must independently decide whether abandoning quantity is permitted and how it is valued; it cannot inherit free expiration as an economic objective. The output's cancellation/expiration label does not prove that a real cancellation occurred. [RL2-C04]

## 5. Experiment E1: objective alignment, behavior-stream dependence and shift

### 5.1 Frozen design and exact objective

Configuration SHA256: `7f10379447b55f2ad057b2fe3cc506306b9fa91b92e7bb9c7fc37f5500a7a8f9`. Code SHA256: `a6462425698586754b20d8a610ea17281231adad5fef8731aa4801cf54d1cb69`. Both were frozen before execution. Original RL1 result input SHA256: `1649535e6d802292199a80dbc17c56c032f88bffbf4a6bbd980ea89eb5aff5d7`.

The DGP is unchanged from the relevant RL1 cells: an observed signal `s_t` in {−1,+1} persists with probability p; the exogenous increment is `0.04 s_t + Normal(0,0.10)`. Position `a_t` is −1, 0 or +1. Reward is `a_t R_t − c|a_t−a_(t−1)|`. Initial holding is zero; initial signal is equiprobable. The exact finite objective is the expected sum of those rewards minus `c|a_(H−1)|` for terminal closure, divided by H. Units are arbitrary additive reward, not percentage return or money. Shorts and immediate full fills belong only to this toy; they do not expand the project's spot action permissions.

The Bellman boundary is `V_H(s,h)=−c|h|`. At each earlier step,

`V_t(s,h)=max_a {a μ_s − c|a−h| + p_s V_(t+1)(s,a) + (1−p_s)V_(t+1)(−s,a)}`.

Remaining horizon is explicit and discount is 1. The finite oracle uses true test parameters. Fitted finite DP uses estimated training parameters. A discounted controller and fixed Q retain RL1's gamma 0.95 and Q learning rate 0.04. A time-aware finite-Q learner was not added; the comparison tests whether the proper planning reference changes the interpretation of the existing fixed Q benchmark, not whether all Q-learning implementations fail. [RL2-S01]

We reuse the original 64 Q/bandit/model records for costs 0.12 and 0.30. Separately, 32 policy-independent uniform-action datasets of 40,000 transitions each train 64 new Q and immediate-reward fits, with exactly the original Q settings. The alternative behavior explores all three actions equally. The full exogenous returns/transitions are observed, so fitted control is entitled to estimate them without action propensities under this structural DGP. This privileged known factorization is part of the task, not a universal advantage of planning over learning.

Registered evaluations use H in {20,200,5000} and p in {0.90,0.55}: 384 seed-cells, 12 policies each. Stationary-policy value uses an augmented Markov transition matrix power; finite policies use a separate backward expectation recursion. Forty-eight short-horizon cross-checks agree to at most 2.22×10^-16. The exact-model finite oracle weakly dominates every tested policy in every matching cell; maximum positive violation is zero.

### 5.2 Results: moderate cost and objective matching

All entries are exact expected net reward per step, averaged over 32 fitted-policy seeds. The oracle column uses true evaluation parameters. In shifted rows, the fitted policies are frozen from p=0.90 training.

| Cost | H | Test p | Original fixed Q | Uniform-stream fixed Q | Discounted fitted DP | Matched finite DP, uniform data | Exact finite oracle | Myopic/flat |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.12 | 20 | 0.90 | 0.003976 | 0.002155 | 0.005200 | 0.009048 | 0.009052 | 0 |
| 0.12 | 200 | 0.90 | 0.012146 | 0.008423 | 0.014920 | 0.015305 | 0.015305 | 0 |
| 0.12 | 5000 | 0.90 | 0.013025 | 0.009082 | 0.015957 | 0.015972 | 0.015972 | 0 |
| 0.12 | 20 | 0.55 | −0.052121 | −0.043750 | −0.074600 | −0.044550 | 0 | 0 |
| 0.12 | 200 | 0.55 | −0.047464 | −0.037709 | −0.068660 | −0.065655 | 0 | 0 |
| 0.12 | 5000 | 0.55 | −0.046967 | −0.037064 | −0.068026 | −0.067906 | 0 | 0 |

At H=5,000,p=0.90,c=0.12, finite DP fitted to the original behavior exceeds original fixed Q by 0.00294745 per step, with a 95% seed-bootstrap interval [0.00166309,0.00454661]. Replacing discounted DP by finite DP on those same fitted models adds only 0.00001538. Thus the original long-horizon superiority of that model controller is not an artifact created by the reported horizon mismatch. At H=20 the correction is materially larger. The new uniform-stream Q is worse in this cell, which demonstrates sensitivity of the fixed training procedure to behavior data; it does not prove that exploratory Q data is always superior.

These intervals cover variation of the fitted policies across synthetic training seeds. Evaluation expectation is computed exactly, so there is no Monte Carlo evaluation error in this table. The intervals do not include uncertainty about real market structure, simulator parameters, costs or independent economic regimes; they are descriptive conditional intervals, not a multiple-testing-adjusted algorithm-selection claim.

### 5.3 Negative result: exact objective, inaccurate model

At c=0.30,p=0.90,H=5,000, the true-model finite oracle, flat, immediate/myopic and discounted fitted controllers all score zero. Finite DP from uniform data scores **−0.00003995** per step, seed interval [−0.00004150,−0.00003718]. At H=200 its mean is −0.00013544. The uniform Q mean is −0.00000250 at H=5,000; the original Q stays flat.

The fitted models have small nonzero stationary unconditional means; uniform-data estimates range approximately −0.002061 to +0.002108, with mean absolute drift 0.000672. The true unconditional mean is zero. At H=5,000, 31 of 32 fitted finite policies enter a position from at least one initial signal, versus 4 of 32 at H=200. A long undiscounted horizon makes tiny fitted drift look worth paying the round-trip cost. The optimizer is optimizing its specified estimated model; the parameter error, not a Bellman error, causes the bad action. Diagnostic values and initial policies are retained in `09-rl-independent-model-diagnostics.json`.

This is a reason to compare shrunk/robust/Bayesian models, not to change the DGP, suppress the negative cell, or conclude that objective mismatch was beneficial in general. No favorable retuning was performed. An uncertainty-aware controller is a proposed next experiment, not a result of this one.

### 5.4 Registered detector extension

A fixed CUSUM uses the log likelihood ratio of signal persistence 0.55 versus 0.90, threshold 8, accumulated with a zero floor. It sees each transition only after it occurs; any detected change switches the next decision to flat permanently, with the exit and final closure cost included. It knows the alternative distribution but not the change time. This favorable specification, irreversibility and the toy's fully liquid authorized exit are explicit limitations.

We evaluate 32 fresh 4,000-step paired episodes in each of two frozen scenarios: p=0.90 throughout, and p changing from 0.90 to 0.55 after 2,000 steps.

| Scenario | Fixed controller | Detector + fixed controller | Frozen original Q | Flat | Alarm detail |
|---|---:|---:|---:|---:|---|
| Stationary 0.90 | 0.015983 | 0.014308 | 0.013009 | 0 | 9/32 false alarms |
| Change to 0.55 | −0.025485 | 0.007624 | −0.016732 | 0 | 2 pre-change false alarms; all remaining 30 detect; median conditional delay 19.5 steps |

In the change scenario, detector minus frozen Q is 0.024355 per step, paired seed interval [0.022180,0.026168]. Under stationarity, detector minus fixed control is −0.001675, interval [−0.002865,−0.000669]. This answers the narrow question of whether a simple change detector can outperform the frozen learned policy in this registered scenario: yes. It also shows why adaptation must pay for its false alarms. Unlike the exact E1 table, these intervals combine simulated path randomness and the assigned Q-training seed, conditional on the specified two scenarios.

A small unused diagnostic boundary was noticed during root review: a hypothetical alarm exactly after step 2,000 would still precede the first changed transition, but the code's label would count it as post-change. No saved alarm occurs at that boundary, so all reported values/counts are unaffected. Frozen code/results were preserved; future reuse should classify that boundary correctly. This is not concealed by a rerun or retuning.

Total original run time was 34.987 seconds on Python 3.12.16/NumPy 2.3.5 in the supplied environment. There were 1.28 million unique new recorded training transitions, reused for 2.56 million Q updates across 64 new fits, no failed trials and no result-based parameter changes. Runtime is not a portable performance claim.

## 6. Experiment E2: proposal probabilities, admitted probabilities and identification

### 6.1 Two valid sampling variables, one invalid mixture

Let raw proposal U have behavior probability b(u|x) and target probability π(u|x). A deterministic shield maps it to admitted action A=g(x,U). If the shield is unchanged, and the sampled proposal itself is retained, proposal-level IS can use `π(U|x)/b(U|x)` to evaluate the policy-plus-shield composite. It is not intrinsically wrong because the proposal was modified.

Alternatively, the admitted behavior probability is `b_g(a|x)=Σ_(u:g(x,u)=a)b(u|x)`, with target `π_g` defined analogously. If reward and transition depend only on the admitted action given the recorded state/history, admitted-action IS uses `π_g(A|x)/b_g(A|x)`. For a randomized shield, replace the indicator mapping by its conditional action kernel and sum or integrate. Continuous clipping/rounding can create probability masses at boundaries; a raw density evaluated at the clipped numeric action is not the probability of that mass.

In the frozen exact example, the raw proposals are long1, long2 and flat. Both long proposals map to admitted long1. Admitted long1 pays 2; flat pays 0.

| Raw proposal | Behavior probability | Target probability | Admitted action |
|---|---:|---:|---|
| long1 | 0.20 | 0.50 | long1 |
| long2 | 0.30 | 0.40 | long1 |
| flat | 0.50 | 0.10 | flat |

Thus the admitted behavior distribution is (0.50,0.50), the admitted target distribution is (0.90,0.10), and the true target value is 1.8.

| Estimator | Exact population expectation | Per-independent-draw variance | Population ESS fraction |
|---|---:|---:|---:|
| Admitted pushforward IS | 1.8 | 3.24 | 25/41 ≈ 0.60976 |
| Valid raw-proposal IS | 1.8 | 292/75 ≈ 3.89333 | 300/541 ≈ 0.55453 |
| Incorrect raw-action-label ratio attached to admitted actions | 2.5 | 6.25 | 729/1258 ≈ 0.57949 |

The incorrect estimator uses raw π(long1)/b(long1)=2.5 for **both** raw proposals that produced admitted long1. It assigns the wrong probability to the sampled variable. Its expected total weight is 1.35 instead of 1; even normalizing the weights gives 50/27≈1.85185 rather than 1.8. A superficially respectable ESS does not repair the error.

The pushforward calculation is a conditional-expectation reduction of the valid raw estimator when admitted action is sufficient for outcomes. In this example it removes within-admitted-action variability. That variance benefit is not universal if the proposal itself affects delay, intervention cost, operational consequences or hidden state. If long2 triggers extra work or a different outcome despite the same final quantity, that information must remain part of the modeled intervention/history. Likewise, a changing or hidden shield cannot be treated as a fixed known map. [RL2-E2; OPE change-of-measure context RL2-S02; shield construction context RL2-S06]

The exact population contains 200/300/500 proposal records, rather than a random sample. Means and variances above are analytic population quantities, not empirical standard errors. The CSV and rational arithmetic are preserved. No financial action is represented by the toy labels.

### 6.2 Unsupported logged actions are a separate problem

Another dataset always logs flat with reward zero. World A gives the unobserved long action reward +1; world B gives −1. The behavior logs are byte-identical. No estimator can point-identify the target action's value from those specified logs alone. Under the deliberately stated reward bounds, the identified range is [−1,+1]. Zero IS weights can yield the number zero, but they do not establish value zero. ESS `(Σw)^2/Σw²` is undefined when every weight is zero and is stored as null.

This confirms the intended scope of RL1 E2. A correct externally justified structural model could supply the missing information; neither a fitted critic's numeric output nor the name "doubly robust" supplies it automatically. Known behavior propensities are needed for particular propensity-based evaluations, not a universal prerequisite for every kind of backtest or every offline-learning implementation. Coverage, causal assumptions and model validity still have to be established for the chosen evidence route.

### 6.3 Structural price-taking replay does not require a logging propensity

The separate structural example observes prices 100→102→101. Positions +1 then −1 earn gross 3. With fee 0.1 per unit changed, opening, reversal and terminal closure cause total turnover 4 and fee 0.4, leaving net 2.6. Under exogenous prices, immediate full unit fills, known fees and no market impact, this wealth is mechanically reconstructible regardless of what an actual historical trader did. No fictional behavior probability is needed.

Those assumptions are doing the identifying work. If an alternative compatible model adds impact cost 2 per absolute position per step, net becomes −1.4, while a historical always-flat observer would see the same price path. The example is not evidence that such a charge is realistic; it demonstrates why capacity/impact/fill assumptions must be explicit and tested. A passive order with unknown queue priority is a different counterfactual from marking a tiny held position on exogenous prices. [RL2-E2; model/impact limits RL2-S04]

## 7. Agreement, disagreement and corrections to RL1

| RL1 position | Independent assessment | Required integration change |
|---|---|---|
| A controlled decision-evaluation platform is the most defensible direction | Agree. Existing deterministic contracts are useful seams; learning must earn an incremental benefit | Preserve the direction while distinguishing source implementation from runtime availability |
| Switching costs can give sequential control value over a myopic bandit | Agree within the invented process | State that the market signal is supplied by construction and the physical state is tiny; this is mechanism evidence |
| Fitted-model DP beats the fixed Q reference in the favorable E1 cell | Supported after horizon matching and an independent uniform behavior stream | Add exact finite oracle and horizon sensitivity; retain that Q remains a fixed discounted learner, not an optimal finite-Q implementation |
| Infinite discounted DP was only a reference for finite-horizon mean reward | Correctly disclosed limitation | Now partially resolved by exact finite DP; the long-horizon conclusion survives, and short-horizon correction matters |
| A better specified objective/controller should be preferred | Refine: estimated finite DP can exploit model error | Add the high-cost negative result and model-uncertainty comparison, not just objective tests |
| Post-shield effective probability is necessary for admitted-action OPE | Agree for that estimand | Correct any blanket wording that raw proposal propensities are invalid: raw-proposal IS of the fixed composite is also valid; mixed variable labels are the error |
| Unsupported-action logs do not identify value; ESS is undefined when all weights vanish | Agree exactly | Keep structural price-taking replay separate and do not require propensities for mechanically reconstructible counterfactual wealth |
| Nonfinancial bandit is a plausible first pilot conditional on contention | Agree with condition; strengthen it to a measured gate | Actual queue has two workers, active bound 16, and no reviewed workload trace. Start with telemetry and simple scheduling |
| Existing adaptive combiner is a baseline | Agree as an inspectable research candidate | Do not imply production use: no allocator caller found in the scoped source search |
| A fixed penalty does not guarantee independent financial safety | Agree for operational architecture | RL1 E3 is a counterexample to its fixed penalty under increased upside, not a theorem that no bounded exact penalty can ever encode a mathematical constraint |
| Flat is safe only in the toy | Agree and reinforce | Fallback/rollback retain obligations, reservations and unresolved order identities; flattening may be infeasible, unauthorized or increase risk |
| Add one trainer rather than every framework | Agree | Delay installation until one task/environment passes the simpler-method and fidelity gates; broad framework matrix is reference material, not proof of tested integration |

The reward-penalty qualification matters. With known bounded rewards and exact optimization, appropriately chosen penalties can sometimes reproduce constrained optima. That does not make an approximate learned policy an authenticated financial authority, ensure correct runtime state, or protect against omitted obligations. The independent enforcement recommendation rests on those operational properties, not on an overbroad claim that penalties are mathematically incapable of expressing any constraint.

## 8. Algorithm and framework disposition refinements

RL1 provides the broad taxonomy and framework comparison requested by the user. This review does not duplicate its entire survey or claim independent current-version auditing of every library. The refinements below target the actual decision and evidence gaps.

| Family | Refined disposition | Evidence that would change the decision |
|---|---|---|
| Small tabular RL, finite DP and exact analytical control | Adopt as diagnostic/reference code; include time and obligations | A richer task must show why finite-state/control approximation is inadequate |
| Robust/Bayesian model estimation + DP/MPC/no-trade bands | First financial adaptive-control comparison | Demonstrate a residual under realistic uncertainty and costs; high-cost E1 warns against certainty-equivalent long horizons |
| Contextual/nonstationary bandits | Conditional experiment for unknown immediate utility or a bounded menu | Actual feedback, meaningful contention/variation, and a gain over recency-weighted rules with equal resources |
| Budgeted bandits and scheduling SMDPs | Select according to resource and delay mechanics | Job-level traces show consumption, release, dependency or delayed utility that the simpler model misses |
| PPO, actor-critic and one trainer such as SB3 | Optional research reference after the task contract | Valid simulator, meaningful state complexity, matched information/tuning and a remaining opportunity after control |
| SAC/TD3 and continuous action policies | Defer unless continuous control materially helps | Discrete target menu is demonstrably limiting; feasibility projection, entropy/turnover and density/mass effects are handled |
| Offline BC→IQL/CQL/FQE | Conditional on the evidence route and relevant support | Logged support or a justified structural model; external/held-out evaluation and uncertainty; BC/control baseline beaten |
| Distributional and risk-sensitive RL | Separate tail objective from epistemic uncertainty; conditional experiment | A specified risk horizon with enough tail evidence and comparison to scenario/CVaR control |
| Learned world models | Scenario or stress tool first | Intervention-valid dynamics, external calibration and held-out model-family robustness before policy-value claims |
| Hierarchical, MARL and RL4CO-style combinatorial stacks | Defer until interaction/scale is demonstrated | Fixed-subpolicy hierarchy or exact/heuristic scheduling fails; multiple software services alone are not a strategic Markov game |
| Continual/meta/transfer RL | Ambitious later trial with outer holdouts | Simple filtered/detected policy menu and scheduled retraining lose under equal data/selection budgets |
| Learned authority, ledger truth, reconciliation or self-approved scientific promotion | Reject as replacement architecture | No reward benchmark can substitute for the underlying authenticated/invariant responsibilities |

Framework choice is downstream of the environment. A thin optional API adapter plus one trainer is proportionate once a task is justified; importing an entire finance RL stack would add another set of wealth, fill and termination semantics requiring parity checks. This is a build-versus-integrate judgment, not a benchmark of those projects' maintenance or runtime quality. Exact control, logging and contract fixtures can be built internally with small inspectable code. The broader library/license/current-status evidence remains in RL1's framework register.

## 9. Ambitious hybrid hypotheses with falsifiers

### H1 — Uncertainty-aware continuation values for bounded allocation

Use a deterministic accounting/constraint transition, a Bayesian or robust forecast model, and a learned continuation value or bounded residual around MPC. The hypothesis is that long-lived state such as reservations and liquidity locks can make a short planning horizon insufficient, while a learned continuation captures that dependence at manageable inference cost. This is an established hybrid class, adapted to project contracts, not claimed novel science.

The decisive comparison is the same forecast model with a longer/robust MPC, shrinkage and a fixed terminal approximation. Falsify the learned branch if its advantage disappears after parameter-uncertainty stress, depends on a favorable simulator, or is below the predetermined maintenance/resource cost. The high-cost E1 failure specifically motivates verifying that the learned continuation does not amplify uncertain drift. **Status:** proposed, not executed. [RL2-P03,P05; RL2-S04]

### H2 — Belief-state fixed-parent execution with a small learned residual

Keep parent quantity, deadline, venue menu and limits external. Represent queue and latency as uncertain beliefs, with outstanding actions and remaining obligations explicit. Compare a bounded schedule selector/residual against current adaptive TWAP, participation, calibrated stochastic control and MPC. A recurrent representation is an estimator of hidden state, not evidence that partial observability has disappeared.

Falsify if the gain vanishes under plausible queue/latency/partial-fill models, depends on unsupported passive fills, trades task completion against a hidden terminal penalty, or requires enriched observations unavailable to baselines. Hold out simulator model families as well as random seeds. This is the most ambitious near-relevant sequential-control branch, but its data/fidelity gate is substantially harder than choosing a trainer. **Status:** proposed and deferred until calibration evidence exists. [RL2-P06; RL2-C04; RL2-S01,S04,S06]

### H3 — Value-of-information scheduling under independently governed science

A scheduler chooses among existing permitted information-gathering jobs using remaining resource budget, measured duration and expected reduction in uncertainty about a registered decision. Selecting a job changes the information available to later choices. This can be a real sequential metareasoning problem if feedback is delayed, tasks differ and resources contend.

Compare FIFO, mandatory-coverage/deadline rules, predicted-duration priority, a Bayesian value-of-information rule, small exact scheduling and a constrained bandit before an SMDP learner. Falsify if queue telemetry shows insufficient contention, an oracle upper bound cannot cover implementation cost, or reward favors favorable results over useful negative evidence. Outcome scoring and promotion thresholds remain external to the scheduler. **Status:** measure first; no actual queue benefit shown. [RL2-P04; RL2-S03]

### H4 — Evidence-aware abstention across identification routes

A policy evaluator attaches a route-specific evidence certificate to each decision: mechanically reconstructible under bounded price-taking assumptions, supported logged-policy evaluation, calibrated simulator evidence, or unidentified. A learned proposer may choose only within a fixed independently admissible envelope and abstains when its route's assumptions fail. The potentially distinctive artifact is a reproducible mapping from proposal through admitted action and obligations to the specific evidence supporting the comparison.

Falsify usefulness if the certificate is merely a label without reproducible assumptions, useful coverage collapses, thresholds are selected after seeing outcomes, or equally safe deterministic eligibility rules achieve the same value at lower cost. This combines established causal evaluation, support diagnostics and runtime constraints; no exhaustive prior-art search establishes novelty. **Status:** engineering/research hypothesis, not a guarantee of no financial loss. [RL2-P02,P07]

## 10. Next gates, resources and stopping rules

The seven full recommendations in `09-rl-independent-recommendations.json` each include all 17 required evaluation fields and 16 separate ordinal axes. There is no weighted total; an invalid scientific, financial or security condition is a veto.

| Gate | Concrete evidence required | Resource envelope and stop condition |
|---|---|---|
| G0 — One executable task contract | Units, causal observations, state/obligations, admitted action, exact horizon, terminal value and baseline equality | CPU exact fixtures; estimated 1–3 engineer-weeks for one task. Stop on accounting/objective mismatch |
| G1 — Identify the evaluation route | Structural replay assumptions or logged support/propensities as appropriate; shield version/context; data/model provenance | Logging and selected audit, estimated 2–4 weeks for one path. Return bounds/abstention where point value is not identified |
| G2 — Establish decision opportunity | Actual queue contention or financial cost/carryover measurements; strongest simple/control comparator and minimum useful effect | Measure before buying compute. Stop if an optimistic upper bound on benefit is below maintenance/operating cost |
| G3 — Quantify model and regime uncertainty | Stable and changed regimes; model-family holdouts; costs, false alarms, missed changes and obligations | Start with CPU control/detector baselines. Stop if plausible uncertainty reverses the claimed gain or if adaptation harms the stable service budget |
| G4 — One bounded learner trial | Frozen algorithm family, tuning budget, seeds, failed-run census, equal information and independent final evaluation | One optional trainer only if needed. No preset GPU allowance implies it will be useful; profile before expanding |
| G5 — Prospective frozen comparison | Untouched chronological evaluation and externally governed release criteria | No funded authority implied. Stop or retain simpler rule if economic incremental value is not established |

Effort ranges are planning estimates, not measured project costs. This independent experiment used about 18.0 MB of raw artifacts, one CPU process and approximately 35 seconds in the supplied environment. It demonstrates that useful methodological falsification can be cheap; it does not estimate the cost of a calibrated exchange simulator. For execution, causal event/latency/queue evidence and data rights may dominate compute cost. For allocation, availability-time correctness, fees, capacity and distinct market regimes can be more valuable than a larger feature vector.

Do not set a universal required number of transitions or seeds. Required evidence depends on effect size, dependence, outcome delay, rare failures and the cost of being wrong. A million synthetic transitions do not supply a missing venue counterfactual. More random seeds on the same historical window do not create more independent economic histories.

## 11. Partial observability, delayed liabilities and scientific selection

A complete environment should distinguish the **economic state**, the **available observation/history**, and the **independent authority state**. Queue position, future liquidity, venue health and latent regimes may be hidden. A model's confidence must separate outcome noise, finite-data parameter uncertainty, representation error and unknown regimes. Neither a large indicator vector nor a recurrent policy proves that the observation is Markov. Robust sets, posterior beliefs and ensembles should state the uncertainty they actually cover; an adversary constrained to the wrong model family gives a limited robustness result.

Pending capital leases, unknown order outcomes, unsettled fills and unfinished parent tasks survive a policy rollback or data cutoff. A fallback can stop new intents, retain reservations, continue independently authorized protective behavior, or escalate an unresolved state. It must not infer that a cancel succeeded, declare reconciliation, or flatten by default. Flat is safe in E1 only because the toy explicitly grants immediate full execution and has no separate obligations or authority restrictions. [RL2-C01,C07,C09,C10]

Reward decomposition must close the ledger: cash flows, marks, fees, funding, external deposits, reservation ownership and terminal obligations have distinct roles. Reservations restrict available cash but do not by themselves destroy owned wealth. A policy rewarded for observed fills can avoid expensive completion; one rewarded for completed experiments can favor trivial tasks; one rewarded for positive results can bias the entire research portfolio. Independent outcome scoring is therefore part of the scientific architecture, not a cosmetic metric choice.

Adaptive selection must count model/reward changes, cost assumptions, checkpoints, hyperparameter searches, early stopping, detector thresholds and abandoned runs in a shared trial family. Freeze the final evaluation before inspecting it. Use calendar/regime units for market uncertainty and training seeds for algorithm variability; cross-fit nuisance models when the chosen estimator requires it. This review reports conditional seed intervals and every registered cell without using them to select a deployment winner. It does not claim simultaneous family-wise coverage for all displayed intervals. [RL2-S02; RL2-C08]

The source of improvement should be decomposed: better prediction, better uncertainty handling, more informative observations, better planning, a corrected objective, or extra selection budget. A method that wins by receiving the true current regime is an oracle reference. A method that wins by spending more trials has a different economic comparison. A method that wins only because its shield rescues forbidden proposals should report intervention frequency and burden alongside admitted return.

## 12. Residual questions and limitations

The work resolves specific conceptual uncertainties and preserves the negative evidence. It leaves these material questions open:

- Which real subsystem has frequent enough action-dependent carryover or information value to justify a learner beyond control/rules? Static code alone does not answer this.
- What data currently measures queue contention, objective utility, exact decision-time information, fill/latency uncertainty and capacity? No actual traces were provided to this review.
- Can the project's structural small-order assumptions be bounded empirically, and where must policy value remain partially identified?
- Does an uncertainty-aware controller remove the high-cost finite-DP drift failure without sacrificing a meaningful favorable-regime benefit? This was deliberately not retuned or tested after observing E1.
- How do unknown change types, gradual drift, recurrent regimes and detector recovery change the positive shift result? The CUSUM trial covers two specified scenarios only.
- Can time-aware finite-horizon Q with a separately registered tuning budget close the diagnostic gap? The experiment compares fixed Q settings and supplies an exact reference, not a universal algorithm ranking.
- What is the correct state/history for admitted-action sufficiency when proposal-dependent latency, intervention cost or hidden shield state matters?
- Which existing research policies are actually exposed through validated entry paths, and which remain importable code? The combiner example warns against equating these.
- Do terminal valuations, exact units and outstanding reservations agree across every relevant replay and native trace? This review reads seams, not the entire system.
- What independently governed minimum economic/service effect would justify extra maintenance, compute and review? None was supplied, so no market-adoption threshold is invented.

The investigation may underweight unobserved institutional practices, private execution data, novel methods outside the targeted sources, and hardware/software integration costs. It did not deeply resurvey every RL framework, reproduce cited deep-learning benchmarks, evaluate real market alpha, inspect credentials, invoke native trading paths, or establish production readiness. Elicit/Consensus limitations were respected without retrying or upgrading them; primary retrieval through alphaXiv and official web sources supplied the needed methodological evidence.

## 13. Source and artifact navigation

External source metadata, read depth, claims, limitations, prior art, conflicts and replication status are in `09-rl-independent-sources.json`. Source confidence and empirical confidence are separate in both that register and the recommendations. Primary references are:

- **RL2-S01:** Pardo, Tavakoli, Levdik and Kormushev, *Time Limits in Reinforcement Learning*, ICML 2018. <https://proceedings.mlr.press/v80/pardo18a.html>.
- **RL2-S02:** Jiang and Li, *Doubly Robust Off-policy Value Evaluation for Reinforcement Learning*, ICML 2016. <https://proceedings.mlr.press/v48/jiang16.html>.
- **RL2-S03:** Badanidiyuru, Kleinberg and Slivkins, *Bandits with Knapsacks*, FOCS 2013; expanded 2017 revision inspected. <https://arxiv.org/abs/1305.2545>.
- **RL2-S04:** Boyd, Busseti, Diamond, Kahn, Koh, Nystrup and Speth, *Multi-Period Trading via Convex Optimization*, 2017. <https://arxiv.org/abs/1705.00109>; DOI 10.1561/2400000023.
- **RL2-S05:** Gerogiannis, Huang and Veeravalli, *Is Prior-Free Black-Box Non-Stationary Reinforcement Learning Feasible?*, AISTATS 2025; selected earlier preprint text inspected. <https://proceedings.mlr.press/v258/gerogiannis25a.html>.
- **RL2-S06:** Alshiekh, Bloem, Ehlers, Könighofer, Niekum and Topcu, *Safe Reinforcement Learning via Shielding*, AAAI 2018; selected author preprint inspected. <https://arxiv.org/abs/1708.08611>.

Core reproduction uses `09-rl-independent-experiments.py`, the frozen config/hash, original `02-rl-experiment-results.json` input, `09-rl-independent-experiment-results.json`, and every file in `09-rl-independent-raw/`. The script makes no project imports, network requests or financial actions. Raw third-party paper/web text in `09-rl-independent-reading-*.json` is reading scratch and should not be redistributed in the final package. The final artifact manifest enumerates deliverables/hashes and that exclusion.
