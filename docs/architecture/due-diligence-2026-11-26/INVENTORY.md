# Architecture, assets and ownership inventory

This is a subsystem inventory backed by enumerated source files, manifests, routes, store documentation and traced code. “Mature” means relatively well-developed local implementation; it does not imply production or financial qualification. Criticality describes damage from incorrect behavior, not exposure to funded trading today.

The complete file list and hashes are in `file-inventory-current.json`. The baseline Python import/function inventory is `python-dependencies.json`; it predates the added promotion-study module. The reviewed source snapshot has 1,197 non-report/non-temporary files. It includes 102 downloaded venue-reference assets; these are supporting references, not 102 application modules.

## Components and execution ownership

| Component / source owner | Purpose and dependencies | Criticality / maturity | Main risk and improvement |
|---|---|---|---|
| `gym-core/src/gym/cli.py`, `commands/` | CLI entry points into collection, research, operator and maintenance services | High / implemented | Broad dispatch ownership; publish supported command/profile matrix and exact invocation receipts |
| `adapters/` public venue clients | REST/WebSocket decoding, market/candle/account observations; aiohttp and venue schemas | High / implemented with fixtures | API drift, timestamp/unit ambiguity; preserve raw responses, bounded decoding and explicit unsupported shapes |
| `services/collector.py` | Async ingestion, normalized publication and heartbeat; adapters/store/raw archive | High / locally tested | Shared-loop blocking and single-host failures; bounded writer ownership and measured lag |
| `adapters/store.py`, store readers | SQLite schema, queries, immutable observations and publication watermark | High / locally tested | Writer contention and migrations; snapshot reads, restore parity and version gates |
| Raw archive writer/manifests | Compressed original messages with segment/sequence/hash references | High / implemented | Raw/SQL consistency, disk growth, open segment loss; joint restore validation and capacity forecast |
| Hourly/multi-venue recorder scripts | Extend candle and cross-venue coverage | High / scheduled | Mutable runtime and partial input coverage; locked runtime profile and expected-slot manifests |
| DataPortal / timeframe panel | Causal market inputs and candle availability for research | High / locally tested | Event-time vs receipt-time confusion; cutoff metamorphic tests and per-run provenance |
| `domain/sim.py`, paper services | Single-market modeled fills, costs, positions and reports | High / locally tested | Modeled queue/liquidity differs from real execution; calibrated assumptions and conservative uncertainty |
| `services/portfolio.py` and portfolio domain | Shared cash, allocation, FX, accounting, replay | High / locally tested | Cross-currency/reduction/order semantics; preserve conservation and versioned cost policy |
| Strategy registry/domain signals | Parameterized indicators and readiness contracts | Medium–High / implemented | Repeated selection, warmup/gaps; record full trial family and causal feature tests |
| Research protocol/ledger / final-run | Hypotheses, attempts, holdout consumption, qualification evidence | High / implemented but evidence-sensitive | Bypass through ad-hoc study runners; one manifest and promotion contract for all paths |
| Replay checkpoints/session scheduler | Resume and prospective decision orchestration | High / implemented | Partial progress and identity mismatch; exact checkpoint and receipt compatibility |
| Champion v1/v2 journals/scorer | Scheduled model + allocation decisions and paper scoreboard | High / active, semantic gaps | F01–F04/F08: cohort, scoring, prices, locks and snapshots |
| Other forward journals | Leader/breadth/funding/mix observations | High / implemented; maturity varies | Continuity, cohort and cost-policy drift; apply the same evidence contract |
| `services/experiments/` studies | Historical GRU, Bellman, adaptive, cross-layer, treasury, netting and related research | Medium–High / exploratory | Separate manual economic engines and selection bias; common kernel plus explicit diagnostic labels |
| New promotion/revival study | Historical promotions, fork/netting/deferral/ceiling diagnostics | High for decisions / exploratory | F16–F19 invalidate stronger evaluation/verification claims; repair before promotion reliance |
| Model artifacts and GRU engine | Load frozen inference weights; NumPy/research dependencies | High / paper only | Model hash alone does not freeze features/engine/parameters; validate full manifest and loadable shapes |
| Advisory/provider integration | Optional bounded research assistance, connections and evidence-linked notes | Medium / capability-specific | Configuration does not prove inference/grounding; no order authority, no hidden paid inference, retain explicit evidence limits |
| `api/` aiohttp service | Loopback data/UI/research/operator API | High / implemented | F10 blocking reads; preserve token/Host/origin boundaries, bounded responses and narrow relays |
| `ui/` browser workspace | Nine EN/FA destinations, markets/research/account/operations/safety/health/rules/backups | Medium–High / browser smoke passed | Alerts fail silently in some outages; shared globals; incomplete automated accessibility audit |
| Offline research dashboard | Portable HTML presentation of study/forward evidence | Medium / implemented | Stale receipts and labels can mislead; show generation/identity/completion and claim class |
| `exec-core` | Exact-money and admission primitives; serde/sha2 | Critical / locally tested | Preserve arithmetic and bounded domains; optional Python kernel must match byte/economic contracts |
| `exec-ipc` | Canonical review/stop/wire codecs; serde | Critical / locally tested | Identity/size/version ambiguity; golden fixtures and malformed-input properties |
| `exec-store` | Durable hash-chain ledger; rusqlite/sha2/fs2 | Critical / locally tested | Single-writer, corruption, retention; replay/fault/backup tests and independent custody evidence |
| `exec-svc` | Windows identity, vault, owner policy, admission, transport and reconciliation | Critical / source implemented, installed qualification unknown | Large trusted computing base; exact-build host drills and authority manifest |
| `exec-kernel-py` | Optional PyO3 bridge to money core | High / separate build/lock profile | Main workspace tests do not cover its complete ABI/dependency qualification; maintain separate checks |
| `contracts/v1`, `v2`, arm-policy | Wire and policy definitions plus golden fixtures | Critical / explicit | Agreement between languages is not venue correctness; version every semantic change |
| Windows helper binaries | Arm/review/submit/account/ceiling/provision/stop/recovery | Critical where elevated / source | Role/logon/installed hash drift; enumerate exact allowed operations and tested identities |
| `scripts/windows/` | Installation, workspace startup, schedules, updates, backup and diagnostics | High / current host configured in part | Interactive-session dependence, mutable checkout and dependency gaps; snapshot task→binary→output lineage |
| GitHub validation workflows | Python/Rust/Windows/browser, audit, mutation, SBOM and kernel checks | High / configured; hosted result not checked | Profile/coverage exclusions and network failures; keep scope and failed checks explicit |
| Docs/ADRs/evidence index | Design rationale, policy, qualification and study history | High for governance / extensive | Drift and unsupported verification words; derive status from versioned receipts, keep policy distinct |

## Data stores and lifecycle

Source reference: `gym-core/docs/storage.md:38–48`, actual store modules and native ledger code. The inventory names ownership classes; it is not an exhaustive scan of private live database contents.

| Store/format | Owner and consumers | Integrity and lifecycle | Failure/scale opportunity |
|---|---|---|---|
| `market.db` SQLite WAL | Collector; research/API | Instruments, rules, immutable quotes/trades/candle vintages and committed publication watermark; schema-gated reads | One writer, large scans, mixed read generations; query plans/latency and read snapshots |
| `multi_venue_quotes.sqlite3` | Multi-venue recorder; routing/forward studies | Quote, funding/margin/pool observations | Venue freshness and market completeness; bind per-venue clocks and eligibility |
| `research.sqlite3` | Research scheduler/jobs | Jobs, hypotheses, alerts and result state | Task completion versus valid output; auditable retry/failed-attempt state |
| `research_protocol.sqlite3` | Research governance | Protocol and holdout/selection evidence | Avoid ad-hoc study bypass; record every trial family and promotion |
| `experiments.sqlite3` | Experiment/checkpoint services | Append/event records and replay identity | Checkpoint compatibility and bounded projections |
| `external_journal.db` | Account/order observation services | External facts, distinct lifecycle/settlement observations | Duplicates/late events; never equate acknowledgement with spendable settlement |
| `offline_reviews.db` | Offline ticket reviews/API | Immutable review history with verification | Full scans and initialization lock on read; F10 |
| `venue_facts.db` | Venue fact ingestion/operator inspection | Dated observed facts | Observation age and applicability, not blanket permissions |
| `backup_status.sqlite3` | Backup/drill receipts/UI | Append-only sanitized receipt evidence | Receipt freshness does not prove source availability or independent recovery |
| `trial_ledger.sqlite3` | Trial multiplicity and research selection | Attempts/families | Count repeated selection and failed trials consistently |
| `fair_price.sqlite3` | Fair-price observations | Timestamped estimates | Separate model estimate from executable quote |
| `probe_budget.db` | Local probe limits | Budget records | Does not itself create owner or funded authority |
| Paper sweep SQLite files | Bounded sweep runner | Per-window result files | Selection multiplicity and input/code snapshot identity |
| Protected executor SQLite | Native service only | WAL/FULL durability, writer lock, hash chain, immutable triggers and checkpoint/replay | Host trust, independent anchors/backups, large-history recovery envelope |
| `raw/YYYYMMDD/*.jsonl.zst` | Collector/archive tooling | Original messages; closed segment byte/hash manifests | SQL/raw joint consistency; open segments, retention and disk growth |
| Forward allocation JSONL | Scheduled research | Append-only decision observations and slot history | Orphan locks, partial tails, full-file reads and mixed engine cohorts |
| Model JSON and registration JSON | Research owner/runner | Frozen weights/declared policy | Full identity enforcement and actual model validation incomplete |
| Immutable run/study JSON + Markdown/HTML | Research/reporting | Portable findings, receipts and evidence index | Atomic multi-artifact completion, hash/claim consistency and reproducibility |

Retention is not one policy: immutable evidence, raw archive relocation, live mutable projections and credentials have different owners. Define a per-class recovery point/time objective and deletion authority before any cleanup. The documentation's roughly 200 MB/hour all-market raw growth is a planning estimate, not a measurement of the current curated feed. Measure actual bytes/hour and days to the 5 GiB stop floor on the target host.

## API surface and trust

Routes are composed in `gym-core/src/gym/api/server.py:522` and API submodules. Inventory groups endpoints by authority to avoid mistaking every POST for venue execution.

| Surface | Examples | Dependencies / controls | Improvement |
|---|---|---|---|
| UI/static | `/`, bundled script/style assets | Local static allowlist, CSP, no CDN requirement | Explicit modules and immutable asset/version identity |
| Public observation | `/api/markets`, `/api/health`, `/api/ready`, `/api/capabilities` | Explicit allowlist and loopback Host | Currentness/unknown distinction; no private account leakage by expansion |
| Evidence/operations | backup status, evidence, timeline, account observations, external order events, venue facts, chaos report | Token for private routes, sanitized observations | Bound/paginate histories and preserve provenance |
| Research | setup/state, compare/validate, run lists/details/summaries, job pause/resume/tick | Shared research dispatch, serialization and input validation | Stable schemas, task/attempt identities and bounded output |
| Rule/config mutation | rules put/import/disable/rollback, presets | Local token and validation | Explicit change receipts and rollback evidence |
| Dry-run/offline review | dry-run ticket, offline ticket reviews | No execution authority; SQLite journal | Nonblocking verified read path, F10 |
| Native review relay | Versioned operator review request | Exact origin, bounded bytes, canonical codec, durable completion | Preserve cancellation/uncertain-response handling; do not add arm/submit encoding casually |

A local token is a session capability. Neither tenant separation nor public-internet deployment was established. Native authority remains outside this browser API's research controls.

## Dependencies, integrations and secrets inventory

| Category | Observed assets / purpose | Risk / custody / next evidence |
|---|---|---|
| Python runtime | Python >=3.11, aiohttp, cryptography, zstandard, tzdata; uv lock | Native wheels/crypto and async compatibility; locked environment/profile identity |
| Research | NumPy/scikit-learn with SciPy/joblib/threadpoolctl and other resolved dependencies | Used operationally by forward inference; include in audit and SBOM scope |
| Dev/test | pytest, Ruff, browser/CDP smoke, optional coverage/mutation tooling | Passing tests don't establish semantic correctness; exact tool versions and negative cases |
| Rust | serde/serde_json, sha2, rusqlite/fs2, Windows-specific integrations | Distinct workspace and optional-kernel lock; advisory availability and build provenance |
| Windows platform | Task Scheduler, DPAPI, restricted service identity, ACLs, WinHTTP | OS/logon/clock/disk are part of trusted operation; current installed qualification unknown |
| Venues | Wallex/Nobitex public feeds and fixed native private origin | API drift, permission, latency, liquidity and settlement; fixtures plus separately authorized real qualification |
| GitHub | CI actions, dependency updates, scanning, artifact outputs | SHA pinning helps; hosted result/branch protections and token permissions need current evidence |
| Browser/API session token | Private local UI operations | Constant-time check and fragment delivery; not a venue credential or multiuser identity |
| Protected venue credential | Service DPAPI ciphertext and generation metadata | Secret value never inspected; custody, actual venue permission and rotation must be independently established |
| Advisory/provider credentials | Optional model/provider research connection | Configuration does not prove successful inference; no secret values or remote paid calls used here |
| Backup passphrase | Authenticated encrypted research backup; sealed local storage | Machine loss can lose sealed copy; independent recovery depends on owner policy and available key |
| Release signing material | Offline private key and installed verification public key | Signatures bind bytes, not safety/qualification; signing/custody process not exercised |
| Owner arm policy/evidence | Hash-bound artifacts, runtime/generation/expiry/ceiling | Attestations are not venue-issued permission or proof of edge |
| Downloaded venue references | HTML/JS/CSS/SVG and API specs | Staleness and redistribution rights unknown; keep separate from executable trusted code |

No secret values are included in this bundle. This is a category/custody inventory, not a claim that every historical secret was found or rotated.

## Host snapshot, pipelines and monitoring

`evidence/dd-scheduler-snapshot.json` records 12 TradingGYM tasks, all with Interactive logon in the captured snapshot. Research was Ready with LastResult 3 and no NextRun; Collector and Multi-Venue Recorder were Running. Their numeric LastResult values are not interpreted as current failure without event/process history. Champion/hourly jobs had LastResult 0. No named TradingGYM Backup, Research Backup or Health Alerts tasks were found. This is a dated inventory, not proof of correct outputs or continuous uptime.

CI has Rust Linux/Windows, Python coverage/complexity, browser, supply-chain, mutation, SBOM and optional-kernel paths. Exact hosted outcomes were not read. The current coverage floor omits `services/experiments/*`, including operational journal/watchdog modules; the supply-chain export misses optional research dependencies. Some CI fixes and test additions landed concurrently and are explicitly reflected in the main report.

Current observability includes collector health/readiness, quality/freshness, disk floor estimates, journal/backup evidence, native runtime/admission/STOP status, a research watchdog and browser alerts. End-to-end alert delivery, service-level objectives and crash recovery are not established by those pieces alone. Connect each scheduled invocation to an expected output slot, source/environment identity, completeness verdict, latency, and last successful notification.

## Cross-layer failure chains

| Initiator | Propagation | Boundary that helps | Residual action |
|---|---|---|---|
| Competing SQLite writer / slow disk | Loop stall → delayed feed/health → stale data | Transactional tick watermark and native independent authority | Nonblocking persistence, bounded lag and backpressure tests |
| Mutable checkout change | New policy → same forward journal → pooled score | Stored engine digests allow forensic detection | Enforce immutable cohort identity before append and score |
| Missing candle/model/registration | Watchdog OK → delayed diagnosis → invalid/missing forward slots | Core inference may still reject; no authority escalation shown | Complete required-input and model validation |
| Writer killed mid-append | Orphan lock/partial tail → every later run fails → health report can itself fail | Original journal remains forensic evidence | OS lock and explicit torn-tail recovery/failure receipt |
| Disk/host loss | Data + local backups + local sealed keys unavailable together | Documented owner risk acceptance | Keep risk visible; reconsider independent copies only through owner policy |
| Ambiguous native send | Unknown venue effect → possible double spend on retry | Durable BeginSend, holds, consumed identity, reconciliation and STOP | Preserve controls; qualify exact build/venue before use |
| Reused historical data | Repeated selection → inflated confidence → premature promotion | Trial/holdout protocol and explicit paper labels | Require complete family history, mature labels and independent cohort evidence |
| Report generated with missing branch fields | New JSON + failed Markdown → stale narrative | Run artifacts retain evidence | Shared schema and explicit multi-artifact completion boundary |
