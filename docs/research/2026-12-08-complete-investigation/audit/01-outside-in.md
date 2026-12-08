# Independent outside-in baseline: trading research and potential execution

## Status and independence record

- Status: **FROZEN v1.0 — independently derived baseline completed before any repository or prior audit inspection.**
- Date: 2026-12-08 (UTC).
- Scope: A small-team system for researching, simulating, qualifying, and potentially executing strategies with real capital.
- Evidence boundary: No repository, existing audit, or other reviewer conclusions have been inspected. This document begins from first principles; external authoritative sources will be used to qualify relevant factual claims.
- Authorization boundary: Private audit only. No trades, publications, messages to external parties, deployments, or source repository mutations are authorized by this work.
- Intended deliverable: A frozen, prioritized, falsifiable capability model, alternative product shapes, failure modes, feasibility tests, open questions, and a record of what would falsify readiness.

## First-principles starting point

A credible system must preserve a defensible chain from an economic hypothesis to data available at the time, an executable decision rule, a realistic simulation, evidence of robustness, a constrained deployment decision, observable orders and executions, and independently reconciled books. Each link needs a clear owner, a durable record, and a way to detect or contain failure. A polished interface, large strategy catalogue, or a favorable backtest cannot substitute for any broken link.

The smallest useful product may stop well before real-money execution. Research workbench, qualification service, paper-trading monitor, human-approved order assistant, and autonomous trader are different products with different costs, authorities, and evidence obligations. The default assumption for this review is that execution readiness must be demonstrated separately from research usefulness.

## 1. Decision model and scope assumptions

This baseline makes no claim that any existing implementation meets or fails a requirement. A requirement is a proposed standard to test. Its applicability depends on the product shape. A research notebook can be useful without live-order infrastructure; a platform that can place orders needs a materially different standard.

**Working assumptions, all unverified:** small team; limited capital and operating budget; at least one decision maker bears financial losses; strategies may be generated or modified programmatically; third-party data and a broker/exchange are likely; no asset class, jurisdiction, customer type, or latency target is known. These assumptions are not facts about a repository.

There are at least four distinct outcomes to measure:

1. **Research usefulness:** Can a user find, reproduce, reject, and compare hypotheses faster and with fewer avoidable mistakes?
2. **Scientific credibility:** Does the evidence support the stated claim after accounting for timing, costs, selection, and uncertainty?
3. **Operational correctness:** Does the system preserve its intended trading and accounting behavior under failures?
4. **Investment merit:** Is the uncertain expected net benefit attractive relative to passive alternatives, capital at risk, and the total cost of operating it?

Success on one axis does not establish success on the others. In particular, a correct simulator can evaluate a losing strategy, and a profitable historical result can be produced by incorrect or selectively chosen analysis.

### Evidence grades

Use grades per capability, not one blended maturity score: **specified → implemented → exercised on realistic fixtures → independently reconciled/reviewed → observed under representative operation**. Documentation proves intent. Code proves implementation exists. A passing test proves only its tested scenario. Backtests show hypothetical historical outcomes. Paper trading shows selected integration behavior. Limited live observation shows selected real-world behavior, while still carrying substantial statistical uncertainty.

### Priority labels

- **R0:** A blocker to making the relevant research or performance claim credible.
- **L0:** A blocker before enabling real-money order submission.
- **P1:** Important to durable adoption, scale, or economic viability; may be delayed only with an explicit bounded operating scope.
- **S:** Scope-dependent obligation; determine applicability before product commitments or capital deployment.

These are gates, not a feature score. Ten attractive P1 features do not offset one failed R0 or L0 condition.

## 2. User needs and authority

The system needs to serve five jobs, even if a small team assigns several jobs to the same person.

| Job | Decision the user must make | Minimum useful evidence | Disconfirming condition |
|---|---|---|---|
| Researcher | Is this hypothesis worth further testing? | Mechanism, data provenance, complete run configuration, net results, uncertainty, alternatives, and failed trials | Only a headline return or best run is available |
| Reviewer / capital owner | Should this exact strategy receive a bounded allocation? | Locked version and inputs; independent review; declared failure thresholds; risk budget; capacity/cost sensitivity | Approval refers to a strategy name while its code, data, or limits can change |
| Operator | What is happening, what is uncertain, and what action is safe? | Actual account state, open-order uncertainty, data freshness, last reconciliation, risk utilization, and actionable alarms | A green dashboard can persist while execution or accounting is stale |
| Accountant / analyst | Why did cash and economic exposure change? | Complete fills, fees, funding, dividends/actions, transfers, valuations, and external reconciliation | P&L is inferred only from equity snapshots or strategy signals |
| Business owner | Is this the best use of money and team time? | Measurable workflow benefit, total operating cost, customer or capital economics, alternatives, and abandonment criteria | Product value depends entirely on finding an unproven trading edge |

**Authority must be explicit.** Research output is evidence, not an instruction to trade. A strategy may propose an order; a separately controlled policy layer decides whether the order is permitted; a narrowly scoped execution component submits it; a human or account owner remains accountable for the risk budget. Human approval is useful only when the approver can see a concrete immutable proposal and enough evidence to assess it. Repeated approval of opaque alerts is not a robust control.

## 3. Falsifiable research requirements

| ID / priority | Requirement and rationale | Acceptance evidence / falsifier |
|---|---|---|
| R01 / R0 | Define instruments, venue assumptions, decision frequency, target user, objective, benchmark, risk budget, and explicit exclusions before interpreting results. | One versioned scope record permits an independent reviewer to reconstruct the intended task. A strategy labeled successful without a defined net objective and comparable benchmark fails. |
| R02 / R0 | State an economic or behavioral hypothesis and an executable decision rule. Explain why a counterparty or market mechanism might leave an opportunity and what would erase it. | A short hypothesis card gives observable predictions, expected turnover, cost tolerance, and rejection conditions. A narrative invented after selecting the winning curve fails. |
| R03 / R0 | Preserve what was knowable when a decision occurred. Distinguish event time, publication/availability time, ingestion time, corrections, and the clock used for decisions. | A deliberately delayed/revised input cannot affect an earlier decision in replay. A contemporary data download silently used as historical knowledge fails. |
| R04 / R0 | Define the historical universe and instrument identities, including listings, delistings, symbol changes, tradability, and venue membership. Prevent present-day membership from masquerading as a historical universe. | A delisted or renamed instrument fixture remains discoverable under its historical identity and follows the declared inclusion rule. Only surviving symbols in a broad-market claim fail. |
| R05 / R0 | Detect missing, duplicate, stale, out-of-order, inconsistent, and impossible data; record repairs and preserve original inputs. Handle calendars, sessions, time zones, and corporate actions coherently. | Known defects trigger the declared exclusion, correction, or stop policy; a result discloses affected intervals and adjustment conventions. Silent forward-fill across a halt or mixing adjusted signals with inconsistent raw execution prices fails. |
| R06 / R0 | Make every claimed result reproducible from versioned data, code, environment, seed, configuration, instrument metadata, and evaluation protocol. | A reviewer reruns a frozen artifact and obtains the same result within declared numerical tolerance. Mutable downloads, missing seeds, or undocumented manual edits prevent reproducibility. |
| R07 / R0 | Register all meaningful trials and selection decisions, including AI-generated variants, prompt changes, feature changes, universes, and parameter searches. | The reported winner links to the entire search history and selection rule. Deleting failed runs or reporting only the selected variant falsifies a claim that selection bias was assessed. |
| R08 / R0 | Separate development, selection, and final evaluation in time. Account for overlap between labels/features and validation periods. Reused test sets become development evidence. | The chronology and leakage boundaries are inspectable; an untouched evaluation is locked before use. A random split of overlapping time-series samples, or repeated tuning to the final period, fails unless a justified alternative design addresses dependence and reuse. |
| R09 / R0 | Measure uncertainty in a way that reflects the number and dependence of observations, tails, nonstationarity, and the search process. | Reports show sample size, horizon, drawdown and exposure, uncertainty assumptions, and sensitivity to selection. A nominal p-value or Sharpe threshold alone cannot qualify a repeatedly selected strategy. |
| R10 / R0 | Report performance net of economically relevant costs and separate trading gains from deposits, withdrawals, leverage, benchmark exposure, and valuation effects. | Recomputed net cash flows and risk-adjusted comparisons agree with the reported measures. Gross P&L, deposits treated as profit, or incomparable leverage between strategy and benchmark fail. |
| R11 / R0 | Assess robustness to reasonable perturbations of parameters, dates, assets, input delays, execution cost, and adverse market conditions. Declare fragile regions and invalidating conditions. | A predeclared sensitivity grid and regime/stress analysis show where the thesis survives. Selecting the best neighboring setting after seeing results is another trial, not independent confirmation. |
| R12 / R0 | State the range of capital and trading rate for which the evidence could plausibly apply. Market impact, liquidity, position concentration, and borrow/financing limits depend on size. | The result includes a capacity/cost envelope and shows behavior when fills or liquidity are worse. Extrapolating small historical trades linearly to large capital without a supported model fails. |

### Scientific interpretation rules

No universal minimum number of trades, months of paper trading, Sharpe ratio, or win rate makes a strategy valid. Evidence requirements depend on holding period, serial dependence, market regimes, payoff shape, selection intensity, and the proposed decision. A thousand highly correlated trades can contain less independent evidence than their count suggests. A passing backtest is a reason for a next bounded experiment, not a guarantee of future returns.

Generated strategies and multiple AI reviewers do not create independent evidence merely by increasing the number of outputs. If all variants consume the same contaminated dataset or all reviewers trust the same incorrect simulator, the shared defect survives agreement. Independent checks need a different observable or implementation path, such as a broker statement, a hand-calculated fixture, or a separately constructed benchmark.

## 4. Falsifiable simulation requirements

| ID / priority | Requirement and rationale | Acceptance evidence / falsifier |
|---|---|---|
| M01 / R0 | Specify the simulation event order, decision time, observation window, order submission time, and earliest permissible fill. | A close-dependent signal cannot receive that same close unless the order was validly formed and submitted before the relevant cutoff under explicit market rules. Ambiguous intrabar stop/limit paths receive conservative treatment or finer data. |
| M02 / R0 | Model the order types and instrument constraints actually used: tick/lot sizes, minimums, rounding, session rules, partial fills, time in force, expiry, cancellation, rejection, and trading halts. | Table-driven representative scenarios agree with a declared execution contract. Assuming every touch fills a limit order or every cancel succeeds immediately fails. |
| M03 / R0 | Include spread, commission/fees, latency slippage, financing/funding, borrow availability and cost, taxes when material to the objective, and action-related cash flows as applicable. | Each cost has a provenance, units, timing, and sensitivity range. Zero-cost defaults cannot silently underwrite a net-profit claim. Irrelevant costs can be explicitly excluded within a bounded scope. |
| M04 / R0 | Apply portfolio constraints at the time orders are formed, including shared cash, margin, pending-order reservations, correlated exposure, and multiple strategies competing for capacity. | Concurrent proposals cannot each spend the same buying power. Sum-of-independent-backtests results are not called an executable portfolio without joint constraint and allocation modeling. |
| M05 / R0, L0 | Keep the strategy's decision semantics consistent across replay, paper, and live modes while allowing environment-specific execution adapters. | A frozen event sequence produces the same target decisions across modes before fill differences; divergences are explained. Identical APIs alone do not prove identical fill behavior. |
| M06 / R0 | Validate the simulator against independently calculated cases, known conservation relationships, and a simple transparent baseline. | Hand-calculated examples cover cash, inventory, fees, actions, and timing. A second dashboard reading the same incorrect result is not independent validation. |

**First research finding:** the central deliverable is an evidence chain with explicit limits, rather than a catalogue of backtest metrics. Every performance claim should be traceable to a frozen experiment and a declared model of what could have been known and executed at the time.

## 5. Accounting, execution, and control requirements

These requirements are independent of whether the strategy is profitable. They become critical as soon as the platform can create real exposure. They also improve simulation credibility because the same economic events need coherent treatment in replay.

| ID / priority | Requirement and rationale | Acceptance evidence / falsifier |
|---|---|---|
| A01 / L0, R0 for P&L claims | Maintain durable economic records for orders, fills, cash movements, fees, financing, actions, and corrections. Distinguish intended exposure, accepted orders, executed exposure, and settled balances. | Starting from a known balance, replay reconstructs positions and cash; arbitrary equity snapshots are not the sole source of truth. Orders alone cannot establish holdings. |
| A02 / L0 | Reconcile against independently obtained broker/exchange records at startup, after disruption, and at a frequency appropriate to the exposure. Cover open orders, fills, positions, balances, fees, and external/manual activity. | An injected missing fill or manual trade produces a visible discrepancy and the declared trading restriction. A reconciliation that compares two projections from the same internal event stream fails the independence test. |
| A03 / L0 | Treat economic events as correctable. Deduplicate transport delivery without losing genuine partial fills, and support reversals/corrections without silently rewriting history. | Duplicate, reordered, late, corrected, and busted execution fixtures converge to the externally confirmed economic state while preserving the original and adjustment records. |
| A04 / R0, L0 | Define valuation, currency conversion, precision/rounding, realized/unrealized P&L, cash-flow handling, and attribution to strategies. Distinguish available funds from equity and settlement claims. | Simple independent accounting examples reconcile; the sum of components explains the change in net asset value after external cash flows within stated tolerances. Stale valuation is identified, not presented as an exact current mark. |
| E01 / L0 | Model order uncertainty explicitly. A timeout is not proof of rejection; an accepted cancel request is not proof of cancellation. | In a submit-then-timeout drill, the system queries/correlates the existing attempt before any new economic instruction. In a cancel/fill race, the fill remains accounted for and the remaining order state is reconciled. |
| E02 / L0 | Persist a stable intent identity and execution attempt before the external side effect, then correlate broker identifiers and state changes. Define broker-specific recovery rather than assuming transport-level exactly-once execution. | Crashes before submission, after submission, after broker acceptance, and after fill recording do not create an unbounded duplicate order. A broker lacking dependable idempotent semantics triggers an explicit ambiguity policy. |
| E03 / L0 | Serialize or coordinate shared account decisions; prevent two workers, scheduled jobs, or restarted instances from independently owning the same execution authority. | A split-brain/restart scenario permits only the active authorized owner to initiate orders; stale owners are fenced or unable to act. A local process flag is insufficient where multiple writers are possible. |
| E04 / L0 | Bound every order against the current account and a risk policy outside strategy control. Include instrument allowlists, permitted direction, order size, price collars, portfolio/concentration limits, leverage, turnover/rate, and pending-order exposure as applicable. | A strategy emitting absurd size, price, symbols, duplicate intents, or repeated reversals is rejected before submission. A model cannot loosen its own guardrails through configuration output. |
| E05 / L0 | Separate disabling new exposure, canceling working orders, and reducing existing positions. Define who can request each, what remains uncertain, and how completion is verified. | A drill establishes what the stop control does during broker outage and partial fills. A button labeled stop that only stops the local loop while orders remain working fails. Forced liquidation is not assumed to be safe under every market condition. |
| E06 / L0 | Fail closed for increased exposure when critical state is unknown: stale data, unverified account state, breached limits, failed risk service, incompatible schema, or lost ownership. Define permitted risk-reduction actions explicitly. | Fault injection blocks new risk without fabricating confirmed zero exposure. A dependency error cannot silently fall back to permissive trading. Existing exposure remains visible and receives an operational response. |
| E07 / L0 | Make live authority a distinct, revocable capability tied to exact account, instruments, approved artifact, risk limits, expiry, and accountable owner. Paper and live environments need a deliberate separation. | A paper configuration or UI toggle cannot reach live credentials. A code/configuration/model change beyond the approved envelope invalidates promotion. An audit records the actor, artifact, limits, and decision. |

### Minimal accounting invariants

For each instrument, opening quantity plus signed effective fills plus action adjustments must explain closing quantity. Opening cash plus external movements plus effective trade cash flows and all other cash events must explain closing cash, with explicit settlement treatment. Cash plus consistently valued assets minus liabilities must explain net asset value. Net asset value changes must separate investment results from external capital flows. The operational books must explain any difference from the broker's independently retrieved view; the broker's view is authoritative for what the broker reports, not a reason to erase unexplained discrepancies.

One can satisfy these requirements with a modest append-only transaction journal and derived views; a complex distributed event-sourcing platform is not intrinsically required. Double-entry bookkeeping is a strong implementation option when multiple currencies, financing, fees, transfers, or liabilities make ad hoc arithmetic fragile. The requirement is reconstructible, reconcilable economic truth, not a particular architectural fashion.

## 6. Operational, security, and lifecycle requirements

| ID / priority | Requirement and rationale | Acceptance evidence / falsifier |
|---|---|---|
| O01 / L0 | Observe market/data freshness, broker connectivity, event lag, order age, rejected orders, unexplained balances, position/exposure limits, and internal failures. Alerts must identify a required action and responsible person. | A stale process with a healthy HTTP endpoint is detected; an unattended critical alarm escalates through a tested path. A green uptime dashboard alone is not operational readiness. |
| O02 / L0 | Provide short runbooks for unknown order outcome, lost connectivity, unexpected position, stale data, risk breach, compromised credential, and failed restart. | Another authorized person can execute the runbook in a drill, retrieve broker state, and determine whether trading may resume. A runbook depending on the unavailable strategy author fails. |
| O03 / L0 | Restore from durable state with reconciliation before resuming execution. Test backups and configuration rollback, including schema compatibility and positions that outlive a deployment. | A clean replacement instance reconstructs prior intent, outstanding orders, holdings, and limits without replaying old trading instructions. Passing stateless health checks is insufficient. |
| O04 / L0 | Keep deployment and research changes from silently altering running strategy semantics. Bind each live instance to a versioned artifact and require a defined rollout/rollback procedure. | A research edit cannot hot-modify a live strategy without the required authorization; rollback preserves accounting and external order state. Model/prompt/feature changes count as behavioral changes. |
| O05 / L0 | Restrict credentials to the narrowest necessary operation and account. Keep secrets out of notebooks, reports, model context, logs, client bundles, and source control. Isolate untrusted generated code and external content from execution authority. | A research job has no usable live-order or withdrawal credential; adversarial data/instructions cannot change policy or exfiltrate secrets. Rotation and emergency revocation are exercised. |
| O06 / P1, L0 if unattended | Match operating hours and response capability to the actual trading schedule and holding risk. Define loss of operator coverage explicitly. | A named operator or contracted mechanism can respond during the supported window; unsupported windows disable new exposure or use a deliberately bounded posture. A small team cannot claim unattended 24/7 readiness merely because its scheduler runs 24/7. |
| O07 / P1 | Control computational and data cost; bound searches, strategy generation, storage growth, API rate use, retries, and backlog. | A failed dependency cannot trigger unlimited retry storms or model spending; users can attribute and cap costs per experiment and strategy. |
| O08 / L0, P1 for research | Preserve an audit trail that links data, decision, proposed order, policy evaluation, approval, external request, response, fills, adjustments, and human interventions. | A reviewer can reconstruct one disputed trade without relying on process memory or mutable UI state. Sensitive fields are redacted without destroying the causal record. |
| G01 / R0, L0 | Define strategy states and exit criteria: hypothesis, development, locked evaluation, review, shadow/paper, limited live if authorized, expanded live, paused, retired. | Promotion requires evidence for a specific artifact and scope; demotion is automatic or operationally enforceable when invalidating conditions occur. A single status flag cannot silently confer trading authority. |
| G02 / L0 | Distinguish intentional retirement, temporary operational pause, statistical degradation, and account-level emergency. Preserve obligations after a strategy stops. | Removing a strategy does not orphan its open orders, positions, liabilities, or reporting. Someone remains responsible until exposure and accounting are resolved. |
| G03 / S | Determine jurisdiction, customer relationship, instruments, data-use rights, advice/execution/custody role, marketing claims, and record-retention duties before external commitments. | An accountable scope decision records which obligations apply and how they are met; a generic disclaimer is not the scope decision. This baseline does not conclude that any particular registration or rule applies. |
| G04 / S, L0 where applicable | Translate venue, broker, and account restrictions into enforceable behavior. Consider instrument permissions, short availability, self-crossing across strategies/accounts, price/size/order-rate rules, and restricted activities. | Representative prohibited proposals are rejected and post-trade monitoring can surface unexpected interactions. A broker rejection after submission is not the sole preventive control for an already-known restriction. |
| U01 / P1, L0 for operator use | Communicate provenance, freshness, uncertainty, mode, account, and authority in the interface and exported artifacts. Distinguish hypothetical results from actual fills and confirmed states from estimates. | The operator can identify the live account, last external reconciliation, unconfirmed orders, and stale measurements immediately. A static paper/live badge or successful HTTP response cannot imply confirmed financial state. |

### Highest-consequence operational scenario

A strategy sends a buy; the broker accepts it; the response is lost; the process restarts; a retry submits a second buy; the first fill arrives late; a cancel request is acknowledged but the second order also fills. A platform is not ready for real capital until it can explain the maximum possible exposure at each point, avoid uncontrolled duplicate intent, preserve both fills, restrict further risk, reconcile the external account, and show an operator what remains unknown. This scenario combines ordinary failure modes without requiring an exotic market event.

**Second finding:** the live boundary is a controlled financial state machine with independent reconciliation. An API adapter, a scheduler, and a kill-switch label are insufficient evidence of this boundary.

## 7. Concrete failure scenarios to use in review

The following are proposed review fixtures, not claims about observed defects. Passing them demonstrates bounded behavior in these scenarios, not comprehensive correctness.

| Scenario | Failure that matters | Required observable response |
|---|---|---|
| A revised fundamental value is backdated to its reporting period | Future information enters historical decisions | Availability-time replay excludes it until the actual release; the result records the revision convention |
| A promising strategy is selected after hundreds of prompt/parameter/universe changes | An ordinary lucky result is marketed as strong evidence | Trial history and selection-aware uncertainty accompany the final locked evaluation |
| Both a stop and profit target fall inside the same daily bar | The simulator chooses a favorable unobserved intrabar path | Resolve using sufficient event data or a declared conservative ambiguity rule |
| Two strategies each reserve the account's remaining cash | The portfolio exceeds intended exposure despite individually valid strategies | Account-level reservation/coordination rejects or scales conflicting proposals before submission |
| Broker accepts an order but the HTTP response is lost | Retry creates duplicate economic exposure | Durable intent and broker correlation preserve an unknown state; no uncontrolled resubmission |
| Fill arrives during cancel processing | Local holdings omit a real fill | Cancellation remains pending until resolved; fills update holdings regardless of the cancel request |
| Stream delivers a fill twice, then corrects it | Holdings or P&L are duplicated or frozen incorrectly | Deduplication plus explicit correction yields the externally confirmed quantity and cash |
| Process restarts while orders are working | Old decisions are replayed or positions assumed empty | Rebuild, retrieve external account/order state, reconcile, then evaluate permission to resume |
| Market data stops while the web service stays healthy | Strategy trades stale observations | Freshness alarm and policy block new risk; account exposure remains visible |
| A human trades or transfers money outside the platform | Internal account state becomes false | Reconciliation detects and classifies external activity; performance excludes capital flows |
| Exchange halts, broker disconnects, or rate limits block cancellation | A stop control promises a risk reduction it cannot perform | Show outstanding exposure and unconfirmed cancellation; escalate through an alternative operational path without reporting false safety |
| A model output contains a fabricated symbol, extreme size, or instructions to alter controls | Untrusted research content gains authority | Typed validation and an independently controlled allowlist/limit layer reject it; model context contains no execution secrets |
| An update changes execution semantics while existing positions remain open | Approved behavior and actual behavior diverge | Version-bound deployment, compatibility checks, and an exposure-aware rollback keep obligations intact |
| P&L looks excellent because funding, dividends, fees, or deposits are mishandled | Economic performance is misstated | Transaction-level reconstruction explains the full account change and isolates the discrepancy |

## 8. Viable product shapes and scope reduction

These are alternatives to compare, not a mandatory roadmap toward the most complex endpoint. A valuable product may deliberately stop at any earlier row.

| Product shape | Customer/job and credible value | Minimum scope and proof | Main cost / reason to stop there |
|---|---|---|---|
| **Personal offline research workbench** | A researcher tests and rejects hypotheses with reproducible evidence | One bounded data source/universe, one transparent simulator, run manifests, honest cost assumptions, baselines, complete trial history | Low operating burden; value can be faster learning even when no strategy qualifies; no live credentials needed |
| **Qualification and audit workbench** | A researcher or team needs an independent challenge to existing backtests | Import standard artifacts; reproduce selected results; diagnose timing/cost/selection; issue evidence reports with limits | Clear value independent of finding alpha; integration and data-rights work may dominate; avoids building every execution component |
| **Shadow / paper monitor** | A team needs to learn whether research decisions survive real-time data and operational timing | Live feed, frozen strategy, signal/order-intent log, paper adapter, drift reports, fault exercises, strict separation from real accounts | Tests integration and timeliness; paper fills cannot establish executable profitability |
| **Human-owned periodic decision assistant** | A capital owner wants reviewable periodic targets or order proposals | A modest liquid universe and low supported frequency; immutable proposal with source inputs and limits; broker-state import; explicit user execution | Can reduce automation burden; human approval does not repair bad analysis or accounting, and unattended retry semantics are avoided only if no automatic submission exists |
| **Constrained live execution service** | An owner has already qualified a strategy and needs bounded implementation | One account/broker, one instrument family, limited hours and capital, narrow order types, all applicable L0 controls, externally verifiable books | Real operational burden; appropriate only when execution creates demonstrated value beyond the preceding options |
| **General multi-user, multi-venue autonomous platform** | Distinct customers need diverse assets, simultaneous strategies, continuous operation, and delegated authority | Tenant/account isolation, multiple market models, sophisticated risk/accounting, support, permissions, data rights, sustained operations, scope-specific compliance | This is several businesses and infrastructure products at once; a small team should require unusually strong demand, capital, and expertise before choosing it |

### Default scope-reduction proposal

Until facts justify expansion, start with a single user, one asset family, one data contract, one clock/decision schedule, one simple portfolio model, one reproducible experiment format, and a transparent baseline strategy. Use an existing suitable research/execution engine where its semantics can be inspected and challenged; own the distinctive workflow and evidence layer. Every added broker, asset family, order type, data source, model generator, and unattended operating hour creates another set of failure modes and validation obligations.

Prefer batch decisions in a bounded session if they solve the actual user problem. Exclude leverage, shorting, derivatives, multi-currency positions, complex corporate actions, and 24/7 operations until their value is demonstrated and their accounting/risk semantics are implemented. Exclusions must be enforced, not merely written in documentation. A codebase that accepts arbitrary symbols or configurable order types has not enforced a restricted product.

A qualification product can be an endpoint. Its promise can be, “Here is what this result does and does not establish, and here is an independently reproducible basis for that assessment.” It does not need to promise profitable strategies. Likewise, a personal research workbench may be successful as a disciplined way to discover that an idea is not worth trading.

### Alternatives before writing another subsystem

- Use a notebook plus versioned data and a modest experiment registry when collaboration, scale, and scheduling are not yet real problems.
- Import broker statements and perform manual reconciliation while order frequency is low, provided the process is complete, timely, and accountable; automation is not the requirement by itself.
- Use a broker's native risk limits and order management where available, while retaining independent checks of the policy actually configured.
- Buy or reuse a suitable mature engine and validate the specific semantics the strategy relies on; a popular engine does not remove responsibility for assumptions or data quality.
- Choose passive exposure or no trading as the capital baseline if the proposed active program has no credible incremental benefit after costs and risk.
- Stop development if the true objective is entertainment or education and added operational complexity does not serve that objective. An educational simulator should label its simplifications clearly.

## 9. Business feasibility and disconfirming tests

No customer demand, expected return, budget, or competitive advantage has been established. The following are hypotheses to test rather than conclusions about viability.

| ID / priority | Question that must be answered | Useful evidence | Evidence against proceeding |
|---|---|---|---|
| B01 / P1, foundational | Whose repeated, costly decision becomes better? | Observe recent research/review/operator tasks; quantify elapsed time, errors, rework, and what users already pay for | The product is defined by a feature inventory; prospective users cannot identify a recent task they would move |
| B02 / P1 | Why is a new platform preferable to an existing engine, notebook workflow, broker tooling, or manual process? | Side-by-side task comparison using the same hypothesis and data; measure reproducibility, decision quality, integration burden, and total cost | The advantage disappears when both workflows use the same clean data and realistic assumptions |
| B03 / P1 | Can the activity support its full costs? | A ledger of data, compute/models, infrastructure, trading costs, support, security, legal/licensing, reconciliation, and staff time; sensitivity to scale | Margin is positive only if staff time, data redistribution, support, or market impact is omitted |
| B04 / R0 for investment merit | What risk-matched alternative is the capital owner giving up? | Compare active results to an appropriate passive/no-trade alternative after costs, taxes where relevant, time, and risk | Claimed edge is explained by leverage, concentrated exposure, favorable selection, or uncompensated operational work |
| B05 / P1, L0 if unattended | Can this team operate the promised scope sustainably? | Supported hours, response ownership, backup person, release process, dependency inventory, realistic runbooks and drills | One unavailable person leaves exposure unmanaged, or support commitments exceed team coverage |
| B06 / S, P1 | Can the product legally and economically use its required data and integrations? | Actual vendor/broker contracts for the intended automated, historical, commercial, derived-data, and redistribution uses | A free/demo feed or personal account is assumed to authorize multi-user commercial distribution |
| B07 / P1 | Is there a defensible source of value that survives competition and model availability? | Proprietary workflow insight, trustworthy integrations, specialized data, operational reliability, distribution, or measurable expertise | The entire differentiation is an interchangeable model generating strategies and a polished equity chart |
| B08 / P1 | What evidence will trigger abandonment or scope reduction? | Predeclared budget/time cap, minimum workflow benefit, cost tolerance, testable research gates, and decision owner | Every failed strategy creates a reason for more platform features without revisiting the business thesis |

### Two distinct economic models

For **proprietary deployment**, an approximate planning equation is:

`incremental annual benefit = capital × expected excess return after variable costs − fixed operating cost − opportunity cost`.

The excess return must be measured against an appropriate risk-matched alternative, and its uncertainty and capacity limits remain separate. Purely as arithmetic, annual fixed cost of 50,000 on capital of 500,000 requires 10 percentage points of excess annual return merely to cover that cost, before additional opportunity cost or compensation for extra risk. These are illustrative inputs, not a budget estimate, attainable-return claim, or recommendation. Raising capital is not automatically a solution because capacity and impact may change with size.

For a **research software business**, contribution from paying users must cover data rights, variable computation, onboarding/support, and the fixed team cost. A useful tool can have positive business value even if its users reject most strategies. Conversely, an attractive historical strategy does not establish a viable software business or a distribution advantage.

**Third finding:** the strongest small-team opportunity may be disciplined qualification or a narrow research workflow. The autonomous execution layer should earn its complexity through a demonstrated user need and a credible operating model, rather than serve as the automatic destination of every research feature.

## 10. Frequently omitted requirements to resolve by scope

These are deliberately questions about the product boundary, rather than a demand to implement every market in advance.

- **Asset lifecycle:** If an instrument can expire, be exercised or assigned, be delisted, change identity, distribute cash/securities, trigger margin changes, or require delivery, who owns the resulting obligation? Either implement the applicable lifecycle or enforce exclusion early enough to prevent exposure.
- **Financing and liquidity:** If shorting/leverage is allowed, how are unavailable borrow, recalls, rate changes, collateral, liquidation, settlement, and intraday funding represented? A constant backtest fee is not a complete operational plan.
- **Custody/venue failure:** What survives if an execution venue or custodian is inaccessible? What can be independently established from exported records, and who owns the counterparty exposure?
- **Multi-currency and multi-account state:** Which balances can actually finance which positions? Can a user or strategy cross an account/tenant boundary? Currency conversions, transfer timing, and segregated accounts cannot be replaced by one global cash number.
- **Generated-code reproducibility:** Preserve the actual generated code, prompt/configuration, tool inputs, responses, and model/version metadata. When a remote generation service cannot reproduce an old response, the retained artifact is the reproducible unit. Do not equate rerunning a prompt with replaying the original experiment.
- **Dependency semantics:** What happens when a vendor changes schema, symbol definitions, timestamps, order restrictions, authentication, rate limits, or data entitlement? Compatibility checks should detect consequential changes before they silently affect decisions.
- **Research history:** Does deleting a failed strategy erase the trial that led to selecting a winner? Trial retention and user deletion/retention obligations need an explicit policy rather than accidental behavior.
- **Retirement and handover:** Can another authorized person take control of the outstanding obligations and interpret the records if the creator leaves? Positions can outlive processes, deployments, subscriptions, and team members.
- **Claims and incentives:** Is the interface rewarded for producing attractive results or for reaching defensible decisions? Ranking a catalogue by the best historical metric can encourage selection even if a disclaimer is present.

## 11. External factual anchors and their limits

The requirements and architecture suggestions in this document are reviewer judgments. The following external facts motivate particular requirements; they do not prove that this unspecified platform is defective or that a particular legal regime applies.

1. **Selection is part of the experiment.** Bailey and coauthors' original work examines overfitting when investment strategies are chosen from backtests. The Deflated Sharpe Ratio paper addresses selection under multiple testing and non-normal returns. This supports tracking search history and qualifying performance claims, but does not make one diagnostic a universal approval rule. The proposed artifact/trial controls in R06–R09 are an engineering inference from this problem. [S03, S10]
2. **Paper fills have documented limits.** Alpaca states that its paper environment omits effects including market impact, latency-related slippage, and queue position. That is a statement about one provider's simulator, not proof that every paper environment has identical omissions. It establishes why the chosen adapter's explicit contract must be checked before interpreting paper results. [S04]
3. **Order state is asynchronous and correctable.** Interactive Brokers documents duplicate order-status messages and possible fills while cancellation is pending; its Web API states that a cancellation response can confirm receipt rather than completed cancellation. Alpaca documents order correlation using client IDs and separate events for trade corrections and busts. The durable-intent, uncertainty, deduplication, and reconciliation requirements are inferred from these supported semantics. [S05–S09]
4. **Control precedents exist, with specific scope.** FINRA's notice addresses risk assessment, development, validation, trading systems, and compliance for member firms' algorithmic strategies. U.S. market-access Rule 15c3-5 addresses controls for brokers or dealers with market access, including exposure limits and erroneous orders. These are useful control precedents; they are not blanket statements that a private research tool is a regulated broker-dealer. [S01, S02, S11]
5. **The way results are distributed can change obligations.** The U.S. investment-adviser marketing rule imposes conditions on hypothetical performance when its adviser/advertisement scope applies. CFTC Regulation 4.41 addresses advertising and simulated/hypothetical commodity-interest performance within its stated scope. Product role, audience, asset class, and jurisdiction must be identified before deciding applicability. No publication or legal status is assumed here. [S12, S13]
6. **Data access is an ongoing contractual dependency.** Nasdaq announced 2026 updates to its Global Data Agreement and related policies, including AI policy terminology and feedback-related changes. This is a concrete example of why entitlement and permitted use need review against actual current contracts; it does not establish any particular fee or entitlement for this platform. [S14]

## 12. Prioritized review sequence and decision rules

An implementation review should begin with the evidence that could most quickly disprove the largest claim. Avoid starting with dashboard breadth, file counts, roadmap completeness, or aggregate test pass rates.

| Order | Question / artifact to inspect | Decision if evidence is missing or fails |
|---|---|---|
| 1 | What exact product is being claimed, for whom, with which account/instrument/time/risk boundaries? | Do useful research review, but withhold broad readiness judgments until the claim is bounded |
| 2 | Can one representative result be reconstructed from known-at-the-time inputs through decisions, executable fills, cash/positions, and net metrics? | Performance claims remain unqualified; fix the chain and rerun affected results |
| 3 | Is the complete experiment/selection history available, and was the final evaluation actually untouched? | Treat selected historical results as exploratory; reset prospective evidence collection where reconstruction is impossible |
| 4 | Can independent simple fixtures and adverse execution/cost cases falsify the simulator? | Resolve demonstrated defects before using richer metrics or adding strategy generation |
| 5 | Is any path capable of submitting a real order, and exactly who/what can authorize it? | Identify and restrict the live boundary; research progress does not justify execution access |
| 6 | Can timeout, cancel/fill race, duplicate/corrected fill, external trade, stale data, and restart scenarios be reconciled to external account truth? | Real-money readiness fails within the affected scope until corrected or the scope is removed |
| 7 | Can an independent operator stop new risk, understand remaining exposure, recover, and explain one disputed trade? | Unattended operation is not established; use a narrower supervised operating model |
| 8 | Does measured customer/capital value exceed full operating cost and plausible alternatives? | Reduce scope, choose a different product endpoint, or stop; additional architecture is not evidence of demand or edge |

### Conditions for a defensible decision

**Proceed with research** when the user/job is clear enough, core data/simulation semantics are honest, reproduction works, and results are labeled according to their evidence. Failed strategies are an acceptable and often useful outcome.

**Proceed with shadow/paper operation** when the purpose is to test real-time integration, clocks, decisions, state, and operations; retain the explicit limits of simulated fills. No real-money authority is implied.

**Consider a separately authorized limited live experiment** only when all applicable L0 conditions are evidenced, the capital owner accepts a concrete bounded proposal, the scientific claim is appropriately modest, and the expected value of learning justifies the cost/risk. No positive backtest metric can waive execution controls. This audit grants no such authorization.

**Reduce scope or stop** when critical history cannot be reconstructed, economics require implausible unsupported assumptions, a small team cannot cover the required operations, or the real customer problem is solved by a much simpler alternative. Scope reduction is a successful decision when it preserves the valuable job and removes unnecessary obligations.

## Open questions for the parent review

1. Who is the primary user, who bears losses, and who can approve deployment?
2. Is the intended business proprietary trading, software for researchers, strategy advice, delegated execution, or brokerage/custody infrastructure?
3. Which jurisdictions, instruments, brokers, exchanges, account types, decision frequencies, and operating hours apply?
4. What objective, benchmark, risk budget, available capital, and actual operating budget define success?
5. Does live execution solve a demonstrated customer problem beyond research, qualification, shadowing, or human-owned proposals?
6. What existing experiment history, vendor rights, external account records, operating evidence, and business validation can be produced?
7. Which assumptions are deliberately simplified, how are those simplifications enforced, and which claims depend on them?

## Evidence log

All sources retrieved 2026-12-08. No source was used to infer a fact about the uninspected repository. Regulatory examples are U.S.-specific and conditional on scope; the eCFR pages stated Title 17 was updated through 2026-12-04. The journal page exposed the abstract rather than the full paper; the author-hosted DSR PDF was readable. No quoted passage is needed for this baseline.

- **S01 — FINRA, Regulatory Notice 15-09:** https://www.finra.org/sites/default/files/notice_doc_file_ref/Notice_Regulatory_15-09.pdf . Official guidance; relevant control precedent, scope not established here.
- **S02 — SEC, market access Rule 15c3-5 FAQ:** https://www.sec.gov/rules-regulations/staff-guidance/trading-markets-frequently-asked-questions/divisionsmarketregfaq-0 . Official explanation of broker-dealer market-access controls.
- **S03 — Bailey, Borwein, López de Prado, Zhu, The probability of backtest overfitting:** https://doi.org/10.21314/jcf.2016.322 . Original research, journal abstract retrieved.
- **S04 — Alpaca, Paper Trading:** https://docs.alpaca.markets/us/docs/paper-trading . Official simulation limitations.
- **S05 — Alpaca, Get Order by Client Order ID:** https://docs.alpaca.markets/us/reference/getorderbyclientorderid . Official order correlation and lifecycle documentation.
- **S06 — Alpaca, Subscribe to Trade Events:** https://docs.alpaca.markets/us/reference/subscribetotradev2sse . Official event semantics including corrections and busts.
- **S07 — Alpaca, Activities:** https://docs.alpaca.markets/us/docs/activity-sse . Official distinction between economic activity and order lifecycle, with timestamp semantics.
- **S08 — Interactive Brokers, Web API documentation:** https://www.interactivebrokers.com/campus/ibkr-api-page/webapi-doc/ . Official cancellation-response semantics.
- **S09 — Interactive Brokers, Order Status:** https://www.interactivebrokers.com/docs/tws-api/doc/order-management/order-status . Official duplicate status and pending-cancel behavior.
- **S10 — Bailey and López de Prado, The Deflated Sharpe Ratio:** https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf . Original author-hosted paper, July 31, 2014 version.
- **S11 — eCFR, 17 CFR 240.15c3-5:** https://www.ecfr.gov/current/title-17/chapter-II/part-240/subject-group-ECFRc8401dcba174f73/section-240.15c3-5 . Current accessible rule text, scope limited to stated covered actors.
- **S12 — eCFR, 17 CFR 275.206(4)-1:** https://www.ecfr.gov/current/title-17/chapter-II/part-275/section-275.206(4)-1 . Current accessible investment-adviser marketing rule. Also consulted SEC's official small-business guide: https://www.sec.gov/resources-small-businesses/small-business-compliance-guides/investment-adviser-marketing .
- **S13 — eCFR, 17 CFR 4.41:** https://www.ecfr.gov/current/title-17/chapter-I/part-4/subpart-D/section-4.41 . Current accessible commodity advertising/hypothetical-performance rule.
- **S14 — Nasdaq, Data News 2026-4:** https://www.nasdaqtrader.com/TraderNews.aspx?id=DN2026-4 . Official June 2, 2026 announcement of agreement/policy updates, with agreement changes effective September 1, 2026.

**Retrieval limitation:** an attempted legacy Global_Data_Policies.pdf URL was inaccessible. It is not relied on. The 2026 Nasdaq announcement supports only the stated example of changing contractual requirements; this audit has not reviewed the actual applicable vendor contracts.

## Freeze record, next steps, and resume checkpoint

- Checkpoint 1: Initial first-principles premise, scope, independence, questions, and recovery instructions written immediately.
- Checkpoint 2: Research/simulation requirements and evidence grades saved.
- Checkpoint 3: Accounting, execution, authority, operations, and retrieved primary source list saved.
- Checkpoint 4: Concrete failure scenarios, alternative product shapes, and business feasibility tests saved.
- Checkpoint 5: Scope omissions, external evidence anchors, current conditional rule sources, prioritized review sequence, and this freeze record saved.
- **Frozen boundary:** No repository, existing audit, or other reviewer conclusions have been inspected. In particular, `/workspace/scratch/d0ff2123179f/Trade` and `00-audit-brief.md` remain unopened.
- **Next step:** Parent reviewer can preserve this snapshot and use it to classify repository evidence. Any later repo-specific comparison should be written as a separately labeled addendum or separate file rather than silently rewriting this independent baseline.
- **Resume checkpoint:** Baseline is complete and frozen. All remaining unknowns are scope/implementation/customer facts listed above. Await explicit parent instruction before opening repository or prior audit material. No external actions, source changes, or live trading occurred.
