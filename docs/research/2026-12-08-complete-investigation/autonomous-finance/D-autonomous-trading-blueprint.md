# D. Autonomous trading system blueprint

**Independent review qualification.** The proposed lifecycle is a target specification. Independent challenge found incomplete input validation and reservation replay in the isolated authority prototype; its fixed-case results do not certify the full lifecycle. See [independent review amendments](N-independent-review-amendments.md).

## Objective and status

This is the proposed complete decision and trading lifecycle, derived from the frozen independent target and the portfolio and architecture investigations. It describes desired behavior, not a deployed system or granted permission. The trading function should implement economically justified portfolio changes while preserving accounting, capital, evidence and authority. Strategy discovery, investment decisions, execution decisions and external outcomes remain distinct.

The lifecycle must accommodate directional and relative-value trading, strategic investing, hedging, liquidity provision and explicit inaction. Its common contracts should support specialized instruments; a spot order workflow cannot silently stand in for option assignment, bond settlement, futures delivery or protocol redemption.

## 1. End-to-end lifecycle

| Stage | Required input and work | Output and accountable owner |
|---|---|---|
| 1. Establish financial purpose | Identify mandate, owner/account perimeter, goals, liabilities, benchmark, permitted activity and resource limits | Versioned mandate, controlled by its authorized owner |
| 2. Discover and screen | Search broad markets and strategies; resolve identity, evidence sufficiency, rights, operational support and eligibility | Research universe, supported simulation universe and admitted financial universe kept separate |
| 3. Build contemporaneous evidence | Ingest market, fundamental, event, chain, account and venue observations with knowledge/effective times and rights | Versioned evidence snapshot; data steward owns provenance and quality |
| 4. Form or update an opportunity | State mechanism, thesis, forecast distribution, horizon, uncertainty, invalidation and alternatives | Nonbinding OpportunityProposal; researcher or investment model owns the rationale |
| 5. Estimate implementable value | Include costs, funding, liquidation capacity, dated resource demand, risk and opportunity cost | Net value range and decision sensitivity; unsupported inputs remain explicit |
| 6. Propose portfolio change | Express desired economic exposure, sleeve purpose, hedge relation, horizon and acceptable implementation envelope | PortfolioTarget or bounded change proposal; it is not an order |
| 7. Resolve shared-portfolio conflicts | Reconcile competing sleeves and strategic/tactical purposes; aggregate gross/net exposures and liabilities; net compatible instructions | One coherent admissible portfolio plan and attribution decisions |
| 8. Independently admit risk | Check mandate, eligibility, state version, data freshness, cash, inventory, collateral, exposure and stress limits | Typed acceptance, reduction, rejection or deferral with reasons |
| 9. Reserve resources and issue permit | Atomically or serially bind the approved exact intent to resources, idempotency key and expiry | CapitalReservation plus narrowly scoped ExecutionPermit |
| 10. Plan and send instructions | Select authorized route, order type, timing, price/quantity bounds, participation and deadline | Durable OrderCommand owned by execution, within the permit |
| 11. Observe external lifecycle | Record acknowledgements, rejects, partial fills, cancels, corrections, unknown outcomes and external activity | Immutable venue facts with source identity and occurrence/knowledge times |
| 12. Account and settle | Post cash, inventory, fees, financing, debt, accrued obligations and settlement changes using instrument-specific semantics | Authoritative journal and dated projections; financial accounting owns truth |
| 13. Reconcile and control residuals | Compare orders, fills, positions, balances and settlement with independent external evidence | Reconciliation finding, quarantine, approved recovery or validated release of commitments |
| 14. Monitor thesis, portfolio and operations | Track invalidation, goal shortfall, risk, liquidity, model drift, implementation quality, service health and data decay | Continue, investigate, reduce, suspend or propose a change under existing authority |
| 15. Attribute and learn | Separate forecast, selection, sizing, market path, execution, financing and operational contributions; retain failures | Evaluation evidence and candidate improvement, never automatic promotion |
| 16. Independently promote or demote | Verify exact artifact, scoped scientific/operational evidence and delegated authority; update permissions only through governance | Capability-specific grant, restriction or revocation; history and obligations retained |

Each stage is allowed to stop with an informative refusal. A failed thesis need not become a trade. A promising forecast need not consume capital. An accepted portfolio proposal may be reduced by independent financial limits. A stopped model does not stop reconciliation of the positions it previously created.

## 2. Decision, control and observation flow

```mermaid
flowchart TD
  E["Versioned evidence"] --> P["Theses and strategy proposals"]
  P --> A["Portfolio arbitration"]
  M["Mandates and eligibility"] --> G["Independent admission"]
  A --> G
  L["Ledger and commitments"] --> G
  G -->|"Admitted exact intent"| R["Resource reservation and permit"]
  G -->|"Rejected or deferred"| P
  R --> X["Execution controller"]
  X --> V["Venue outcomes"]
  V --> L
  V --> C["Independent reconciliation"]
  L --> C
  C -->|"State and exceptions"| A
  C -->|"Quarantine new risk"| G
```

The internal reservation transaction does not make two external venues atomic. A cross-venue trade can leave an unmatched leg, trapped collateral or a financing obligation. A strategy must specify those contingent states, their budgets and permitted recovery. An apparent arbitrage is not admissible merely because two displayed prices differ.

## 3. Contracts that make the lifecycle reviewable

An opportunity includes its instrument/claim identity, evidence snapshot, strategy/thesis reference, forecast distribution or scenario set, uncertainty, all eight clocks, net-cost model, capacity estimate, resource schedule, invalidation and alternatives. It must state whether a sell reduces attributed inventory, reduces the entire portfolio or proposes a separately permitted short exposure.

A portfolio plan includes current state and mandate versions, target economic exposure, execution deltas, attribution/netting decisions, protected reserves, dated obligations and rejection reasons. Identical asset symbols at different custodians do not establish transferable capital or compatible settlement. A hedge is evaluated with its protected exposure and purpose; it is not discarded merely because its standalone expected return is negative.

An execution permit binds an immutable approved intent, principal, account, venue/instrument scope, maximum quantities/notional/collateral, cumulative budget, policy epoch, permitted order behavior, deadline and recovery scope. Altering the payload, destination, policy version or budget requires a new decision. Rephrasing a rejected instruction must not bypass the gate.

External execution events carry venue identity, order/trade identifiers, instrument, side, quantity, price, fee amount and fee currency, correction relation, occurrence and observation times, and provenance. The ledger records the actual economic result even when a model predicted another fee convention or quantity. Reconciliation may quarantine the result; it may not omit it to preserve a desired balance.

Detailed design contracts are provided in [the architecture contract catalog](agents/03-architecture/contracts.md) and [the portfolio contract sketches](agents/02-portfolio/contracts.ts). They remain design artifacts until implemented, tested and approved for a specific scope.

## 4. State machines and failure handling

An order can be proposed, admitted, reserved, submitted, acknowledged, partially filled, filled, cancel-pending, cancelled, rejected, expired locally or externally unresolved. These states must not collapse into a single success/failure flag. A cancellation request and local timeout do not prove that the venue cannot fill. A fill can race a cancel or arrive after a disconnect. Unknown orders retain conservative commitments until evidence resolves them.

Idempotency is durable and scoped to economic intent. It prevents an internal retry from casually generating a new commitment. External systems can still behave unexpectedly, so command identity, event deduplication and reconciliation are all necessary. Recovery replays reconstruct state and decide what requires external inquiry; they do not blindly resend all historical commands.

The halt vocabulary should distinguish stopping new risk, cancelling known orders, reducing exposure under a preauthorized rule, isolating an adapter, suspending a strategy and freezing a permission grant. None promises instantaneous zero inventory. Debt, unsettled trades, residual positions, collateral and pending external effects survive a halt. The incident record names the unresolved obligation, its owner, the evidence needed and the allowed next action.

The frozen architecture experiment illustrates the limited modeled property: naive snapshot-based admission oversubscribed in four of six schedules, whereas guarded admission did not. Unexpected external fills could still break the model's cash assumptions. These results justify specific checks and independent challenge; they do not prove production concurrency, authentication, durability or venue safety. [ARCH-E01]

## 5. Execution is an economic optimization problem

Execution should optimize the approved objective—such as implementation shortfall, completion probability, benchmark tracking or inventory risk—inside the financial envelope. It must distinguish order arrival information from later price knowledge, model actual order-type and queue semantics where supported, and account for partial fills, residual inventory, fees, rebates, financing and adverse selection. Bar data cannot establish an unknown within-bar sequence or queue position.

Execution policies need simpler benchmarks: immediate market execution with an honest cost model, scheduled time slices, volume-aware schedules where trustworthy volume is available, bounded limit rules, or classical control appropriate to the instrument. A learned execution policy is a challenger using the same information, action constraints and accounting. Changing the fill simulator to reward that policy invalidates the comparison.

Portfolio turnover and observation frequency should be separated. Frequent observations can reveal stale quotes, hedge deterioration or a better execution opportunity while the strategic allocation remains unchanged. Conversely, a long holding period does not eliminate settlement, financing, corporate-action or monitoring work.

## 6. Evaluation and incremental implementation

Evaluate at several levels. Instrument conformance checks validate payoff, quantity, fee, settlement and lifecycle semantics. State-machine cases test reservations, retries, uncertain outcomes and recovery. Synthetic mechanism tests exercise controlled failures. Historical studies assess strategies only with contemporaneous evidence, full trial history and credible costs. Prospective shadow studies and controlled operational rehearsals test additional claims. No layer substitutes for the others.

Use separate scorecards for forecast calibration, portfolio utility, goal/liquidity satisfaction, implementation shortfall, constraint violations, reconciliation quality, operational recovery and complete economic cost. The ROOT-EXP-01 counterexample shows why a lower average forecast error alone cannot rank net decision value: under the same cost-aware rule, errors near the trade/no-trade boundary can matter more than larger harmless forecast errors. Its construction is analytical, not evidence that a specific forecasting model trades profitably.

The first implementation slice should close this entire lifecycle for one explicitly supported scope before increasing financial complexity. Broad research and investment-thesis work can proceed in parallel. Expansion should add an instrument's real lifecycle and verification cases, then its execution authority only if separately approved. The existing project commitments and promotion checkpoints remain unchanged by this blueprint.
