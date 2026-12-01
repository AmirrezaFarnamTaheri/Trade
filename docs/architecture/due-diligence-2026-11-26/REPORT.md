# TradingGYM technical due diligence and improvement assessment

> Latest source update: [2fae24b focused review](LATEST-CHANGES-REVIEW.md). Earlier findings and full-suite results below describe 0a947c0; do not treat them as current repair dispositions.

Assessment date: **2026-11-26**. Repository: `D:\GitHub\Trade`.

Initial investigation: `a5e408686555f423191f5753e5dd8164604aa945`, including the working tree present at investigation time. Concurrent work advanced the checkout to `0a947c0a5c7666b77eaac361fcd596c4ce34d563`; the relevant source changes were inspected and the finding dispositions below updated. This report did not make those repairs. Test evidence is version-bounded in [VERIFICATION.md](VERIFICATION.md).

This is a local assessment, not deployment approval, security certification, proof of profitability, or investment advice. No credential values were collected; no funded actions, service installation, scheduler changes, push, or publication were performed.

## 1. Executive summary

**The project is a valuable research observatory with a substantial safety-oriented execution design. Its next value milestone is trustworthy, reproducible prospective evidence. It is not yet a qualified autonomous trading product.**

The core has unusually explicit distinctions between observation, simulation, operator intent, and permission to affect an account. Transactional collection, receipt-time data, exact-money contracts, durable uncertainty holds, separate Windows principals, immutable research artifacts, and bilingual authority warnings are assets worth preserving. The refreshed local run passed **2,366 Python tests (5 skipped, 35 subtests)** and **264 Rust tests (one ignored)**, and the real-browser smoke exercised nine destinations. These are meaningful engineering strengths, with environment and qualification limits recorded in VERIFICATION.md.

The principal weakness is uneven application of those controls. Newer champion research and monitoring paths bypass safeguards already present in the mature core. A registered model hash is enforced, but the engine and policy are not frozen; price marks can be stale and inconsistent with the selected venue; a process crash can strand a journal lock; health checks can report OK with missing data or invalid model content. A current terminal-NAV defect also understates the last rebalance cost. The newly added promotion study further overstates its Bellman evaluation and netting verification: label maturity is not purged across the split, and an exposure-verification flag is unconditional. These affect the credibility and continuity of the research product even while funded execution stays disarmed.

The highest-return investment is **consolidating evidence, accounting, and operational contracts**, before adding further strategies or a new deployment platform. Preserve historical journals; identify mixed-engine cohorts as exploratory; repair scoring and health semantics; launch a newly registered immutable forward cohort. Then use measured reliability and independently evaluated results to decide whether more funded-path work is justified.

### Decision assessment

| Decision | Assessment | Reason and condition |
|---|---|---|
| Continue public observation and exploratory research | Appropriate with remediation | Useful data and research tooling already exist; expose freshness, lineage, and model limitations |
| Treat existing champion scoreboards as a frozen prospective experiment | Not supported as currently pooled | Observed v1/v2 journals contain multiple engine digests, with no enforced engine cohort boundary |
| Claim repeatable net trading edge | Not established | Retrospective selection, modeled fills, immature forward evidence, and scoring defects prevent this conclusion |
| Expand automatic funded trading | Not justified by this assessment | Exact installed-build, venue, custody, permission and prospective gates remain; cancel/protective-exit transport is absent |
| Rewrite everything or migrate to microservices | Poor near-term return | SQLite transactions and separate native authority simplify the current single-host model; repair duplicated semantics first |
| Invest in an evidence platform | High strategic value | A common accounting/lineage contract reduces the cost of every subsequent experiment and review |

### Highest priorities

1. **Research integrity:** enforce complete cohort identity and correct terminal NAV and quote eligibility. Retain mixed historical data with explicit limitations.
2. **Operational truth:** require expected data/model coverage, handle failed checks, distinguish observed from declared executor state, and expose scheduler/dependency failures.
3. **Continuity and responsiveness:** replace orphanable locks, make reads snapshot-consistent, and remove synchronous SQLite waits from shared event loops.
4. **Qualification discipline:** separate core, scheduled research, and exploratory coverage; audit every installed dependency profile; bind validation to exact source and environment identities.
5. **Strategic consolidation:** one versioned evidence/accounting kernel, a reproducible experiment manifest, and a measured reliability program.

Effort labels in this report: S = roughly 1–3 engineer-days, M = 1–2 weeks, L = 3–6 weeks, XL = multi-phase initiative. These are planning estimates, not commitments. ROI is qualitative; no business revenue, staffing cost, or customer adoption dataset was supplied.

## 2. System overview

### Purpose, scope and operating model

TradingGYM observes Wallex and Nobitex markets, stores market evidence, evaluates strategies and shared-cash portfolios, records prospective paper decisions, and presents results in an English/Persian local workspace and a separate offline research dashboard. The documented ambition is an autonomous agent, while the delivered operating contract remains observation and paper research with funded execution disarmed.

The deployment is primarily a Windows workstation: Python processes collect and analyze data, Task Scheduler runs recurring jobs, SQLite and compressed raw segments hold observations, a loopback aiohttp server serves a zero-CDN JavaScript UI, and a separately protected Rust service owns privileged account/execution boundaries. There is no evidence of a required Kubernetes/cloud control plane or a multi-tenant product.

The owner-defined checkpoint is **2027-02-08**. `PRODUCT.md` requires feed-quality and independently consumed holdout evidence before funded-path continuation. The report preserves that policy rather than treating test passage as authority. Current documentation also records the owner's cancellation of off-machine backup scheduling and second-machine restoration; this is a retained risk decision, not permission to silently re-enable either.

### Inventory and coverage

The refreshed inventory contains **1,197 files** excluding this report bundle and temporary audit artifacts: 780 under `gym-core`, 111 executor files, 19 contracts, 45 top-level documentation files, 97 evidence artifacts, 28 scripts, five GitHub configuration/workflow files, and 102 downloaded venue-reference assets, plus root files. Initial AST analysis covered all **285 then-present Python source modules / 64,354 physical lines**; a new promotion-study module was added concurrently and reviewed separately.

These counts describe enumeration and structural analysis, not equal-depth semantic review of every line. Critical workflows received source tracing and negative-case probes. Large libraries, generated/downloaded assets, all experiment parameter combinations, real venue effects, and privileged installed-host behavior were not exhaustively executed. This limitation matters for acquisition-level reliance.

See [INVENTORY.md](INVENTORY.md), [file-inventory-current.json](file-inventory-current.json), and [python-dependencies.json](python-dependencies.json). The original inventory and research/security appendices are preserved so historical evidence is not silently rewritten.

## 3. Architecture and dependency analysis

```mermaid
flowchart LR
  V[Wallex / Nobitex public feeds] --> C[Collectors and candle refresh]
  C --> R[Compressed raw evidence]
  C --> M[SQLite market observations and publication watermark]
  M --> P[DataPortal / replay / portfolio / research ledger]
  M --> J[Champion and other prospective journals]
  P --> E[Versioned reports and evidence]
  J --> E
  E --> U[Local EN/FA workspace and offline dashboard]
  T[Windows Task Scheduler] --> C
  T --> J
  O[Operator exact ticket] --> A[Native review and admission]
  W[Owner evidence / arm policy] --> A
  A --> L[Protected durable ledger / reservations]
  L --> N[One-shot native LIMIT transport]
  N --> X[Account observations and settlement reconciliation]
  X --> L
  S[Independent STOP / disarm] --> A
```

The diagram distinguishes the source architecture from installed qualification. The last native-effect path exists in source; the diagram does not assert that it is armed or installed.

### Critical end-to-end workflows

**Observation to usable knowledge.** Venue messages enter adapters and raw archives; normalized quotes/trades/candles and rules enter SQLite. Complete collector ticks publish a committed watermark in the same transaction as normalized effects. Failed ticks roll back SQL and restore cached state. Prospective consumers of the mature core use receipt-time knowledge and snapshot reads rather than assuming wall-clock passage means data is committed. Raw files and SQL references still form a cross-resource durability boundary; restore validation must reconcile both. Collector websocket writes outside the publication-specific nonblocking path can block the event loop under writer contention.

**Historical replay to candidate comparison.** Data selection, causal FX, strategy parameters, liquidity/cost models, and portfolio cash policy feed replay and versioned result artifacts. Model selection and repeated experiments require a complete trial family/attempt history; a high retrospective score is not an independent holdout. Reusing the same data for further adaptive, Bellman, GRU or ensemble variants increases selection opportunity even if every individual computation uses chronological bars.

**Registered forward tracking.** A model and registration feed scheduled scripts, which read current databases, compute allocations, append JSONL and calculate scoreboards. This path currently executes the mutable checkout, only partially enforces the registration, lacks one coherent read snapshot for all market reads, and uses separate scoring logic. The resulting semantic divergence is the main architecture risk in this assessment.

**Browser to local services.** aiohttp serves an allowlisted public read surface and token-protected private operations. The middleware checks loopback Host, uses constant-time token comparison, applies CSP, and caps request bodies. Native operator review has additional origin and durable-completion semantics. An offline-review GET nevertheless opens and verifies a journal synchronously; a five-second SQLite wait can freeze unrelated UI/API work. This local-session token model should not be repurposed as multiuser authorization without a separate design.

**Exact operator intent to possible native effect.** Canonical ticket codecs bind exact values and identities. Native admission checks operator/logon/runtime, owner evidence, arm revision, market/fee/balance information, installation ceilings and existing holds. It persists reservation and BeginSend before transport; a lease is rechecked before bytes can leave. Unknown outcomes retain holds and cannot become automatic retries. Acknowledgement is separate from settlement. STOP and startup-disarmed behavior are valuable independent controls. Exact venue response, permission, build identity and installed-host security still require qualification.

**Recovery.** Research backup uses consistent SQLite backup and authenticated encrypted containers with closed raw-segment verification; executor recovery is a different authority and store. Same-host decrypt/restore success does not establish survival of laptop/disk loss. Archive relocation, raw/SQL consistency, key availability, identity rebinding, and elapsed restore time must be evaluated together. No production restore was performed here.

**Operational supervision.** Task Scheduler starts collectors and recurring journals; the health script reads databases/models/journals; the browser can emit desktop alerts. These are separate layers with no currently demonstrated end-to-end unattended alert guarantee. A scheduled task's last result is evidence about an invocation, not proof of fresh, semantically valid output. The browser alert path suppresses some disconnected/unreachable conditions.

### Architectural judgment

Keep the modular monolith for research and the native service as a separate trust boundary. Avoid sharing privileged credentials or money authority with Python models. Extract a common versioned accounting and evidence contract that research branches can call. Maintain one transaction owner per durable state boundary; introduce read projections and worker queues where blocking and scale measurements justify them. Do not distribute authority and cash state merely to reduce file size.

Static dependency concentrations—76 internal imports from `research_actions`, 40 from the research command dispatcher, and broad use of `domain.model`—identify change-impact centers. They are not automatically defects. The 2,604-line native recovery module and large experiment/dashboard modules deserve contract-preserving decomposition; exact historical bytes and replay behavior must survive any refactor.

## 4. Findings and opportunities

The detailed current finding register is [FINDINGS.md](FINDINGS.md). Each item includes evidence, root cause, impact, category, severity/value, confidence, effort, ROI, recommendation and validation. The research and native appendices provide deeper workflow and failure analysis. No Critical exploitable vulnerability was demonstrated; absence of a demonstrated bypass is not a clean security certification.

### Current issue summary

| ID | Area | Severity | Current conclusion |
|---|---|---|---|
| F01 | Research governance | High | Frozen forward identity does not enforce engine/policy; mixed engine digests are pooled |
| F02 | Accounting | Medium | Terminal NAV remains marked before final rebalance fees |
| F03 | Market data | High | Forward scoring accepts stale and route-inconsistent midpoints |
| F04 | Reliability | High | Crash can leave an exclusive-create lock that blocks subsequent journal runs |
| F05 | Operations | High | Missing registration/empty model can receive OK; v1 registration path is wrong |
| F06 | Data health | High | Missing required candle/trade coverage and future timestamps can appear healthy |
| F07 | Operations | Medium | Malformed dependency can abort the whole health report, leaving old evidence |
| F08 | Consistency | Medium | Forward decision reads can mix independently committed data generations |
| F09 | Collector performance | Medium | Synchronous persistence can stall asyncio under writer contention |
| F10 | API performance | Medium | Offline-review GET blocks shared loop and scans unbounded history |
| F11 | Supply chain | Medium | CI audit profile omits optional research packages actually used in scheduled work |
| F12 | Deployment | Medium | Journal installer does not establish complete locked inference dependencies |
| F13 | Alerts/UX | Medium | Disconnected/unreachable backend states can produce no desktop alert |
| F14 | Test governance | Medium | Broad experiments coverage exclusion also excludes operational forward/watchdog code |
| F15 | Maintainability | Low | Manual global-script dependencies complicate UI changes |
| F16 | Research validity | High | New Bellman evaluation lacks label-maturity purging and counts repeated states as lot forks |
| F17 | Evidence claims | Medium | Netting exposure verification is a constant rather than a checked ledger invariant |
| F18 | Research reliability | Medium | Sparse-data study output crashes and can leave mismatched receipt/report generations |
| F19 | Model correctness | Medium | Hindsight recurrence reinvests wealth before its modeled realization |

The primary register contains **19 open findings: six High, twelve Medium and one Low**. Related test gaps are consolidated into their owning finding rather than counted twice. See [delta-review.md](delta-review.md) for the full review of concurrent research changes. The subsequently requested external-review integration adds supplemental control gaps and qualification tasks, including GRU loader validation, without silently reclassifying unverified allegations as proven vulnerabilities; its dispositions and scope are separate from this primary count.

**Repaired during concurrent work:** the alphabetical sell/buy ordering defect and fees charged on requested rather than affordable notional were corrected. Current isolated probes confirm both repairs. They remain in historical appendices for provenance and are not counted as open defects.

### Strengths to protect

- Preserve canonical exact-money wire formats, append-only reconstruction, durable uncertainty and conservative holds; replace neither with floating-point execution logic nor optimistic retries.
- Preserve public observation / paper / operator / owner authority separation. Model providers and research code must remain unable to arm or send orders.
- Preserve causal availability timestamps, candle vintage distinctions, committed publication watermarks, and immutable source references.
- Preserve negative evidence, failed attempts, declared costs and stale/unpriced states. Do not turn a missing measurement into zero or a pass.
- Preserve zero-CDN UI operation and English/Persian accessibility requirements. Current browser checks cover all nine routes, multiple widths, both languages and both themes; axe-core was unavailable, so this is not full accessibility conformance.
- Preserve pinned CI actions, lockfiles, cross-platform Rust tests, security scans, SBOM work and mutation-test evidence. Make their scope explicit as the research runtime expands.

### Peer benchmarking and mechanisms to adapt

| Reference | Documented mechanism / pitfall | Adaptation here | Cost/tradeoff and validation |
|---|---|---|---|
| [NautilusTrader reconciliation](https://nautilustrader.io/docs/latest/concepts/execution/reconciliation/) | Venue reports reconcile internal event state; startup and continuous checks are distinct | Keep command outcome, order lifecycle, fill identity, settlement and position projections separate; build replayable reconciliation fixtures | Extend existing native boundaries rather than import an entire platform; test unknown outcomes, late fills, restart and duplicate reports |
| [QuantConnect reconciliation](https://www.quantconnect.com/docs/v2/cloud-platform/live-trading/reconciliation) | Data timing, modeled fills, stale marks, restart state and brokerage behavior produce replay/live divergence | Run a matched replay alongside every immutable forward cohort and attribute differences to data, decisions, costs, fills and state | Requires compatible initial state and data; compare decision traces and ledger events, not just end returns |
| [Freqtrade lookahead analysis](https://www.freqtrade.io/en/latest/lookahead-analysis/) | Compare baseline and sliced runs to expose future-data leakage | Add cutoff/truncation tests for every deployable signal and feature pipeline | A passed leakage test cannot remove selection bias; perturb unavailable future inputs and require earlier decisions to remain unchanged |
| [Freqtrade backtesting](https://www.freqtrade.io/en/stable/backtesting/) | Dynamic universes undermine reproducibility; exported result bundles retain strategy/config evidence | Pin eligible universes and bundle transitive code, costs, inputs and environment per experiment | Include more than the top-level strategy file; reproduce from a clean environment and identical data snapshot |
| [MLflow registry](https://www.mlflow.org/docs/latest/registry/) | Versioned artifacts and lineage; aliases are mutable pointers | Adopt immutable model/run identity and explicit promotion lineage; resolve aliases before registration | A full server is optional; first implement the manifest locally. Reject mismatched engine/model/config combinations |
| [SQLite WAL](https://www.sqlite.org/wal.html) | Readers and writers can overlap, but one writer and SQLITE_BUSY remain | Use bounded single-owner persistence and snapshot readers; measure queue/lock/loop latency | Preserve transaction publication order; test stalled disk, queue saturation and interruption before adding another database |
| [Google SRE alerting](https://sre.google/workbook/alerting-on-slos/) | Actionable service-level indicators and multi-window burn alerts | Monitor missing expected decision slots, unusable inputs and heartbeat age; route actionable sustained failures | Baseline workload first; test disconnection, sleep/logoff, corrupt output and recovery without alert storms |

These are primary-source reference mechanisms accessed on 2026-11-26. They are not comparative profit claims, market-share claims, or assertions that the peer systems have solved every execution risk. Historical pitfalls are transferable mechanisms, not accusations of documented failure by those projects.

### Transformational opportunities

### External-review research agenda

The supplied external reviews are integrated with dispositions in [EXTERNAL-REVIEW-INTEGRATION.md](EXTERNAL-REVIEW-INTEGRATION.md). Their numerical observations are dated claims, not refreshed live measurements. Their strongest additional research proposals are retained in this order:

1. **Execution fidelity before new alpha:** a size/side-specific implementation-shortfall gate using fees, spread, depth, borrow and adverse-selection uncertainty. Calibrate it against paper observations first; predicted alpha must have a declared uncertainty model. A fixed 1.5 multiplier is a candidate parameter, not a proven threshold.
2. **Robustness and causal inference:** label-maturity purging, episode-deletion sensitivity, complete trial-family accounting and predictable betting processes. Anytime-valid methods control specified error under their assumptions; they do not manufacture sample size or shorten an inadequate-power study by assertion. PBO and SPA are distinct diagnostics, not interchangeable guarantees of global error control.
3. **Tail-aware portfolio experiments:** compare factor covariance, side-specific turnover costs and CVaR constraints against the current simple baseline. Require out-of-sample calibration, solver feasibility and stressed liquidation modeling. A CVaR constraint cannot guarantee absence of liquidation or eliminate model error.
4. **Local-market signals:** preregister TMN/USDT cross-rate basis, signed-flow toxicity, borrow/pool crowding and cross-venue stale-quote filters. Verify units, availability times, aggressor classification and data continuity. Signed volume imbalance is not automatically VPIN; pool APR is not risk-free cash yield; sleeve orthogonality must be measured.
5. **Execution-aware exits and capital sharing:** add exact lot-size exit-book cost and borrow timing to causal exit evaluation only after F16 is repaired. Test dynamic allocation against fixed sleeves with full cash, venue and settlement constraints. Cancel/reprice ideas remain simulated because funded cancellation transport is absent.

Every item is a separately registered experiment with a simple control, explicit cost sensitivity, held-out evaluation and a stop rule. None changes the existing authority or backup policy. This agenda supplements T01–T04; it does not outrank the accounting, lineage and health repairs.

**T01 — One evidence and accounting kernel (XL, high strategic value, medium confidence in return).** The mature portfolio/replay code already carries stronger cash, liquidity, snapshot and lineage controls than the new forward scripts. Define common versioned decision, fill, fee, cash, FX, mark and uncertainty events; let strategies supply signals while the kernel owns economics and evidence. Use a strangler migration with identical fixture outputs. A 10x reduction in repeated implementation/review effort is an experiment target, not a measured benefit. Baseline duplicated code paths and time to qualify a new strategy, then target a tenfold decrease in duplicated accounting implementations and materially shorter qualification time without reduced invariants.

**T02 — Reproducible research as the product (L–XL, high value, medium confidence).** A local manifest and evidence browser can answer what was known, which policy ran, what was selected, what failed, and why a promotion was allowed. This has durable value even if no trading edge survives. Begin with immutable cohort launch and matched replay; add provenance exploration, parameter/feature diffs, multiplicity accounting and promotion receipts. Measure reproducibility success, time to explain an anomalous result, and percentage of reports with complete lineage. Avoid making a remote ML platform a prerequisite.

**T03 — Qualification as an executable release artifact (L, high value, high confidence in need).** Bind installed hashes, environment, Windows principals, permitted operations, test results, corruption/recovery drills and measured limits into a signed/reviewed manifest. Separate source correctness, installation correctness and venue behavior. Support an explicit NO-GO result. Build automation for read-only and isolated checks first; authority-expanding or venue-effect steps remain separately approved.

**T04 — Reliability budget for research evidence (M–L, high value, medium confidence).** Operate collection and forward decisions against measured availability/freshness/completeness targets. Track missing slots, invalid inputs, stale reports, raw growth, WAL lag, restore time and known risk acceptances. Reduce operator toil through one diagnostic report with causal failure explanations. A 10x reliability improvement must be stated as a reduction in a measured failure rate, never inferred from adding monitoring.

## 5. Prioritized roadmap

| Horizon / owner | Deliverable | Dependencies | Acceptance and decision gate |
|---|---|---|---|
| Immediate: research owner | Label current pooled champion observations exploratory; preserve raw records and registrations | F01 | Every scoreboard shows cohort compatibility and explicit caveats; no historical rewrite |
| Quick wins: research/backend | Fix terminal NAV, stale quote policy, OS-released journal locks | F02–F04 | Fee/cash/holdings reconciliation; stale/route counterexamples abstain; killed process cannot wedge next run |
| Quick wins: operations | Correct model path, validate real model shapes and required inputs; isolate check failures | F05–F07 | Every injected missing/corrupt/future/stale case produces current FAIL/UNKNOWN with reason |
| Quick wins: platform | Audit/install complete runtime profiles; make coverage boundaries explicit | F11, F12, F14 | Clean locked environment launches journal preflight; scheduled code has its own coverage/negative-case gate |
| Immediate/near term: research reviewer | Correct promotion claims, sparse publication and hindsight chronology; rebuild purged lot-level Bellman evaluation | F16–F19 | No unsupported verified/OOS labels; future outcomes cannot influence earlier model; one fork per lot; brute-force feasible-schedule parity |
| Near term: research/platform | Immutable cohort release and snapshot decision read | F01, F08; scoring repairs first | Changing any bound input forks or rejects cohort; concurrent writes cannot change one decision snapshot |
| Near term: backend | Nonblocking offline-review read and bounded pagination | F10 | Writer contention does not block independent heartbeat; history size does not cause unbounded response work |
| Medium term: data owner | Single-owner writer prototype and load envelope | F09 | Preserve normalized/raw ordering and watermark; measure p95/p99 lag, queue bound and crash recovery at 1x/5x/10x load |
| Medium term: operations/product | Scheduler-to-output diagnostics and independent alert design | F13; owner deployment policy | Logoff, disconnect and stopped backend are detected; alerts deduplicate and clear; current backup risk remains visible |
| Medium term: research | Matched forward/replay reconciliation, causal cutoff and execution-model sensitivity | Immutable cohorts | Differences attributed per decision; repeated-selection accounting retained; no live-edge label from synthetic tests |
| Strategic: engineering | T01/T02 common evidence kernel and reproducible research workspace | Passing invariants and cohort contracts | Two research branches and one forward runner share semantics; historical results remain reproducible |
| Conditional: security/platform | T03 exact-build/host/venue qualification | Existing owner/checkpoint gates | Review signed evidence and explicit capability limits; no capital authority merely from implementation completion |

Suggested sequencing assumes a small team: one research/backend owner and one platform/operations owner can handle the first phase concurrently, with an independent reviewer for evidence semantics. The number of engineers, actual ownership and availability are unknown. Do not add all initiatives to active work simultaneously; keep the existing experiment budget and checkpoint discipline.

Avoid near-term spending on Kubernetes, distributed databases, wholesale frontend framework replacement, or more complex ML solely to improve a retrospective score. The current evidence favors contract reuse, clean experiments and reliable local operations. Reconsider infrastructure only when a measured workload or deployment requirement exceeds the single-host design.

## 6. Assumptions, unknowns and final verdict

**Evidence:** current source/configuration, original and refreshed file hashes, full baseline test logs, fresh browser smoke, isolated arithmetic/lock/event-loop probes, bounded read-only journal observations, and a read-only scheduler snapshot. New commits were inspected and repaired findings reclassified. See the verification ledger for exact scope.

**Inference:** duplicated economics and monitoring policy are the dominant source of preventable inconsistency; a common contract and immutable cohort release will likely have greater return than immediate infrastructure expansion. This inference is supported by concrete cross-path differences, but its cost benefit is not yet measured.

**Assumptions:** workstation-local operation remains the intended deployment; the documented zero funded-loss budget and canceled backup schedule remain policy; repository evidence is authorized for local review. These policies were not changed.

**Unknowns:** independently verified strategy edge; account/legal eligibility and terms; venue trade/withdraw permissions; installed binary and ACL correctness; real order/cancel/settlement behavior; hosted CI status; complete audit of every credential store and historical secret; power-loss/disk-loss recovery; large-history limits; complete per-family research multiplicity; current staffing, revenue, ownership and third-party redistribution rights. None are inferred from the passing tests.

The supplied scope permits broad investigation, but practical completeness is not literal exhaustive proof. Source enumeration, structural scans, traced workflows and targeted probes cover each major subsystem. Branch-exhaustive review, formal verification, production chaos, live venue qualification and full accessibility conformance remain outside the verified evidence.

**Final verdict:** continue developing the observatory, with research-evidence integrity as the next release gate. Preserve the protected native boundary and existing funded restrictions. Treat the current champion line as exploratory until lineage, pricing, accounting and continuity controls are repaired and a clean prospective cohort has accumulated independent evidence. The best strategic asset is a trustworthy research-and-evidence platform; profitable autonomous execution remains a hypothesis that must earn its next investment.
