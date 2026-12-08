# H. System and multi-agent architecture alternatives

![Proposed responsibility and evidence flow. Promotion evidence is an input to owner/governance decisions, never an automatic grant. Current project authority remains separate.](figures/financial-architecture.png)

**Artifact location.** The preserved specialist section refers to files under `agents/03-architecture/` unless a different path is written explicitly.

**Independent review qualification.** The atomic coordination result reproduces. Malformed-fill processing and incomplete replay invalidate production-kernel and complete-recovery claims for the isolated authority prototype. The architecture remains a design proposal. See [independent review amendments](N-independent-review-amendments.md).

This chapter preserves the specialist synthesis from `agents/03-architecture/report.md`. The specialist handoff is a historical snapshot; the final central cross-review register records subsequent challenges and qualifications. Proposed contracts and maturity levels do not change existing project authority or promotion policies.


## Principal conclusion

The most ambitious defensible target is a **financial decision platform with a small deterministic authority and accounting core, hierarchical portfolio controllers, product-specific execution, and a broad autonomous research layer**. Intelligence can be distributed; authority over the same scarce capital cannot be informally distributed. Every proposal must cross a typed, authenticated, versioned admission boundary before any external financial action.

A modular monolith, event-driven execution, hierarchical control and research agents are compatible choices at different architectural levels. The target should combine them deliberately. There is no reason to create a treasury agent, accounting agent, risk agent and execution agent merely because those responsibilities have human job titles. Deterministic modules, financial models, optimizers and state machines are better owners of many of those responsibilities. Agents are valuable when the work involves uncertain research paths, diverse evidence, bounded tool use and independent questions.

The independent baseline was frozen at `2026-12-08T16:54:36.779647+00:00`, SHA256 `468e96334ac9498e4a21f8684b8b4b09eb40d5b744baf72ed2ab3e1bc4b8b0af`, before repository/prior-report inspection. The baseline is unchanged. The source register distinguishes authoritative specifications, maintainer/vendor accounts, research studies and local synthetic evidence. Project reconciliation was subsequently authorized and is recorded separately in `project-reconciliation.md`.

## 1. What the whole system should accomplish

The financial decision unit is a proposed change to an economic exposure, resource allocation, research task or monitoring policy. A good system can explain why an opportunity deserves attention, what assumptions justify it, how much capital and liquidity it consumes, which alternative it displaces, what could invalidate it, what action is feasible, and when abstention dominates.

The baseline defines twelve connected capability families: mandates and identity; data and knowledge; eligibility; investment intelligence; opportunity discovery; research; independent evaluation and promotion; portfolio and capital coordination; strategy adaptation; execution and position management; independent risk/treasury/reconciliation; operations and explanation. This extends beyond price forecasting and order submission to liabilities, emergency liquidity, financing, settlement, tax context, instrument lifecycle, evidence quality and human accountability.

Unify interfaces and accounting identities while preserving product semantics. Equity valuation, a stablecoin redemption thesis, bond duration, a perpetual funding trade and a speculative token exit problem can share provenance and decision envelopes. They cannot safely share one undifferentiated price-series model, one notional calculation, one collateral rule or one investment horizon. A new asset can enter a research universe before its venue, lifecycle and legal access are eligible for execution.

Seven time axes must remain separate: observation frequency, feature lookback, prediction horizon, decision cadence, execution duration, holding period and rebalancing cadence. A long-term investment may use second-level execution observations without changing its multi-year thesis. A short-term tactical sell may reduce a tactical sleeve without liquidating a protected long-term holding. Shared capital requires explicit sleeve attribution, competing target arbitration and aggregation of both current and contingent exposure.

## 2. Logical blueprint and data/decision flows

```mermaid
flowchart TD
    S["Market and account sources"] --> D["Versioned evidence and instruments"]
    D --> R["Research and investment analysis"]
    R --> P["Typed decision proposals"]
    R --> E["Independent evaluation"]
    E --> G["Promotion governance"]
    G --> M["Approved mandates and capabilities"]
    M --> C["Strategic and tactical controllers"]
    P --> C
    C --> A["Portfolio arbitration"]
    D --> K["Independent risk and treasury"]
    A --> I["Admission and reservations"]
    K --> I
    M --> I
    I --> J["Authoritative journal and outbox"]
    J --> X["Bounded execution adapters"]
    X --> V["Venues and custodians"]
    V --> O["Independent observations"]
    O --> Q["Reconciliation and incidents"]
    Q --> J
    Q --> K
    Q --> C
```

The diagram shows logical responsibilities, not nineteen mandatory services. A transactional kernel may own mandate references, resource reservations, the financial journal and approved outbox in one process/database. Research and externally exposed adapters deserve process/identity isolation. Market-data and analytics consumers can be asynchronous. Financial admission cannot rely on eventually consistent available-cash caches.

### Evidence plane

Keep raw source observations separate from derived facts, interpretations and recommendations. Preserve event time, when the system could know the fact, effective interval, historical vintage, identity, units, licensing and confidence. Documents, news, tool outputs and other agents' messages are untrusted evidence. They cannot alter tool permissions, authorize capital, create a mandate or weaken an evaluator's protocol.

### Financial control plane

Mandates define objectives and boundaries. A strategic controller allocates protected reserves and broad risk budgets; tactical controllers propose changes inside them; a portfolio arbiter combines and resolves targets; independent risk and treasury checks assess current obligations; the admission kernel atomically binds the accepted decision to resource commitments and a bounded execution permit.

Global constraints should include issuer, currency, counterparty, factor, liquidity, gross and net exposure, leverage, margin, settlement and conditional obligations. Independent acceptance of each strategy proposal does not imply the aggregate is acceptable. A hedge is classified by its portfolio purpose; it is not automatically removed by a strategy that sees an unwanted standalone position.

### Execution and truth plane

An executor may choose child order timing, size and route only within the approved envelope. A market-making or low-latency execution policy needs a deterministic, preauthorized envelope and a locally enforceable risk path; an LLM conversation is not an appropriate owner of a latency-critical guard.

The journal is the authoritative internal financial history. Venue, broker, custodian and settlement statements are independent external facts against which it must reconcile. There is no globally atomic transaction spanning all counterparties. Maintain uncertainty explicitly, retain commitments for ambiguous outcomes, record corrections rather than rewriting history, and provide scoped incident controls.

NIST's distinction between policy decision and enforcement supports this boundary without supplying financial semantics. US market-access controls and EU algorithmic-trading requirements provide institutional precedents for independent limits, authorized access, attribution and emergency cancellation. Their legal applicability depends on the operator and venue; this report does not determine it. [ARCH-S01](https://csrc.nist.gov/pubs/sp/800/207/final) [ARCH-S02](https://www.sec.gov/files/rules/final/2010/34-63241-secg.htm) [ARCH-S03](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32017R0589)

## 3. Architecture alternatives and maintenance economics

| Alternative | Appropriate use | Principal failure modes | Engineering/operating economics | Decision |
|---|---|---|---|---|
| **Modular monolith with protected execution boundary** | Small/medium deployments; cohesive journal/reservation ownership; research services isolated | Shared process failure, poor module discipline, database contention, release coupling | Lowest distributed coordination burden; strong local transactions; easier replay and incident reconstruction. Still requires serious separation of privileges | Preferred initial deployment form for the authority kernel; enforce modules and contracts |
| **Event-driven services** | Independent venue geography, high ingestion volume, distinct security domains, separate operator ownership or SLOs | Reordering, duplicates, partial failures, stale caches, schema skew, split-brain writers, backpressure and retry storms | Independent scaling/availability can help; adds brokers, tracing, deploy coordination, state migration, on-call and cross-service incident cost | Extract services only for a measured boundary-specific benefit |
| **Hierarchical strategic/tactical/execution controllers** | Multiple horizons and mandates sharing capital | Stale envelopes, oscillation, inconsistent objectives, hidden constraints, local optimization harming global liquidity | More policy design and stress testing; clearer decision ownership and lower cross-horizon interference. Compatible with either deployment form above | Preferred logical control structure; compare against static sleeves and simple constrained allocation |
| **Orchestrator with specialist research agents** | Parallel literature/company/protocol analysis, evidence exploration and bounded experiment planning | Shared-model errors, duplicated effort, missing context, incorrect verification, runaway tool use, ungrounded consensus | Useful when information or independent paths exceed one context; expensive when workers repeatedly consume shared state | Permit in the research plane subject to task evaluation and resource budgets |
| **Decentralized agents sharing one financial account** | A simulation research hypothesis; perhaps agents owning truly isolated budgets | Double commitments, conflicting intent, inconsistent account state, agent collusion/error propagation, unclear veto and recovery ownership | Coordination and audit cost grow rapidly; financial risk remains even if individual agents are capable | Reject shared-account mutation without a central deterministic admission authority |
| **One universal agent owning research, risk, execution and accounting** | Human-facing research interface calling protected services | Self-approval, goal conflict, unverifiable state, unbounded privileges, inability to audit internal intent | Appears cheap initially but concentrates epistemic and operational failure; external guards are still necessary | Reject as the capital authority; retain only a bounded interface role |

Service boundaries, controller hierarchy and agent count are separate axes. A monolith can run hierarchical policies; event-driven modules need not be agents; agents can run asynchronously without financial permissions. A separate service is justified when its fault/security/scale/latency/ownership requirement exceeds the cost of distributed consistency and operations. Splitting a capital invariant across services before specifying its serialization owner is an architectural regression.

An economic evaluation should count incremental after-cost financial benefit, reductions in expected operational losses, operator time saved, data and compute, model/tool usage, integration, incident response and ongoing maintenance. For a pure incremental-return justification, a simple break-even relation is `required capital = annual incremental fixed cost / credible incremental net return`. Illustratively, a hypothetical $30,000 annual increment requires $15 million of capital to break even at 20 basis points of incremental annual return. Neither input is an estimate for this project, and the relation excludes uncertainty and other benefits. It demonstrates why small-capital systems may obtain greater value from trustworthy analysis, cost reduction and operational control than a large always-on agent fleet.

Current primary evidence supports testing agentic delegation rather than assuming it. Anthropic reports practical gains for parallel research alongside high token cost and difficulty with tightly interdependent tasks; its internal comparisons do not establish equal-cost superiority or financial returns. MAST identifies system-design, inter-agent and verification failures across general-agent benchmarks; those failure rates are not production finance rates. [ARCH-S09](https://www.anthropic.com/research/multi-agent-research-system) [ARCH-S14](https://arxiv.org/abs/2503.13657)

A 2026 preprint on 300 synthetic credit memos found a narrow three-call division of review could improve some defect detection while adding false alarms, with only small balanced-accuracy changes and roughly 2.2–2.4 times the tokens of one call. It had no trading, tools or interacting agents. The relevant design lesson is to measure misses, false alarms, cost and prompt sensitivity separately, using strong single-agent and repeated-sampling baselines. [ARCH-S10](https://arxiv.org/abs/2610.27488)

## 4. Explicit authority and executable guard ownership

| Responsibility | Propose | Approve | Reject / veto | Execute financial action | Observe | Reconcile |
|---|---|---|---|---|---|---|
| Human/mandate governance | Objectives and permission changes | Mandates, limits and grants | Revoke/deny scope | Only separately delegated operator actions | All authorized evidence | Review material exceptions |
| Research / investment analysis | Theses, strategies and economic targets | No financial/self-deployment approval | Withdraw own proposal; flag uncertainty | None | Authorized public/development evidence | Compare research outcomes, not account corrections |
| Independent evaluator | Validation findings | Scientific attestation only | Veto scientific promotion | None | Protected evaluation inputs | Reproduce experimental evidence |
| Promotion authority | Promotion/demotion plan | Capability/artifact-specific grants within owner authorization | Deny or demote | No order transport | Evidence and governance state | Governance/evidence consistency |
| Portfolio allocator | Global targets, sleeve budgets and intents | Allocation policy decisions inside mandate; still subject to admission | Reject conflicting/infeasible proposals | None directly | Positions, obligations and approved evidence | Attribution analysis |
| Risk engine | Hedges or protective actions | Risk predicates only | Independent admission veto and scoped hold | Only separately preauthorized protective path | All relevant exposure and quality evidence | Risk-view discrepancies |
| Treasury | Liquidity, collateral and reserve plans | Treasury predicates / authorized resource policy | Veto unavailable liquidity or reserve breach | Transfers/borrowing require separate capabilities | Cash, liabilities, settlement and venue health | Treasury statements and obligations |
| Admission/reservation kernel | No investment thesis | Bind exact intent, guard evidence, authority and atomic resources | Fail closed on any mandatory unknown/denial | Emits bounded approved outbox, not arbitrary decisions | Current authoritative state | Apply authorized corrections through journal |
| Execution adapter | Child implementation choices inside envelope | No broader permission | Reject invalid or stale permit/venue condition | Exact approved scope only | Authenticated venue messages | Report order/command facts; cannot silently invent account truth |
| Observer | Evidence | None | Flag untrustworthy source | None | External facts, including inconvenient ones | Supply independent records |
| Reconciler | Corrections and incident actions | Only preauthorized adjustment scope; material corrections separately approved | Quarantine scope and block new risk | No discretionary trade | Internal and external financial records | Primary reconciliation owner |
| Operations/security | Diagnosis and recovery | Only its own operational scope | Disable compromised/unhealthy boundary | No implicit trading/custody authority | Health and identity evidence | State recovery with accounting owner |

Each guard needs an executable owner and failure policy:

| Guard | Enforcement owner | Inputs | Failure behavior |
|---|---|---|---|
| Identity, scope, epoch and expiry | Protected admission + adapter boundary | Authenticated principal, grant, current epoch, trusted clock | Reject new action; keep observation/authorized cancellation available |
| Instrument and venue eligibility | Instrument registry + admission | Product rules, legal/access evidence, supported lifecycle, licensing | Research-only or disabled scope |
| Capital, inventory, margin and protected reserves | Transactional resource owner | Journal, conservative pending obligations, verified balances | Atomic rejection; no partial unreserved approval |
| Global portfolio and factor constraints | Independent risk + commit-time admission | Positions, all open commitments, current risk model/bounds | Hold or reduce only through independently approved response |
| Price, size, fee, child and cumulative bounds | Execution boundary | Exact immutable permit and remaining resource budget | Reject invalid child/replacement; preserve parent commitment |
| Data/evidence freshness and model version | Admission + model registry | Known-at snapshots, quality status, artifact hash | Abstain/new-risk hold; no guessing missing mandatory values |
| Unknown orders and reconciliation | Reconciliation owner + admission | Source coverage, order/trade IDs, balance/position snapshots | Retain conservative commitments and quarantine affected scope |
| Research data/trial budget and promotion | Sandbox scheduler + independent evaluator/governance | Locked protocol, access policy, all trials, protected holdout | Stop task, invalidate contaminated evidence, deny promotion |

No learned policy owns accounting, authentication, capability minting, custody, permission expansion, or the final enforcement of hard financial constraints. Models can estimate risk; independent software must enforce the approved limits against named inputs and known uncertainty. An `ALLOW` result from a pure function is not authenticated capital authority.

## 5. Contracts, state and cross-horizon conflict resolution

The complete contract catalog is in `contracts.md`; representative typed declarations are in `contract-sketches.ts`. Contracts distinguish proposals, financial intents, guard decisions, reservations, permits, commands, observations, reconciliation findings, scientific attestations and governance grants. Common provenance does not collapse their distinct powers.

For conflicting horizons, arbitrate target holdings and resource envelopes rather than majority-voting on BUY/SELL words. Five units owned by a long sleeve and two by a tactical sleeve can become five and zero after a tactical exit; a global sell-all interpretation is wrong. Netting across sleeves is possible only after compatible mandates, tax/lot rules, attribution, gross exposure and settlement obligations are checked. Internal economic attribution does not pretend an external fill occurred.

An atomic financial commit must record the decision, reservation and outbox together. Expensive risk calculations can precede it but must bind to current state/version and freshness bounds. Stable command identity plus adapter-specific retry policy and reconciliation is safer than an assumed exactly-once effect. Database serialization cannot extend over venue APIs. [ARCH-S07](https://www.postgresql.org/docs/18/mvcc-serialization-failure-handling.html) [ARCH-S08](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)

Cancel-pending, unknown, locally expired and externally canceled are different states. A cancellation request or local timeout does not release exposure. FIX's documented order scenarios support preserving fills during cancellation and replacement; product/venue adapters must still specify their own exact behavior. [ARCH-S04](https://www.fixtrading.org/wp-content/uploads/download-manager-files/FIX-Latest-as-of-EP284-Order-State-Changes.pdf)

## 6. Autonomy without self-authorized capital

`autonomy-model.md` supplies the full nine-level × twelve-dimension matrix, common level prerequisites and evidence, permitted/prohibited actions, limits, monitoring, human duties, failure recovery, promotion and demotion. It also names capability-specific promotion owners and demotion/reinstatement triggers. This should coexist with an evidence-state model: implementation, scientific validation, operational integration, host certification and owner authorization are distinct facts.

Independent research, evaluation and promotion should use separate identities, data access, artifact hashes and decision rights. Merely asking another copy of a model to approve the first model does not provide independence. Conversely, organizational separation alone does not ensure review quality. Qualified challenge, locked criteria, protected confirmation data, complete failed trials and authority to veto remain essential.

The current US interagency guidance is SR26-2 (April 2026), which superseded SR11-7. It emphasizes risk-based validation and effective challenge but expressly excludes generative and agentic AI models, and its validation discussion does not prescribe one organizational structure. The agent separation proposed here comes from the investigation brief and architectural risk reasoning; it must not be presented as a requirement imposed by that guidance. [ARCH-S13](https://www.federalreserve.gov/frrs/guidance/supervisory-guidance-on-model-risk-management.htm)

## 7. Frozen synthetic experiment: what was demonstrated

ARCH-EXP-01 froze protocol and configuration before execution and then froze implementation. It compared naive snapshot-check admission with atomic resource admission, and exercised authority, duplicate commands, payload alteration, expiry, self-promotion, stale evidence, cross-horizon ownership, aggregate exposure, cancel races, unknown outcomes, unexpected fills, kill races, duplicate fill identities, replay and deterministic arbitration.

| Measure | Observed result |
|---|---:|
| Valid two-request admission schedules enumerated | 6 |
| Naive oversubscription schedules | 4 |
| Guarded oversubscription schedules | 0 |
| Fixed adversarial cases passed | 17 / 17 |
| Random seeds and attempted transitions | 50; 5,000 |
| Randomized modeled invariant failures | 0 |
| Synthetic command emissions / unique fills | 145 / 135 |

The most consequential negative result is the limit of local invariants. Injecting an unexplained twelve-unit fill into an account with 10,000 cash at 1,000 per unit produces cash of −2,000. The modeled guard correctly records the external fact, raises an exception and blocks new risk. It cannot retroactively prevent external account activity. A purported invariant that refuses to record this fill would make the financial record false.

This is an in-memory integer spot model with no fees, market motion, settlement lag, derivatives, real authentication, durable database or venue transport. The same agent wrote model and oracle. Independent challenge is required and has been assigned by the root investigator. Passing these cases demonstrates a bounded mechanism, not production correctness, failure probability, investment profitability or authorization. The immutable first-run record is `experiment/run-0001.json`.

## 8. Build, adopt, integrate and deliberately avoid

Build or adapt the domain-specific authority/reservation/mandate contracts and the cross-horizon attribution rules. Adopt standard envelopes and established financial lifecycle semantics where they fit. Integrate external engines only through exact versioned conformance boundaries, preserving independent authority.

NautilusTrader's documentation is a useful architectural example of separate risk, execution and portfolio ownership. Its current execution policy page also documents important limits: no universal exactly-once delivery, uncertain outcomes, incomplete-history limitations, and enqueue-before-send behavior that does not wait for durable storage. These are reasons for explicit integration contracts and independent durability gates, not reasons to assume the engine supplies the entire financial control system. [ARCH-S11](https://nautilustrader.io/docs/latest/concepts/architecture/) [ARCH-S12](https://nautilustrader.io/docs/latest/concepts/execution/policies/)

The practical development sequence is: preserve exact financial boundaries and evidence identities; formalize the contract/authority map; expand investment-thesis and market/product semantics in read-only research; exercise portfolio conflicts and reservations in paper operation; independently verify prospective shadow decisions; only then consider a separately authorized narrow financial capability. An advanced research-and-investment intelligence product remains valuable even if no strategy earns permission for funded execution.

The long-term ambition is coherent: a platform that coordinates research, investment decisions, portfolio construction, capital use and execution under explicit mandates. Its limits should be empirical and economic. The ability to discover a strategy, the ability to simulate it, the ability to execute it reliably and the authority to commit funds must remain separately demonstrable.

## Navigation

- `independent-baseline.md`, `baseline-freeze.json` — immutable first-principles target.
- `autonomy-model.md` — all nine levels across twelve capabilities, including independent promotion/demotion.
- `contracts.md`, `contract-sketches.ts` — interface catalog, typed sketches and lifecycle diagram.
- `experiment/` — preregistration, freezes, code and immutable first run.
- `project-reconciliation.md`, `project-evidence.json` — later read-only project assessment, separate from the independent baseline.
- `recommendations.json` — all seventeen required recommendation fields.
- `sources.json`, `research-notes.md`, `negative-findings.md`, `open-questions.md`, `progress.md` — evidence and recovery records.
