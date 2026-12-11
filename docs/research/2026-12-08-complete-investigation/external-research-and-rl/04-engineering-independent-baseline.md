# G2 engineering independent baseline — frozen before repository inspection

Freeze date: 2026-12-08 (session date). Scope: data/architecture/platform integration and engineering economics. The project implementation and earlier audit artifacts have not been opened at this point. This is a deliberately falsifiable outside-in assessment, not a finding about TradingGYM.

## 1. Problem worth solving

The most defensible product objective is to let a small research team determine what its data supports, reproduce a decision using only information available then, compare methods under a common execution/accounting contract, and prevent experimental evidence from silently becoming operational authority. A general-purpose trading platform is only one possible implementation. A rigorous research evidence workbench or adapter-based decision-support product may have greater value and lower maintenance cost.

The scarce resource is trustworthy evidence under realistic constraints, not model variety. The first design should make it cheap to invalidate attractive but flawed results, identify missing data, and stop work that cannot affect a decision. A system that makes an honest negative result easy is preferable to one that makes an impressive equity curve easy.

## 2. First-principles capability model

1. **Domain identity.** Instruments are identified by venue, market, native symbol, asset and quote identities, lifecycle validity, and metadata version. Asset balances distinguish currency, denomination, scale and free/reserved state. Prices and quantities preserve exchange increments. A human display unit must never silently become a storage unit.
2. **Temporal information boundary.** Event time is distinct from observation/receipt time, publication time when supplied, processing time, and correction validity. Historical simulation can request a knowledge cutoff and identify which version was actually available then. Unknown availability cannot be promoted to known.
3. **Dataset contract.** Every run identifies immutable input bytes/manifests, schema and calendar/timezone rules, transformations, rights, acquisition path, filtering/adjustment policy, gaps and quality flags. Snapshot identity alone is insufficient to establish point-in-time validity.
4. **Canonical transitions.** A compact execution/accounting state machine owns reservation, submission intent, acknowledgments, partial fills, cancel requests, cancellation acceptance, rejections, fees, reconciliation and recovery. Retry delivery does not duplicate financial effects. Terminal-state labels never replace explicit quantity accounting.
5. **Replaceable execution semantics.** Strategies emit bounded intents. Research simulators, historical replay and external execution adapters implement explicit contracts. Shared code improves consistency but does not establish real-market realism.
6. **Exact financial boundary.** Authoritative ledger changes use exact decimal or scaled-integer values with explicit currency and rounding policies. Float analytics may be derived views. Conformance vectors cover serialization, fee rounding, units and overflow across language boundaries.
7. **Evidence-bound decisions.** An experiment binds data, code, environment, assumptions, seeds, trial family, costs, metrics and failure reasons. A capability label states implemented, tested, demonstrated, operationally available and authorized separately.
8. **Operational recovery.** Durable intents and financial events can be replayed; unexplained positions require reconciliation and block further risk increases. Recovery claims require interruption/fault experiments, not just normal-path logs.
9. **Human understanding.** Interfaces expose data freshness, unknown/missing costs, out-of-sample status and uncertainty before aggregate scores; keyboard, contrast, locale, bidirectional text and numeric formatting are testable. A warning that nobody can understand is not a control.
10. **Proportionate dependency governance.** Code/data/model licenses and deployment rights are explicit; upgrade provenance and rollback are reproducible. Heavy distributed infrastructure requires a measured bottleneck, not an aspirational roadmap.

## 3. Candidate architectures, without presuming the current one

| Alternative | When defensible | Major cost / failure test |
|---|---|---|
| A. Single-language modular monolith, immutable data files and local transactional catalog | One operator or small team; workloads fit one host | Reject if measured throughput, concurrency or recovery requirements cannot be met |
| B. Research workbench over a proven external engine | Team differentiation lies in local data, qualification and explanation | Reject if instrument/venue/settlement semantics require invasive engine forks or rights prohibit deployment |
| C. Thin adapters plus independently testable financial kernel | Multiple languages or engine providers are genuinely necessary | Reject if generated contracts/fixtures cannot prevent divergent money or state semantics |
| D. Federated services/event streaming platform | Multiple teams, independent scaling and clear operational owners | Defer without measured service-level needs, staffing and failure-recovery capacity |
| E. Evidence and decision-support product without funded execution | Data and research can create value before execution quality is known | Prefer when the funded trading business case remains unproven |

Default hypothesis: A or B with a small shared financial contract is better for a small project than C or D. This is a resource-dependent hypothesis, not a universal rule. A foreign-language numerical or simulator dependency can remain behind a stable process boundary rather than forcing a rewrite.

## 4. What to borrow, build, and avoid

Build the minimal local domain contract, evidence/admission policy, rights registry and adapters for genuinely underserved venues. Compare established engines for accounting/event models, research tools for experiment tracking, and specialist solvers for optimization. Do not build a solver, exchange connector, model registry, distributed scheduler or time-series database merely to make the architecture look complete.

Use small standard representations first: versioned JSON/columnar manifests and transactional metadata may satisfy provenance needs before a lakehouse or feature store is justified. Adopt an interoperability vocabulary before adopting a server. Immutable identifiers do not remove a need for semantic validation. Event sourcing does not itself solve partial network failures, venue reconciliation, duplicate messages, corrupted events or inappropriate retention.

For one-person operational scope, prefer explicit ownership and a recoverable local process. Distribution transfers correctness into clocks, retries, deployment and availability. Services are justified only after a bounded process cannot satisfy a real requirement.

## 5. Initial external evidence anchors and limits

- ENG-001, NautilusTrader official concepts overview, retrieved 2026-12-08: explicit domain value types, data/execution/accounting boundaries and replay concepts provide an inspectable comparator. Read depth at freeze: search extract; no source or performance verification.
- ENG-002, FIX Trading Community order state changes, November 2023 EP284: state matrices include fills during cancellation and replacement. This motivates lifecycle tests, not automatic FIX protocol adoption. Read depth: official PDF search extract.
- ENG-003, Apache Iceberg official reliability documentation: immutable snapshots and atomic metadata commits exemplify dataset versioning. Historical knowledge availability and licensing remain application responsibilities. Read depth: official documentation extract; no benchmark.
- ENG-004, OpenLineage official facets specification: extensible run/job/input/output metadata and immutable schema pointers provide an interoperability vocabulary. Read depth: official specification extract; no implementation validation.

These sources are project/standards-author descriptions, not independent evidence that a package is superior. Their suitability, licensing and current code must be checked after freeze. No empirical performance claim is made here.

## 6. Claims that must be defeated before adoption

- “More advanced models require a more advanced platform”: demonstrate a task-level gain against the simple baseline first.
- “One code path guarantees research/production parity”: compare clocks, adapters, data ordering, fills, fees and reconciliation assumptions.
- “Immutable snapshots prevent look-ahead”: show available-at filtering of a correction that arrived after a decision.
- “Idempotent API requests prevent duplicate financial effects”: include repeated messages, ambiguous submissions and restarts.
- “A green dashboard means readiness”: trace each label to evidence, scope, expiry and authority.
- “A mature framework solves our exchange”: run local instrument, denomination, fee and cancel/fill conformance vectors.
- “A dormant repository is abandoned”: require explicit archive/deprecation/maintainer statements or qualify maintenance as unknown.

## 7. Pre-registered isolated experiment

Hypothesis H-ENG-1: an explicit knowledge-time data contract and replay identity rule prevent demonstrable errors missed by a latest-row/event-time selector and non-idempotent reducer.

Fixture: synthetic bars with late publication and revised observations; explicit as-of decision cutoffs; synthetic order events including duplicated fill delivery, cancel/fill crossing, restart replay and mixed denomination fixtures. All amounts use a documented integer unit. No real market performance or product production code is executed.

Comparators: (A) simple latest-row filtering by event time, non-deduplicating event fold; (B) knowledge-aware version selection, stable event identity and exact ledger fold. Add an deliberately underspecified ID-only deduplication variant if it reveals a concrete limitation.

Primary metrics: unavailable-future observations consumed, exact cash/reservation/inventory conservation, duplicate financial effects, replay state equality, conflicting IDs detected. Secondary metrics: schema/fixture size and implementation complexity. Timing is descriptive only and not a platform benchmark.

Acceptance: corrected versions are absent before availability and present afterward; repeated byte-identical events have no extra effect; same identity/different payload is rejected; interruption/replay gives the same state and digest; reserved plus free balances reconcile at all allowed lifecycle transitions; unknown or mixed units are rejected unless explicit conversion is supplied. Stop if fixture assumptions cannot be stated or the two implementations merely share the same bug. Report adversarial cases and limits, including no venue fidelity, no concurrency proof, and no profitability implication.

## 8. No-build / contraction tests

1. If direct integration with a maintained engine passes the domain conformance suite with fewer project-owned lines and no critical semantic compromise, do not build a competing engine.
2. If a folder of immutable columnar files plus a manifest meets measured needs, do not introduce a lakehouse, streaming cluster or feature store.
3. If one process meets measured batch latency and recovery objectives, do not split microservices.
4. If exact money can be owned in one core and serialized with integers/decimal strings, retire parallel authoritative arithmetic.
5. If an experiment cannot name a decision changed by its result, do not add it to the roadmap.
6. If local historical execution data is absent, do not treat richer simulation UI or model complexity as evidence of realistic fills.
7. If data usage or distribution rights are unknown, quarantine the dataset for the disputed use; do not infer rights from API access.
8. If no independent negative/adversarial case can fail a claimed control, the claim remains unverified.

## 9. Reconciliation protocol

After freezing this document, inspect the pinned repository and audit artifacts as hypotheses to test. Record preserve/refine/unify/replace/defer dispositions independently. Separate observed code from executed behavior and external descriptions. Score proposals with ordinal estimates, explicit uncertainty and hard safety/scientific gates; do not combine upside with unresolved financial correctness. The baseline file is immutable; later corrections belong in the research report.
