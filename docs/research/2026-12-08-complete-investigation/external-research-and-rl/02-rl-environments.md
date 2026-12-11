# Proposed environment contracts and safe integration architecture

These are research designs, not implemented capabilities. They follow the independent baseline, inspected project seams [RL-C01–RL-C10], Gymnasium API [RL020], constrained/shielded RL [RL005,RL006], offline-evaluation requirements [RL007], and risk/reward literature [RL008,RL012,RL018,RL019]. Every environment has an independently enforced feasibility boundary and a replaceable policy. The project needs several environments sharing a financial transition kernel, not one universal trading environment.

## 1. Mathematical distinctions

An MDP is `(S,A,P,r,gamma,mu)`. A policy maps state to an action distribution; actions influence rewards and potentially the next state. For finance, use a POMDP when only `o_t ~ O(.|s_t)` is observed. A causal history or filtered belief `b_t` can inform decisions; neither a finite observation window nor an LSTM proves a sufficient statistic. Never pass future fills, final bars or smoothed future regime labels as current observations.

A CMDP adds `E_pi[sum gamma^t c_j] <= d_j`. This is a useful objective-level budget, but a small expected violation rate does not enforce per-order cash, legal instrument or authority requirements. A pathwise admissible set `A_safe(x_t)` belongs to independent operational state `x_t`, even when the learner uses an imperfect belief about market state. A semi-Markov model adds random holding time `Delta_t`; use actual elapsed time for opportunity/risk accumulation and discounting, avoiding an incentive to manufacture more steps. Stochastic control/DP/MPC is often the direct alternative when the transition model is identifiable. A Markov game adds multiple agents' actions; this is appropriate for counterfactual agent interaction, not merely for software split into services. [RL001,RL005,RL006,RL014,RL030]

## 2. Shared transition and episode contract

Required inputs: dataset manifest/hash; instrument metadata and denomination; event time and availability time; costs/calibration version; calendar; current holdings, available and reserved cash, obligations and order lifecycle; a read-only risk/authority snapshot; policy/model/feature versions; RNG seed(s); and a maximum compute budget. An episode initialization must declare initial holdings and unresolved obligations rather than assuming every trial begins liquid and debt-free.

One step performs: validate proposal schema and timestamp → compute permissible proposal set → deterministic rounding/constraint checks → reserve where applicable within the simulated ledger → advance events using availability order → process acknowledgements/fills/cancels/timeouts without inventing success → post accounting → construct next causal observation → report objective reward and separate hard-constraint/quality diagnostics. Log the proposed action, feasible set, admitted action, rejection reason and behavior probability. The learner cannot edit any of these after execution.

`terminated` means an economic/task terminal (completed parent order, contract maturity, specified bankruptcy/default state). `truncated` means an external cutoff (dataset end, computation timeout, operator interruption). Value bootstrapping and terminal liability must follow the chosen economic task, not blindly treat every truncated historical segment as a cash reset. A data gap is not a profitable exit. Rollback preserves outstanding orders and reservations. [RL020]

## 3. Environment A — research/data allocation

**Initial scope:** one bounded, nonfinancial choice among already allowed research jobs or market-data repair tasks. The current research queue has a capacity limit of16 active jobs and claims queued work in sequence [RL-C06]. First establish that diverse contention exists; a learner cannot improve a mostly empty homogeneous queue.

- **State/observation:** queue type, age, estimated duration, deadline, dependency status, compute/memory use, dataset staleness/coverage, past job outcomes available by now, pending feedback, missingness and budget left. Avoid future experiment results or eventual candidate returns.
- **Action:** select one allowed job; wait; or select from a fixed menu of collection intervals under service rate limits. No arbitrary shell command, budget increase, access grant, deployment, message or trading action.
- **Transition:** job occupies resources and completes/fails after a measured duration; completion can unlock dependencies. If decisions are isolated with no carryover, use a contextual bandit. If resources/dependencies persist, use an SMDP with job duration and remaining budget.
- **Reward:** externally specified service utility, such as completed critical coverage repair or reduction in preregistered uncertainty, minus measured CPU/time/storage cost. Reward confirmed outcomes; maintain delayed-feedback records. Do not reward number of trials, positive p-values or reported backtest returns.
- **Termination:** fixed daily/weekly research-budget horizon, with pending-job cost/liability retained; failure and cancellation are explicit outcomes. Data outages force a deterministic mandatory collection/recovery policy where necessary.
- **Baselines:** FIFO, deadline-first, shortest expected processing time, fixed mandatory coverage, cost-normalized value-of-information rule, contextual Thompson/UCB/recency rule. RL4CO is unjustified until exact/greedy scheduling actually struggles.
- **Acceptance:** preregister minimum resource savings/service improvement; compare on held-out arrival streams with mandatory coverage and failure recovery unchanged. If learner cannot beat a calibrated priority rule, retain the rule. No funded exploration is involved.

## 4. Environment B — spot portfolio and strategy allocation

**Formulation:** finite-horizon POMDP/CMDP with daily/hourly decision clock, or an MDP conditional on a deliberately limited estimated state. Separate forecasting/model uncertainty from constraints.

- **Observation:** point-in-time prices/returns, spreads and executable depth, filtered regime probabilities, prediction uncertainty, shrunk covariance/risk estimates, existing units and valuation, cash by denomination, reservations and pending orders, strategy eligibility, issuer/venue exposure, previous target and turnover, peak wealth if drawdown enters reward, missingness flags.
- **Action:** bounded target weights plus cash, or a small menu of target changes/no-trade bands; allow explicit abstention. The learner cannot choose leverage, short permission, legal symbols, fee conventions or risk ceilings. Quantize using the existing planner; projected/admitted action is the economic action used in evaluation.
- **Transition:** shared account transition updates actual simulated fills, fees/funding, holdings, marks and outstanding orders. Returns may be treated as exogenous only within a documented small-order capacity limit. Endogenous impact needs a distinct validated model. No frictionless immediate target fulfillment.
- **Base reward:** `r_t = U(W_{t+1}) - U(W_t)` net of external deposits/withdrawals and using consistent numeraire/valuation. Owned reserved cash is still an asset: do not subtract reservations twice or give release of a reservation a profit reward. Fees, spread, impact, borrow/funding and liquidation obligations enter once through accounting. For log utility, wealth must be positive and bankruptcy handled explicitly; reward clipping changes the objective and must be disclosed.
- **Auxiliary objectives:** turnover, uncertainty, concentration and drawdown penalties may reflect preferences. Max exposure, solvency, available capital, authorized instruments and exact integer limits remain hard constraints. CVaR is applied to episode loss distribution, with declared confidence level/horizon; arbitrary per-step quantile penalties are not the same objective.
- **Discount/horizon:** use `gamma=1` for specified finite economic horizons unless a documented time preference justifies another choice; include horizon/time-to-end in state. Computational discounting can alter the financial target.
- **Terminal:** cash/holdings liquidation or conservative terminal marking under a disclosed executable-liquidity assumption, including fees and pending liabilities. Do not erase holdings to make episodes comparable.
- **Baselines:** cash; equal-weight/hold; existing decayed shrinkage combiner; volatility target; robust mean-variance/CVaR optimizer; no-trade band; MPC; forecast→optimizer. E1 supports testing temporal effects but contains no evidence that the actual return signal exists.
- **Acceptance:** paired net utility over untouched time windows; turnover/cost and worst regime constraints; action-support/feasibility checks; independent prospective frozen-version comparison. Deep RL is rejected if its gain is economically smaller than operating and review cost.

## 5. Environment C — fixed-parent-order execution

**Formulation:** event-driven POMDP/SMDP. The parent quantity, direction, deadline, acceptable price envelope, authorized venue set and maximum participation are fixed outside the learner. The learner is a child-order scheduler.

- **Observation:** remaining parent quantity/time; parent arrival reference; available/reserved inventory; outstanding orders, acknowledgements and ages; causal L2 updates/trades; best bid/ask and depth; observed latency; fill/queue uncertainty; venue health; recent flow/volatility; cost calibration version. Queue state is a belief when unavailable, not a fictional observed rank.
- **Action:** wait, cancel an eligible known order, submit one bounded child using an allowed order type/price level/size, or recommend fallback. Empty/unknown safe-action sets cause deterministic abstention. Every action is checked independently at admission against current—not proposed—state.
- **Transition:** event simulator enqueues intent, applies latency, competing events, partial fills, cancel races, exchange behavior, rate limits and balance changes. Historical replay can assess small passive/aggressive hypotheses only with explicit intervention assumptions. With no market-by-order data, queue fills may be bounded rather than point-estimated. In ABIDES, counterparties react, but the reaction law is synthetic until calibrated.
- **Reward:** negative signed implementation shortfall relative to fixed parent arrival benchmark, net fees, plus inventory/time risk if part of the mandate. Explicit terminal penalty/value for uncompleted obligation prevents a no-fill policy appearing to have zero execution cost. If the task permits abandoning a parent, that is an explicit outside option with opportunity cost, not an accidental terminal loophole.
- **Terminal:** parent complete or deadline, carrying unfilled liability and outstanding order status; an exchange outage does not imply cancellation success. Decision step termination is separate from known final settlement.
- **Baselines:** immediate qualified execution; equal TWAP; current volume-aware adaptive TWAP; participation; calibrated Almgren–Chriss-style schedule; receding-horizon optimizer; supervised cost/fill model + deterministic scheduling.
- **Acceptance:** compare completion-adjusted cost and tail cost, with equal parent tasks, latency, limits, data and calibration; no favorable comparison based on unequal fill completion. Report adoption only for specific venue, size/participation and urgency cells. This extends the project's existing NOT_COMPARABLE treatment for partial/unequal fills [RL-C01].

## 6. Environment D — hedging and inventory

**Formulation:** finite-horizon stochastic control/POMDP. Relevant only where instrument contracts and liabilities actually exist and can be marked. For current unleveraged spot, start with inventory/concentration management; a derivatives hedging environment needs a separate scope.

- **Observation:** current liability, hedge assets, Greeks/scenario exposures where valid, uncertainty, liquidity, funding/borrow, time to maturity, cash/reservations and outstanding hedges.
- **Action:** bounded hedge targets from an approved instrument menu; no new derivative permission.
- **Transition:** joint price/liability evolution, execution costs and settlement; instrument specification includes expiry, exercise, collateral and liquidation behavior where relevant.
- **Reward:** negative convex risk measure of terminal hedging loss plus actual cost, or utility of hedged P&L. Per-step delta error is a shaping surrogate and needs an alignment check.
- **Terminal:** contract maturity/closeout, with liabilities retained. Tail risk must include gap/illiquidity scenarios.
- **Baselines:** no hedge where admissible; delta/static hedge; no-trade region; robust control/MPC; scenario convex optimizer. Deep Hedging [RL008] is established prior art and a simulation framework, not new project-specific proof.
- **Acceptance:** reduction in cost-adjusted hedging loss and tail error against strong controls across independently generated and historical regimes. Without real liability and executable hedge data, defer.

## 7. Environment E — treasury and cross-venue capital

**Formulation:** stochastic network-flow/inventory control, possibly SMDP, often solvable by robust/stochastic optimization before RL.

- **Observation:** available/reserved/settling balances by venue and denomination; obligations; withdrawal/deposit status and delays; haircuts; issuer/counterparty concentrations; fee/spread; projected cash demands with uncertainty; venue limits and health.
- **Action:** propose bounded rebalance or reserve targets for an offline scenario; actual transfers and credentials remain outside scope. Asset/denomination conversion is not silently treated as risk-free.
- **Transition:** stochastic settlement delays/failures, conversion cost, cash demand, outages, depegs and capital lockup; ownership and available-to-spend are separate.
- **Reward:** service shortfall and idle-capital opportunity cost, transfers/FX friction, exposure risk. Hard minimum liquidity and counterparty limits remain independent. Interest earned cannot offset a violated obligation.
- **Terminal:** assess residual liabilities and assets in transit; no reset of frozen venue balances to cash.
- **Baselines:** fixed reserve, chance-constrained/network flow, robust MPC, scenario stress reserve. **Defer RL** absent genuine demand/settlement histories and superiority over optimization.

## 8. Environment F — operational recovery policy

**Formulation:** finite safe workflow state machine plus optional contextual ranking of approved diagnostic actions. An SMDP can model durations in a chaos lab. This does not grant a learned agent emergency control.

- **Observation:** health checks, unknown-order/reconciliation status, failure category, resource constraints, elapsed downtime and durable event sequence.
- **Action:** select permitted read-only diagnostic or replay/backup verification in an isolated test; wait/escalate. The learner cannot arm, reconcile by declaration, retry a potentially committed financial operation, restore credentials or grant authority.
- **Transition:** deterministic workflow preconditions plus measured diagnostic duration/failure probabilities; unresolved external side effects remain unresolved.
- **Reward:** time-to-correct-diagnosis, recovery service quality and false intervention cost, not raw uptime achieved by bypassing checks.
- **Terminal:** restored verified state or explicit escalation/time cutoff; pending obligations remain.
- **Baselines:** deterministic runbook, decision tree, Bayesian diagnosis. Reject RL for emergency invariants; consider it only for expensive diagnostic ordering after enough incident examples.

## 9. Reward engineering and formal constraints

Represent profitability, capital efficiency and opportunity cost in a consistent cash/wealth accounting model; do not sum overlapping proxies for the same cost. Sharpe/differential Sharpe objectives are noisy ratio objectives and can favor tiny exposure or unstable denominator estimates. A risk-adjusted historical score does not necessarily implement terminal utility. Mean–variance is generally time-inconsistent: precommitment and equilibrium problems differ. The recent reward-alignment paper [RL012] explicitly separates alignment from achieved historical performance; its restricted certificate should be used as an audit idea, not generalized without proof.

If shaping is necessary, potential-based `F(s,a,s') = gamma*Phi(s') - Phi(s)` telescopes in discounted return, with appropriate terminal potential/initial-state handling. Arbitrary bonuses for fills, activity, diversification, turnover or avoiding realized losses can change the optimum. For a finite-horizon undiscounted task, define time-dependent potentials and endpoint treatment deliberately. The shaping PDF extraction was garbled in this investigation; the cited theorem is supported by the primary author/indexed summary, while the telescoping observation is direct algebra [RL019].

**Hard independent requirements:** correct denomination/precision; conservation and double-entry balance; no double-spend/reservation overrun; allowable instruments/actions; exposure/counterparty/issuer/participation and price caps; stale/unknown-state rejection; existing operator/service permission; order identity/idempotency and fencing; explicit acknowledgement/settlement/reconciliation; stop-mode enforcement; no model access to credentials, ledger mutation or safety configuration. A learned uncertainty score may tighten an action envelope, never relax independent limits.

Control barrier functions can be useful for smooth known dynamics; discrete order books, jumps, uncertain fills and stale balances violate typical assumptions. Begin with explicit invariants and reachability/runbook checks on known operational states. Formal safety claims must name assumptions and model scope. No shield can guarantee no financial loss under arbitrary market jumps or venue default. [RL005,RL006,RL018]

## 10. Proposed authority architecture

```mermaid
flowchart TD
  D["Immutable causal observations"] --> A["Research environment adapter"]
  A --> P["Versioned policy proposal"]
  B["Deterministic baseline"] --> P
  P --> V["Independent schema and risk checks"]
  S["Ledger, reservations and limits"] --> V
  V -->|"admissible research action"| E["Simulated event and accounting kernel"]
  V -->|"invalid or uncertain"| F["Prescribed safe fallback"]
  E --> L["Decision and outcome evidence"]
  F --> L
  L --> A
  L --> R["Independent evaluation and release review"]
  R --> H["Human-governed future authority boundary"]
```

The final node is an architectural boundary, not an authorization or implemented deployment plan. The learner and training environment remain unprivileged. The inspected Rust pure admission model explicitly never creates funded authority, and its booleans are not authenticated capabilities [RL-C09]. A future operational proposal would still face the separate restricted service's own current admission/reservation checks. No research artifact or high reward substitutes for that boundary.

Log raw and admitted actions separately. If a shield maps raw proposals `a_raw` to `g(x,a_raw)`, the effective action probability is the probability mass of all raw proposals mapped to that admitted action. Naively reusing raw-policy propensity in OPE evaluates the wrong intervention. A policy trained without the same shield may learn impossible transitions. Measure rejection rate, fallback dwell time, constraints hit, unsupported-action rate, latency and policy drift independently of reward.

Runtime invalidity triggers the prescribed mode for the actual obligations: usually block new admissions and preserve reservations/unknown orders while deterministic recovery proceeds. “Flatten immediately” is not a universally safe fallback under outages, stale prices or pending orders. Version rollback changes the policy artifact while preserving the authoritative account/order state. Model artifacts should be immutable/signed by the research release process, loaded from trusted formats, resource-limited and separate from any credential-bearing process.
