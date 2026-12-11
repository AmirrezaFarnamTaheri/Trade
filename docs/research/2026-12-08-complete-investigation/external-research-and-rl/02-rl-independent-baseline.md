# Frozen independent baseline: adaptive decision systems for TradingGYM

Status: written on 2026-12-08 before reading repository contents or prior audits. Inputs are the two assignment briefs only. This is a first-principles hypothesis document, not a finding about the implementation. Freeze the bytes after writing; later reconciliations belong in the research report.

## Fundamental problem and counterfactual system

The defensible objective is to choose actions that improve a defined outcome under uncertainty, transaction and operating costs, resource limits, and independent safety constraints. Predicting a price is neither necessary nor sufficient. A sequential learner is justified when actions influence later feasible decisions, inventories, costs, information, or resources and a simpler controller leaves measurable value unclaimed. If an action only selects among contemporaneous alternatives and has no consequential delayed effect, a contextual bandit or supervised decision rule should normally precede full RL.

A system built from scratch should separate: (1) immutable observations and event timing; (2) mathematical decision problems; (3) deterministic financial accounting and admissibility; (4) simulation and counterfactual assumptions; (5) candidate learned and classical policies; (6) experiment provenance, uncertainty, and selection correction; and (7) an independently governed execution boundary. A research agent may propose an action. It must not mint buying power, rewrite limits, repair its own fills, supply the authority token that admits its action, or disable rejection and reconciliation. The policy must remain useful when replaced by a deterministic controller.

Financial control is generally partially observed. Prices, order books, inventory, pending orders, elapsed time, market quality flags, venue health, and estimated regimes form an observation, not proof of a Markov state. A recurrent network cannot manufacture identification of unobserved market impact. Replaying a historical book under a different large order is an assumption about intervention, not an observed counterfactual. Separate observation uncertainty, model uncertainty, and structural uncertainty.

## Independent formulations worth testing

1. **Compute/data/research allocation.** Context: job queue, estimated information gain, current data gaps, resource use and deadlines. Action: select a bounded job or data subscription. Reward: preregistered improvement in validation precision or service completion minus resource cost. Delayed measurements require pending-outcome tracking. Start with deterministic priority scheduling and nonstationary contextual bandits; escalate to semi-Markov RL only if job dependencies and occupied resources dominate outcomes. Do not reward number of experiments, attractive Sharpe ratios, or publication-like narratives.
2. **Strategy allocation and rebalancing.** Observation: point-in-time signals, holdings, cash, risk forecasts and outstanding reservations. Action: bounded target weights or no-trade choice. Transition: returns and fills update one authoritative accounting kernel. Reward: net utility after fees, spread, impact, borrow/funding and liquidation obligations. Alternatives: equal weights, volatility targeting, shrinkage mean-variance, risk budgeting, robust convex optimization, no-trade regions, and model predictive control (MPC). An MDP with real switching costs can justify temporal learning; a return predictor feeding a convex optimizer may capture most benefit.
3. **Execution of a fixed parent order.** Observation: remaining quantity/time, book and queue evidence, venue state, prior acknowledgements and participation. Action: small bounded child-order proposal, cancel or wait. Reward: signed implementation shortfall plus an explicit terminal completion valuation. Baselines: immediate execution, TWAP, participation, calibrated stochastic control/MPC. Do not let the agent choose parent urgency, erase unfilled obligations, or retrospectively price fills at a favorable midpoint. Event-driven/SMDP timing is likely preferable to one candle per action.
4. **Hedging and inventory.** Observation: instrument exposures, hedge instruments, executable liquidity, pending orders and risk budget. Action: bounded hedge quantity. Reward: hedging error/risk plus full cost. Start with delta/static hedge and robust control. Stochastic control is a serious competing formulation, not merely an RL baseline checkbox.
5. **Operational recovery.** Observation: health and reconciliation state. Action: select among already authorized safe workflows. Reward: time to restored consistent state and service quality. Hard rules own halt, reconciliation, and restart permission. Recovery can use a contextual bandit in a test system; emergency actuation should remain a deterministic state machine.

These are different environments. Shared datasets, accounting, provenance and interfaces are appropriate. One universal trading environment is likely to conceal incompatible horizons, legal actions and terminal obligations.

## Evidence hierarchy and decision rules

Algorithmic capability is weaker evidence than environment validity; environment validity is weaker than causal transport to an actual venue; a successful paper replay is weaker than independently measured net benefit. Use explicit labels: independently verified locally, externally supported, theoretically justified under stated assumptions, plausible untested, speculative, or contradicted. No synthetic result demonstrates financial alpha or funded readiness.

Each experiment needs an immutable data identifier, information-availability times, instrument universe definition, action log with feasible actions and behavior propensity where available, costs and accounting version, code/configuration hashes, all attempted trials and seeds, and the decision made before observing the test results. Validation must split on time and information dependence, retain stress regimes, count failed trials, and report economic as well as statistical differences. Seed uncertainty and market-path uncertainty are different; more random seeds do not create more independent market regimes. Costs should be measured or bounded, not selected to rescue a strategy.

At least one deterministic policy, one statistical/optimization policy, and a nonsequential learning baseline must compete with RL. Match information, action constraints, tuning budget and fee assumptions. Report wall time, samples and maintenance burden. A deep policy wins only when its incremental benefit survives a holdout, an uncertainty analysis respecting serial dependence, changed costs and regimes, ablations, and a new prospective evaluation. The smallest useful effect should be chosen using implementation/operating economics before the final test.

Offline policy evaluation cannot identify the consequences of unsupported actions. Importance weighting requires reliable behavior probabilities and overlap; clipping trades variance for bias. Doubly robust estimators are not doubly magical: lack of support or jointly wrong nuisance models defeats them. A fitted critic or world model can extrapolate with great numerical confidence while being unidentifiable. Report overlap, effective sample size, largest weight, assumptions, and an abstention when necessary. Distinguish total policy value from incremental value conditional on the safety shield.

## Initial algorithm dispositions, subject to research

Tabular Q/SARSA, dynamic programming and small contextual bandits are excellent diagnostic instruments. PPO is a plausible on-policy reference for small auditable environments; SAC/TD3 may fit bounded continuous controls but make simulator and critic errors consequential. DQN families suit finite action menus. Offline CQL/IQL and behavior cloning merit investigation only with honest behavior-support evidence. Decision Transformers need diverse high-quality trajectory data and a defensible conditioning target. World models are scenario generators and hypothesis instruments before they are execution policies. MARL and hierarchical agents may fit simulation or separated timescales; complexity needs a demonstrated coordination problem. Meta/continual RL and evolutionary search require stable evaluations, not a license to optimize an ever-changing test set. Risk-sensitive objectives should complement hard constraints, never replace them.

## Falsifiers and rejected shortcuts

- If a no-trade band or MPC matches the learned rebalancer at lower cost, adopt the simpler controller.
- If a contextual bandit matches full RL for scheduling, there is no evidence that bootstrapped temporal credit assignment is useful.
- If a policy advantage vanishes under realistic queueing, fees, partial fills, market impact or timing, it is simulator exploitation or an economically irrelevant result.
- If policy value relies on actions absent from logged behavior and unsupported by a validated structural model, withhold an OPE conclusion.
- If the learner can exceed an invariant by accepting a large reward penalty, the architecture is unsafe regardless of average return.
- If improvements require repeated retuning on the nominal holdout, the holdout no longer validates selection.
- If state reconstruction uses a later event or revised feature, the experiment is invalid until reconstructed.
- If robustness requires an oracle regime label or future volatility, reject that claim; test filtering with delayed observations.
- If a claimed hybrid is already known under control, optimization, or bandit terminology, describe it as an adaptation; novelty remains unestablished until a broader prior-art search.
- If actual data, compute or implementation costs exceed plausible incremental gains, defer financial RL and consider the product as a reproducible decision-evaluation workbench.

## Preregistered local experiment concepts

**E1: sequential switching versus simpler policies.** A synthetic Markov signal and held action create known switching costs. Compare no-action, immediate greedy/contextual-bandit choice, persistence-aware deterministic control, dynamic-programming oracle and tabular Q-learning across costs, persistence and independent seeds. Train and evaluation random streams are separate. Report the full census, failures, train/evaluation steps, and the fact the transition model is invented. Test whether sequential structure exists, whether Q learning recovers it, and whether it adds anything over an adequate controller. A changed persistence regime tests brittleness.

**E2: unsupported-action OPE.** Construct two environments with identical behavior data but opposite rewards for an unobserved action. Demonstrate that unsupported policy value is not identified even with arbitrary data volume. Contrast observed-support estimates and effective sample size. This is a logical negative fixture, not a claim that every OPE method fails.

**E3: penalty reward versus independent safety.** Deliberately increase the reward of an inadmissible position until any fixed penalty is defeated. Compare with a separately applied deterministic admissibility function, including NaN, stale state, and absent authorization. Report rejected proposals, executed actions, and accounting invariants. Also test a terminal inventory/unfinished-order reward loophole against explicit terminal liability.

Hyperparameters, experiment dimensions and acceptance criteria will be recorded before each run. These experiments are deliberately narrow and use no real data, orders, capital or credentials. They are evidence about methodology and structure, not a replication of published financial performance.

## Open questions before inspection

What markets, capital scale, data history and event granularity are actually available? Is there one authoritative accounting transition? Are order acknowledgements, cash reservations and reconciliation distinct? Is behavior-policy provenance logged? Are models research-only? What are the true latency, liquidity and fee constraints? What metric would justify maintenance of a learned policy? Where does the project possess valid counterfactual data rather than only predictive labels? Which operational task provides the cheapest safe pilot? These remain unknown at baseline freeze.
