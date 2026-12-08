# TradingGYM RL and adaptive decision systems investigation

RL1 completed research snapshot — 2026-12-08. Broad scoped investigation with explicit evidence limits; independent RL2 critique remains pending. Earlier checkpoints are retained as a recovery record.

## Scope and provenance

The frozen independent baseline was written from the two briefs before repository or audit inspection. Subsequent evidence will be reconciled here. Repository target: `3459570ee606ccaf9a794bd7588503891012242f`. This track owns files named `02-rl-*`. No repository modifications or funded actions are authorized.

## Checkpoint log

- C0: read both briefs; created independent baseline, this report and empty structured source register. Planned synthetic sequential switching, unsupported OPE and independent safety negative fixtures.

## Recovery map

- `02-rl-independent-baseline.md`: frozen first-principles baseline; checksum in separate `.sha256` file.
- `02-rl-sources.json`: source metadata and exact read depth.
- `02-rl-experiments.py`, `02-rl-experiment-results.json`, and proposal/experiment registers: to be created incrementally.

## Package navigation and deliverable coverage

| Required RL deliverable | Where to find it |
|---|---|
| 1 Literature review | Sections below; source metadata/read depths in `02-rl-sources.json` |
| 2 Algorithm/framework matrices | `02-rl-algorithms.md`, `02-rl-frameworks.md` |
| 3 Project capability gaps | Independent code reconciliation below, source IDs RL-C01–RL-C10 |
| 4 All relevant subsystem opportunities | Subsystem map below |
| 5–6 Environment architectures and state/action/transition/reward specs | `02-rl-environments.md`, six separate environments and shared contract |
| 7 Hybrid proposals | Hybrid/prior-art section and `02-rl-proposals.json` |
| 8 Safe integration architecture | Environment document sections9–10; no financial authority granted |
| 9 Independent benchmarks | E1–E3 below; executable code/config/per-seed results saved |
| 10 Prioritized backlog | Proposal/experiment registers and roadmap below |
| 11 Data/compute requirements | Resource section and per-proposal estimates |
| 12 Failure modes/risks | Failure register and environment constraints |
| 13 Build/adopt/integrate | Framework matrix and proposal dispositions |
| 14 Phased roadmap | Roadmap below |
| 15 Rejected/unjustified uses | Rejection register below and algorithm dispositions |
| 16 Novel hypotheses/falsifiers | Hybrid classification and experiment register; novelty not claimed without sufficient prior-art search |

This covers the requested topics, but does not claim exhaustive literature recall, complete source auditing, deep-algorithm replication or production readiness.

## Checkpoint C1 — independently observed evidence

The repository SHA matches the assigned target. A focused search of `gym-core/src`, `gym-core/pyproject.toml` and the main README found no `gymnasium`, `stable_baselines`, `reinforcement`, PPO, SAC, bandit or Q-learning implementation. This is a scoped negative finding, not proof of absence anywhere in the repository. The Python package called `gym` is not evidence that the project implements OpenAI Gym or Gymnasium.

Direct source inspection shows `services/adaptive_twap.py` already plans from earlier public print volume and quotes, returns PAPER_ONLY authority, makes passive proposals NONFILL when queue evidence is unknown, and labels unequal/partial fill cost comparisons NOT_COMPARABLE. `domain/rebalance_planner.py` provides immutable holdings/quotes/constraints, executable-quote and age checks, and unleveraged spot decision snapshots. `services/trading/capital_arbiter.py` grants scoped leases through a proposal admission command and transfers available assets into reservation holds. These are useful integration seams to preserve; their end-to-end safety is not established by this reading.

Primary selected text has been retrieved and inspected for CQL, IQL, statistical evaluation, CPO, shielding and a recent reward-alignment paper. CQL's conservative bound is conditional on its assumptions and is not an unrestricted certificate for an arbitrary trained neural policy. IQL explicitly seeks the best values under dataset action support. CPO constrains expected discounted costs; formal shielding instead depends on a faithful environment abstraction and explicit specifications. These distinctions support independent deterministic financial invariants.

Recent discovery includes a 2026 financial RL multiplicity study and a 2026 reward-alignment workshop paper. Their findings will be treated as unreplicated external evidence, with metadata and selected methods verified before use. DOI retrieval through alphaXiv returned empty text for the multiplicity study; web retrieval remains necessary. The latter is a recorded access limitation rather than a negative paper result.

Open gaps: no measured venue data or compute budget yet; no behavior propensities verified; simulator causal fidelity and prospective event histories require separate checks. No prior audit has yet been used as evidence in this track.

## Checkpoint C2 — experiments and framework reading

The fixed synthetic E1–E3 run completed in 56.07 seconds with Python 3.12.16 / NumPy 2.3.5. E1 contains 128 training runs,256 evaluation seed-cells, six policies per cell and 5.12 million training interactions; no failed trials or result-driven retuning. At persistence 0.90/switch cost 0.12, Q-learning averaged 0.01302 arbitrary reward units per step, the contextual bandit 0 and fitted-model dynamic programming 0.01630. Under a persistence shift to0.55 the same frozen Q/controller averaged−0.04710/−0.06795 while flat/bandit scored 0. This supports a sequential-control formulation and a simple controller baseline, not a financial-alpha claim or universal algorithm ranking. Full per-seed results and assumptions are saved.

E2 produces identical logged data in two worlds with unsupported target-action values +1/−1; a naive zero importance-weight estimate is not identified. E3 shows a fixed penalty loses to sufficiently large proposed upside while a separate toy admissibility function rejects inadmissible, stale and unauthorized proposals. This does not test the actual project gate.

Selected current implementation/README and license text have been retrieved for Gymnasium, SB3, CleanRL, TorchRL, FinRL-Meta, TensorTrade, ABIDES, PettingZoo, d3rlpy, Acme, Dopamine, PureJaxRL and RL4CO. FinRL's stock environment and Qlib's simple order-execution simulator were also inspected. The requested RLlib source path was unavailable through alphaXiv; official current documentation was retrieved instead. Framework benchmark claims are not independently reproduced. Dopamine's README explicitly states best-effort maintenance. Readable current source does not establish healthy maintenance or operational suitability.

Recovery: `02-rl-experiments.py`, `02-rl-experiment-config.json`, `02-rl-experiment-results.json`; raw reading artifacts prefixed02-rl-primary/framework are scratch evidence for reading and are excluded from final redistributed package. Final sources contain concise paraphrases, not copied papers.

## Executive judgment

TradingGYM's most defensible adaptive-system opportunity is to become a **controlled decision-evaluation platform**: strong deterministic financial mechanics, reproducible competing policies, and explicit evidence about when adaptation adds value. The next step is a shared research environment contract and serious control/bandit baselines. Adding a neural buy/sell agent is not the highest-confidence advance.

The inspected code already contains useful foundations: causal paper TWAP, deterministic spot rebalance constraints, an adaptive shrinkage combiner with cash abstention, scoped capital leases, bounded durable research jobs, a prospective trial budget and a pure Rust admission model that deliberately cannot create funded authority. Preserve these semantics. RL should provide bounded proposals to these contracts and compete with their existing rules. The name `gym` does not mean the project already implements Gymnasium. [RL-C01–RL-C09]

Three conclusions are independently supported by local experiments. Sequential switching cost can create value beyond a myopic decision rule. In a tractable environment an estimated-model controller can capture that value more effectively than the fixed Q-learning baseline. A regime shift can invalidate both, while a simple flat policy remains better. These are structural findings from an invented process with an explicitly informative signal—not evidence of financial alpha. The two negative fixtures establish why unsupported OPE and reward-only safety should be rejected.

The recommended initial research choices are: optional Gymnasium adapter; one SB3 reference trainer plus independent small control code; a nonfinancial bandit pilot only after observing queue/collection contention; robust optimization/MPC for rebalancing before neural RL; and execution RL only after completion-adjusted replay/cost/queue evidence is adequate. CQL/IQL are later offline comparisons conditional on support. World models, MARL, transfer/meta/continual methods remain useful research directions with much heavier prerequisites. No model gets financial authority through this report.

## Literature synthesis and evidence quality

### Sequential decisions versus forecasting

The fundamental distinction is the consequence of an action. Position and inventory decisions change later switching costs and feasible actions; execution changes remaining quantity and potentially the book; scheduling occupies resources and changes the next queue. These are sequential control problems. A predictor followed by an optimizer can solve many of them without model-free RL. Conversely, optimizing prediction error alone can miss decision cost or utility. The appropriate comparison is matched forecast→optimizer/control versus learned policy, not forecasting versus an unrelated agent with a richer information set. [RL001,RL008,RL014; reasoning illustrated in E1]

The financial RL survey maps a broad literature, including earlier combinations of RL with Almgren–Chriss execution, risk-aware bandits and multi-agent portfolio methods. It is useful for discovery, not proof of superior economics. Its retrieved manuscript contains some pro-RL framing about adaptability and constraints that this investigation does not accept as general comparative evidence: classical optimization can also be adaptive and constrained, and online RL is not inherently faster at inference. The survey's167 included papers were not individually re-reviewed here. [RL011]

### Why conservative offline methods are relevant—and limited

CQL addresses overoptimistic Q estimates under action-distribution shift by conservative regularization. Its theoretical lower bounds use assumptions about sampling/coverage, penalty size and representation; they are not automatic certificates for any trained neural critic. IQL avoids directly evaluating unseen actions during value training and then extracts a policy with advantage-weighted regression. The paper's own constrained-support objective makes clear why it cannot reveal an entirely unobserved action's true financial consequences. These are sensible candidates once decision data exists; neither is a repair for missing transition identification. [RL002,RL003]

Decision Transformer is an established sequence-modeling approach, not evidence that selecting a desired return makes that return attainable. The inspected Atari table uses three seeds and shows heterogeneous results across games. Conditional imitation can select lucky returns in a noisy financial dataset, so compare it with matched behavior cloning and supported value-learning methods. Here it is deferred rather than presumed inferior. [RL009]

### Safety and risk are different properties

CPO concerns expected discounted cost constraints within a CMDP. Shielding concerns an independently synthesized safe-action mechanism given a faithful abstraction and safety specification. Financial safety additionally requires authenticated authority, exact accounting, reservations, timely state and known order outcomes. None of those should be inferred from a reward or neural safety classifier. A deterministic shield is necessary for the proposed architecture but still cannot promise freedom from all market losses or external venue failure. [RL005,RL006; RL-C02–RL-C04,RL-C09]

Deep Hedging provides established precedent for learned policies optimizing convex risk measures under frictions. The inspected experiment uses a Heston synthetic market; applicability depends on the scenario generator and real liabilities/hedges. CVaR control similarly has established risk-sensitive/robust foundations, but a tail functional over trajectory loss is not equivalent to adding arbitrary per-step drawdown penalties. State augmentation, horizon and time consistency matter. [RL008,RL018]

The recent reward-alignment paper separates “learning the intended financial objective” from “earning better realized returns.” Its retrieved selected text restricts the certificate to finite exogenous state and specific continuation assumptions. The authors report historical alignment without improved realized investment performance. This is a useful negative finding and an audit pattern, not a general certificate for the project. Its workshop acceptance is a statement in the manuscript; this investigation did not separately verify the venue record or replicate its calculations. [RL012]

### Scientific evaluation and emerging work

The statistical-precipice study shows how few-run benchmark point estimates and aggregate choices can alter conclusions. Its interval/performance-profile practices transfer to the project, but market history requires additional time dependence and regime handling. Thirty random seeds on one market period are not thirty independent market samples. The recent financial multiplicity article points in the same methodological direction, but only indexed abstract/introduction/conclusion were accessible; no exact effects or seed-count claims from it are used as evidence. [RL004,RL013]

DreamerV3 demonstrates strong learned-world-model behavior in multiple game/control benchmarks. This supports investigating model-based policy learning, but does not establish an intervention-valid financial world model. Recent discovery also surfaced flow/diffusion policy and offline-safe-reachability work. Those leads were not read deeply enough to recommend implementations and remain explicit search residuals. The near-term emerging direction with the clearest relevance is objective-alignment auditing and support-aware abstention, not a promise of autonomous market mastery. [RL010,RL012; discovery log]

### Educational path

Read Sutton–Barto for bandits/TD/DP and credit assignment [RL001]; inspect CleanRL/SB3 side by side for actual PPO mechanics [RL021,RL022]; study Jiang–Li before interpreting offline scores [RL007]; read CQL/IQL after understanding support [RL002,RL003]; use CPO/shielding to separate expected budgets from runtime invariants [RL005,RL006]; study execution/hedging control to construct strong alternatives [RL008,RL014,RL018]. This sequence reduces dependence on tutorial profitability claims. The textbook is a foundational reference, not a claim that its full text was read in this session.

## Independent project reconciliation and capability gaps

The baseline was frozen before code reading, SHA256 `48af42b6d8d42c46f40f2afa24bf5e875191c32b32eaea6c32cbea20877ad8e5`. Repository SHA was independently checked. No prior audit conclusions were used to derive this track's findings. Peer engineering-source information is labeled as such in the framework register; it is not misrepresented as this agent's independent metadata audit.

| Independent requirement | Direct project evidence | Gap and implication |
|---|---|---|
| Causal market decisions | Adaptive TWAP uses earlier print volume/quotes, separates decision/fill observation, refuses unknown-queue passive fills [RL-C01] | Preserve; not yet proof of all simulator paths or calibrated fill counterfactuals |
| Hard spot constraints | Rebalance snapshots validate denomination/precision/quote freshness, caps and unleveraged spot [RL-C02] | Preserve planner as action projection/check; learner outputs targets rather than order authority |
| Capital state | Scoped leases post transfers to reservation holds through admission command [RL-C03] | Use authoritative available/reserved balance; no second learner-owned ledger |
| Executor boundary | Python ticket comparison returns DISARMED/no funded authority; pure Rust admission always denies financial authority [RL-C04,RL-C09] | Preserve distinction between numerical advice and authenticated capability; full service validation remains separate |
| Adaptive baseline | DecayedShrinkageCombiner uses ordered realized outcomes, bounded allocation and abstention reserve [RL-C05] | Benchmark it before adding RL; adaptive does not require RL |
| Safe nonfinancial pilot | ResearchJobStore allows bounded actions,16 active capacity, durable states/idempotency and no automatic retry after uncertain interruption [RL-C06] | Measure contention/job utility first; schedule proposals must preserve mandatory recovery semantics |
| Scientific governance | Trial governance checks open trial budgets, family attempts and release evidence fields [RL-C07] | Extend these records to policy/trainer/seeds/action support; do not bypass by putting trials in a new tool |
| RL environment/trainer | Focused search found no named RL/Gymnasium dependency or implementation in `gym-core/src`, pyproject and README [RL-C08] | Build optional adapter/training contracts rather than assuming environment compatibility |
| Behavior-support/OPE | No verified propensity/action-support dataset was established in this inspection | Offline RL deployment value is unestablished; add log contract or use explicit structural replay assumptions |
| Financial proof | Source was read, not exercised end to end; no venue dataset/real fills evaluated here | Claims are implemented-code observations, not operational validation or profitability |

Inventory-only filenames in the next table are potential integration seams; their existence is not a claim of functional correctness. R marks selected source read; I marks filename/function inventory only. All paths are relative to `gym-core/src/gym/` unless `executor/` is stated.

## Opportunities across the full lifecycle

| Subsystem/opportunity | Formulation and first alternative | Candidate project seam and evidence | Disposition |
|---|---|---|---|
| Dynamic portfolio construction | Multi-period control; shrinkage/robust optimizer | `domain/portfolio_policy.py` I, `domain/rebalance_planner.py` R | Optimize first; RL experiment later |
| Asset and strategy allocation | Bandit if independent periods; MDP with switching | `domain/meta_combiner.py` R, `services/allocation.py` I | Existing adaptive baseline first |
| Capital across strategies | Constrained optimizer; sequential lease opportunity cost | `services/trading/capital_arbiter.py` R | Learned ranking may propose; leases remain deterministic |
| Position sizing | Convex sizing/volatility target before continuous RL | `services/fractional_sizing.py` I, rebalance planner R | Refine models; defer neural policy |
| Portfolio rebalancing | No-trade region/MPC versus PPO/Q | `domain/rebalance_planner.py` R | High-value controlled comparison after cost parity |
| Risk-budget allocation | Risk contributions/robust CVaR optimizer | `domain/spot_risk.py` I, policy R/I | Proposals bounded by independent ceilings |
| Dynamic hedging | Stochastic control/Deep Hedging | `services/margin.py` I, instrument/account contracts | Defer without validated liabilities/hedge market data |
| Optimal execution | Fixed-parent SMDP; TWAP/participation/MPC | `services/adaptive_twap.py` R, `execution_choice.py` I | Conditional high-value RL experiment |
| Routing/placement | Contextual costs or SMDP with queues/latency | `trading/venue_adviser.py` I, `domain/execution/maker_quote_planner.py` I | Cost estimator + rule first |
| Market making | Inventory Markov game; classical spread control | maker planner I, `domain/passive_execution.py` I | Defer due queue/adverse-selection evidence burden |
| Inventory | Bounded stochastic control/no-trade band | holdings/constraints R, `trading/account_twin.py` I | Small control benchmark before deep policy |
| Liquidity management | Chance-constrained reserves | `services/liquidity.py` I, capital leases R | Optimization first |
| Transaction-cost reduction | Supervised TCA + controller; RL residual | `execution_calibration.py`, `domain/tca_markout.py` I | Calibrate before policy learning |
| Entry/exit adaptation | POMDP and regime risk; deterministic barriers | `trading/scheduler.py` I | Defer free-form policy; preserve preauthorized exits |
| Strategy switching | Contextual bandit plus switching-cost MDP comparison | meta combiner R, `strategy_retirement.py` I | Experiment; local E1 describes relevant distinction |
| Regime adaptation | Filter/change detection plus frozen policy menu | `services/drift.py` I, meta combiner R | Experiment with filtered—not oracle—regimes |
| Treasury | Network-flow/MPC | `services/treasury/treasury_service.py` I | Classical scenarios first, RL deferred |
| Cross-venue capital | Settlement-delay SMDP; robust network optimization | conversion and treasury services I | Defer transfers/RL without demand/settlement evidence |
| Drawdown-aware decisions | Peak-wealth augmented state; hard stop limits | policy/planner R/I, Rust stop model I | Penalty may guide; limit never learned away |
| Compute resources | Contextual bandit/SMDP | `services/research_jobs.py` R | Cheapest plausible nonfinancial pilot if contention exists |
| Market-data prioritization | Value-of-information bandit with minimum coverage | `collector_catalog.py`, `collector_streams.py`, `probe_budget.py` I | Experiment after actual service/cost telemetry |
| Automated experiments | Constrained design-of-experiments, bandit arms | research jobs R, `research_protocol.py` I, trial governance R | Adapt orchestration without changing acceptance rules |
| Hypothesis selection | Bayesian value of information; delayed reward | trial governance R, `experiment_scorecard.py` I | Experiment; do not reward favorable results |
| Parameter adaptation | Bounded menu/control + prospective update cadence | strategy registries I, trial governance R | Frozen candidate comparison first |
| Autonomous research agents | Plan/read/propose under deterministic governance | jobs/governance R; actions catalog I | Assistance within budget; reject self-awarded promotion/authority |
| Operational scheduling/recovery | Safe workflow state machine; diagnostic bandit | research jobs R, `restore_gate.py`, `doctor.py` I | Keep emergency controls deterministic |
| Data quality/anomalies | Supervised/rule detection; bandit only for inspection allocation | `market_quality.py`, `feed_crosscheck.py` I | Most anomaly detection is not an RL problem |
| Forecasting/representation | Statistical/supervised estimation | forward/GRU and market-model inventory I | RL unnecessary for pure forecast task; compare calibration and downstream utility |
| Accounting/reconciliation/authorization | Invariants/state machine/cryptographic authority | lease/ticket/admission R; native service I | **Reject learned replacement** |

## Off-policy evaluation: what can and cannot be concluded

Historical prices and historical decisions are different datasets. In a sufficiently small price-taking allocation model, exogenous returns plus exact accounting can generate alternative portfolio rewards without logged behavior propensities. That is a structural counterfactual replay assumption and may be useful. For order placement, queue priority, market impact or action-dependent data collection, the same shortcut is usually unsupported unless intervention dynamics are validated. Lack of logged action diversity is not repaired by adding more OHLCV rows.

| Method | Required assumptions/data | Useful diagnostics | What it cannot establish |
|---|---|---|---|
| On-policy simulator rollout | Credible simulator, defined action/state, matched costs | Sensitivity to fill/latency/impact model, calibration, out-of-model stress | Real-world policy value if simulator interventions are wrong |
| Importance sampling | Known/consistently estimated behavior probabilities; target trajectory support; appropriate sample independence | Support by state/regime/action, weight tails, max weight, ESS, horizon | Unsupported actions; long-horizon low-variance guarantee |
| Weighted/clipped IS | Same overlap; explicitly accept bias from normalization/clipping | Compare clipping thresholds and biased/unbiased estimates | A small numerical variance does not mean correct value |
| Doubly robust | Support, independently fitted/cross-fitted nuisance models/policy evaluation; at least appropriate model/propensity correctness | Cross-fitting, residuals, weight diagnostics, disagreement | Missing support or shared misspecification/confounding [RL007] |
| Fitted Q evaluation | Bellman/value-class adequacy, relevant transition coverage and evaluation policy | Held-out Bellman residuals, ensemble disagreement, stress extrapolation | Low residual alone does not identify OOD action values |
| Conservative offline value | Valid conservative-method assumptions and tuning | Calibration/coverage, comparison to supported BC and lower bounds | A blanket safety/financial guarantee from CQL's name [RL002] |
| Partial identification/abstention | Reward bounds or explicitly justified structural restrictions | Range of values across observationally compatible models | A point estimate where evidence only supports an interval |

For weighted trajectories, a common ESS diagnostic is `(sum w)^2 / sum(w^2)`; when all weights are zero, this is undefined and should not be displayed as healthy evidence. Even large ESS is not proof of missing-confounder control. Continuous policies require density/overlap reasoning, not counting exact action matches. Post-mask/post-shield effective behavior must be logged, since the financial intervention is the admitted action. A learned model or fitted critic may return a number for an unsupported action; E2 proves that this is a model assumption, not identification from those logs.

## Experiment design, validation and multiple testing

Create a preregistered decision question and minimum useful effect before final evaluation. Freeze universe, costs, feature availability, action limits and baselines. Split by calendar/information dependence; embargo/purge overlapping outcomes when the label/holding horizon creates leakage. Train normalizers, regime filters and cost models only on past training data. Holdout inspection consumes evidence; it cannot be reset by renaming a policy or seed.

Use a nested census: algorithm family → environment/cost model → feature/reward choices → hyperparameters/checkpoints → training seeds → test periods/regimes. All attempts, crashes and rejected fits count. Seeding random initialization is separate from dependence among market episodes; report both. Use paired common market paths where appropriate, block/bootstrap at the independent temporal/regime unit for market uncertainty and seed-level uncertainty for training. A CI over seeds conditional on one market history is labeled that way. Avoid interpreting overlapping CIs as a formal equality test or non-overlap as a complete model-selection procedure. [RL004,RL007]

For a financial candidate, compare net utility/shortfall and tail risk against existing rules, equal-weight/cash, calibrated forecast→optimizer, and a bandit/control baseline using equal information and tuning budgets. Stress fees, spread, impact, latency, nonfills, queue uncertainty, limit changes, outages, depegs, liquidity collapse, correlated strategy losses and unavailable hedges. Use measured calibration intervals where possible; arbitrary cost multiples are sensitivity scenarios, not measured exchange conditions. Report policy rejection/fallback and turnover alongside reward.

Selection adjustment should correspond to the full family of searched policies/metrics, with a preselected procedure and enough data to support it. Family-wise correction and deflated performance diagnostics are not replacements for a locked prospective comparison. Do not select the best seed for release and report its CI as if it were a prespecified algorithm. Early stopping/checkpoint selection counts as part of the strategy. Runtime/compute/data/storage/review cost belongs in the economic case.

## Independently reproduced synthetic experiments

**Reproduction:** `python 02-rl-experiments.py` in an isolated directory with Python 3.12 / NumPy 2.3.5. No network, repository imports, market files, credentials or live orders. Code SHA256 `293b619fb03a25f9cab12005746440646d9efc5419e09d14bd38eafb784f2d09`. The measured run took 56.07 seconds on the supplied Linux runtime. Hardware performance is not a portable benchmark.

The root reviewer independently reran an isolated copy without changing the script. Its reproduction record reports identical configuration bytes and identical substantive results after excluding runtime fields (`10-root-reproduction-results.json`). This is a repeatability check of this implementation, not an independent replication of financial literature or verification against a second implementation.

### E1: when sequential switching matters

Signal `s_t∈{-1,+1}` is observed and persists with probability `p`. Synthetic market return is `0.04*s_t + Normal(0,0.10)`. Position `a_t∈{-1,0,+1}` earns `a_t*return_t - c*abs(a_t-a_{t-1})`. This intentionally supplies predictable returns and contains no venue mechanics. Six states (signal, previous position), three actions and full observable exogenous transitions make model estimation unusually easy. Training uses p = 0.90,40000 steps,epsilon 0.15,Q learning rate 0.04,gamma 0.95. All are fixed without post-result tuning.

Q and the immediate contextual-bandit estimator use the same exploratory Q-generated stream. Fitted-model control estimates transition persistence and conditional return means from that stream, then uses value iteration. Current-regime oracle uses true test dynamics and is an optimistic information reference. Flat and follow-signal rules complete the comparison. Evaluation uses5000 fresh steps per seed/regime, common exogenous paths across methods and terminal liquidation cost. All18 state-action cells were visited at least47 times in every training run. The fitting budget is not equal FLOPs: sample access is matched and model simplicity is part of the comparison.

| Test persistence | Switching cost | Q-learning | Contextual bandit | Fitted-model control | Current-regime DP | Flat |
|---:|---:|---:|---:|---:|---:|---:|
| 0.90 | 0.00 | 0.036940 | 0.040077 | 0.040077 | 0.040077 | 0 |
| 0.55 | 0.00 | 0.037129 | 0.039823 | 0.039823 | 0.039823 | 0 |
| 0.90 | 0.03 | 0.033869 | 0.032959 | 0.034132 | 0.034132 | 0 |
| 0.55 | 0.03 | 0.012516 | 0.012383 | 0.012880 | 0.012880 | 0 |
| 0.90 | 0.12 | 0.013021 | 0.000000 | 0.016296 | 0.016296 | 0 |
| 0.55 | 0.12 | −0.047102 | 0.000000 | −0.067952 | 0.000000 | 0 |
| 0.90 | 0.30 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0 |
| 0.55 | 0.30 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0 |

Values are mean arbitrary net reward units per step over 32 seeds. The census is 128 training runs,256 evaluation seed-cells,1536 policy evaluations and 5.12 million training interactions; zero failed trials and zero result-driven hyperparameter changes. Full per-seed values, learned policies, estimated models, cost/turnover and 5000-resample paired seed-bootstrap intervals are in the JSON.

At p = 0.90,c = 0.12,Q minus bandit is0.013021,95%seed-bootstrap interval[0.011240,0.014510]; Q minus fitted-model control interval[−0.005203,−0.001737]. At shifted p = 0.55,c = 0.12,Q's smaller loss than frozen control is not a successful policy: both lose against flat. Zero-cost cells favor the immediate/controller rule over the fixed Q learner; high-cost cells produce no trading for learned/control policies. These results reject a claim of generic RL superiority while supporting the existence of delayed decision effects.

**Limits:** one deliberately simple process; no financial alpha; one fixed learner configuration; behavior collection favors Q and model control uses exogenous observability; gamma-discounted DP is not the exact finite-horizon mean-reward bound used in reporting; independent synthetic seeds do not represent real market regimes; no PPO/SAC/offline neural method was benchmarked. Eight cells are reported without winner selection or family-wise significance claims. Retuning could change Q results and would require a new registered experiment rather than erasing this one.

### E2: unsupported-action nonidentifiability

Behavior always takes action 0 and observes reward0. Two worlds produce the same10000 rows and identical SHA256, while target action 1 gives +1 in one world and −1 in the other. The target-action support is 0; naive ordinary IS returns 0, and ESS is undefined. The correct result is NOT_IDENTIFIABLE_FROM_LOGS. This analytical one-step construction does not refute supported OPE or valid structural intervention models; it exposes an impossible inference from the specified observations.

### E3: reward hacking and independent admissibility

With a fixed penalty 100 for a position above cap 1, raising per-unit upside from 1 to 100 makes position 100 score 9900 and defeat the penalty. A separate gate rejects it and also rejects NaN, stale state, missing authorization and string actions. All admitted toy actions remain within cap. A second fixture shows why rewarding only execution cost prefers doing nothing (reward 0 rather than −10); explicit unfinished-obligation cost changes the comparison to −30 versus −10. These are constructed counterexamples, not tests of the project's live gate. Flat is a safe fallback only in this toy and must not be generalized to actual outstanding obligations.

## Hybrid hypotheses, prior art and falsification

| Hypothesis | Prior-art classification | Necessary comparison/falsifier |
|---|---|---|
| Bayesian regime/cost estimates + robust MPC + bounded RL residual | Established components/combination class; project-specific adaptation [RL008,RL011,RL014,RL018] | Same forecast→MPC without RL; reject if residual gains disappear after costs or regime filtering |
| Nonfinancial bandit allocates data/research budget using value of information | Established bandit/design-of-experiments direction [RL015]; root metareasoning track extends sources | Fixed priority and Bayesian value-of-information rule; reject if queue rarely constrained or utility gaming dominates |
| Execution agent chooses among deterministic TWAP/participation/MPC schedules | Established hierarchical/control mixture idea; no novelty claim | Best validated static schedule and contextual rule; reject if switching/cancellation overhead exceeds benefit |
| Support certificate couples action/venue/regime coverage with policy abstention | Safety/OPE established [RL006,RL007]; exact project integration may be useful engineering differentiation | Measure calibration and useful coverage; reject thresholds chosen on final outcomes or support that omits shield effects |
| Objective-alignment audit compares learned actions with analytical control fixtures before replay | Established analytical benchmarking; recent residual certificate supports research [RL012] | If action decisions differ despite optimized reward, stop adoption until objective mismatch explained |
| Scenario ensemble trains robust policy across latency/queue/cost/outage models | Domain randomization/robust control established [RL018,RL029] | Hold out scenario families, not only RNG seeds; reject if benefit relies on one simulator or unseen adverse model reverses it |
| Graph representation of asset/strategy/issuer exposure feeds bounded allocator | Graph learning+allocation established broad direction; detailed prior-art search incomplete | Shrunk covariance/linear factors and explicit exposure matrix; reject if graph adds no held-out utility or leaks contemporaneous/future membership |
| Causal model learns action-dependent execution impact | Established causal/OPE problem, financially difficult | Identified intervention or credible structural assumptions required; prediction accuracy alone falsifies no causal null |
| Evolutionary strategy discovery + governed adaptive allocator | Established search/selection hybrid [RL011]; not new science | Equal search budget and full trial census; reject if improvement reflects selecting noise or exceeding compute budget |
| Slow capital allocator + fast execution policies + independent safety | Established hierarchy/architecture [RL006,RL028]; project-specific contracts may differentiate | Fixed subpolicies then one level adapted at a time; reject if joint adaptation destroys attribution/parity |
| Self-improving research system with independently fixed promotion rules | Governed automation adaptation; not evidence of autonomous scientific discovery | Externally assessed prediction/decision quality, not self-scored claims; stop if validation contamination increases |

The potentially distinctive product is a **decision contract and evidence trail** linking policy proposals, admitted actions, capital reservations, uncertainty and reproducible evaluation across classical and learned policies. This is an engineering/product hypothesis. No claim of scientific novelty or market uniqueness is made; adequate prior-art investigation would need broader searches of institutional implementations and unavailable private systems.

## Data and compute requirements

The most valuable new data is not necessarily more indicators. It is causal decision/outcome information: actual information-availability times; feasible action set; raw/admitted proposal; model and normalizer version; behavior probability where randomized; pre/post holdings and reservations; latency and acknowledgements; partial fills/cancel races; fee tier, instrument rule and cost version; missingness/venue quality; parent-order obligations; and enough adverse regimes to test transport. Venue-specific queue data and settlement-delay histories have higher marginal value for execution/treasury control than another unvalidated price predictor.

| Stage | Data | Planning resource envelope, not measured price quote | Exit condition |
|---|---|---|---|
| Contract/analytical fixtures | Hand-built exact accounting and known MDP cases | CPU laptop/workstation; days-to-weeks engineering | Parity, explicit terminal obligations and unsupported-action abstention |
| Bandit pilot | Hundreds-to-thousands of meaningful observed nonfinancial decisions may be a starting design budget; power depends on effect/noise/delay | CPU; simple models; no GPU;2–4 engineer-weeks estimate | Adequate feedback and held-out savings beyond a fixed rule |
| Rebalancing comparison | Point-in-time multi-regime panel with realistic costs, eligibility and holdings | First cap20–100 CPU-hours and a small preregistered candidate family;2–6 weeks after data ready | Strong control baseline and costs do not erase incremental value |
| PPO/SAC prototype | Many valid simulator transitions plus independent historical/scenario blocks | Planning cap50–200 GPU-hours and bounded CPUs, then stop/review; not a claim that these hours suffice | Effect large enough to justify expanded budget, no simulator defects |
| Offline IQL/CQL | Supported state/action trajectories with behavior/rejection and outcome context | Modest MLP on CPU/single GPU; memory dominated by replay;2–6 weeks after logs ready | Coverage and OPE assumptions remain defensible; BC baseline beaten |
| Event-based execution/MARL/world models | L2/L3, trades, latency and participant/impact calibration across regimes | Potentially months of engineering and far more simulation compute; do not budget blindly | Simulator calibration and causal limits accepted before policy search |

These are effort/budget proposals, not measured implementation costs. Size storage explicitly:10 million transitions with128 float32 observation features require5.12 GB for observations alone; storing both current/next observations doubles that before actions/rewards/metadata. Event provenance and raw books can dominate. Vectorization/GPU acceleration must be profiled; migrating exact financial arithmetic to float32 for speed can change rounding, cash feasibility and policy rankings. Existing minimal runtime dependencies favor isolated optional research packages. [RL-C08,RL031]

## Failure register and operational implications

| Failure | Detection/acceptance gate | Required response |
|---|---|---|
| Future data or smoothed regime leakage | Availability-time audit, shifted-feature placebo, normalizer freeze | Invalidate affected results; rebuild causal data |
| Unsupported action or hidden operator confounder | Support/propensity audit, model disagreement/partial bounds | Abstain from OPE value claim; constrain target or collect safe evidence |
| Unrealistic fills/costs | Partial/queue/latency stress, completion-adjusted comparator | Repair simulator; no policy promotion |
| Reward hacking/terminal liability loss | Analytical counterexamples and accounting reward decomposition | Fix objective/terminal contract; do not compensate with tuning |
| Hard limit encoded only as penalty | Adversarial high-upside/NaN/stale/unknown-state fixtures | Independent deterministic gate required |
| Wrong denomination/precision or duplicated ledger | Cross-kernel/accounting differential traces | Block integration until exact agreement |
| Regime shift/forgetting | Held-out regime and frozen-policy prospective tests | Fallback/abstain; separate retraining review |
| Best-seed/checkpoint selection | Trial census and family-aware evaluation | Count selection; preserve independent final test |
| Multi-agent/world-model simulator exploitation | Unseen opponents/scenario families; external calibration | Restrict claims; defer deployment |
| Unauthorized model artifact/runtime dependency | Trusted artifact formats/pins/resource limits; no credentials | Reject artifact/process; preserve authority separation |
| Policy projection changes behavior | Raw/admitted action and effective propensity logging | Evaluate shielded intervention, not nominal raw policy |
| Operational recovery gaming | Invariants and unresolved-side-effect retention | Keep deterministic recovery/authority decisions |

These are research acceptance requirements, not a new authorization flow. No funded operation is requested or performed.

## Prioritized roadmap and build/adopt decisions

**Phase0—preserve and clarify (now).** Freeze the evidence boundary, formalize one financial transition/observation contract and objective accounting, preserve reservations/admission, and add causal decision/propensity logs where feasible. Build project-specific contracts; integrate standard APIs only at the research edge. Reuse existing trial/governance rather than opening an uncounted parallel search process. [RL-P01,RL-P02,RL-P12]

**Phase1—prove a low-complexity decision problem (next).** Measure nonfinancial contention and compare rules/bandit if justified. In finance, run the existing adaptive combiner/no-trade/robust optimizer/MPC comparison with identical cost and eligibility data. Adopt the simpler controller when it wins. Use the synthetic fixtures as regression concepts, not target performance levels. [RL-P03,RL-P04]

**Phase2—one bounded financial RL experiment (conditional).** Prefer fixed-parent execution only after fill/queue/cost data is adequate, or bounded rebalancing where exogenous-return/capacity assumptions are defensible. Use one trainer and registered seeds/tuning budget. No single favorable historical result permits promotion. [RL-P05,RL-P06]

**Phase3—supported offline learning and robustness (later).** With sufficient logged action coverage, compare BC/IQL/CQL plus support-aware OPE. Add adversarial scenario models and calibrated risk-sensitive objectives as separate ablations. Expand compute only when measured benefit exceeds its cost and review burden. [RL-P07,RL-P08,RL-P09]

**Phase4—ambitious research (only after evidence).** Hierarchical allocation/execution, MARL, learned market world models, graph/causal hybrids and continual adaptation may support a high-quality research product. They remain optional experiments; deployment authority is a separate externally governed scope. [RL-P10,RL-P11,RL-P13–RL-P16]

Detailed problem statements, source mappings, alternatives, acceptance/stopping criteria, effort estimates, dependencies, licenses and16 separate ordinal scores are in `02-rl-proposals.json`. No safety-compensating aggregate is computed. A proposal with a failed invariant, invalid identification or unacceptable security risk is ineligible regardless of its expected scientific impact.

## Rejected or unjustified applications

| Rejected/deferred idea | Reason now | What could change the decision |
|---|---|---|
| Uncontrolled online exploration with money | Violates task boundary and lacks evidence/authority | Separate explicit scope and validated governance; never justified by this report |
| Learned replacement for accounting, permissions or reconciliation | Truth/invariants/authentication are not reward preferences | No reason to learn these authorities; learning may assist anomaly detection only |
| One universal environment for portfolio/execution/research/recovery | Different timing, actions, obligations and terminal semantics | Shared kernel/API contracts, separate environments |
| Default DDPG/Rainbow/Decision Transformer because more advanced | No matched evidence or data prerequisites | Specific registered comparison after simple baseline failure |
| Whole FinRL/TensorTrade runtime replaces project finance | Duplicated semantics and mismatched market assumptions | Narrow imported component with exact parity, license and data audit |
| World model treated as market truth | Counterfactual market reaction unverified | Calibrated scope plus held-out intervention evidence and model uncertainty |
| RL tunes its own risk ceilings/promotion tests | Optimizes away the constraint and contaminates validation | Independent fixed bounds; policy only proposes within them |
| MARL for a collection of services | No demonstrated strategic game or benefit | A defined interaction model and opponent/generalization experiment |
| GPU/distributed/JAX stack by default | No measured throughput bottleneck; exact arithmetic risk | Profiled benefit under verified semantic parity |
| Interpret an unsupported FQE/DR number as safe policy value | E2 nonidentifiability and missing overlap | Supported actions or credible external structural knowledge; otherwise interval/abstain |

## Residual questions and investigation limits

This track did not run real financial data, install deep RL frameworks, replicate published financial performance, audit every source file, verify all current software releases, prove the Rust service end-to-end safe, or read every paper in full. Read depth is explicitly recorded. No prior audit findings were imported. Raw academic pages are reading scratch rather than redistributed content. Claims of current maintenance are limited to what official source or peer metadata actually showed.

Open questions for RL2 and subsequent work: Does any real subsystem have enough action-dependent delayed structure to justify RL? Are actual costs/latencies/counterfactual fill assumptions identifiable? Is behavior diversity present, and what does the shield do to propensity? How independent are available market windows? What economics defines the minimum useful effect? Does a queue bandit have enough demand to matter? Which exact immutable policy/data/cost/authority version tuple can be reconstructed today? Do terminal wealth and obligations agree across Python and Rust/replay paths? How should the reference DP objective be matched exactly to the finite-horizon evaluation in a follow-up E1? Could a simpler change detector + controller outperform both frozen policies under shift? These are concrete research questions, not evidence gaps to hide with a larger network.

The broadest realistic potential is a transparent laboratory for comparing financial and operational decisions under real constraints. The strongest ambitious direction is a governed adaptive research/control system with validated environments and explicit uncertainty. Under limited resources, build the evidence and control contracts first, choose one cheap nonfinancial pilot or one well-measured financial decision, and stop branches that fail the simpler alternative.
