# G. Adaptive intelligence and reinforcement learning

![Independently checked synthetic comparison. Means are unannualized toy currency per episode. The estimated-model controller uses the same logged data and structural model assumptions; these results do not settle harder RL tasks.](figures/rl-comparison.png)

**Artifact location.** The preserved specialist section refers to files under `agents/07-adaptive/` unless a different path is written explicitly.

**Central review qualification.** Independent reconstruction supports the registered negative RL comparison. The reserve is provably slack on the generated paths, terminal exits are assumed available, and malformed/off-domain states are not a validated safety envelope. See [independent review amendments](N-independent-review-amendments.md). The specialist report below is preserved as a handoff snapshot; the central amendments control interpretation.

# Specialist 07 — adaptive intelligence, reinforcement learning and stable financial control

**As of 8 December 2026. Research and design only.** The independent baseline was frozen before project inspection. The project reconciliation distinguishes current main, unmerged repairs, limited verification and proposals. No trades, funds, credentials, deployment, repository mutation or expanded financial authority occurred.

## Principal conclusion

The strongest architecture learns **bounded estimates and bounded decisions inside an independently enforced financial system**. It does not learn its own permissions, ledger, capital reservations or promotion rules. A broad financial intelligence system needs different methods for research prioritization, forecasts, strategy selection, allocation, execution and hedging. Reinforcement learning is one candidate for some of those jobs; it is not the organizing principle for all of them.

The new frozen synthetic experiment produced a useful negative result. Selected tabular Q-learning earned 0.81206 toy-currency units per nominal episode versus 0.82896 for a controller estimated from the same training data. Simple hysteresis, myopic control and horizon-three MPC matched the exact nominal optimum. Faster belief adaptation helped after the signal relationship reversed, but reduced stationary PnL and increased switching cost and sign errors. The experiment was not retuned to make RL win. These are narrowly scoped mechanism findings, not market returns or operational certification. [E07: experiment-results.md; experiment-output-v2/final/summary.json]

There are defensible long-term RL research opportunities in execution, inventory and frictional hedging when actions affect future state, delayed costs matter, the task repeats often, and classical controllers provide credible baselines. Their value depends much more on a valid economic environment, observation/action support and objective definition than on the neural architecture. Near-term priorities are causal evidence, exact constraints, estimated-model control baselines and measured adaptation costs.

## 1. Financial responsibilities require different decision problems

| Responsibility | Information and permissible action | Objective and horizon | Preferred starting approach |
|---|---|---|---|
| Research prioritization | Hypothesis registry, uncertainty, source/data gaps, compute queues; allocate bounded research jobs or data requests | Expected decision value per resource unit; hours to months; delayed and censored outcomes | Deterministic mandatory queue, value-of-information rules, then contextual bandit experiments if utility becomes observable |
| Prediction and risk estimation | Point-in-time returns, fundamentals, volatility, costs, liquidity and event labels; output distributions/estimates | Proper predictive scores and downstream utility; horizon-specific delayed labels | Simple statistical/Bayesian models, calibrated supervised learning, bounded ensembles |
| Strategy selection | Comparable approved-strategy outcomes, context, unresolved exposures and switching obligations; activate or reweight eligible strategies | Net portfolio contribution after switching, diversification, capacity and uncertainty; days to months | Shrinkage, hysteresis, fixed reference allocation, cost-aware optimization; bandits only if their abstraction is valid |
| Capital allocation | Authoritative wealth, available/reserved cash, liabilities, factor exposures, mandates, uncertain forecasts; propose target weights/budgets | Mandate-specific utility, risk/shortfall, turnover and liquidity; days to years | Classical robust/Bayesian optimization, scenario stochastic programming and MPC |
| Execution and inventory | Authorized parent intent, remaining quantity/deadline, queue/depth state, own outstanding orders, uncertainty and actual costs; select bounded child actions | Implementation shortfall, completion probability, adverse selection and inventory risk; milliseconds to hours | Fixed/TWAP/participation rules, calibrated optimal-control/MPC comparators; conditional offline/model-based RL research |
| Hedging | Approved liability/payoff, hedge instruments, Greeks/scenarios, cost/financing, collateral and constraints; propose hedges | Residual risk under a chosen risk measure after costs; intraday to contract life | Delta/vega and no-trade-band baselines, stochastic control/robust optimization; conditional deep hedging |
| Adaptation and abstention | Forecast residuals, support/missingness, reconciled outcomes, regime hypotheses and operational state; propose bounded updates or reduce activity | Limit deterioration and unnecessary changes; multiple monitoring/retraining clocks | Monitoring, Bayesian/change-detection diagnostics, conservative fallback and controlled challenger promotion |

The abstraction must include consequences. Switching between two strategies can crystallize taxes, liquidate a hedge, incur financing, and release capital only after settlement. Calling the choice a “bandit arm” does not remove those state variables. Conversely, if all approved strategies can be evaluated causally on an exogenous price tape with a declared negligible-impact model, feedback may be closer to a full-information expert problem than a bandit. Execution fills generally do not have that property.

Multi-market unification should concern **contracts, units, provenance and authority**, while decision models remain specialized. A stablecoin redemption model, an equity earnings model, an options hedge and a thin-token exit model have different latent risks and feasible actions. Observation frequency, feature lookback, forecast horizon, action frequency, execution horizon, expected holding period and rebalancing interval should be explicit independent fields.

## 2. A formal decision contract before a learning algorithm

Let the financial state include inventory, available and reserved capital, unresolved orders, liabilities, mandate constraints and remaining time. Market conditions may contain latent liquidity, counterparty and regime variables. The policy observes only information available at its decision time, and may maintain a belief state over latent variables. The next action is a proposal; the admission service computes its executable form.

A useful generic objective is expected mandate utility of reconciled wealth and obligations, less execution, financing, turnover and adaptation costs, with independently enforced hard constraints. Which risk measure belongs in the objective depends on the mandate. Expected PnL, expected utility, downside shortfall and a liability-hedging loss are different objectives. A policy trained for one cannot claim optimality for all of them.

Three distinctions prevent recurring errors:

1. **A feature vector is not automatically a Markov state.** Unobserved queue position, outstanding orders, past commitments, changing market participants and omitted time-to-expiry can make the problem partially observable. Memory models can help inference; they do not prove sufficiency.
2. **A penalty is not a hard limit.** A reward term discouraging leverage can still permit occasional violations if compensated by other rewards. Constraints must be checked on the actual rounded order and ledger state after any policy projection.
3. **A simulator is a causal model.** Its action-effect assumptions determine what counterfactuals are meaningful. A policy can exploit an erroneous fill, reset, terminal or cost rule perfectly while being economically useless.

Classical multiperiod optimization already offers a disciplined separation between forecasts and decisions, combining expected returns, risk and trading/holding costs in a receding-horizon procedure. This is a strong starting comparator whenever the problem admits that structure. [S07-01](https://web.stanford.edu/~boyd/papers/cvx_portfolio.html)

## 3. Method map: what each family contributes and what it assumes

### Prediction, estimation and adaptive experts

**Supervised prediction** maps available inputs to a future target or distribution. It suits cost, spread, volatility, liquidity, event and return estimates. Actions usually do not enter the training objective. Evaluate timestamps, label maturity, missingness, calibration and loss under the decision's actual horizon. Better RMSE or classification accuracy need not improve net utility: the model may improve predictions where no admissible trade exists or degrade rare high-cost decisions. Use a fixed decision layer to isolate forecast contribution, and a fixed forecast to isolate control contribution.

**Bayesian updating** changes beliefs about parameters, hypotheses or regimes. It is valuable when uncertainty itself affects action, such as a deteriorating investment thesis or uncertain default/liquidity parameters. A posterior is conditional on the likelihood and prior. Treat model misspecification, alternative hypotheses, tail stress and feedback delays separately; posterior concentration is not assurance that the model is true.

**Online learning and adaptive ensembles** update predictions or expert weights after outcomes become available. They can support gradual forecast drift, but overlapping labels and delayed outcomes make “one new return per bar” misleading. Mixing correlated experts may add little diversification. A mixture-of-experts gate can learn context-dependent weights, but the gate and experts together create a larger selection problem. Preserve calibrated uncertainty, weight bounds, a frozen reference, outcome availability and turnover costs.

**Regime and change detection** estimate shifts in a specified distribution. Bayesian online changepoint detection, for example, infers run length within its generative assumptions. It does not label a change as profitable to trade. Monitor data quality and forecast residuals separately from economic regime hypotheses. A detector can be useful solely by triggering abstention or investigation. Measure false alarms, detection delay, missed breaks and resulting economic costs jointly. [S07-23](https://arxiv.org/abs/0710.3742)

**Meta-learning** trains across tasks to improve adaptation to related new tasks. The foundational MAML formulation explicitly relies on a distribution of tasks and trains for rapid fine-tuning. Markets should not be declared related merely because both have OHLCV bars: fee, leverage, settlement, trading-hour and information structures can differ. Hold out entire markets, periods and economic mechanisms; stop transfer if it produces negative transfer or unstable calibration. [S07-25](https://proceedings.mlr.press/v70/finn17a.html)

**Evolutionary search and AutoML** generate/select hypotheses, features and parameterizations. Their main contribution may be research throughput. They do not create new independent evidence. Every candidate, invalid trial, early stop and reward/feature revision belongs in the trial census. Generated candidates cannot read protected confirmation data, alter evaluation or approve themselves. Search over simulators and reward definitions is also search and must be recorded.

### Bandits versus stateful control

**Contextual bandits** choose among actions using observed context and learn from action-specific outcomes. Their cleanest initial financial-system use is bounded research scheduling, where an exploration mistake consumes a capped compute budget. For strategy allocation, state-changing inventory, delayed settlement and correlated concurrent strategies may invalidate the abstraction. Log behavior probabilities, action eligibility, context, outcome maturity and censoring if off-policy evaluation is intended.

**Nonstationary bandits** allow changing reward processes and may use windows, discounting or restarts. Their performance guarantees apply to specific variation/change assumptions and feedback models. Switching costs can fundamentally change the learning problem; neither stationary regret nor a frictionless best-arm comparator captures liquidation or reallocation costs. Compare with a feasible, cost-aware policy class rather than a clairvoyant strategy that changes every instant for free. [S07-15](https://jmlr.org/papers/v24/22-0387.html), [S07-22](https://www.microsoft.com/en-us/research/publication/bandits-switching-costs-t-23-regret/)

**Classical portfolio optimization** is well suited to transparent budgets, constraints, uncertainty sets and cost models. Robust and Bayesian variants address uncertain inputs; they remain conditional on those uncertainty models. A precise feasible optimizer can still make a bad economic decision from biased forecasts. Equality of accounting and feasibility belongs outside a statistical objective.

**Stochastic control and dynamic programming** directly address future state consequences when transition/reward models are known or estimable. They provide exact solutions for small tasks, useful analytical benchmarks for larger approximations, and a way to distinguish estimation error from control error. Dimensionality and model misspecification limit them; those limitations should be demonstrated before invoking a more complex learner.

**MPC** repeatedly solves a finite planning problem and executes its first action. It can handle updated forecasts, inventory, turnover, funding and constraints. The planning horizon, terminal value, forecast decay and reoptimization cadence matter. A short horizon can systematically ignore future liabilities; a fabricated terminal liquidation can overstate costs or conceal residual obligations. Compare several economically justified terminal approximations on development data, then freeze one. A bounded trajectory heuristic should not be labeled an optimizer without an appropriate certificate.

### Reinforcement-learning variants

| Family | Distinct contribution and plausible role | Essential assumptions and limitations |
|---|---|---|
| Tabular RL | Learned value/action tables for small control tasks; excellent diagnostics against exact DP | State coverage, repeated supported transitions and a defined finite/discounted objective. Small-state success is not a path to universal financial intelligence. |
| Deep RL | Function approximation for complex nonlinear state/action relationships in execution, inventory or hedging | More data and training variation; sensitivity to normalization, reward scale and simulator errors. Must beat strong classical controllers after full costs and maintenance. |
| Offline RL | Policy learning without new environment interaction, from logged action/outcome histories | Support/coverage, confounding, behavior-policy knowledge and nonstationarity. Standard off-policy algorithms can overestimate unsupported actions. Pessimism helps under assumptions; it cannot manufacture evidence. |
| Model-based RL | Learn dynamics/rewards, then plan or generate policy training trajectories | Learning a model that predicts common observations is not enough; its action-sensitive errors must be bounded where a planner searches. Learned-model exploitation and compounding errors are central risks. |
| Hierarchical RL | Decompose parent intent, tactical allocation and execution into temporally extended subpolicies | Correct interfaces, termination, budgets and attribution. Hierarchy adds coordination state; the high-level learner still cannot change authority. |
| Distributional RL | Model the distribution of discounted returns, potentially supporting risk-sensitive decisions | A fitted distribution is not automatically calibrated for financial tails, changing regimes or coherent dynamic risk. The foundational work itself distinguishes evaluation/control stability issues. |
| Constrained RL | Optimize reward while regulating specified expected costs or constraints | Expected/approximate constraint satisfaction is not per-action compliance. Safety-cost proxies, feasible policies and estimation error matter. Hard financial admission remains independent. |
| Safe/shielded RL | Compose a learner with a runtime filter or certified fallback under a safety model | Safety depends on the model, observability and existence of a feasible fallback. Financial distress can eliminate safe exits; blocking a new order does not remove existing exposure. |

Offline support and pessimism are supported by the offline-RL tutorial and CQL work; distributional and constrained formulations are grounded in the original papers. None demonstrates that these variants solve TradingGYM's economic or operational gaps. [S07-02](https://arxiv.org/abs/2005.01643), [S07-03](https://arxiv.org/abs/2006.04779), [S07-24](https://proceedings.mlr.press/v70/bellemare17a.html), [S07-19](https://proceedings.mlr.press/v70/achiam17a.html)

## 4. Offline data: what can actually be identified

A historical price path can support a hypothetical inventory path under explicit negligible-impact, execution and availability assumptions. It does not reveal what would have happened had a different real order joined a queue, crossed multiple levels, moved price, consumed collateral or caused other participants to respond. Repeated RL interaction with that historical simulator is **simulation training**, not new independent market evidence.

For logged-action evaluation, specify the target policy, behavior policy, admissible actions, decision-time covariates, outcome definition and censoring. Unsupported actions should be refused or reported unidentifiable, not assigned confident model rewards. Deterministic historical behavior can create zero-probability action regions. Hidden selection variables can confound observed outcomes; unknown behavior probabilities can invalidate importance-weighted estimates. Long horizons multiply uncertainty and can make effective sample size small.

Doubly robust evaluation combines outcome modeling and weighting and can reduce bias/variance under appropriate assumptions. It does not fix a missing causal identification argument. The relevant paper also addresses inherent difficulty, which matters when a superficially large dataset contains few supported trajectories for the target policy. [S07-04](https://proceedings.mlr.press/v48/jiang16.html)

Distinguish four evidence levels: synthetic mechanism experiments; historical simulations with declared fill/impact assumptions; structural simulations calibrated to action-sensitive observations; and prospective shadow/paper outcomes. None automatically authorizes funded exploration. Historical controls may be useful falsifiers even when they cannot identify every intervention.

## 5. Stable learning: adaptation is an economic action

The total adaptation burden includes trading turnover, strategy close/reopen costs, lost queue priority, temporary hedges, financing, taxes when applicable, research compute, evaluation latency, downtime and operational maintenance. Regime false alarms may repeatedly crystallize those costs. Catastrophic forgetting may remove behavior needed when a prior regime returns; excessive stability may leave the system using an obsolete model.

| Mechanism | Benefit | Cost or failure mode to measure |
|---|---|---|
| Bounded weight/update movement | Prevents abrupt policy jumps and excessive turnover | Can delay response to a true structural break |
| Hysteresis, minimum dwell and cooldown | Reduces noisy flip-flopping | May hold a deteriorating strategy too long |
| Shrinkage and conservative priors | Reduces reaction to small noisy samples | Can suppress a genuinely new effect |
| Separate drift and operational monitors | Distinguishes broken data/execution from economic change | Shared errors or badly calibrated thresholds can still miss failures |
| Replay/retention of prior regimes | Reduces forgetting and allows recurrence checks | Retains obsolete data and can slow useful adaptation |
| Fixed reference and shadow challenger | Makes deterioration and incremental value observable | Opportunity cost while a candidate waits for evidence |
| Rollback and exposure reduction | Limits harm when assumptions fail | Rollback cannot undo executed trades, debt or lost liquidity |
| Explicit outcome-maturity queue | Avoids updating from future or unresolved labels | Slower learning and state bookkeeping |

A practical update contract binds model/data version, fitting cutoff, admissible parameter range, maximum update cadence/magnitude, affected instruments/sleeves, rollback reference, minimum evidence and monitoring thresholds. The updater produces a candidate artifact. An independent evaluator checks it against protected criteria. Only the already-authorized promotion process can accept it; researchers cannot silently expand those criteria to accommodate a favored model.

Recent 2026 preprints propose runtime shielding under nonstationarity and comparing required adaptation with calibrated recovery speed. Their raw relevant pages were read through alphaXiv. Their empirical environments are driving simulations, and their guarantees are conditional on model/fallback/calibration assumptions. They are useful hypothesis sources, not reproduced finance evidence or permission to learn financial limits. The enduring design lesson is to distinguish policy competence from enforcement and to measure transition-period failures. [S07-16](https://arxiv.org/abs/2605.18841), [S07-17](https://arxiv.org/abs/2607.21646)

## 6. Where RL could earn its complexity

### Execution and inventory

This is the most defensible conditional opportunity because an order changes future inventory, remaining quantity, queue position and available time. A learned policy could approximate a difficult stochastic controller when state/action dimensions or nonlinear costs defeat a simple model. The necessary evidence is intervention-relevant: causal order timestamps, queue/fill/cancel outcomes, partial fills, adverse selection, cost by size, outstanding orders and model uncertainty. Compare matched authorized parent orders against fixed slices, participation rules, liquidity-aware deterministic scheduling and calibrated MPC. Compare completion and residual inventory as well as mean cost; a policy that fills less cannot claim savings from a smaller executed task.

An initial experiment should constrain one venue/instrument, parent order type, size/participation band and deadline. It may operate only in historical/structural simulation and shadow modes authorized by the research task. Unsupported queue effects remain unsupported. No randomized funded order is justified to make the training dataset more convenient.

### Frictional hedging

Hedging is another plausible application because the liability is explicit and path-dependent actions matter even without directional alpha. Deep Hedging offers a research framework for transaction costs and nonlinear risk measures; its author-reported synthetic demonstration is evidence of a method under a model, not proof of universal superiority or financial safety. Compare delta/vega hedges, no-trade bands, classical stochastic control and robust scenario optimization under the same payoff, market dynamics, costs and collateral assumptions. [S07-18](https://arxiv.org/abs/1802.03042)

### Research allocation and approved-strategy coordination

Research scheduling offers bounded exploration without market-capital risk, but it still needs a meaningful utility label. A completed backtest is not automatically valuable; information that correctly rejects a hypothesis may be more useful. Mandatory data-quality, security and evaluation tasks cannot be starved by an optimizer chasing easy short-term rewards. Start with fixed priority/deadline/age rules and measure queue costs before a contextual bandit.

Strategy selection has a lower-confidence RL case. Many benefits may come from shrinking noisy performance estimates, penalizing turnover and enforcing diversified budgets. If future effects are negligible, a bandit or expert aggregator may suffice. If capital lockup, shared liquidity or coupled positions matter, use stateful optimization/control. Require evidence that a learned manager adds net value beyond fixed weights and a robust constrained allocator.

### Cases where traditional methods dominate

Use deterministic software for permissions, eligibility, arithmetic, journal reconciliation, order-state transitions, reservations, emergency limits and promotion authority. Use a transparent optimizer when the objective and feasible set are tractable and forecasts can be supplied separately. Use a simple threshold/hysteresis controller where it captures the economic decision and performs within the relevant uncertainty margin. A deep policy that approximates an already adequate convex/DP solution at greater training and audit cost has not demonstrated an advantage.

## 7. Authority separation is part of the architecture

```mermaid
flowchart TD
  A["Research and training"] --> B["Candidate registry"]
  B --> C["Independent evaluation"]
  C --> D["Authorized promotion"]
  D --> E["Approved policy registry"]
  E --> F["Decision proposals"]
  F --> G["Deterministic admission"]
  G --> H["Authorized execution"]
  H --> I["Authoritative ledger"]
  I --> J["Outcome and drift monitoring"]
  J --> A
  J --> G
  K["Mandates and permissions"] --> G
```

The diagram is a target design, not an implemented or approved operating state. Monitoring may reduce activity inside existing authority; it may not enlarge a mandate. Execution exists only where separately authorized.

| Learned component may propose | It must never control |
|---|---|
| Forecasts, uncertainty estimates and research priorities | Owner identity, jurisdiction, instrument eligibility, permissions or custody |
| Bounded expert weights or candidate allocation | Ledger truth, reserved capital, liability recognition or reconciliation |
| Child-order choices inside a fixed parent intent | Gross/net exposure ceilings, leverage limits, emergency stops or authorization budgets |
| A revised model artifact and supporting evidence | Protected data access, trial deletion, evaluation criteria or its own promotion |
| Abstention or an investigation request | Erasing existing obligations or claiming an unavailable liquidation |

Independent enforcement itself needs correct inputs. A hard gate based on stale balances or an invalid liquidity model can make locally consistent decisions with bad consequences. Fail-closed admission, reconciled positions and explicit residual obligations are therefore prerequisites, not outputs of learning.

## 8. Actual bounded experiment

The frozen task has 32 decisions, an observable three-state signal, zero/one share, exogenous price increments, a purchase-admission flag, 0.08 turnover cost and paid terminal liquidation. Cash starts at 1,000 with a reserve of 800. The routine paths keep that reserve slack; separate malformed/capital probes check refusal. The gate constrains purchase admission, position size, action validity and cash reserve. **It does not model an exchange halt or unavailable exit: sells and terminal liquidation are assumed available.**

Five training seeds produced 800,000 logged synthetic transitions. Fifteen original Q fits used three prespecified rates; validation selected one global rate, 0.05, before final paths were generated. Four frozen final cases each used 4,096 new paths and 35 policy realizations. The resulting 573,440 episode-policy records reuse paired exogenous paths and are not that many independent market observations. The same training data feed Q and empirical-model DP; the latter uses the declared exogenous structure to pool observations.

| Method | Nominal | Fee shock | Edge reversal | Liquidity/transition shift |
|---|---:|---:|---:|---:|
| Cash | 0.00000 | 0.00000 | 0.00000 | 0.00000 |
| Tabular Q, selected rate | 0.81206 | 0.30535 | −0.32685 | 0.37252 |
| Empirical-model DP | 0.82896 | 0.37520 | −0.29284 | 0.38976 |
| Slow EWMA | 0.79893 | 0.36053 | −0.15224 | 0.39017 |
| Fast EWMA | 0.65154 | 0.10758 | 0.17540 | 0.33078 |
| True-model scenario DP | 0.82896 | 0.40226 | 0.68993 | 0.46886 |

Values are mean toy PnL. The scenario oracle knows actual dynamics and the shift schedule and is information advantaged. Nominal empirical DP, MPC, myopic and hysteresis coincide; this makes the problem too simple to demonstrate a long-horizon-learning benefit. That limitation was retained rather than tuned away.

Q underperformed empirical DP in every case/seed. All descriptive conditional paired intervals for Q-minus-DP were below zero, but they are not a general multiple-testing-adjusted discovery. Fast EWMA generated about 5.79 nominal mean-sign errors per episode versus 1.01 for slow EWMA, while recovering more quickly after reversal. These are sign-error diagnostics, not calibrated changepoint false-alarm probabilities. Turnover and liquidation costs are charged; retraining, taxes, financing and real impact are absent.

Expected-return optimality does not guarantee preferred risk behavior: under liquidity/transition shift, the scenario oracle improves mean PnL while showing worse average maximum drawdown and worse 5% tail PnL than empirical DP. A mandate must choose its objective explicitly.

Backward DP matched a separately formulated linear-programming oracle across all finite states in four cases. Twelve analytic one-step states and eight hard-gate probes passed. Every simulated ledger step reconciled to incremental net reward, with maximum discrepancy approximately 4.05×10⁻¹³ and zero realized hard-limit violations. Same author wrote the DP and LP; separate reviewer independence is addressed below. [E07]

The first frozen version failed a scalar NumPy type-promotion probe before fitting or validation. Its original source and failure record remain intact. A separate v2 amendment fixed input coercion, froze new hashes and passed verification. One accepted training/final run followed; no final-driven tuning occurred. Full raw paths, all candidates, selection hashes, episode results and representative ledger traces are retained.

## 9. External software: adopt narrow capabilities

Official sources support Gymnasium as a common interface, SB3 as reference algorithms, TorchRL as modular research machinery, and FinRL as financial environment patterns. All four observed repository licenses are MIT; data/dependency rights remain separate. The observed version evidence includes Gymnasium 1.4.0, SB3 stable 2.9.2 versus master docs 2.10.0a0, TorchRL stable docs 0.15 and a moving FinRL master. These are inspected versions, not an installed compatibility guarantee. [S07-09–14,26–29; framework-benchmark.md]

The immediate adoption target is a **thin research adapter around independently verified financial accounting**, plus at most the learner library needed by a justified experiment. Do not adopt all frameworks as mandatory dependencies. Termination, truncation, auto-reset, terminal observation, normalization, reward scaling, action rounding and terminal obligations belong in conformance tests. The FinRL source review identified a stored-reward terminal branch that specifically needs executable reward-telescoping verification before reuse; no whole-library defect or installed reproduction is claimed. [S07-26]

## 10. TradingGYM reconciliation and practical sequence

Current main contains useful adaptive heuristics, supervised veto research, safe data-only ridge/GBDT/GRU inference, causal regime filters, typed proposals, forecast scoring and bounded paper adaptive TWAP. These are foundations to preserve. They do not demonstrate general RL capability, profitable forecasts, calibrated economic regimes or operational autonomy. `MetaAllocator` accepts OOS-named arrays without enforcing a nested OOS data protocol; its Black–Litterman-named mode is a confidence tilt. A separate adaptive-voting class accumulates lifetime moments despite a decayed label. [P07: project-reconciliation.md and project-evidence-manifest.json]

The unmerged repair branch corrects exact allocation-budget arithmetic, explicitly labels its multiperiod challenger as a bounded heuristic, and changes overlapping-label meta-gate confidence output to `NOT_ESTABLISHED`. Those repairs must remain separate from current-main claims. Prior test receipts support scoped engineering claims, not market profitability. Prior GRU conformance and queue telemetry remain representation/measurement evidence with explicit limitations. [P07]

Recommended sequence:

1. Bind causal data, labels, model versions, reward ledger and actual action semantics into one research decision contract. Preserve independent admission and promotion. Adopt the truthful labels and exact-budget principles already reflected in the repair branch through the project's authorized process.
2. Build an economic benchmark harness with fixed/hysteresis, estimated-model DP/MPC and robust optimization comparators. Include cash, terminal obligations, realistic costs, action support, residual exposure and common information cuts.
3. Test slow bounded ensemble/forecast adaptation and change-triggered abstention on a defined task. Evaluate utility after switching and monitoring cost. Do not start by giving a learner unrestricted strategy/capital authority.
4. Measure research scheduling utility and queue resource costs; consider a contextual bandit only when those outcomes exist and mandatory jobs are protected.
5. Consider narrowly bounded execution or hedging RL only after intervention-relevant simulators, classical comparators, reproducible training and independent evaluation expose a real unresolved control gap.

## 11. Economics, stopping rules and alternative futures

Compute is not the dominant obstacle for the small experiment: fitting/selection took about 3.8 seconds and final evaluation about 9.6 seconds in the recorded CPU runtime, excluding research and review. Those timings say nothing about the cost of obtaining licensed action-sensitive data, validating a realistic market simulator, maintaining models or operating a financial service.

A proposed adaptive capability should pay for its incremental data, compute, validation, monitoring, execution and operational burden through a measured task-specific benefit. For execution, that benefit may be reduced shortfall for equal completed quantity; for hedging, lower liability risk at matched cost/capital; for research, more useful validated decisions per budget. None requires persistent directional alpha, but each requires an honest counterfactual comparator.

Stop a candidate when apparent gains disappear under plausible costs, when support is inadequate, when the result depends on a chosen seed, when improvements are economically smaller than maintenance burden, or when correctness depends on weakening hard constraints. Defer a complex learner when a simpler controller meets the objective within uncertainty. Reject online exploration with real capital here, self-promotion, unrestricted cross-market transfer, and a universal agent that controls accounting/permissions alongside trades.

The ambitious defensible destination is an auditable financial decision system with specialized statistical and learned components, explicit uncertainty, bounded multi-horizon controllers and independently governed evolution. A conservative but valuable destination is a research/control workbench that improves forecasts, risk estimates, allocation and execution decisions without making autonomous funded trading claims. Both futures benefit from the same evidence and authority boundaries.

## 12. Open questions and reviewer independence

Unknown owner jurisdiction, capital, accounts, eligibility, market-data rights and operational resources prevent a concrete funded-market plan. Unknown real execution intervention data prevents a justified offline execution-policy claim. The availability and representativeness of prior raw financial data remain unresolved. No experiment here measures real capacity, market impact, financing, liquidation failure or portfolio contagion.

Further scientific questions include how much useful adaptation survives dependence-aware confirmation; which outcome delays make online updating impractical; whether a change detector improves abstention after all false-alarm costs; whether related tasks exist for safe transfer; and whether a validated structural simulator can support a policy beyond its behavior-data region. These are stopping gates, not assumptions to fill with optimistic scores.

This assignment used one specialist agent. Three other agents occupied the available slots during its work, so it spawned no additional reviewer. The baseline was independent of project/peer conclusions until freeze. The DP/LP cross-check uses distinct mathematical formulations but one author. Assignment 10 was requested for separate challenge; its evidence and limitations should be added by root without rewriting this experiment's frozen artifacts. This package does not claim independent external replication merely because it contains several algorithms or many paths.

## Package navigation

- `independent-baseline.md` and `baseline-freeze.json`: immutable Phase A model and proof of chronology.
- `sources.json`: 29 primary official/author sources, exact claim/limitation and retrieval metadata.
- `framework-benchmark.md`: build/adopt boundaries and API/financial conformance hazards.
- `project-reconciliation.md` and `project-evidence-manifest.json`: pinned implementation, repairs and validated/proposed distinctions.
- `experiment-protocol.md`, `experiment-config.json`, original/v2 code and freezes, amendment and failures: complete scientific chronology.
- `experiment-results.md` and `experiment-output-v2`: raw data, trial census, selection freeze, exact/MC results, accounting traces and hashes.
- `recommendations.json`, `negative-and-open-findings.md`, `progress.md` and `manifest.json`: actionable register, recoverability and remaining uncertainty.
