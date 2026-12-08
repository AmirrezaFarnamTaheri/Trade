# Independent target baseline — architecture and financial authority

Status: first-principles design frozen before any project or prior-investigation inspection. This is a normative capability model and set of hypotheses, not a claim about TradingGYM or evidence of profitable trading. The assignment brief is the only project-specific input used. External primary sources will subsequently test these propositions in the separate report; changes require an amendment.

## 1. Objective and unit of decision

The system should convert evidence and explicit mandates into accountable financial decisions over multiple instruments, markets, horizons, currencies, and objectives. It must also decide to investigate, defer, hold, hedge, reduce, abstain, or stop. Financial usefulness includes preserving liquidity, improving research quality, reducing operational losses, reducing trading costs, and explaining portfolio exposures; persistent directional alpha is not a prerequisite for every product capability.

The fundamental object is a bounded decision proposal with an evidence set, an intended economic exposure, a horizon, uncertainty, invalidation conditions, a mandate reference, and a maximum resource envelope. A natural-language thesis is useful evidence but is not an executable authorization. An order is the physical implementation of a portfolio decision, not a replacement for that decision. A fill is an observed external fact even when it arrives after a cancellation request or exceeds expectations.

## 2. Capability model spanning the entire ambition

1. **Mandates and financial identity:** approved objectives, beneficiaries, accounts, instruments, legal access, risk tolerance, liabilities, reserve requirements, horizons, tax/accounting context, and explicit delegations. Instrument identity distinguishes underlying economic exposure from listed contract and venue symbol. No mandate is created implicitly by a learned policy.
2. **Data and knowledge:** ingest licensed market, fundamental, macroeconomic, corporate-action, on-chain, venue, news, and account data; preserve event time, knowledge time, effective time, vintages, units, provenance, source conflict, and missingness. Untrusted text cannot alter permissions. A shared evidence layer supports reproducibility without granting all workers access to all information.
3. **Market and instrument eligibility:** deterministically enforce access, liquidity, operational support, valuation, settlement, financing, borrow, expiry, custody, and data sufficiency requirements. Eligibility is distinct from attractiveness. Newly discovered instruments default to research-only.
4. **Investment intelligence:** machine-readable theses containing valuation assumptions, scenario distributions, catalysts, risks, horizon, evidence, monitoring rules, and invalidation triggers. Specialized models for companies, bonds, currencies, commodities, protocols, stablecoins, and speculative tokens feed common decision contracts without pretending identical financial semantics.
5. **Opportunity discovery:** compare marginal expected net utility, uncertainty, liquidity, capacity, financing, risk contribution, and attention cost; dynamically prioritize research and data acquisition. No-action and reserve alternatives remain explicit candidates.
6. **Quantitative research:** generate hypotheses, implement candidates, run chronological experiments, retain all trials and failures, track compute and data budgets, and propose artifacts. Research workers cannot alter protected evaluation, authorize model deployment, or use live execution credentials.
7. **Independent scientific evaluation:** maintain preregistered protocols, protected holdouts, baselines, trial registry, robustness tests, cost models, and evidence grades. A separate promotion function verifies artifact hashes, scope, reproducibility, and approvals. Good historical performance alone grants no financial authority.
8. **Portfolio and capital coordination:** translate goals into strategic allocations and sleeves; aggregate net/gross issuer, currency, factor, liquidity, leverage, counterparty and derivative exposures; compare opportunity cost; arbitrate conflicting targets; reserve cash, collateral, inventory, and risk capacity atomically. Use a single authoritative financial journal with subledgers and sleeve attribution. Physical venue balances remain external facts to reconcile.
9. **Adaptive strategy management:** monitor model deterioration and regime uncertainty; select, size, suspend, or recalibrate strategies under approved constraints. Optimizers, statistical controllers, bandits, RL, and fixed rules are candidates whose incremental utility must be measured. Online change of authority, guard code, accounting, or validation standards is excluded.
10. **Execution and position management:** route approved intents, optimize execution inside a bounded envelope, manage partial fills and uncertain outcomes, manage financing, expiry, corporate actions, hedges and residual positions, and preserve attribution. Distinguish observation frequency, feature lookback, forecast horizon, decision cadence, execution duration, holding period, and rebalance cadence.
11. **Independent risk, treasury, reconciliation:** pre-admission and continuing constraints; cash/settlement planning; collateral, borrowing and liquidity stress; order and fill reconciliation; position and balance reconciliation; exception ownership and recovery. Learned forecasts may inform conservative estimates; enforceable limits remain independently owned.
12. **Operations and explanation:** auditable lineage from evidence to proposal to approval to order to settlement; quality and drift monitoring; incidents, diagnosis, alerts, health gates, kill paths, recovery rehearsals, access management, retention, versioning, and human supervision. Diagnosis may be agentic; destructive repair and financial authority changes require separate authorization.

## 3. Preferred logical decomposition

Use a **hybrid of a small transactional authority kernel, hierarchical portfolio controllers, deterministic event-driven execution, and sandboxed research agents**. Logical modules need not be separate deployments. Start with a modular monolith for authority, reservations, journal, mandates, and policy evaluations where one transaction provides useful consistency; isolate execution adapters and untrusted research processes from the outset. Move modules into services only when fault containment, security, venue geography, latency, throughput, or independent operations justify the new distributed invariants.

Three logical planes are distinct:

- **Evidence and research plane:** generates observations, theses, features, experiments, and decision proposals; cannot cause capital mutation.
- **Financial control plane:** owns mandates, eligibility, independent validation, portfolio arbitration, risk and liquidity admission, reservations, authoritative journal and scoped capabilities.
- **Execution and observation plane:** turns an exact approved intent into venue instructions; ingests external outcomes; continues observations and authorized risk-reduction paths during a hold on new risk.

Research agents can collaborate through bounded tasks and evidence contracts. Portfolio decisions should be hierarchical: a slower strategic controller defines allocations and protected reserves; tactical controllers propose targets within envelopes; a deterministic arbitration step creates portfolio-level intents; execution chooses implementation within approved limits. A universal agent or a society of peer trading agents should not independently mutate a shared account.

## 4. Alternative architectures to evaluate

**A. Modular monolith:** one operational deployment with internal module contracts and a transactional journal. Low coordination burden and simpler atomic reservations; broad process failure and shared deployment risks. Suitable baseline until isolation or measured throughput requires separation.

**B. Event-driven services:** separate data, portfolio, risk, execution, reconciliation and research deployments. Good isolation and independent scaling; out-of-order events, duplication, split-brain writers, backpressure and partial failure become first-order costs. Events carry facts; synchronous or serialized admission still controls scarce financial resources.

**C. Hierarchical controllers:** explicit strategic, tactical and execution timescales with approved envelopes and global aggregation. Reduces cross-horizon interference; stale budgets, model mismatch and controller oscillation need freshness, hysteresis and coordination. It is a control structure compatible with A or B, not an exclusive deployment choice.

**D. Decentralized multi-agent system:** specialized agents debate and propose policies. Useful for parallel research and heterogeneous evidence; shared failure causes, unbounded conversation, inconsistent state and nonreproducible authority are unacceptable in the capital path. Test against a single capable agent and deterministic workflow on task quality, cost, latency and error severity.

**E. Single universal financial agent:** low initial conceptual overhead but a large epistemic and authority blast radius; no independent validator, accounting authority, or reliable state machine. Consider only as a research interface that calls protected software, never as the authority kernel.

## 5. Authority and ownership

Authority is an explicit capability tuple: principal, tenant/account, action, instruments/venues, market state, mandate version, model/artifact version, time interval, maximum notional/quantity/collateral, cumulative budget, and policy epoch. It is minted by an authorized governance function and checked at every consequential boundary. Source text, an agent's self-description, consensus among models, or high autonomy in another dimension cannot mint authority.

**Propose** creates a nonbinding immutable candidate. **Approve** attests that a named candidate fits an existing mandate and resources are reserved; it does not expand the mandate. **Reject** returns typed reasons and cannot be bypassed by rephrasing. **Execute** implements only a matching unexpired approved envelope through an authenticated adapter. **Observe** records evidence without rewriting external facts. **Reconcile** compares internal journals to independent venue/custodian/settlement evidence, posts authorized corrections with provenance, and escalates mismatches. **Promote/demote** changes a capability-specific permission envelope under a separate governance process. Withdrawal, custody, secrets, and arbitrary code execution are separate capabilities, not side effects of execution authority.

The research actor may propose but never approve its own deployment. Portfolio allocation may propose a capital plan but cannot override independent risk or treasury guards. Risk may veto and apply preauthorized risk-reduction actions but cannot increase a mandate or direct unrestricted investments. Execution cannot invent an investment intent. Reconciliation may observe and quarantine mismatches; corrections must preserve audit history and designated approval limits. Every boundary names one owner; duplicate informal ownership is a defect.

## 6. Financial state and invariants

Maintain an append-only authoritative journal with deterministic projections for cash, positions, liabilities, orders, reservations and sleeve attribution. A single authoritative journal may be replicated for availability; only fenced writers may mutate a given financial resource. Market marks and risk estimates are versioned derived views, not accounting facts. A physical account shared by sleeves requires attribution rules; synthetic internal netting does not prove a venue fill or change legal settlement.

Core invariants:

1. No external financial command without valid scope, approved exact intent, current mandatory guards and a committed reservation.
2. Approval and reservation are atomic or a serialized workflow cannot expose approved execution without reserved resources.
3. Available settled cash/inventory/collateral minus protected reserves and live commitments remains nonnegative under explicitly stated reservation assumptions; leverage uses a separate approved margin model and stress buffers.
4. At-least-once delivery must produce at-most-once economic command intent, using durable idempotency records, venue identifiers and reconciliation. Exactly-once external effects are not assumed.
5. Timeout, disconnect, cancel request and expired local intent are not proof that an external order disappeared. Unknown orders retain worst-case exposure and reservations until externally resolved.
6. Partial fills and corrections cannot be discarded to make a local invariant appear satisfied. Account truth updates first; exceptions suspend new risk and trigger recovery.
7. Revoking a policy epoch blocks unsent risk-increasing commands; in-flight effects remain possible and must be reconciled. A kill switch has multiple scoped actions rather than an unrealistic promise of instantaneous zero positions.
8. Global exposure constraints cover existing positions, open orders, conditional obligations, correlated/hedged exposures and conservative stress. Net order cancellation cannot erase gross sleeve obligations or attribution.
9. Reconciliation failure, stale mandatory evidence, unknown schema versions and invalid units fail closed for new risk. Observation and scoped cancellation/reduction remain available when authorized and operationally valid.
10. Every funded permission increase requires independent scientific and operational evidence for that capability and scope; demotion can be automatic and local without erasing accounting obligations.

## 7. Contract design

Every financial envelope includes schema name/version, event and correlation IDs, causation, authenticated issuer, creation and knowledge timestamps, expiry, tenant/account, mandate/policy references, artifact hashes, typed currency/quantity/price, and immutable payload hash. Separate commands, factual events, proposals and decisions. Commands identify a designated owner and expected state version; events preserve occurrence and observation times. Use decimals or scaled integers with explicit rounding; no untagged floats for capital. Avoid optional fields that blur research simulation with live authority.

Key contracts: InstrumentDefinition, EvidenceObservation, InvestmentThesis, ExperimentProtocol, EvaluationAttestation, ModelPromotion, OpportunityProposal, PortfolioTarget, CapitalReservation, RiskDecision, ExecutionPermit, OrderCommand, VenueExecutionEvent, ReconciliationFinding, CapabilityGrant, CapabilityRevocation, and IncidentState. Unknown critical fields or unsupported major versions are rejected; additive metadata can be tolerated only under a declared compatibility policy. Replay never blindly reissues venue commands.

## 8. Multidimensional autonomy

Track the nine requested levels separately for monitoring, discovery, research, strategy selection, portfolio construction, capital allocation, execution, position management, risk monitoring, adaptation, diagnosis and reporting. Level 1 is manual assistance; 2 automated intelligence; 3 autonomous research/discovery; 4 autonomous proposals; 5 simulation/paper; 6 independent shadow verification; 7 individually human-authorized bounded financial execution; 8 conditional execution under explicit mandates; 9 multi-strategy/multi-market autonomy under continuous independent governance.

The levels are labels for evidence and allowed action, not a scalar safety score. Some capabilities do not themselves spend capital at any level. A research system may have advanced independent task selection while execution remains disabled; a deterministic execution service may operate under a tightly bounded mandate while research stays manual. Model adaptation, risk overrides, settlement movements, leverage, shorting, derivatives, new venues and new instruments need their own scopes and promotion evidence. At level 9 the system still cannot self-expand authority or waive independent governance.

Promotion requires version-specific evidence and explicit approval against a registered envelope. Demotion reacts to evidence decay, drift, model changes, stale data, reconciliation breaks, guard failures, incidents or revoked mandates. Demoting trading does not disable accounting, observation or necessary authorized incident response. Reinstatement must resolve root cause and revalidate the changed scope; a recovered process does not automatically recover its previous authority.

## 9. Research/evaluation/promotion independence

Separate process identities, storage permissions, data visibility, and decision rights—not merely prompt labels. Researchers access development data and public evidence. Evaluators own protected confirmation data and locked protocols. Promotion authorities verify scientific attestations plus operational demonstrations, financial and legal access, and human delegations. Research results are candidate artifacts; deployment artifacts are content addressed; any modification invalidates the previous attestation unless explicitly within a validated adaptation envelope. Independent reviewers must be able to reproduce failures and veto promotion.

## 10. Bounded experiment and interpretation

Design a synthetic, deterministic, integer-currency state machine comparing naive concurrent admission with atomic reservations, immutable approvals, scoped execution, conflict arbitration and reconciliation. Freeze protocol, configurations, adversarial cases and success criteria before execution. Include duplicate requests, stale grants, simultaneous oversubscription, contradictory sleeve targets, delayed fills after cancel, unknown orders, unauthorized self-promotion, altered payloads and kill-switch races. The experiment can falsify an invariant in the modeled state machine; it cannot establish profitability, prove distributed production correctness or confer financial authority.

## 11. Unresolved assumptions to investigate

The target deployment scale, jurisdiction, capital, operators, supported venues, data rights, latency needs, and access constraints are unknown. Therefore no concrete staffing, cost, profitable strategy, jurisdictional permission, or immediate project readiness is asserted. Architecture decisions will use measurable break-even criteria for service extraction and agentic delegation. The broad ambition remains feasible as a sequence of capability-specific programs; the feasibility of autonomous profitable multi-market trading remains empirical and scope dependent.
