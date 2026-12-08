# G2 — Engineering, data contracts and build/adopt/integrate research

**Conclusion:** preserve TradingGYM's small runtime, local venue knowledge, temporal storage, exact-money boundaries and existing verification gates. The highest-value engineering work is to make the existing contracts explicit at every relevant caller, preserve evidence across tools, and compare a narrowly scoped external engine before deciding whether any substantial subsystem should be replaced. There is no evidence in this review that a whole-platform rewrite, distributed cluster, lakehouse or additional AI layer would improve the project.

This review covers architecture/data engineering, framework selection and integration economics. The subsequent G5 specialist owns deeper security, formal assurance, recovery and human-factor assessment; quantitative and RL specialists own their scientific domains. Those boundaries matter: this is a substantial selected-source review, not a complete independent certification of every component.

## 1. Evidence boundary and independent baseline

The independent assessment was written and frozen **before any repository or prior-audit inspection**:

- File: `04-engineering-independent-baseline.md`.
- SHA-256: `d026d5827781b43a10e59cf79f4083e45c2b741023623b299bc8fb5025a6398f`.
- Local repository pin: `3459570ee606ccaf9a794bd7588503891012242f`.
- The GitHub connector independently returned that same current default-branch SHA, with commit timestamp 2026-12-02T12:04:51Z. No fetch/reset or repository modification was performed.
- Retrieval date for external evidence: **2026-12-08**.
- External comparison: **24 pinned repositories**, including every named general framework and selected data/provenance alternatives.
- Structured register: **10 proposals**, each with the requested **17 assessment fields** and **16 ordinal scoring axes**.
- Executed evidence: **one isolated synthetic contract experiment**, with temporal-selection and event-replay components. No external framework was installed, benchmarked or used to trade.

The source register has full metadata, read depth, pin/date, limitations, conflicts and replication status. API repository activity is an observation, not a maintenance guarantee. Framework README claims and documentation are not measured performance or financial-safety evidence. [ENG-010–033, ENG-090, ENG-100]

### What this review established

| Claim class | Established here | What remains unknown |
|---|---|---|
| Source identity | Local and current remote SHA agree | Installed service/build identity |
| Repository capability | Selected implementations, tests and CI definitions read | Actual result of every gate at this SHA; installed behavior |
| External framework | Metadata, selected docs/source/tests and license terms inspected | End-to-end local compatibility, venue fidelity, latency, throughput, memory, uptime |
| Synthetic contract | Exact expected results reproduced in local Python | Production implementation refinement, database crash consistency, exchange behavior |
| Economics | No credible engineering reason found for indiscriminate expansion | ROI, sustainable edge, operating budget, team capacity, opportunity cost in money |

The prior historical financial audit was read after freezing the baseline. Its distinctions between independent accounts and shared capital, overlapping windows, displayed-capacity assumptions and marked versus settled value remain useful questions. Its underlying market receipts were **not** replayed here, and its dated defects are **not** asserted to be present in current code. The later due-diligence bundle index was read; its full findings were not treated as authority. [ENG-091]

## 2. Outside-in requirements and how the repository changed the assessment

The independent baseline prioritized ten properties: instrument/denomination identity, knowledge-time boundaries, immutable data contracts, canonical lifecycle transitions, replaceable execution semantics, exact money, evidence-bound decisions, recoverability, understandable status, and proportionate dependencies.

Inspection changed the practical recommendation. Many of these foundations already exist:

| Existing strength | Observed evidence | Disposition |
|---|---|---|
| Temporal storage | Immutable candle vintages; `as_of` versus `knowledge_as_of`; collector publication watermark; native receipt times | Preserve; make query intent explicit |
| Honest data provenance | Research observations explicitly label authenticity and rights as unverified | Preserve; extend rights to use-scoped manifests |
| Exact finance | Decimal/scaled-quantity types, Python double-entry accounting, Rust kernel and decimal-string Python binding | Preserve; specify semantic/error contracts |
| Separated authority | Python observation/paper plane and protected Rust custody; funded state documented disarmed | Preserve; never collapse ownership for convenience |
| Independent numerical verification | CVXPY/skfolio oracle test sources and Hypothesis verification group | Preserve; add coverage only for a demonstrated gap |
| Cross-language checks | Rust-kernel CI builds extension and runs suite under `GYM_RUST_KERNEL=1` | Preserve; record actual evidence and range/fallback behavior |
| Small application runtime | Four direct dependencies: aiohttp, cryptography, zstandard, tzdata | Preserve unless a concrete runtime need justifies more |
| Architectural constraints | Tests enforce inward imports and named financial SQL writers | Preserve; reconcile stale documentation |
| Operational engineering | Signed-update, SBOM, audit, synthetic recovery, mutation and browser/axe CI definitions | Preserve; deeper G5 review determines gaps |

These are **source/configuration observations**, not newly executed proof of production readiness. In particular, optional `pytest.importorskip` calls do not imply the oracle tests are omitted in CI: the main Python job explicitly installs the research and verification groups. The separate Rust-kernel job provides a different configuration. [ENG-090]

A clear documentation defect is bounded and actionable: `gym-core/docs/architecture.md` still names owners under `services/experiments/`, while the pinned tree has relevant active forward helpers under `services/forward/` and archived historical runners. Updating an owner map is justified; alleging missing functionality from the obsolete path would be wrong.

## 3. Data contracts: the most valuable immediate refinement

### 3.1 Snapshot identity and historical knowledge are different

A hash answers which bytes were used. It does not answer whether a correction or observation was available at an earlier decision time. Iceberg snapshots illustrate reproducible table states, while its retention specification also shows that historical snapshots and uniquely required files can be expired. Neither property supplies financial publication/receipt semantics. [ENG-003, ENG-030, ENG-058]

TradingGYM already separates closed-bar availability from archived fetch time. In `adapters/candle_reader.py`, an omitted `knowledge_as_of` selects the latest candle projection; a supplied cutoff chooses a retained vintage. The source also exposes both arguments independently. Several forward and trading callers omit the knowledge cutoff. That is a **query-policy ambiguity requiring a caller audit**, not proof of leakage: a genuinely prospective read of current data can be legitimate, and the shadow journal bounds slot admission rather than freely backfilling arbitrary history. [ENG-090]

Use two explicit query policies:

1. **AsKnown(cutoff):** only versions actually available by the stated knowledge time; missing history remains missing.
2. **LatestReconstruction(reason):** a retrospective reconstruction using current retained information, labeled accordingly.

The artifact should bind the policy, decision time, scheduled slot, input snapshot, version identifiers and receipt/publication meanings. A single run-end cutoff is not automatically sufficient for a strategy that claims every historical decision was made with contemporaneous knowledge.

### 3.2 Minimum portable manifest

| Manifest group | Required meaning |
|---|---|
| Identity | Run/trial/dataset IDs; schema version; source code and environment identities |
| Instrument | Venue, native symbol, base/quote identities, denomination and atomic scale; valid metadata interval |
| Clocks | Economic event time, bar close, source publication if known, native receipt/fetch, processing and decision time |
| Versions | Immutable content digests; correction/revision IDs; source segment references; transform identity |
| Query policy | As-known versus reconstruction; cutoff inclusion rule; calendar/timezone; filtering and adjustment |
| Quality | Gaps, duplicates, unknown aggressor, stale observations, closure versus missing capture; propagation policy |
| Rights | Provider/evidence reference; permitted use and distribution scope; expiry/restrictions; verified/unknown status |
| Research | Trial family, configuration, costs, selection role, failed/pruned outcomes, holdout treatment |
| Retention | Which inputs must remain recoverable, who owns retention, and how recovery is demonstrated |

Data access is not evidence of permission for redistribution or model/product use. This review did not determine the legal rights of local exchange data. Preserve explicit unknowns and ask a use-specific rights question before an integration depends on that right.

OpenLineage's run/job/input/output facets offer a useful portable vocabulary, including quality metrics and immutable custom schema pointers. MLflow can display dataset metadata and run comparisons. Neither enforces a truthful complete trial census or proves that the underlying bytes remain available. Adapt the vocabulary into existing manifests before introducing a tracking server. [ENG-004, ENG-025, ENG-031, ENG-044, ENG-057]

## 4. Architecture direction and ownership

### Current selected source view

```mermaid
flowchart TD
    V["Public venue observations"] --> C["Python collector and adapters"]
    C --> M["SQLite market data and raw segments"]
    M --> F["Forward and paper research services"]
    M --> R["Simulation and portfolio replay"]
    R --> P["Python exact paper accounting"]
    F --> E["Research and trial evidence"]
    P --> E
    K["Rust exact kernel"] -. "optional arithmetic binding" .-> R
    O["Protected operator intent"] --> X["Rust executor policy and store"]
    X --> L["Protected funded ledger"]
```

This diagram omits many modules and represents source-level responsibilities. The optional arithmetic binding is not a transfer of custody. Source documentation describes the executor as disarmed/not certified; the diagram is not evidence that an installed funded path is available. [ENG-090]

### Proposed responsibility view

```mermaid
flowchart TD
    D["Versioned observations and rights"] --> Q["Explicit temporal query contract"]
    Q --> N["Native research engine"]
    Q --> A["External research engine adapters"]
    N --> T["Exact transition conformance"]
    A --> T
    T --> E["Canonical evidence envelope"]
    E --> U["Operator evidence and uncertainty views"]
    E --> Z["Optional lineage or experiment export"]
    I["Separate protected intent"] --> X["Rust custody and recovery"]
    X --> L["Authoritative funded ledger"]
```

The proposed change is an interoperability and verification layer around existing owners. There is deliberately no route from a favorable external backtest or model-registry status into execution permission.

### Alternatives

| Direction | Best case | Cost and stopping rule | Assessment |
|---|---|---|---|
| Current modular monolith, clearer contracts | Small team and local operation | Stop extraction when it adds ceremony without reducing semantic duplication | Preferred near-term |
| Workbench over an external engine | Team value lies in local data and evidence | Stop if local rules require invasive forks or fail conformance | Research-only experiment |
| More Rust financial kernel reuse | Demonstrated cross-language or performance issue | Stop if shared implementation removes independent checks or complicates builds without benefit | Selective |
| Services/lakehouse/cluster | Measured concurrency/scale beyond one host; named operators | Stop without a concrete service-level objective and staffing | Defer |
| Evidence/decision-support product | Research useful before an execution business case is established | Must help users make a better supported decision | Strong alternative future |

Keep the functional domain core, adapters and explicit workflow owners. Unifying semantic definitions does not require merging paper and funded ledgers or eliminating deliberately independent oracles. Classify each component as active, frozen reference, archive or experiment before retiring it.

## 5. External project benchmark: what is transferable

The full JSON/CSV matrix records architecture, financial correctness, modeling, extensibility, execution realism, scientific rigor, risk, UX, performance, reliability/maintenance, status, license, pin and read scope. **All performance columns are UNMEASURED.** There is no numeric ranking or claim that one framework produces better returns.

| Family | Candidate | Transferable lesson or bounded use | Principal limit |
|---|---|---|---|
| Execution/replay | NautilusTrader | Shared Rust/Python kernel, fixed-point value types and configurable execution models | Local venue adapter, precision and queue assumptions still need tests |
| Execution/replay | LEAN | Pluggable event-driven models and readable fill/test contracts | Built-in backtests generally assume complete fills; partial fills need customization |
| Connectors/lifecycle | Hummingbot | Controller → executor → connector separation; in-flight order/fill handling | Connector behavior and local semantics unverified; V1 maintenance differs from V2 |
| Bot/research | Freqtrade | Truncated-run lookahead diagnostics and explicit caveats | Only exercised signals are checked; false positives/negatives remain |
| Historical reference | Zipline / Reloaded | Event-driven replay and per-bar volume budgeting | Original compatibility burden; Reloaded redirects new features toward another project |
| Historical reference | Backtrader | Readable feed/strategy/broker concepts | Current compatibility and maintenance responsiveness not established |
| Batch exploration | vectorbt | Composable array experiments and analysis | No execution realism/performance replication; Commons Clause matters |
| Quant ML | Qlib | Data/workflow/recorder boundaries; explicit restricted-load migration | Research artifacts need a trusted boundary; no custody authority |
| RL education | FinRL | Classic educational pipeline and explicit newer-framework transition | Not a production-readiness guarantee; detailed RL review separate |
| Valuation | QuantLib | Independent instrument valuation when relevant | No current derivative requirement established |
| Portfolio | PyPortfolioOpt, Riskfolio-Lib, skfolio | Candidate optimizer/estimator oracles | Continuous weights need executable exact feasibility |
| Optimization | CVXPY | Independent objective/constraint formulation and solver comparison | Modeling layer, not a solver or financial guarantee |
| Uncertainty | PyMC | Named Bayesian/calibration experiment | More complex inference needs a simple baseline and calibration evidence |
| Research governance | MLflow, Optuna | Run comparison and trial/search metadata | A registry/search tool does not prevent selective reporting |
| Compute | Ray | Task/actor scaling when one-host limits matter | No measured bottleneck; no exactly-once monetary guarantee |
| Data | DuckDB, DVC | Read-only analytical exports and portable file identity | Keep transactional ownership and retained source evidence |
| Data | Iceberg, lakeFS | Snapshot/branch/retention concepts | Current scale need not justify a catalog/control-plane service |
| Provenance | OpenLineage | Standard metadata vocabulary | Truthfulness and completeness remain application obligations |

### Selected source findings that change decisions

**LEAN:** source and tests corroborate the complete-fill baseline. Therefore adopting LEAN does not, by itself, solve thin-book partial fills. Its explicit model seam is useful for a matched comparator. [ENG-010, ENG-040]

**NautilusTrader:** current code/documentation exposes exact constructors and fixed-point storage, but the inspected Money interface also permits operations involving floating-point values. The local adapter still needs a strict monetary boundary. Official trade-execution docs explicitly state queue/hidden-order limitations and optimistic behavior when aggressor side is unknown. That transparency is valuable; it is not evidence that local fills are realistic. [ENG-011, ENG-042, ENG-059]

**Hummingbot:** selected source/test reads show Decimal amounts, fill identities, serialized order state and lifecycle handling. The Foundation explicitly no longer actively maintains V1 templates while community work may continue. Borrow the modular lifecycle lesson; do not copy a template merely because it remains shipped. [ENG-012, ENG-043]

**Freqtrade:** the lookahead implementation compares truncated/sliced results, and documentation describes untriggered-signal and pairlist/limit-order limitations. Adapt it as one falsification technique, not a certificate. [ENG-013, ENG-041]

**Qlib:** the pinned README and recorder source document a restricted artifact-loading default and migration implications. This is a concrete reminder to evaluate saved-model compatibility and unsafe deserialization when integrating research tools. No vulnerability exploitation was attempted. [ENG-014]

**Numerical libraries:** existing TradingGYM CVXPY/skfolio oracle sources already implement the sensible first integration. Do not replace them with a new optimizer ecosystem unless it supplies a distinct verified capability. Solver status, feasible set and residuals matter more than two similar weight vectors. [ENG-022, ENG-023, ENG-032, ENG-090]

### Current status and license findings

Repository metadata was checked on 2026-12-08; full commit IDs are in the matrix. Representative default-branch dates: LEAN/Nautilus/Freqtrade 2026-12-08; Hummingbot 2026-11-18; Qlib 2026-12-07; FinRL 2026-11-27; original Zipline 2020-10-14; Reloaded 2026-12-01; Backtrader 2023-04-19. These dates are not interpreted as a complete release/support policy. Original Zipline and Backtrader were **not archived** in the API. [ENG-010–018]

Most API-detected permissive licenses require ordinary package/transitive verification. Material exceptions or clarifications:

- **vectorbt:** pinned license contains Apache 2.0 plus Commons Clause; not plain Apache 2.0.
- **lakeFS 1.87.0:** pinned license is BSL 1.1 with an unmodified/internal-use production grant and version-specific four-year change mechanism.
- **NautilusTrader:** LGPL v3 license header inspected.
- **Freqtrade / Backtrader:** GPL v3 detected; Freqtrade license header inspected.
- **QuantLib:** BSD-style terms and component notices inspected.
- **PyMC:** license identifies Apache 2.0 and included AePPL MIT code.
- **PyPortfolioOpt / DVC:** repositories now resolve to `PyPortfolio/PyPortfolioOpt` and `treeverse/dvc`, respectively.

This is an engineering compatibility inventory. Distribution, hosted-product, linking and data-rights applicability must be evaluated for the concrete intended use; no blanket legal conclusion is made. [ENG-011–033]

## 6. Independently executed experiment H-ENG-1

### Method

A standalone Python-standard-library program uses synthetic observations and one spot order. It imports no TradingGYM code and performs no network, real-market or funded operation.

The data comparator selects the newest eligible event either with or without a knowledge-time filter. Both use the same immutable dataset. The lifecycle comparator folds reserve, partial fill, cancel request, cancel acknowledgement, later-delivered fill, duplicate delivery and final reconciliation events. A robust variant checks identity plus payload; simpler variants omit deduplication, release holds on request, or ignore identity conflicts.

### Results

| Check | Result |
|---|---|
| Decision cutoffs | 5 |
| Naive event-time reads of unavailable versions | 3 |
| Knowledge-aware reads of unavailable versions | 0 |
| Permitted unique delivery permutations | 30 |
| Final robust state digests | 1 |
| JSON-roundtrip restart/redelivery cases | 240 |
| Equal final states after restart/redelivery | 240 |
| Robust final free / held / paid TMN | 96,997 / 0 / 3,003 |
| Robust final base units | 3 |
| Naive release/dedup variant | Negative held cash and cumulative-fill disagreement |
| Identity-only dedup | Silently ignored a conflicting payload |
| Identity-plus-payload rule | Rejected conflict |
| Denomination mismatch / new fill after assumed final fence | Rejected |

The conclusions are narrow but useful: snapshot immutability is not sufficient for as-known historical decisions; cancellation intent is not settlement; duplicate protection must distinguish identical redelivery from inconsistent identity reuse. [ENG-100]

### Limits and reproducibility

Availability timestamps and the final reconciliation fence are assumed trustworthy inputs. A JSON roundtrip is not a crash-consistent database test. Enumeration covers one finite event alphabet and fixed payload set, not all histories. It does not model multi-order shared budgets, margin, hidden liquidity, network partitions, clock skew or corrupted storage. **This experiment does not show that TradingGYM has the naive defects.** It supplies a portable acceptance fixture for current and external implementations.

Run:

```bash
python3 04-engineering-experiment.py
```

Outputs are `04-engineering-experiment-fixture.json` and `04-engineering-experiment-results.json`. Results embed code/fixture/dataset hashes and Python version.

## 7. Build, adopt, integrate and retire map

| Capability | Decision | Concrete next step | Retirement condition |
|---|---|---|---|
| Venue rules, denomination and custody policy | Build/preserve locally | Version semantics and verify local receipt/scale contracts | Do not outsource authority to research framework |
| Temporal storage | Preserve/refine | Explicit query modes and propagated version identities | No storage rewrite without a measured deficiency |
| Financial kernel | Preserve/unify semantics | Typed error/fallback contract and portable traces | Remove duplicate active arithmetic only after equivalent behavior; retain independent oracle |
| Numerical optimization | Preserve test-only integration | Maintain CVXPY/skfolio gates; expand a demonstrably missing case | Replace custom solver only after matched correctness and maintenance evidence |
| External event engine | Experiment | Narrow Nautilus/LEAN adapter comparison | Retire native subsystem only if new engine passes local contracts and saves ownership burden |
| Provenance | Adapt | Canonical envelope with OpenLineage-compatible vocabulary | Retire duplicate projection/ID only after artifact migration |
| Tracking UI | Optional integrate | One-way MLflow export if comparison work is costly | Never replace immutable local authority with mutable registry tags |
| Data analytics | Experiment after profiling | Indexed SQLite versus read-only export on identical rows | No transactional database replacement from analytical speed alone |
| Historical source | Preserve archive | Link old evidence to original code identity | Retire runtime reachability, not reproducibility |
| Microservices, cluster, lakehouse | Defer | Name unmet workload and operator owner first | Reject if no measurable constraint requires them |

Migration should proceed by strangler-style adapters: fixed contract, representative traces, comparison, shadow use, explicit cutover criteria and reversible fallback. No funded deployment is proposed or authorized by this report.

## 8. Prioritized proposals and scoring

The complete 17-field assessments and 16-axis scores are in `04-engineering-recommendations.json`.

| ID | Priority / disposition | Proposal | Planning effort |
|---|---|---|---|
| ENG-P01 | Immediate / refine | Explicit temporal query intent and lineage | 1–3 engineer-weeks |
| ENG-P02 | Immediate / preserve-unify | One financial semantic contract; independent oracles retained | 1–3 weeks |
| ENG-P04 | Immediate / preserve | Numerical oracles plus exact executable feasibility | Days to weeks per demonstrated gap |
| ENG-P06 | Immediate / refine | Current owner map; safe retirement classification | Days for documentation |
| ENG-P05 | Short term / adapt | Portable evidence envelope; export before server | 1–2 weeks |
| ENG-P03 | Short term / experiment | Narrow external engine conformance | 2–6 weeks; stop on mismatch/cost |
| ENG-P08 | Short term / experiment | Bounded lifecycle counterexample generation | 1–3 weeks per small boundary |
| ENG-P09 | Short term / refine | Capability/freshness/uncertainty in EN/FA | 1–2 weeks |
| ENG-P10 | Preserve / targeted refine | Release evidence and rollback/recovery mapping | Days to 3 weeks for actual gap |
| ENG-P07 | Defer / measured experiment | Storage/compute changes only after profiling | 3–10 days for narrow benchmark |

Effort ranges are planning judgments for a maintainer familiar with the code, not commitments. Benefit/evidence axes run 0–4 with higher stronger; effort, maintenance, risk, security exposure and opportunity cost axes run 0–4 with higher more burdensome. **Financial/economic value is UNVERIFIED for every proposal.** There is no aggregate score. Money correctness, authority, scientific validity and recovery gates cannot be compensated by upside.

## 9. Next experiments and stopping rules

1. **Temporal caller conformance:** compare retained versions across reader APIs and real entry points using late corrections. Accept only explicit, consistent cutoffs and labels. Stop claiming as-known history when source vintages do not exist.
2. **Money/error envelope:** exact Python/Rust/independent rational fixtures over scale, overflow, fee asset and invalid input. Accept only accounted differences and typed failure modes. A favorable average error is insufficient.
3. **External engine trace match:** native versus pinned Nautilus and, if feasible, LEAN on one narrow synthetic spot tape. Compare fills, cash, inventory, fees, event order and refusal reasons. Stop if unexplained financial mismatch or excessive adapter forks emerge.
4. **Evidence portability:** recreate a saved run and its failed/pruned sibling from the envelope on a clean environment. Require unchanged input identities and selection-role labels.
5. **Read-only analytics benchmark:** only after profiling identifies a bottleneck, compare actual workload latency, memory, artifact size and operator steps. Same selected rows are a gate; speed cannot excuse changed temporal meaning.
6. **Recovery model refinement:** translate a bounded cancel/fill/restart counterexample into the implementation test suite. Model and runtime must be mapped explicitly; no full-verification label from bounded success.

## 10. Standards and human factors, proportionately applied

NIST SSDF supplies an adaptable development vocabulary; the official status page lists 1.1 final and 1.2/Rev.1 as a draft. OWASP ASVS 5.0.0 offers application verification requirements. TUF illustrates signed metadata roles, expiry and anti-rollback/freeze checks beyond a bare artifact signature. FIX order-state matrices provide cancellation/replacement race scenarios. These sources motivate a targeted gap review; they do not justify adding every institutional process or claiming compliance. Legal/contract applicability to this project is **UNVERIFIED**. [ENG-002, ENG-047–049, ENG-052]

The repository already has signed-update/SBOM/recovery and accessibility test definitions. G5 should map the actual controls to concrete threats and installed-host evidence before recommending additions.

For the interface, separate **implemented, tested, installed, available and authorized** state. Pair results with temporal policy, freshness and unknown cost/data conditions. WCAG status/focus guidance and W3C bidirectional text guidance are relevant to the EN/FA product, especially negative amounts, instrument identifiers and TMN/IRR/USDT units. An automated axe pass does not establish that an operator correctly understands these states; a small task-based user evaluation supplies different evidence. [ENG-050, ENG-051, ENG-056, ENG-090]

## 11. Educational map

| Resource | Use it to learn | Concrete exercise |
|---|---|---|
| Lamport TLA+ course [ENG-053] | State machines, safety/liveness and refinement | Model reserve/cancel/fill/recover with a small finite state space |
| Hypothesis stateful guide [ENG-055] | Generate action histories and minimize failures | Compare ledger transitions to an independent simple model |
| FIX order-state matrices [ENG-002] | Realistic lifecycle race scenarios | Convert one cancel/replace crossing into an exact fixture |
| Boyd/Vandenberghe [ENG-054] | Convexity, duality and optimality | Explain objective/constraint/residual checks for one current allocator |
| LEAN fill source/tests [ENG-010/040] | Separate model assumptions from engine capability | Write a matched partial-fill adapter case |
| Nautilus domain/execution docs [ENG-011/042] | Typed financial values and simulation assumptions | Trace precision and queue assumptions into the local contract |
| OpenLineage/Iceberg [ENG-004/058] | Provenance vocabulary and retained snapshots | Reconstruct a run after an intentional data correction |
| W3C status/bidi guidance [ENG-050/056] | Accessible uncertainty/status in two directions | Test EN/FA unknown/stale/negative-money states without a mouse |
| SSDF/ASVS/TUF [ENG-047/049/052] | Threat-oriented software evidence | Identify one existing control and one genuinely uncovered attack |

No course was completed or book fully reviewed here. These are curated primary-author learning resources, with an exercise tied to a real project responsibility.

## 12. Failure lessons, rejected ideas and alternative futures

**Explicitly observed transitions:** Hummingbot Foundation stopped active V1-template maintenance; FinRL points newer production-focused work toward FinRL-Trading; Zipline Reloaded describes maintenance/security/compatibility work while redirecting new feature development. These are narrower and more useful statements than “the old framework is abandoned.” [ENG-015, ENG-017, ENG-043]

**Rejected now:** wholesale rewrite in Rust, automatic adoption of a fashionable engine, direct optimizer/model-to-order authority, new microservices/cluster without bottlenecks, lakehouse solely for reproducibility, and a model registry as the scientific source of truth. They can become relevant only when their prerequisites and measurable advantage appear.

**Conservative future:** a reliable local research and paper observatory with explicit temporal/evidence contracts. This is the best practical engineering direction under unknown staffing/resources.

**Scientific workbench future:** a portable local-venue dataset/qualification/conformance product that can falsify claims across engines. Its differentiation would be trustworthy local semantics and evidence, not the number of models. This is an engineering hypothesis requiring user demand and economic validation.

**Execution future:** a separate, much higher assurance program with complete venue transport, reconciliation, recovery, local data rights and installed-host evidence. Research tools can support it but cannot establish it.

**Comprehensive intelligence future:** only justified by users who need the additional datasets and explanations. Default expansion would dilute ownership and increase unverified claims.

## 13. Unresolved questions and possible blind spots

- Local data redistribution/training/product rights, complete historical revision coverage, real execution receipts and source authenticity were not established.
- The intended team, operator capacity, hardware, available capital and business value of alternative product directions remain unknown.
- No external framework was installed; precise dependency compatibility, deterministic behavior, failure recovery and speed remain unverified.
- G2 did not fully enumerate dynamic runtime reachability, all financial invariants or all web/API permissions.
- Simulated late fills assume an eventual trustworthy reconciliation fence; proving completeness at a real venue is harder.
- A shared implementation can improve parity while also sharing the same bug; independent oracles must remain.
- Primary project docs are useful but interested sources. Negative cases and current license files helped challenge them; this is not a comprehensive search of all framework incident histories.
- Selected repository dates are observations at retrieval, not promises of future support.
- Conformance may reveal that current native code is the better choice; the research is designed to permit that outcome.

## 14. Recovery and artifact index

### Final deliverables

- `04-engineering-independent-baseline.md` — immutable baseline and pre-registration.
- `04-engineering-research.md` — this substantive report.
- `04-engineering-sources.json` — 51 annotated primary/local/experiment records.
- `04-engineering-framework-matrix.json` and `.csv` — 24 framework/data-tool comparisons.
- `04-engineering-recommendations.json` — 10 fully assessed/scored proposals.
- `04-engineering-experiment.py` — standalone executable experiment.
- `04-engineering-experiment-fixture.json` and `04-engineering-experiment-results.json` — inputs, outcomes, code/fixture hashes and limits.

### Research log

Baseline froze before repository inspection. First source read corrected the assumption that temporal/exact/verification infrastructure was missing. A later CI read corrected concern that optional oracle imports might be skipped in main CI. Caller tracing narrowed potential vintage concerns to an explicit-policy recommendation rather than an unproved leakage finding. License inspection resolved NOASSERTION metadata into concrete current terms. The isolated experiment completed before synthesis. No unresolved hypothesis was promoted into a proven repository defect.

Raw retrieved responses remain in `04-engineering-raw-*.json` as reading/recovery scratch. They are **not intended for the delivered report package** because they contain substantial third-party text. The final source register uses original concise annotations.

### Tool limitations

GitHub public-fetch rejects `/license` and redirected `/repositories/{id}` endpoints; pinned license files were retrieved through file contents instead. Repository-ID tool schema advertised strings but accepted integers, resolving moved repositories. Context7 supplied three scoped official-doc excerpts with rolling branches; exact served documentation commits were not established. Official web retrieval filled documentation/standards gaps. No network restriction or inaccessible source was bypassed.
