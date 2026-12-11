# F. Portfolio management and capital allocation architecture

**Artifact location.** The preserved specialist section refers to files under `agents/02-portfolio/` unless a different path is written explicitly.

**Independent review qualification.** The base LP and certificate reproduce. The delayed-settlement lifecycle omits an exposure/receivable distinction; negative reservations are accepted by the toy helper, and some netting rejection labels are not executable enforcement tests. These prototypes are not general capital-safety controls. See [independent review amendments](N-independent-review-amendments.md).

This chapter preserves the specialist synthesis from `agents/02-portfolio/report.md`. The specialist handoff is a historical snapshot; the final central cross-review register records subsequent challenges and qualifications. Proposed contracts and maturity levels do not change existing project authority or promotion policies.


**Specialist02 — final research handoff,2026-12-08**

## Principal finding

TradingGYM's portfolio ambition is best organized around a governed balance sheet: one authoritative ledger, explicit investment mandates, dated liabilities and resource commitments, consolidated risk admission, and separate strategic, tactical and execution decisions. Mathematical optimization and learning can improve proposals within that structure. Neither should define cash, change investor authority, delete obligations or decide that unsettled money is spendable.

The project already has valuable pieces: exact simulated double-entry accounting, capital leases and settlement guards, immutable economic proposals, attribution lots, several sensible allocation baselines, and a constrained spot target optimizer with cost, uncertainty and CVaR terms plus numerical certificates. A substantial part of the task is to extend these foundations. A professional wealth and multi-horizon system additionally needs owner-approved mandates, external liability calendars, true temporal capital planning, and risk/settlement semantics for every expanded instrument and account. Main and unmerged repair capabilities differ; the read-only evidence is in `project-reconciliation.md`.

The independent capability baseline and experiment protocol were frozen before their respective next phases. The baseline SHA256 is `21b959c6953e4a933017b76921b6837d8e39f090d7ea5c7836b048c0141f4caf`. The independent baseline was not altered after project inspection. No personalized portfolio is recommended: actual goals, tax status, balance sheet, jurisdiction and authority remain unknown.

## 1. Investment policy is the executable objective

An IPS specifies whose money and obligations are represented, the purpose of investing, relevant risks and constraints, and who can change the policy. CFA professional guidance supplies the practical basis for that requirement [PORT-S01–S03]. The proposed architecture makes those choices machine-readable without letting a model invent them.

A mandate should specify economic owner and account perimeter; base and liability currencies; contractual cash flows and discretionary goals; willingness and financial capacity to take risk; eligible instruments/venues; prohibited activity; benchmark; concentration, liquidity and leverage bounds; tax treatment; hedging permissions; rebalancing authority; and escalation/review events. A goal also needs a date or window, inflation convention, currency, priority, partial-fulfillment utility and acceptable shortfall. No solver may silently convert a due liability into an optional target.

The hierarchy is a configuration, not a universal asset allocation. Existing settlement and financing commitments need resources. Emergency liquidity, due liabilities and necessary hedges impose further constraints. Strategic, tactical and speculative allocations compete for what remains under the approved policy. Speculation should have an explicit loss/capital cap if permitted at all. The correct decision can be to keep uncommitted cash because its future option value exceeds a present opportunity's uncertain gain.

## 2. Controllers and ownership

| Responsibility | Suitable primary mechanism | Authority |
|---|---|---|
| Mandate, legal eligibility, goals and exception policy | Human-approved versioned policy | May define/change the feasible financial perimeter |
| Strategic targets and goal sufficiency | Scenario planning, constrained optimization, DP where tractable | Proposes dated targets and resource envelopes |
| Tactical allocation and competing opportunities | Deterministic constrained LP/QP/MPC; statistical forecasts; bounded learned challengers | Proposes target deltas within mandate |
| Global risk and capital admission | Independent deterministic checks on canonical state | Admits/reduces/rejects commitments; never invents state |
| Implementation | Separate execution controller | Works only approved quantities, prices, timing and venues |
| Accounting, settlement and reconciliation | Exact ledger and evidence-backed event processing | Establishes actual financial state |
| Scientific promotion | Independent evaluator | Controls evidence gates and model approval; no generator self-approval |

A modular monolith can implement these responsibilities coherently. Separate language agents are optional. Computational frequency does not determine financial authority. A strategic position held for years may be executed over minutes; a seconds-level forecast can change the route or urgency without gaining authority to cancel the investment thesis.

Distinguish observation time, feature lookback, prediction horizon, decision frequency, order horizon, holding period, settlement horizon and rebalancing cadence. Each proposal declares these clocks. Data availability and authority versions must be explicit, especially when asynchronous controllers share a state snapshot.

## 3. Shared capital and conflict resolution

Virtual sleeves are useful for attribution, budgets and behavior. They must conserve the actual portfolio's economic claims. Physical accounts are appropriate when ownership, custody, financing, taxation or mandate requires separation; a consolidated risk view does not make their cash instantly transferable.

A strategy that says SELL must identify whether it means reducing its own lot, reducing global exposure, or opening a new short overlay. Several target weights are not simply added. The allocator converts compatible intents into an admissible common target and records why proposals were reduced, rejected or deferred. A hedge has an explicit purpose, owner and invalidation rule; its negative position is not unexplained inventory that an alpha model may erase.

Order netting is an economic and legal operation. Compatible opposite requests within the same owner/account/instrument/settlement perimeter can change sleeve attribution and reduce external turnover. They do not create market fills, realized investment gains or cross-account liquidity. Preserve cost basis and quantities. A cash security and a derivative hedge require separate gross, funding and counterparty treatment even when their deltas offset.

Reservations bind specific resources across dates and accounts. Atomic revision checks and idempotency protect concurrent proposals. A fill converts the relevant reservation into actual economic events; it must not be double-counted. Cancellation requests, timeouts and local lease expiry do not prove an order can no longer fill. Resources remain encumbered until the relevant venue/fill/settlement evidence is sufficiently final. The main project already has important parts of this lifecycle; broadening its semantics is safer than adding another reservation book.

`contracts.ts` specifies seven proposed contract families: investment proposal, capital reservation, arbitration decision, netting plan, execution obligation, settlement event and exposure snapshot. It is a design document with explicit units and immutable references, not production implementation.

## 4. Economically comparable opportunities across horizons

The unit of comparison is incremental value to the same constrained portfolio. Let S include positions, settled cash, obligations, collateral, outstanding orders, tax lots and mandate state. For a proposal p, compare a feasible plan allowed to use p with the best feasible alternative without p:

\[
\Delta V_p(t,S)=V(t,S;\,p\text{ eligible})-V(t,S;\,p\text{ excluded}).
\]

Both plans use the same dated costs, risk/goal objective, information and authority. If p is mandatory, its purpose is a constraint rather than an optional return source. A common terminal date requires explicit reinvestment and mark-to-market assumptions. Alternatively, optimize dated cash-flow/goal utility. Neither method assumes the same opportunity reappears after its first maturity.

For convex problems, the dual price of a cash, capacity, factor or collateral constraint estimates the local value of an additional unit of that resource. The synthetic certificate makes this concrete: a CU of t3 liquidity has multiplier3/95, a unit of t2 factor headroom42/475, and a unit of B capacity147/4750 in its current optimum. These are local mathematical values under declared assumptions, not universal capital prices. Discrete lots, taxes, nonlinear costs and active-set changes require full with/without comparison.

The existing main `CapitalArbiter` uses priority first and regularized expected net wealth per locked capital-hour within a rank. Preserve that transparent baseline. Capital-time ratios cannot capture a liability due before an investment settles, a hedge's risk benefit, tail dependence, loss capacity or nonrepeatability. The experiment demonstrates why replacing those factors with a single rate can miss a better feasible portfolio.

## 5. Portfolio construction methods and their role

| Method | Useful role | Main qualification |
|---|---|---|
| Cash/no action, fixed mandate allocation, equal weight, threshold rebalance | Strong practical and scientific baselines | Equal weight is not a suitable liability plan by itself |
| Shrinkage minimum variance / constrained mean–variance | Transparent liquid-asset baseline | Estimated means, covariance and horizon assumptions can dominate output |
| Risk budgets, risk parity and HRP | Diversify estimated risk with limited return forecasting | Equal risk contribution does not imply equal tail risk, funding need or goal success |
| Black–Litterman / Bayesian views | Combine a reference prior with uncertain absolute/relative views | Correlated views, uncertainty and consistent units/horizons must be recorded |
| Robust and distributionally robust optimization | Reduce sensitivity to specified uncertainty | Protection is limited to the chosen set; overconservatism and misspecification remain |
| CVaR / expected shortfall | Target modeled tail losses and liability shortfall | Scenario tails must include financing, liquidity and basis stress; no maximum-loss guarantee |
| Multiperiod stochastic optimization / MPC | Plan dated cash and trades, then replan from newly available information | Future recourse cannot use realized information unavailable at the decision |
| Goal-based DP / stochastic control | Competing dated goals and partial fulfillment | Preferences and state-space dimensionality matter; liabilities remain mandatory |
| Tax-aware optimization | After-tax lot-level trade planning | Requires actual owner/jurisdiction rules; basis alone is insufficient |
| Fractional Kelly | A research sizing benchmark under explicit distribution assumptions | Not a default rule for liabilities, drawdown or uncertain tails |
| Learned allocation / RL | Approximate difficult dynamic decisions after simpler methods are strong | Must improve matched after-cost utility while using the identical financial action gate |

The mathematical literature supports tractable multiperiod control, robust formulations, CVaR and goal-based optimization [PORT-S06,S07,S09–S12]. It does not provide blanket evidence that complexity wins. DeMiguel and colleagues' studied estimators did not consistently outperform1/N across their seven datasets, making estimation error and simple baselines material to validation [PORT-S08]. Main already implements several risk-allocation baselines and richer spot target penalties; external estimators should be challengers and references, not duplicate features marketed as new intelligence.

Tax, turnover, currency and liquidity are not add-on charts. They change the feasible decision. Rebalancing can be restricted by realized taxes, order size, debt, settlement or currency mismatch. A base-currency gain may fail a foreign-currency liability. Collateral posted for a hedge may reduce total risk while increasing near-term cash demands. FSB guidance on margin/collateral stress and BIS guidance on complementary gross, net and counterparty metrics support this design discipline [PORT-S04,S05,S21]. Applicability to a specific user's legal obligations remains unresolved.

## 6. Hard rules, model risk and infeasibility

A hard admission rule can be deterministic even when its input is uncertain. Cash balances and permissions are different from forecast CVaR or factor sensitivity. The latter must disclose model, timestamp, missingness and sensitivity. No software can promise a continuous risk limit survives arbitrary market gaps. It can refuse new commitments, identify actual breaches and follow an approved recovery policy.

Hard ownership belongs to the mandate/risk/treasury layer: legal eligibility, allowed borrowing, dated cash, reservation bounds, concentration, factor/counterparty/gross/net limits and required stress coverage. Soft optimization can trade expected utility, discretionary goal probability, turnover, tax, benchmark deviations and risk budgets inside that perimeter. The same quantity may be hard in one mandate and a penalty in another; the model cannot choose the classification.

Infeasibility must be explicit. A diagnostic should name the conflicting constraints and required resources. It must not silently widen limits or drop an obligation. Emergency liquidation, hedge reduction, financing and strategy suspension require predeclared authority. Unknown or unreconciled financial state blocks new risk.

## 7. Synthetic evidence and its limits

The preregistered experiment allocated100 CU across four dated opportunities while honoring45 CU of liabilities, a required purchase, a premium/collateral-bearing hedge, a10 CU cash floor and global exposure limits. Joint deterministic LP terminal cash was60.701053 CU, versus59.650000 for a fixed feasible allocation and59.556000 for feasible period-return ranking. Independent maximal sleeves were infeasible; their apparent terminal wealth is not an attainable outcome.

An exact rational dual certificate and a separately coded vertex enumerator verify the LP optimum to floating-point tolerance. These checks are independent algorithms authored by the same specialist. Independent reviewer challenge remains required. Results, source, protocol hash, config, raw events, CSV and figures are in `experiments/cross_horizon/`.

All five preregistered fixed-plan stresses break at least one constraint. A delayed settlement leaves the full t1 plan19.111842 CU below its required cash floor; B earning0% rather than3% leaves the t3 reserve short1.05 CU. A reserve shortfall is not automatically a defaulted liability, and the test does not model an emergency recourse waterfall. The optimal deterministic solution is consequently not robust to unmodeled uncertainty. Stress-known-at-t0 optimization is expressly a counterfactual, not observed adaptation.

Netting10 purchase units against15 sale units reduces synthetic external turnover25→5 and proportional cost0.025→0.005 CU. Reservation replay/cancel/partial-fill checks preserve the toy cash buffer. These are mechanism demonstrations and arithmetic/state-machine tests, not evidence of live alpha, production safety or funded readiness. No Sharpe ratio, CAGR or p-value is appropriate for this deterministic fixture.

## 8. Technology, economics and starting path

Official documentation supports selective reuse: QuantLib for needed instrument valuation/analytics; Cvxportfolio for MPC references; Riskfolio-Lib and skfolio for selected allocation estimators and comparison workflows [PORT-S13–S19,S22,S23]. The compact decisions and limitations are in `technology-matrix.md`. No external package was installed or runtime-certified here. One material verified limit is that skfolio's documented DistributionallyRobustCVaR estimator does not support transaction costs or regularization; that limitation must not disappear behind a generic DRO label.

A professional starting sequence is:

1. Preserve exact ledger, observed-fact separation, lease lifecycle, current risk baselines and independent certificates; integrate accepted repairs only through an authorized workflow.
2. Define actual owner/mandate/account/currency scope and a dated liability registry. Refuse personalized allocation while essential inputs are unknown.
3. Extend proposals, reservations and global exposure snapshots. Build recovery rules for stale, incomplete and infeasible states.
4. Add a small exact time-expanded LP/MPC challenger against static/no-action/current ranking; require independent oracle and execution/settlement realism.
5. Measure after-cost wealth, goal shortfall, liquidity, true external turnover and maintenance cost. Expand uncertainty, taxes, instruments or learning only when justified by evidence.

Value can exist without persistent directional alpha: avoiding double commitments, measuring liability coverage, reducing duplicate turnover, controlling financing/collateral needs, maintaining defensible attribution and making risk uncertainty visible. Economic feasibility remains conditional. Estimate measured annual savings or validated after-cost investment benefit, subtract data/solver/compute/custody/review/maintenance costs, and retain the simpler controller when complexity does not pay. This investigation supplies no defensible live capital minimum or expected return because the user's accessible instruments and operating costs are unknown.

## 9. Final decisions and unresolved questions

Twelve recommendations `PORT-01` through `PORT-12` contain all17 requested fields, with exact main/repair provenance. The immediate priorities are executable mandates, preserving/generalizing financial state and independent admission, and carrying forward accepted treasury/precision repairs. Multiperiod allocation is a justified isolated experiment. Learned allocation is conditional and deferred as a central authority.

Still unresolved: actual financial owner, legal access, tax rules and account perimeter; amount/timing/currency of liabilities; permitted borrowing and derivatives; the completeness of factor/counterparty maps; credible forecast uncertainty; transaction and operating costs; independent review of the synthetic code; prospective evidence; and production platform gates. Root's specialist10 is assigned the independent experimental challenge. This specialist performed source inspection and isolated simulation only. No trades, funds, credentials, external messages, deployments, merges or repository changes were made.

## Package navigation

- `independent-baseline.md` / `baseline-freeze.json`: immutable first-principles target.
- `report.md`: this synthesis.
- `project-reconciliation.md` / `project-source-manifest.json`: targeted main-versus-repair evidence.
- `contracts.ts`: typed financial-contract design.
- `recommendations.json`:12 complete17-field recommendations.
- `sources.json`:23 primary/official sources and claim limits.
- `technology-matrix.md`: adopt/adapt/integrate decisions.
- `experiments/cross_horizon/`: frozen protocol, code, config, raw results, exact oracle, CSV and PNG/SVG.
- `project-probe-protocol.json` / `project-probe-result.json`: isolated current heuristic semantics probe.
- `negative-results.md`, `research-notes.md`, `open-questions.md`, `progress.md`: limitations and recovery trail.
