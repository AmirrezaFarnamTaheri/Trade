# TradingGYM architecture, codebase design and maintainability audit

Status: COMPLETE for the explicitly described architecture subaudit; unresolved evidence is listed. Reviewer: architecture. Started and finalized 2026-12-08.
Pinned source: `3459570ee606ccaf9a794bd7588503891012242f` in `AmirrezaFarnamTaheri/Trade`.
Scope: architecture, code quality, consolidation, persistence boundaries, performance, API/UI design and accessibility, tests, documentation design. Audit-only; tracked source will not be edited.

## Recovery checkpoint

Final recovery state: report and machine-readable registers are complete; see the final checkpoint and artifact manifest. Earlier numbered checkpoints preserve the investigation history. Tracked repository unchanged. Root owns persistence and cross-workstream synthesis.

## Evidence and coverage discipline

`02-architecture-coverage.tsv` records inspected files and whether inspection was full, targeted, search-only or mechanical. Findings will distinguish confirmed behavior, supported risks, opportunities and unknowns. Tests/output from audit probes will remain outside the repository. Root coordinates full suites.

## Preliminary assessment

Independent preliminary assessment recorded before previous audit conclusions: the Python domain has a real, measurable inward dependency boundary; the system is substantial but remains a local modular monolith with protected Rust execution custody. The primary design concern is not language count but ambiguous ownership and duplicated projections across historical and newer research engines. Newly added Desk surfaces appear to mix live observations, hardcoded capability status and illustrative stress arithmetic without sufficiently explicit provenance. These are hypotheses pending targeted verification. Prior reviewer conclusions have not been read.

## Findings

Six significant findings: ARCH01 synthetic Desk provenance (P2), ARCH02 capability/status drift (P2), ARCH03 hidden facade dependency risk (P2), ARCH04 Persian result localization (P3), ARCH05 documentation navigation/provenance (P3), ARCH06 asynchronous venue comparison (P2). All are reproduced or source-verified; ARCH03 is explicitly a maintainability risk rather than an observed established-entrypoint failure. Details below and in `02-architecture-findings.json`.

## Strengths

Preserve the measured inward domain boundary, SQL writer ownership, transactional financial journal, verified simulated reference projections, bounded research subprocesses, frozen scientific identities and protected native custody split. Five structured strengths appear in the finding register; none is a profitability or production-readiness certificate.

## Consolidation and target design

Recommend selective consolidation inside the current modular monolith. The later target-design section includes current/target diagrams, three-option comparison, exact proposed path/symbol changes and six reversible batches. Twelve responsibility clusters, all-file disposition and documentation ownership are separate CSV registers.

## Limitations

Static repository review cannot establish installed/deployed behavior or operational qualification. No live venue actions are authorized.


## Checkpoint 1 — measured baseline and initial code evidence

All 1,651 tracked files were mechanically inventoried for bytes/lines; this is not semantic review. Total tracked bytes: 53,806,672. `02-architecture-metrics.json` retains per-file measurements, Python static imports and function spans. AST scan: 374 Python runtime modules and 1,640 internal import edges (including conditional/local imports); six nontrivial strongly connected components. No static `gym.domain` imports point to `gym.services`, `gym.adapters`, `gym.api` or `gym.commands`, a confirmed architecture strength. Static graph does not resolve dynamic dispatch or prove runtime independence.

Six SCCs: (1) accounting capital/double-entry/order-attempt plus forecast proposals; (2) performance/portfolio diagnostics; (3) blend strategies/registry; (4) evidence/trial governance; (5) arm preflight/doctor/shadow portfolio journal; (6) research actions/execution handlers/workflow handlers. They require individual examination because local/type-only imports can be deliberate and functional.

Largest production modules include Python `commands/research.py` 694 lines, `domain/performance.py` 605, `services/trading/promoted_portfolio.py` 583, API server 582 and CLI 579. JS `workspace-config.js` is 142,382 bytes/1,055 lines, largely translation data; `research.js` is 73,575 bytes/762 lines. Rust custody file size is not itself a defect. Python source fan-in centres on `domain.model` (182), `domain.strategy` (96) and `domain.market_models` (92). Largest fan-out is CLI research (42), workflow handlers (41), server (34), execution handlers (29). Branch proxies in metrics JSON count boolean/iteration constructs and are NOT McCabe measurements; use repository Ruff ratchet for real complexity.

### Preserved strengths identified so far

- Root README explicitly distinguishes observation/paper research from capital authority and states a zero funded-loss budget (`README.md:5–26`). No live edge is claimed.
- Product has a precommitted 2027-02-08 stop rule tied to feed quality, independent holdout and DSR (`PRODUCT.md:41–54`). Validation of whether evidence actually satisfies this rule belongs to quant/governance workstream.
- Native/reference Desk API verifies frame identity, environment and fidelity, checks simulated account ledger head and never grants funded authority (`gym-core/src/gym/api/desk_reference.py:22–92`). It exposes simulated lineage, unlike the generic Desk calculator under investigation.
- Static domain boundary and explicit protected executor separation should survive refactoring.
- Complexity ratchet exists and rejects new functions over 20 and growth over baseline (`gym-core/scripts/complexity_ratchet.py:1–78`); full run coordinated by root.

### Pending verification

- Generic Desk and Twins provenance: `ui/desk-workspace.js:58–75` submits fixed gross edge/cost and displays baseline/stress; `services/trading/desk_projections.py` computes assumed arithmetic and static readiness statements. Establish whether surrounding UI labels synthetic/illustrative data.
- Root/executor README claims no cancellation transport; check current Rust transport before calling it stale.
- New Desk calls collector from a worker thread; contrast established market route's immutable event-loop snapshot. Establish actual race/exposure before asserting a defect.
- Legacy namespace may be an alias rather than a real enforced quarantine; investigate caller graph and actual architecture tests.

Recovery: metrics file complete; no repository files modified. Next inspect Desk context/tests and Rust cancel wiring, then persistence and overlap clusters.


## Checkpoint 2 — independently verified findings

### ARCH-01 — Desk counterfactual results lack their synthetic assumptions and provenance

Classification: confirmed defect in evidence presentation; severity P2 (medium); confidence verified for calculation and strongly supported for UI presentation pending browser.

Affected: `gym-core/src/gym/services/trading/desk_projections.py:219–267`, `gym-core/src/gym/ui/desk-workspace.js:58–75`, `gym-core/src/gym/ui/index.html:125`, `DESIGN.md:210–221`.

The UI always submits gross edge 18 bps and cost 6 bps, neither exposed as editable or displayed assumptions. The service defaults to these same values for an empty request, constructs five arithmetic variants from fixed deltas, and applies crash and depeg multipliers of 0.1 and 0.05. It reads no market, portfolio, decision frame, account or stored replay. Empty input reproduced a 12 bps baseline and the five values NO_TRADE=0, DELAYED=7.5, ALTERNATE_VENUE=10, BUFFER_EDGE_VS_CENTER=13.5, NO_RISK_OVERLAY=9. Default UI controls reproduced a stressed value of -55.5 bps. The response lacks data-source, strategy, time window, exposure model and calibration evidence. The panel and results say Counterfactual Twins/Stress Lab and Baseline net, with no synthetic/illustrative qualifier.

Expected: results explicitly identify a scenario calculator and all assumed values, or are generated from a pinned, reproducible decision/replay with source/time/fidelity. Actual: a research-branded panel can be read as portfolio/strategy evidence despite constant hypothetical inputs. Root cause: API projections and UI contain standalone toy calculations outside the canonical reference/replay model. Impact: operator interpretation and scientific claims; no funded authority is granted. Existing mitigation: response `funded_authority=false`, global disarmed UI, read-only route.

Resolution: immediately label the calculator and surface every assumption; later replace or bind it to reference scenario replay. Prefer existing `api/desk_reference.py` and `services/trading/reference_scenarios.py` with lineage over another engine. Complexity low for labeling, medium for real replay integration. Acceptance: empty/fresh stores cannot display evidence-looking returns; each result has data/strategy/frame/fidelity IDs or an explicit illustrative status; UI EN/FA tests assert provenance and baseline assumptions. Residual risk: any modeled replay still requires venue calibration and cannot establish profitability.

### ARCH-02 — Desk capability catalog diverges from implemented allocation policies

Classification: confirmed defect in capability/operational status projection; severity P2; confidence verified.

Affected: `services/trading/desk_projections.py:120–153,181–207`; `domain/portfolio/meta_allocator.py:14–18`; `docs/architecture/tradinggym-v5.1-implementation.md:18–20` (all under gym-core/src/gym except docs).

Desk advertises `MVO_SHRINKAGE`, `HRP`, `HERC`, `NCO`, `EQUAL_RISK` as MetaAllocator paradigms; the actual MetaAllocator's accepted paradigms are `STATIC_EQUAL`, `EQUAL_RISK_CONTRIBUTION`, `BLACK_LITTERMAN_UNCERTAINTY`, `OPPORTUNITY_CONDITIONED`. Separate HRP or optimizer utilities elsewhere do not establish these five as MetaAllocator modes. `build_strategies_projection()` constructs `operational_integration=VERIFIED` unconditionally; `build_operations_projection(None,None)` succeeds and returns paper-ready flags, proving status is not derived from runtime evidence. Qualification is otherwise conservative (EXPLORATORY/NONE/UNQUALIFIED/PENDING/DISARMED) and blocks custody consideration; preserve these safeguards.

Root cause: independent hardcoded metadata in documentation, API and domain configuration. Impact: an operator or developer cannot rely on the Desk to enumerate supported policies or current integration status. Recommendation: one capability descriptor with explicit source implementation/version, status category (implemented/tested/integrated/qualified/authorized), and optional evidence references; derive modes from the authoritative domain enum/configuration. Runtime health must remain a separate observed projection. Complexity low–medium. Acceptance: enumerate supported policies and instantiate every advertised value; unavailable evidence yields UNKNOWN/PENDING; docs generated or checked against the same manifest. Residual risk: implementation existence remains distinct from deployment/qualification.

### ARCH-03 — File extraction retained hidden reverse dependencies and import-order coupling

Classification: potential maintainability/reproducibility risk with verified structural evidence; severity P2; confidence verified structure, not an observed production failure.

Affected: `collector_catalog.py:19–43`, `collector_streams.py:20–25` in services; `adapters/segments.py:26–27,98,294`; `adapters/persistence/store_replay.py:129–130`; `services/portfolio_replay/replay_helpers.py:25–27`; `services/forward/champion_forward_scorer.py:19–20`; `commands/account_maintenance.py:14–15`.

Seven extracted modules reach back into their owner façade via `sys.modules`. A fresh process importing `gym.services.collector_catalog.parse_asset_count` and calling it with `'2'` raised `KeyError: 'gym.services.collector'`; importing `gym.services.collector` first produced 2. Current established entrypoints import the façade, so this is not evidence that the CLI is broken. The coupling matters when these extracted modules are reused or imported independently and is invisible to ordinary AST import topology/manifest closure. Existing `test_import_boundaries.py:52–74` deliberately checks eager top-level cycles; it does not claim to forbid local or dynamic cycles, so the passing test is not false.

Resolution: extract constants and narrow injectable dependencies to leaf modules; retain compatibility re-exports only at façades. Import standard-library dependencies directly (e.g. `hashlib.file_digest`), avoid reaching through a façade to borrow its imports. Move source-independent action helpers to an `actions/common.py` owner rather than handlers importing `research_actions`. Do not replace these with another service locator. Complexity medium; preserve tests' injected clocks/IO hooks explicitly. Acceptance: new direct-import subprocess tests for intended public helpers, no `sys.modules` back-pointers in active runtime owners, static/runtime graph documents deliberate cycles, frozen replay/contract outputs unchanged. Residual risk: dynamic plugin imports need explicit manifest declarations when introduced.

### ARCH-04 — New Desk result content bypasses English/Persian translation

Classification: confirmed source-level localization defect; severity P3; confidence strongly supported, browser pending.

`ui/desk-workspace.js:9–20,75` hardcodes Custody, Markets qualified, table headers and Baseline net/Stressed net/Twin mode/Net bps. Only the surrounding buttons and controls have translation keys (`workspace-config.js:1043–1051`). `workspace-overview.js:7–9` translates data-t attributes, which the result strings lack. This violates the existing bilingual contract and is especially visible as English content in Persian RTL results. Existing browser smoke checks only five table rows (`tests/browser_smoke.cjs:771–788`); full language/theme scans occur earlier at lines237–268, before these populated panels are opened. Resolve with the common translation/render layer and rerender results on language changes while preserving focus. Acceptance: assert translated result labels for both pre- and post-result language switching; open populated Desk panels during accessibility scans. No evidence yet of a screen-reader violation; browser accessibility tool availability is separately reported.

### ARCH-05 — Documentation navigation and historical citations were not migrated with source moves

Classification: confirmed documentation defect; severity P3; confidence verified.

Mechanical Markdown path scan found 62 missing-target candidates (not 62 operational defects). Current `docs/README.md:29` links to removed `gym-core/src/gym/services/experiments/README.md`; `executor/docs/service-security-status.md:11` links to moved `evidence/2026-11-16-review-branches.md` (actual archive path must be used). Most other candidates are relative file/line citations in historical review reports pointing to deleted/moved experiment modules. Those historic reports must be pinned to their audited commit, not rewritten to imply findings on current code. A data/live file link can legitimately be external runtime evidence; do not call it deleted source. Full candidate list is `02-document-link-candidates.json`.

Recommendation: keep root and package entrypoints current, pin historical code citations to historical commits, and add a doc link check with explicit runtime/external-evidence exceptions. Preserve the reports' content/hashes; create an index mapping old paths to provenance rather than deleting audit history. Acceptance: zero unexplained broken links in canonical current docs, historic citations resolvable at their original commits. Complexity low.

### Disconfirmation and limitations

- Root/executor README statements that real cancellation/protective-exit transport is absent remain supported. `exec-core/spot_lifecycle.rs` adds policy contracts; the only cancellation implementations found in exec-svc are fake execution and offline recovery recording. A `DispatchDelete` enum variant is not native transport. Do not mark this README claim stale merely due to its date.
- `services/legacy/` quarantine has an actual AST guard (`tests/test_import_boundaries.py`), with four explicit reference/frozen-lineage exceptions. It is not simply an unenforced label.
- An exact AST function-body scan (functions >=9 lines, docstring stripped; runtime/scripts/astra-review Python) found no identical-body duplicate clusters. Semantic overlap remains significant, but it should not be described as demonstrated copy-paste duplication.
- Most FinancialStore multi-query snapshot operations explicitly issue BEGIN; the earlier possible generic workflow-read concern is not a finding. Its process-safe BEGIN IMMEDIATE/FULL-synchronous writes, explicit schema-migration transaction and per-commodity domain separation are positive evidence.

Browser checkpoint: original smoke plus targeted read-only probes ran in an isolated copy using a workspace synthetic store. Seed succeeded; Chromium launcher failed to provide CDP because `/usr/lib/chromium/chromium` is absent. An isolated Playwright headless browser download is being attempted before classifying real-browser verification unavailable.

## Checkpoint 3 — dashboard timing, render reproduction, and browser limit

### ARCH-06 — Offline dashboard compares independently latest venue quotes as a current basis

Domain: R/D/N (UX, data engineering, persistence). Classification: confirmed defect. Severity: P2. Confidence: verified. Affected source: `gym-core/src/gym/services/forward/research_dashboard.py:106–138,203–219,407`; renderer `gym-core/src/gym/services/forward/dashboard_charts_js.py:487–499`. Active caller: `gym-core/scripts/build_research_dashboard.py` invokes the builder against the research/live SQLite stores; this is a generated offline dashboard, not the protected executor.

The query groups by venue and symbol and selects independent maximum row IDs. It reads `ts_avail` but discards it from the exported spread rows. There is no maximum observation age or allowed cross-venue time skew. The renderer calls the panel a Live Multi-Venue Observatory and shows a cross-venue basis without observation timestamps. Page generation time cannot substitute for the underlying quote time. Expected: an as-of comparison with disclosed timestamps and a maximum age/skew, or an explicitly unavailable comparison. Actual synthetic fixture: Nobitex midpoint 100 dated 2020-01-01 and Wallex midpoint 200 dated 2026-12-08 produce `nbx_vs_wlx_basis_bps=-5000.0`, without any timestamp or stale flag in the result. This proves acceptance of incomparable observations; it is not evidence that a deployed dashboard actually displayed a stale basis.

Root cause: independent latest-row selection and loss of source clock metadata in the projection. Impact: misleading research/operator interpretation of cross-venue opportunities, spreads, and current venue quality. Downstream: generated HTML charts/tooltips; no demonstrated path to funded execution. Existing mitigation: offline/static nature and disarmed label, neither of which identifies quote age. Resolution: use an explicit dashboard as-of clock; require per-venue quote age, maximum skew and quality; export each source timestamp and freshness state; suppress basis when either observation fails. Keep older data visible only as explicitly historical. Alternative: remove the cross-venue basis until a comparable snapshot exists. Complexity low–medium; dependency: define allowed age/skew per quote cadence. Acceptance: synthetic old/fresh and out-of-order pairs are unavailable; equal-time qualified pairs retain the correct arithmetic; generated labels distinguish build time from quote time. Residual risk: simultaneous quotes still do not establish executable size, fees, inventory mobility or tradable arbitrage.

ARCH-01 and ARCH-04 are additionally verified with actual `desk-workspace.js` executed in a Node VM with a minimal DOM stub and actual response data from the Python probe. The English and Persian cases both rendered `Baseline net`, `Stressed net`, `Twin mode`, `Net bps`, and the English strategy/overview table labels; both submitted hardcoded gross edge 18 and cost 6. This is rendering-string evidence, not visual layout, accessibility-tree, keyboard, screen-reader, or browser interaction validation. See `02-desk-render-results.json`.

Real-browser verification was attempted with a synthetic store and isolated copy of the repository browser smoke. Seeding succeeded and the local API started, but browser CDP timed out. `/usr/bin/chromium` is a launcher whose expected `/usr/lib/chromium/chromium` binary is absent. A bounded Playwright headless-shell installation into the audit directory then failed because its CDN returned `Site Unavailable`; see `02-browser-install.log`. Therefore real-browser/axe/RTL layout validation remains UNVERIFIED in this audit. No passing browser result is claimed. Repository browser checks and historical Edge reports remain repository evidence, not a new independent pass.

The `gstack-workflows:plan-eng-review` skill was read and applied as a final architecture/migration checklist: inspect source first, state constraints, compare alternatives, include acceptance criteria and stop before implementation. This audit remains read-only against tracked source.

Recovery: all six findings have preserved evidence and reproductions. Next complete the explicit responsibility/overlap matrix, file disposition and reversible migration plan, evidence-scoped scorecards, and machine-readable finding register. No tracked repository changes.

## Final architectural assessment

**Recommend selective consolidation inside the existing modular monolith, while retaining the Python/Rust custody boundary and frozen research identities.** The measured inward domain boundary, small installed dependency surface, explicit SQL ownership, protected native authority, and scientific reference hashes are valuable. The main observed weakness is the gap between what a layer actually knows and what its projection claims: illustrative arithmetic becomes a research result, a supported-mode list becomes inaccurate, a static declaration becomes VERIFIED, and an asynchronous quote pair becomes a live basis.

This review found no basis for a framework replacement, microservice decomposition, language consolidation, or blanket deletion of legacy code. Those moves would increase the number of financial, scientific and operational contracts requiring requalification. Small ownership repairs can address the demonstrated problems without replacing working machinery. This is a design recommendation, not authorization to implement it.

### Responsibility and runtime map

The API/CLI are composition entrypoints, Python domain objects own pure rules, adapters own IO, services coordinate use cases, and Rust retains a separate protected authority boundary. The observatory's market SQLite/archive, research/job stores, simulated financial ledger and native custody state serve different consistency/authority purposes. Treating them as one database would hide distinctions that currently help prevent research output from becoming authority.

```mermaid
flowchart TD
  UI["Local EN/FA workspace"] --> API["Loopback API and job submission"]
  CLI["CLI and scheduled research"] --> S["Python application services"]
  API --> S
  S --> D["Pure domain rules"]
  S --> A["Persistence and venue adapters"]
  A --> DB["Market, research and simulated journal stores"]
  S -. "dynamic facade access" .-> H["Extracted helper modules"]
  H -. "reverse dependencies" .-> S
  F["Forward scripts and offline dashboard"] --> D
  F --> DB
```

This diagram describes the inspected research runtime. The protected Rust service is a separate process/product boundary. Shared versioned tickets, receipts and arithmetic fixtures do not authorize a research process to submit a funded order. Current source cancellation policy types do not prove that the native service has cancellation transport; the documented installation ceiling remains material.

### Quantified maintainability baseline

| Purpose | Tracked files | Bytes | Physical text lines |
|---|---:|---:|---:|
| Python runtime | 374 | 3,261,352 | 67,647 |
| UI assets | 24 | 479,543 | 4,741 |
| Python/UI tests | 374 | 2,246,780 | 45,202 |
| Rust runtime | 62 | 657,508 | 18,311 |
| Rust tests | 49 | 314,134 | 9,234 |
| Research/utility scripts | 70 | 543,179 | 10,935 |
| gym-core documentation | 27 | 243,708 | 2,808 |
| Root docs/review evidence | 432 | 40,781,261 | 474,099 |
| Evidence directory | 151 | 3,576,856 | 43,471 |
| Other tracked material | 88 | 1,702,351 | 12,879 |

These categories total 1,651 files and 53,806,672 bytes. Physical lines include generated research tables/JSON; 474,099 lines under docs are not 474,099 lines of hand-maintained prose. No semantically meaningful target is achieved by deleting lines alone. `02-architecture-metrics.json` has file-level measurements. `02-architecture-metrics-reproduce.py` independently reproduced the file/byte/module/edge/SCC/clone counts without changing source. Size is measured on the pinned checkout, not a shallow estimate of repository history or runtime data size.

The 374 runtime Python modules contain 1,640 internal static import edges and six SCCs when function-local and conditional imports are included. Eager top-level cycles are separately prohibited by repository tests. The domain has zero upward imports into services/adapters/API/commands. Large fan-in to `domain.model`, `strategy` and `market_models` is consistent with shared domain types. CLI/research dispatcher fan-out merits scrutiny when adding features; it does not by itself establish a god object. Seven dynamic back-pointer owners are the more concrete issue.

Exact-body duplicate detection found zero identical Python function-body clusters meeting its threshold (physical span at least nine lines, docstring stripped, argument/body identifiers and literal values retained; runtime, scripts and astra-review Python). This cannot detect semantic duplication, renamed-variable clones, duplicated short financial rules, HTML/JS templates, or cross-language algorithms. `02-architecture-consolidation.csv` records twelve semantic responsibility clusters with actual consumers, status, canonical ownership and migration constraints.

### Persistence and bounded performance observations

`FinancialStore._write()` enables FULL synchronous behavior and BEGIN IMMEDIATE; initialization runs its schema transitions inside that transaction. `sqlite_migrations.execute_schema()` executes complete statements individually instead of releasing the lock through `executescript`. Snapshot methods explicitly open transactions across their multi-query reads. This is substantively stronger than treating every database access as a generic connection helper. Keep simulated account scope, journal identity, immutable event history, query projection and native custody authority distinct.

The earlier hypothesis that the generic workflow reader necessarily produced inconsistent snapshots was rejected after inspecting actual snapshot callers. No universal corruption or race claim is made. Local hash chains and immutable triggers provide integrity evidence within their threat model; the architecture review does not certify malicious-host tamper resistance. Native security and actual crash/recovery results belong to the parent execution/security workstream.

Two bounded microbenchmarks characterize possible growth pressure. They ran the actual JSONL reader and actual dashboard quote query on synthetic local files/SQLite rows, five warm-cache samples at each size:

| Synthetic records | JSONL bytes | Median complete JSONL read | Median latest-quote SQL |
|---:|---:|---:|---:|
| 10,000 | 558,890 | 16.645 ms | 0.573 ms |
| 100,000 | 5,688,890 | 127.801 ms | 5.497 ms |

SQLite `EXPLAIN QUERY PLAN` reported `SCAN venue_quotes USING COVERING INDEX idx_venue_quotes_venue_sym_ts`; the grouped maximum-ID query visits the historical index. `snapshot_io.read_jsonl_records` materializes the full text and records. `forward/io_utils.append_jsonl_locked` uses this reader under its journal lock for duplicate-slot detection. Consequently append/dedup cost grows with retained history. These are measured/design scaling characteristics, not evidence that a deployed SLO is breached. Synthetic rows are narrow, caches warm, and other audit jobs may share CPU. Full traces, storage growth rates, end-to-end throughput, retention limits, network load, Windows memory behavior and long-run p95/p99 latency remain UNVERIFIED. The root's ingestion/full-suite results are separate evidence and should not be substituted for operational capacity.

Recommended performance work is conditional: first retain per-action duration/queue age and bytes/rows, define expected retention and batch cadence, and benchmark a representative anonymized snapshot. If growth becomes material, maintain a timestamp-aware latest-qualified quote projection or perform indexed bounded lookups; use a durable dedup index/checkpoint for a new journal format rather than rescanning an unbounded JSONL file. Preserve old journal bytes and version the new format. Do not introduce a distributed database or optimize the small Desk arithmetic based on these results.

The research job supervisor executes a controlled serial queue and disposable allowlisted subprocesses with deadlines/resource limits. This favors collector/UI responsiveness and clear interruption semantics over parallel throughput. Preserve boundedness; raise concurrency only after measuring memory, writer contention and disk exhaustion on representative workloads.

## Target design and explicit consolidation decisions

### Three feasible choices

| Option | Correctness / scientific identity | Custody / operations | Maintainability and performance | Migration effort and reversibility | Decision |
|---|---|---|---|---|---|
| Incremental fixes only | Fix labels, stale comparisons, exact metadata drift; preserves current outputs otherwise | Existing boundaries retained | Fast but leaves hidden facade coupling and dual IO/manifest ownership | Small, highly reversible | Appropriate immediate batch |
| Selective consolidation | One owner per active financial effect, IO primitive and capability fact; preserve frozen engines and independent numerical oracles | Native boundary unchanged; versioned interfaces and rollback retained | Removes concrete ownership conflicts; enables measured query/journal improvements | Medium, staged and reversible | Recommended target |
| Broad engine/UI/platform rewrite | Requires financial, causal, scientific and artifact-identity requalification | Recreates deployment/authority risks without demonstrated necessity | Potential eventual uniformity, but introduces unproven replacements and migration backlog | Large, least reversible | Reject unless future requirements demonstrate that existing architecture cannot meet a specific acceptance gate |

No numerical effort estimate is justified from source review alone. The migration sizes above are relative. A narrowly shared primitive is appropriate when it removes duplicated knowledge; a new abstraction is not justified merely because several filenames contain portfolio, risk or venue.

### Proposed tree (additions are narrow owners, not a new framework)

```text
Trade/
  gym-core/src/gym/
    domain/
      accounting/              authoritative simulated account rules
      execution/               planning and workflow rules
      forecasts/               proposal and evidence contracts
      instruments/             units and scales
      portfolio/               allocation policies
      strategies/              specialist controllers
      paper_ledger.py          frozen reference bytes retained
    adapters/
      atomic_text.py           one tested atomic publication primitive
      snapshot_io.py           bounded/documented snapshot readers
      archive_policy.py        proposed leaf archive constants, if needed
      persistence/             transactional SQL ownership retained
    services/
      actions/common.py        proposed source-independent dispatch helpers
      collector_policy.py      proposed leaf limits/configuration
      provenance.py            proposed shared source-closure primitive
      trading/                 WorkflowOMS, reference adapters and projections
      forward/                 explicit versioned research lineages
      legacy/                  continuity namespace with removal criteria
    api/                       request/response and authentication boundaries
    ui/                        existing bilingual modules, provenance-aware rendering
  executor/                    protected authority remains separate
  contracts/                   versioned cross-language wire and arithmetic fixtures
  docs/
    README.md                  current documentation index
    adr/                       decisions and supersession metadata
    architecture/              current design and commit-pinned historical reviews
  evidence/                    immutable research/review artifacts and index
```

The existing domain subpackages are retained. The only proposed new leaf owners solve observed coupling: `collector_policy` avoids catalog/streams reaching back into collector; `archive_policy` avoids archive helpers borrowing store globals; `actions/common` avoids handlers importing their dispatcher; `provenance` allows a reusable closure implementation while retaining separate lineage-specific manifest schemas. If a proposed file would contain only a one-off value with no shared responsibility, import directly or pass the dependency instead of creating it.

```mermaid
flowchart TD
  Entry["API, CLI and job composition"] --> Projection["Observed capability and evidence projection"]
  Entry --> Work["Application workflows"]
  Projection --> Read["Verified read models"]
  Work --> Rules["Pure domain and contracts"]
  Work --> IO["Canonical persistence and IO owners"]
  Read --> IO
  IO --> Store["Separate scoped stores"]
  Work --> Leaf["Leaf policies and explicit dependencies"]
  Frozen["Frozen research adapters"] --> Rules
  Frozen --> Version["Versioned outputs and preserved receipts"]
```

Dependency rules: domain remains IO-free; adapters do not import services/API; services do not import API; composition roots may depend inward; extracted helpers do not dynamically borrow facade globals. Only designated persistence owners mutate financial/governance tables. New account effects use WorkflowOMS/FinancialStore, while retained historical ledgers stay behind explicit reference adapters. Separate stores and custody state remain separate. Static library existence, integration tests, prospective evidence, economic qualification, host certification and owner authorization remain distinct facts. UI/API can project a fact only with its type, provenance and time, and cannot infer authorization from a research score.

### Exact disposition and old-to-new mapping for proposed changes

| Existing path/symbol | Action and canonical destination | Affected consumers / contracts | Preservation / deletion rule |
|---|---|---|---|
| `services/trading/desk_projections.py:run_counterfactual_twins` | Modify in place to disclose assumptions immediately; use existing reference scenario workflow for genuine replay | `api/desk.py`, `ui/desk-workspace.js`, Desk tests and v5.1 capability doc | Retain old schema only with explicit illustrative semantics; no silent result reinterpretation |
| `desk_projections.py:build_strategies_projection` | Derive supported allocator names from `domain/portfolio/meta_allocator.py:AllocationParadigm`; static claims become declared capabilities | Desk API/UI and implementation matrix | No VERIFIED status without a traceable integration/evidence reference |
| `ui/desk-workspace.js` strings | Modify in place using `workspace-config.js` translations and common renderer | Language switching, dynamic tables and browser smoke | Preserve focus, form drafts, event wiring and numerical direction |
| `forward/research_dashboard.py:_query_latest_venue_spreads` | Modify snapshot query and payload contract with source clocks/quality/skew | `dashboard_charts_js.py`, dashboard generator, tests | Unavailable comparison for stale or skewed pairs; source time never replaced by build time |
| `collector_catalog.py:_c`, `collector_streams.py:_c` | Extract shared limits/configuration to proposed `services/collector_policy.py`; pass injected IO/clock where used | `services/collector.py`, catalog and stream tests, façade reexports | Characterize monkeypatch hooks before moving; no new runtime service locator |
| `adapters/segments.py:_store` | Direct stdlib imports; move genuinely shared archive constants to proposed `adapters/archive_policy.py` | `adapters/store.py`, archive read/write/recovery tests | Preserve record encoding, hashes, chunk ordering and recovery behavior |
| `adapters/persistence/store_replay.py` facade lookup | Use explicit contracts/imports or constructor dependencies already owned by persistence | `financial_store.py`, recovery/replay tests | Preserve private mixin contract during transition; do not broaden SQL writers |
| `portfolio_replay/replay_helpers.py` and `commands/account_maintenance.py` back-pointers | Move stable helper dependencies to leaf owner or pass explicit callables | `services/portfolio.py`, `commands/maintenance.py`, CLI public command syntax | Keep import compatibility through a bounded release/deprecation period |
| `forward/champion_forward_scorer.py` facade lookup | Direct local contract/parameter dependency, preserving old lineage version | `champion_forward_journal.py`, scorer CLI/tests | Changes affecting research identity require new cohort/version; do not overwrite old journals |
| `services/actions/*` helper imports from dispatcher | Extract source-independent helpers into proposed `actions/common.py`; leave dispatch in `research_actions.py` | CLI/API/job action keys and worker protocol | No catalog/action authority expansion; public result/error shape remains stable |
| `forward/io_utils.py:write_text_atomic` | Delegate to `adapters/atomic_text.py:write_text` with explicit mkdir behavior; retain JSON serializer wrapper | Champion/leader/v2 journal receipts and operational health | Preserve encoding, sorted keys, whitespace/newline and content hashes; release/version effect is explicit |
| `trading/reproducibility.py:_source_closure` and `forward/io_utils.py:semantic_engine_digest` | Extract closure implementation to proposed `services/provenance.py` once quant Q08 input completeness is fixed | Reference manifests and forward cohort IDs | Separate manifest schema/versions; intentional dynamic dependencies declared; legacy hashes remain reproducible |
| `domain/performance.py` / v3 DSR alternative | Quant-approved canonical DSR owner in performance; retain old artifact interpretation | Metrics/report/tests; do not remove other active v3 gates/denomination checks | Independent statistical oracle survives; old reports retain historical formula/version |
| `PaperTicketLedger` | Retain and mark compatibility/library-only until external-consumer evidence | `tests/test_single_engine_parity.py`; no current internal runtime caller found | No deletion based solely on static references |
| `domain/paper_ledger.py`, legacy service owners | Retain frozen bytes/continuity paths | Reference, promoted and forward workflows; checkpoint obligations | Whole-workflow retirement only after explicit protocol/consumer review and reproducible archive |
| `docs/README.md:29`, executor security status link | Correct current navigation; point to existing archive | Current indices/runbooks | Preserve archived evidence bodies and hashes |
| Historical review relative source links | Add reviewed-commit links or adjacent provenance index | Historic review readers | Never silently point old finding to unrelated current lines |

All unspecified tracked files are retained by default. `02-architecture-file-disposition.csv` covers all 1,651 paths with an explicit preservation or unknown classification. Its complete inventory is not a claim that every file has a complete semantic review. No entire implementation is classified proven dead by this subaudit.

### Dependency-ordered, reversible migration batches

**Batch 0 — Freeze baselines and truthful presentation.** Save the pinned source/version, current response fixtures and raw historical receipts; correct ARCH01/02/04 labels and advertised enum values; fix two confirmed current documentation links. Relevant files are the first three rows and documentation rows above. Acceptance: empty-store and real-source result cases distinguish illustrative, observed, historical, unknown and authorized; EN/FA labels match; supported enum round-trips. Rollback: restore UI/API code together with its versioned response semantics. This is the smallest change and has no financial-engine or schema effect.

**Batch 1 — Correct comparable market evidence.** Change the dashboard query/payload/render trio for ARCH06. Establish the age/skew/quality policy before implementing the join. Acceptance: synthetic old/fresh, out-of-order, excessive-skew, missing-venue and simultaneous-valid cases; separate build/source clocks. Rollback: restore generator version, keep prior HTML artifacts immutable, mark the old comparison unqualified. Do not discard raw venue rows.

**Batch 2 — Remove facade reverse dependencies.** One owner at a time: collector, archive, persistence replay, portfolio helpers, command helpers, action common helpers, and forward scorer last. Preserve compatibility reexports. Characterize existing injected clocks/IO hooks and error contracts first. Acceptance: intended public helpers import in a clean subprocess, eager import DAG remains valid, domain/adapters/services constraints pass, complete affected behavior fixtures match. For archive and financial helpers, add interrupted-write/replay checks and independent accounting oracles appropriate to that boundary. Rollback: one bounded commit per owner; no database format change in this batch.

**Batch 3 — Consolidate publication and manifest mechanics.** Share the atomic-text primitive without changing bytes; only then adopt a complete dependency/input manifest in a new forward cohort version. Quant-owned Q08 input-identity defect is a prerequisite. Acceptance: failure before replacement preserves last complete receipt; same-process concurrent writes stage uniquely; canonical JSON bytes remain stable; every influential code/input change changes new identity; untouched legacy reproducer remains exact. Rollback: revert active callers/version selection, never rewrite an existing cohort/journal identity.

**Batch 4 — Make integration claims evidence-backed.** Bind Desk integration statuses to actual controller/allocator/evaluator entrypoints and evidence receipts. Keep research, prospective, economic, operational, host and owner states separate. Wire only a bounded pilot/reference workflow when its semantics and tests are established; do not wire every uncalled library to justify its existence. Acceptance: a failed/missing evidence record yields pending/unavailable; qualification evaluator status and the projection agree; no automatic arming or custody escalation. Rollback: return to honest declared-capability-only projection.

**Batch 5 — Conditional performance and retirement.** Use representative workload telemetry to decide whether latest-qualified quote tables or indexed journal dedup are needed; introduce new schema/version with dual-read comparison and backup/restore proof. Retire a full old workflow only after its CLI/API/Windows tasks/notebooks and frozen protocol obligations are inventoried. Acceptance: representative memory/latency/disk budgets, exact replay parity where promised, crash/restart/idempotency and archive accessibility. Rollback: retained original store/journal reader and immutable source/data snapshots. No destructive migration is proposed without an actual operational requirement.

### Architecture enforcement

Keep existing import layers, four-runtime-dependency assertion, frozen ledger hash, SQL-writer ownership, eager DAG and complexity ratchet as CI gates. Add focused gates for intended public helper imports, advertised enum/implementation parity, evidence state provenance, stale quote comparison, dynamic EN/FA results and current-document link validity. Shared cross-language fixtures remain gates; independent numerical and financial oracles must not simply call the canonical implementation they are supposed to validate.

Use semantic overlap inventories, file size, raw branch proxies and unused-symbol candidates as advisory review aids. Static non-reference is not proof of dead code. Track compatibility-owner removal criteria and reviewed commits, and periodically review them at the checkpoint. Avoid a new mandatory full-browser/benchmark gate for every documentation edit; run affected suites by risk and retain full required CI gates. Browser smoke should exercise populated Desk states before its accessibility scans and record actual viewport/theme/language conditions.

### Changeability scenarios

| Change | Owners that must change | Current friction / preservation requirement |
|---|---|---|
| Add a venue | Venue adapter/metadata, instrument normalization, recorder/provenance projection, certification/cost evidence and protected transport if ever authorized | Keep per-venue semantics; shared clocks/quality contract prevents the dashboard from manufacturing a comparable quote |
| Add an instrument | Scale/denomination rules, venue lot metadata, accounting valuation/risk, fixtures and display formatting | Preserve exact quanta and separate TMN/IRR/USDT meanings; a display alias must not silently change a research cohort |
| Change fees or rounding | Canonical financial rule/model, shared fixture/oracle, reference version and manifests | ADR0005 explains why exact native sizing can change historical contextual identities; never silently replace rounding |
| Add a strategy | Pure controller/proposal, independent qualification evidence, allocator compatibility, orchestration, capability projection and UI | Today library existence and integration are too easy to conflate; explicit status source reduces duplicated metadata |
| Change risk policy | Pure policy, admission/lease workflow, validation fixture and guarded projection | Preserve owner authorization and account scope; configuration must be bound to the decision/evidence |
| Migrate a wire contract | Versioned contract/schema, Python producer/consumer, Rust parser/authority and shared fixtures | Keep explicit compatibility window; a shared DTO must not collapse trust boundaries |
| Correct accounting invariant | Canonical accounting domain + authorized persistence writer, replay/migration audit and independent oracle | Frozen research oracle remains intact; changed interpretation requires a new lineage, not edited evidence |
| Extend Desk results | API typed/provenance response, existing renderer, EN/FA keys, populated-state browser tests | Correct ARCH01/02/04 now so new panels inherit honest metadata rather than static status strings |

## Documentation ownership and knowledge preservation

`02-architecture-documentation.csv` assigns twelve documentation families a proposed owner, canonical purpose, disposition and specific reference update. The canonical hierarchy should be simple: root README states current scope/ceiling; PRODUCT states objective and checkpoint; DESIGN states user-facing meaning; package READMEs/runbooks explain operation; versioned contracts/fixtures define normative interfaces; ADRs record decisions and supersession; current architecture documents describe verified integration; dated reviews/evidence remain historical with commit/source/input identity.

The current root README's disarmed/zero-funded-loss-budget language is a strength. The no-real-cancel-transport claim was tested against source reachability and was not declared stale merely because the README predates new policy types. By contrast, the v5.1 implementation matrix lists MetaAllocator modes that the enum does not accept, a concrete current contradiction. Treat successful historical Edge smoke and old performance figures as dated receipts, never as current independent validation. Existing review reports should be preserved even when findings were fixed. A supersession/index record should connect historical finding, fixing commit, current verification and remaining limit.

Two current navigation fixes are confirmed, but the mechanical missing-target count is deliberately not treated as 62 operational defects. Path-valued data/live links may represent unavailable runtime data; historical code references require their original commit. A canonical-doc link gate should allow documented runtime/external artifacts and should not reward deleting inconvenient evidence. Adding another omnibus roadmap would worsen duplicated status ownership; keep one current product checkpoint and link research proposals to it.

## Verification, reproducibility and exact limits

### Commands and preserved outputs

All commands ran outside tracked source except read-only `rg`, source reads, `git ls-files`/`rev-parse` and imports. Audit scripts write only under `/workspace/scratch/d0ff2123179f/tradinggym-audit`. Python commands use the parent's locked isolated environment and the pinned checkout's source; no native venue order, arm, credential operation, repository patch, publication or deployment was performed.

From `/workspace/scratch/d0ff2123179f`:

```bash
tradinggym-audit/.venv/bin/python tradinggym-audit/02-architecture-metrics-reproduce.py
PYTHONPATH=/workspace/scratch/d0ff2123179f/Trade/gym-core/src tradinggym-audit/.venv/bin/python tradinggym-audit/02-architecture-probes.py
/opt/codex/runtimes/codex-primary-runtime/dependencies/node/bin/node tradinggym-audit/02-desk-render-probe.cjs
PYTHONPATH=/workspace/scratch/d0ff2123179f/Trade/gym-core/src tradinggym-audit/.venv/bin/python tradinggym-audit/02-architecture-performance.py
```

Observed outputs:

- Metrics: commit `3459570ee606ccaf9a794bd7588503891012242f`; 1651 files; 53806672 bytes; 374 modules; 1640 edges; empty domain-upward list; six SCCs; zero qualifying exact-body clone groups. Exit 0.
- Architecture probe: wrote `02-architecture-probe-results.json`. Exact structured outputs include 12/-55.5 bps default cases, four real allocator enum values, paper-ready without collector, the fresh-import KeyError/facade-first success, and -5000 bps asynchronous venue basis. Exit 0.
- Node DOM probe: wrote `02-desk-render-results.json`; both language cases retained English result labels and submitted gross18/cost6. Exit 0. No browser assertion.
- Performance: wrote `02-architecture-performance-results.json`; Python 3.11.18, SQLite 3.53.1, Linux host, two bounded sample sizes, five samples each. Exit 0. Exact plan and median results preserved.

The real-browser attempt used the isolated copied smoke `02-browser-smoke-extended.cjs`, with `GYM_PYTHON` pointing to the locked audit interpreter, `GYM_BROWSER=/usr/bin/chromium`, `TMPDIR` under the audit workspace, and `GYM_SCREENSHOT_DIR` under `browser-results`. The added section only records Desk label/assumption observations; it does not relax the repository assertions. Output: `Error: Timed out: browser CDP` at line 126. Direct launcher inspection confirmed its binary absent. The subsequent bounded install command was:

```bash
PLAYWRIGHT_BROWSERS_PATH=/workspace/scratch/d0ff2123179f/tradinggym-audit/browser-cache /opt/codex/runtimes/codex-primary-runtime/dependencies/node/bin/node /opt/codex/runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/cli.js install chromium --only-shell
```

It failed with HTTP 403 and `Site Unavailable` from the Chromium CDN. Both attempt logs are preserved. No visual screenshot, actual browser interaction, fresh axe result, keyboard traversal, mobile breakpoints, theme contrast or screen-reader result is claimed.

The parent coordinated full pytest, lint, complexity, CI and security verification, avoiding redundant broad suites here. Parent report `04-execution-security-operations.md` records the successful second local Python run: 2,562 passed, 28 skipped, 3 warnings, 35 passing subtests in 164.13 seconds. The first run's DiskLow cases were caused by the 4.9 GB `/tmp` filesystem being smaller than the project's 5 GiB safety floor. The second run used workspace temporary files without weakening the guard. Those details and exact remote CI results belong to the parent report; they should not be turned into architecture-specific proof of browser accessibility, native installed-host behavior, financial correctness or profitability.

### Additional observations not elevated as findings

- Malformed `stress` values of list/string/integer produce AttributeError in the calculator; the API catches ValueError/TypeError. This is a localized error-contract hardening candidate saved in the probe, not one of the six significant findings. Validate request shape at the API boundary if the calculator is retained.
- Desk projection reads the mutable collector from a worker thread. Existing market routes capture their snapshots on the loop thread. No reproducible race or incoherent financial effect was established here, so no confirmed concurrency defect is asserted. An immutable observation snapshot would simplify the projection contract.
- A dynamic facade lookup is verified in seven owners. The observed standalone import failure does not prove any established CLI path fails.
- A standalone library with only test/re-export references is not automatically dead or deceptive. The issue is representing it as integrated without evidence, and keeping its public/deprecation status explicit.
- A source integrity hash does not prove independent authenticity against an owner who can replace both data and receipts. No universal tamper-proof claim is certified by this architecture audit.
- Prior dated reviews contain related freshness and research warnings, inspected only after recording the independent preliminary assessment and current probes. ARCH06 concerns the currently reachable dashboard projection; it is not a claim that a previously fixed forward execution pricing path regressed. Quant-owned statistical/cohort findings are referenced in consolidation only, not duplicated in the architecture finding count.

### Coverage and scoring

All 1,651 tracked files were mechanically inventoried. This reviewer's conservative final semantic coverage is 16 full-file reads and 41 targeted-file reads, plus 19 search-only files; the remaining 1,575 files have mechanical-only coverage in this subaudit. Every runtime Python module was AST-scanned. Full-file read means the content was read, not exhaustive formal verification of every behavior. `02-architecture-coverage.tsv` records a single unambiguous status per file and supersedes earlier broad/full labels where tool output had been truncated. Team coverage must merge other reviewers' records; these counts do not claim a complete line-by-line audit of the repository.

Eighteen subsystem scorecards in `02-architecture-scorecards.json`/CSV assess only evidence-supported dimensions. Scores are provisional judgments on the prompt's 0–10 scale, not percentages. Financial integrity, scientific integrity, security, production readiness and installed-host operation are mostly UNVERIFIED in this child review because specialist evidence is required. A high architecture boundary score cannot compensate for a failed financial, scientific or authority gate. The generic Desk and offline dashboard receive low presentation-correctness scores based on reproduced behavior, while pure domain boundaries and financial ownership score strongly for inspected architecture. No aggregate average is recommended.

### Open evidence needed before broader readiness claims

1. Real-browser populated Desk verification in EN/FA, RTL, light/dark, keyboard and accessibility states on an installed executable; retain screenshots/axe results and exact environment.
2. Observed specialist/MetaAllocator/qualification/treasury orchestration with traceable input/output receipts, separate from unit-test/library availability.
3. Representative long-duration collector/research/financial-store coexistence measurements, resource budgets, backup/restore and interruption evidence on the owner host.
4. Complete external consumer inventory before removing compatibility ledgers, old CLI paths, script entrypoints or any frozen research workflow.
5. Quant-approved canonical statistics and complete source/input identity for any forward cohort migration.
6. Native installed-host authority and transport qualification, which cannot be inferred from domain enums, UI DISARMED strings or Linux unit tests.

## Commit-pinned source index and artifact manifest

The complete per-finding source ranges/URLs and full required finding fields are in `02-architecture-findings.json`. Primary entry links:

- ARCH01: [generic counterfactual implementation](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/trading/desk_projections.py#L219-L267) and [UI submission/result](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/ui/desk-workspace.js#L58-L75).
- ARCH02: [Desk allocator catalog](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/trading/desk_projections.py#L120-L153) and [actual allocation enum](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/portfolio/meta_allocator.py#L14-L18).
- ARCH03: [fresh-import back-pointer](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/collector_catalog.py#L19-L43).
- ARCH04: [untranslated result rendering](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/ui/desk-workspace.js#L9-L20).
- ARCH05: [current docs index](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/docs/README.md#L29) and [executor evidence link](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/executor/docs/service-security-status.md#L11).
- ARCH06: [latest venue query and discarded times](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/forward/research_dashboard.py#L106-L138) and [live chart projection](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/forward/dashboard_charts_js.py#L487-L499).

| Artifact | Purpose |
|---|---|
| `02-architecture.md` | This gradual report, findings, strengths, current/target diagrams, explicit old/new map and reversible migration |
| `02-architecture-findings.json` | Six findings, five strengths, all mandatory fields and commit-pinned sources |
| `02-architecture-consolidation.csv` | Twelve semantic overlap clusters, canonical owners, active consumers and preservation gates |
| `02-architecture-file-disposition.csv` | Every tracked path, explicit retained/unknown/historical/compatibility disposition |
| `02-architecture-documentation.csv` | Twelve documentation families, proposed ownership/freshness/disposition |
| `02-architecture-scorecards.json`, `.csv` | Eighteen evidence-scoped subsystem scorecards with uncertainty |
| `02-architecture-coverage.tsv`, `02-architecture-coverage-summary.json` | Mechanical vs search vs read coverage reconciliation |
| `02-architecture-metrics.json`, `02-architecture-remeasurement.json` | File/import/function baseline and independently rerun summary |
| `02-architecture-exact-duplicates.json` | Exact-body scan result, empty qualifying set |
| `02-document-link-candidates.json` | Missing-target candidate list; requires contextual classification |
| `02-architecture-probes.py`, `02-architecture-probe-results.json` | Synthetic Desk/import/dashboard reproductions |
| `02-desk-render-probe.cjs`, `02-desk-render-results.json` | Actual Desk JS in a minimal DOM stub; explicitly not browser/layout evidence |
| `02-architecture-performance.py`, `02-architecture-performance-results.json` | Bounded synthetic query/JSONL scaling observation |
| `02-browser-smoke-extended.cjs`, `02-browser-smoke.log`, `02-browser-install.log` | Failed real-browser attempt and bounded installation fallback |
| `02-architecture-metrics-reproduce.py`, `02-build-registers.py`, `02-finalize-coverage.py` | Reproducible audit artifact generation, outside source |

Final recovery checkpoint: architecture subaudit complete at the pinned commit. Six findings and five strengths recorded; no source changes, deployment or trading actions. Parent can merge the JSON registers and coverage, persist this snapshot, and reconcile quant-owned statistics/cohort identity and root-owned security/CI. Remaining evidence is explicitly listed rather than silently assumed. The real-browser environment is the only attempted architecture verification blocked by tool/runtime availability.

Artifact validation completed: all `02-*.json` files parse; all 38 commit-pinned finding/strength source ranges point to existing lines; coverage and disposition each contain exactly 1,651 matching unique paths. `git status --short` emitted no entries; `git rev-parse HEAD` remained `3459570ee606ccaf9a794bd7588503891012242f`. This validates artifact consistency and unchanged checkout, not additional product behavior.
