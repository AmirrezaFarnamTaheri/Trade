> Historical investigation at a5e4086. See REPORT.md for current disposition after concurrent commits; R02 and the R03 fee-basis defect were repaired. Historical evidence is preserved here.

# Research, data and simulation due diligence — 2026-11-26

Scope: current Python source in D:/GitHub/Trade; current working tree a5e4086 plus existing changes. Read-only investigation; only tmp artifacts created. No source patches, scheduler changes, network orders or writes to live SQLite/evidence. All source paths below are relative to repository root.

## Assessment

The core observation/replay platform demonstrates unusually deliberate safeguards: exact Decimal monetary values, chronological availability timestamps, transactionally published collector watermarks, input/output digests, versioned run identities, snapshot-isolated replay, holdout overlap refusal, token-owned scheduled attempts and checkpoint prefix validation. These are valuable foundations worth retaining.

The newer experiments and champion journals bypass several of those shared controls. Their live forward score is currently a provisional shadow mark series, not a qualified execution-equivalent record or a clean frozen-strategy cohort. The strongest recommendation is to consolidate these paths onto the existing durable research protocol and authoritative accounting kernel before adding further strategy families. This is a concrete reuse opportunity within the codebase, not a wholesale rewrite proposal.

## Inventory and coverage

AST traversal covered all 285 Python source modules, 64,354 source lines and 1,515 internal import edges. The inventory is machine-readable in tmp/dd-python-inventory.json and tmp/dd-python-dependencies.json. There are 158 services, 91 domain modules, 18 adapters, six API modules, six command modules, four contracts, CLI and package initialization. Within services, 42 experiment modules account for 17,668 lines. No domain-to-service import edge was found in the AST import map. This establishes structural coverage, not proof of exhaustive line-by-line semantic verification.

Dependency concentrations: research_actions imports 76 internal modules, commands/research 40, commands/maintenance 31, api/server 30, services/portfolio 26. domain/model has 136 incoming imports, market_models 74, strategy 66, timeframe_panel 56. These are change-impact and test-prioritization indicators, not defects by themselves. Dynamic imports and external runtime dispatch are outside this static map.

| Component family | Purpose and dependencies | Maturity / criticality | Risks and opportunities |
| --- | --- | --- | --- |
| collector.py, Wallex/Nobitex adapters, public-feed adapters | WebSocket/REST observation, validation and normalization; aiohttp, market model, SQLite/raw archive | Implemented observation substrate; high | Preserve reconnect and malformed-input evidence. Move blocking persistence off event loop; measure publication lag and backlog. |
| adapters/store.py, sqlite_migrations.py, data_portal.py, candle_reader.py | Exact text-valued prices, rule timelines, candles, top-of-book and compressed original frames; sqlite3 and zstandard | Mature core; critical research provenance | Core has stronger snapshot/quality contracts than experimental candle reader. Unify readers and expose archive/readiness state. |
| domain/sim.py, paper_ledger.py, services/session.py | Fee/slippage/fill/order-state simulation and paper cash accounting | Implemented simulator; high | Simulated fills remain assumptions requiring venue calibration; do not infer transport qualification. |
| services/portfolio.py and margin/OTC/mixed-route helpers | Shared cash, multi-currency, route selection, reserves, risk and valuation; DataPortal, Decimal domain | Rich core replay, high complexity; critical | Centralize accounting reuse; maintain legacy version compatibility and invalid/stale valuation states. |
| research_ledger.py, research_protocol.py, trial/holdout ledgers, replay_checkpoint.py | Durable experiments, owner-token scheduling, holdout looks and reproducibility | Strong core controls; critical | Experimental journals form a parallel control plane. Apply same admission and lineage rules to every forward family. |
| robustness, SPA, walk_forward, temporal_validation, statistical_inference | Temporal selection and uncertainty analysis | Implemented research methods; high | Causality does not establish independent holdout or multiplicity control. Preserve trial-family denominators and dependent-period assumptions. |
| experiments/* and domain strategy families | Slow/fast sleeves, GRU, convex/ADMM weights, Bellman and lot-scoped adaptive research | Extensive exploratory implementation; high research value, unqualified economic edge | 17,668 service lines plus domain math need common experiment manifest, accounting and data fixtures. |
| champion/leader journals | Frozen model shadow decisions and pooled forward score; NumPy GRU, candle reader, JSONL | Operational research paths; critical evidence trust | Confirmed cohort drift, accounting, stale mark and lock-recovery defects. |
| operational_health.py and dashboard | Freshness, model and journal status | Useful observability, incomplete semantic validation; medium-high | Validate cohort integrity, per-symbol availability, expected cadence and net accounting, not file existence alone. |

Dependencies: base runtime aiohttp>=3.9, cryptography>=44, zstandard>=0.22, tzdata; Python>=3.11. Research group NumPy>=2 and scikit-learn>=1.5; dev pytest>=8 and pinned ruff. Exact resolved supply-chain assessment belongs to parent review. SQLite and Windows scheduler are shared resources; local Python code remains the deployed research runtime.

## End-to-end workflows and verified strengths

1. **Observation:** WebSocket frame → raw zstd append with content hash → parsed depth/trade → normalized SQLite → periodic publication. collector.py:232-271 records raw references and retains trades; REST overlap handling at 273-292 explicitly uses multiplicity because venue trade IDs are unavailable. This is a stated approximation, not perfect deduplication. Tick at 294-317 saves and restores cached state with a SAVEPOINT and publishes `collector_publication` in the same transaction. Clock regression pauses publication (295-302). WS reconnect logic and fatal code handling are at 560-617.
2. **Storage:** store.py:78-105 validates schema, uses WAL, 30-second busy timeout and migrations. Segment files are exclusive-created; close hashes the finished file (222-265). Recovering orphan/truncated segments retains files and records quality events (402-427). Raw and SQLite are separate durability resources: zstd block flush is not fsync and a crash can leave normalized references without an intact tail. The existing replay audit/recovery approach is valuable; quantify this recovery point rather than advertise atomic durability across both stores.
3. **Replay:** portfolio.py:106-126 opens an explicit read snapshot; request normalization at 129-153 gates incompatible accounting modes. Quote streams are heap-merged chronologically (842-868); input fingerprints cover quote/data/rules/currency/valuation revisions (870-948). This is a sound bounded-memory merge architecture, with numerical reproducibility and version compatibility constraints.
4. **Scheduled research:** research_ledger.py:417-460 assigns claim IDs, checks ownership before failure or success publication, and commits result references plus next due time under ownership. A superseded worker cannot simply overwrite a newer attempt. Replay checkpoint validation checks engine, input/output and prefix identities (replay_checkpoint.py:39-98); portfolio checkpoint prefixes are checked during replay (portfolio.py:805-840).
5. **Research governance:** holdout_ledger.py:64-84 serializes overlap detection and records explicit rescoring; missing coverage conservatively overlaps (31-38). The existence of these protections does not prove every experimental entry point uses them. temporal_validation.py describes a bounded successive-window 70/30 design and one-period purge, rather than claiming generic nested cross-validation.
6. **Champion forward:** mutable scheduled script → load fixed model and current engine → per-symbol closed-bar reads → optimizer/GRU → live quotes → JSONL → event scorer → score/dashboard. The new path is where confirmed control and economic-equivalence gaps concentrate.

## Confirmed findings

### R01 — Prospective cohort engine and parameter drift

- Evidence: champion_forward_journal.py:400-405 computes current engine digest but validates only model SHA. champion_v2_journal.py:241-248 does the same. Registration contains slow/ignition weights and universe, but those are not enforced against invocation. Install-ChampionJournals.ps1:61-76 and 85-99 invoke scripts in the mutable checkout. Scorer champion_forward_journal.py:565-574 pools events without model/engine cohort checks.
- Read-only observation at 2026-11-26 08:15:36 UTC: v1 13 events, seven engine digests, 12 events differ from registration; v2 22 events, 11 digests, 19 differ. Saved in tmp/dd-journal-cohort-observations.json. Whole-package hashing means unrelated edits can change the digest; these counts do not prove every version changed strategy behavior. They do prove the purported frozen engine identity is unenforced and the pooled series lacks clean version isolation.
- Root cause: model freezing substitutes for full decision-policy freezing, and deployment uses the development tree.
- Impact: technical lineage ambiguity; operational silent cohort mixing; business conclusions about forward strategy quality cannot be attributed to one frozen decision policy. No funded execution impact asserted.
- Category high-leverage improvement; severity high; confidence high; effort L; ROI high.
- Recommendation: immutable release directory plus semantic manifest covering transitive strategy code, feature schema, model, parameters, universe/cost/mark policy and environment. Reject mismatch or open a new cohort with explicit predecessor; do not rewrite historical records. Reuse research_protocol/research_ledger identities.
- Validation: deliberately alter engine, weights, universe, model and cost policy; all incompatible runs must fail or produce new cohort. Score cannot pool cohorts implicitly; a report must label historical mixed-cohort observations.

### R02 — Alphabetical rotation changes forward economic outcomes

- Evidence: champion_forward_journal.py:526-553 processes sells and buys in one alphabetical loop. Temporary probe with $0 cash, ten ZZZ units at $100 and AAA target 100% ends with $1000 cash and no AAA because its purchase is attempted before ZZZ sells.
- Root cause: target reconciliation conflates cash-releasing reductions with cash-consuming expansions.
- Impact: unintended cash exposure and symbol-name-dependent returns; comparisons between strategy weights and realized shadow portfolio become invalid.
- Category incremental correctness repair; severity high; confidence high; effort M; ROI high.
- Recommendation: compute target deltas from one marked NAV; reduce/sell first, then use a declared deterministic budget policy for buys. Reconcile resulting weights and cash.
- Validation: relabeling symbols must preserve economic outcomes; rotations and partial purchases must respect cash, fees and asset conservation.

### R03 — Fee accounting and terminal NAV disagree

- Evidence: champion_forward_journal.py:537 computes fees on requested delta before affordability clipping at 539. A $100 cash purchase toward $1000 target at 100 bps charges $10 rather than approximately $0.99. Lines 612 and 627 compute NAV before final rebalance but return that NAV at 640. A one-event $1000 test returns NAV=$1000 and total fees=$10.
- Root cause: estimated order fee is posted as actual fee; mark-to-market report is taken before final ledger mutation.
- Impact: biased net return, misleading fee totals and drawdown input (v2 uses this scorer). Current CLI passes the default zero fee, so this fee-specific defect is latent there; zero-cost scoring itself means output is gross.
- Category incremental; severity medium; confidence high; effort M; ROI high.
- Recommendation: solve affordable executed notional including fee, charge fee on actual fill, recompute post-event NAV, and label gross versus net score. CLI must expose explicit cost policy before net performance claims.
- Validation: cash + inventory marked value = initial wealth + PnL - booked costs; final fee affects same event output; partial-fill fee matches actual notional.

### R04 — Stale and route-inconsistent prices enter forward marks

- Evidence: _latest_live_quotes at champion_forward_journal.py:182-201 filters only upper timestamp bound and non-null bid/ask; it does not require freshness/quality flags. Resolver at 499-503 always prefers Nobitex midpoint, even when recorded recommendation is Wallex. Temporary probe with Nobitex timestamp in 2020/mid=1 and fresh recommended Wallex mid=100 resolves to 1. Historical journal audit found 22 v2 Wallex quote observations older than one hour, worst PAXG age 210,677.9 seconds; these stale Wallex observations do not alone prove the scorer selected them because it prefers Nobitex.
- Root cause: telemetry selection and economic mark/fill policy are mixed, and timestamp availability is treated as sufficient quality.
- Impact: stale valuations can hide drawdown or fabricate returns; route advice and account marks can disagree; same-event midpoint fills omit executable side/spread/latency/depth.
- Category high-leverage evidence quality improvement; severity high; confidence high; effort M; ROI high.
- Recommendation: explicit eligible quote contract with quality, non-crossed positive sides, max age, as-of, venue, size and selected mark/fill semantics; propagate unavailable/stale valuation instead of carrying silent freshness assumptions. Keep midpoint shadow return labeled separately from executable simulation.
- Validation: future/stale/crossed/flagged quotes rejected; selected route is consistent; no fresh observation means unpriced/incomplete result; adverse side/depth replay differs transparently from gross marks.

### R05 — Process death can permanently stop champion journal appends

- Evidence: champion_forward_journal.py:324 creates `.lock` with O_EXCL; only `finally` removes it (340-345). Existing orphan lock causes every new call to timeout, reproduced in an isolated temporary directory. services/_journal_lock.py:41-53 already provides OS-held locks released by process death.
- Root cause: duplicate persistence implementation uses lockfile existence as ownership.
- Impact: unattended gaps until manual intervention; a subsequent stale health threshold may delay detection. Atomic append deduplication also does not serialize reading previous weights with appending new state.
- Category incremental; severity high for scheduled forward continuity; confidence high; effort S; ROI high.
- Recommendation: reuse journal_lock for read-decide-append, OS-level ownership, and a defined corrupt-tail quarantine/recovery protocol. Do not delete an extant lock merely on age while an owner may be alive.
- Validation: kill writer during append, restart automatically, preserve complete prior records, no duplicate slots and no invented decisions.

### R06 — Model watchdog silently skips v1 registration validation

- Evidence: operational_health.py:197 references `champion-registration.json`, while canonical file and recorder use `champion-v1-registration.json`. Former is absent in checkout. _check_frozen_model lines 159-167 leaves registration_match=None when missing and returns OK for a valid model schema.
- Root cause: duplicated path construction plus fail-open health semantics for required provenance.
- Impact: a green model status does not certify expected registration identity; erodes operational trust.
- Category incremental; severity medium; confidence high; effort S; ROI high.
- Recommendation: canonical path resolver; distinguish required-registration missing from optional checks; return FAIL or UNVERIFIED.
- Validation: missing registration, mismatched hash, malformed metadata and wrong path cannot be green.

### R07 — Forward decisions mix database generations

- Evidence: champion_forward_journal.py:428-451 and champion_v2_journal.py:282-347 perform many per-symbol reads through candle_reader.open_readonly_market_db without BEGIN. Reads are not enclosed in an explicit read transaction. Compare portfolio.py:115-126, which deliberately requires its own snapshot.
- Root cause: experimental reader bypasses the core snapshot contract.
- Impact: a concurrent candle refresh may change later-symbol inputs midway through a decision; hashes of code/model do not make the decision reproducible. This is a code-proven race possibility, not a demonstrated corrupted live record.
- Category high-leverage data-contract consolidation; severity medium; confidence high for missing transaction, medium for occurrence; effort M; ROI high.
- Recommendation: snapshot each database explicitly; record closed-candle watermark and input digest. For separate venue DBs, declare a bounded cross-store freshness envelope rather than pretending distributed atomicity.
- Validation: concurrent candle writer during portfolio read cannot alter the decision snapshot; deterministic replay reproduces the recorded inputs and outputs.

### R08 — Collector still blocks its asyncio loop during ordinary persistence

- Evidence: collector.py:572 calls synchronous handle_frame; _record_trade at 268 writes SQLite. store.py:80-85 configures 30-second busy timeout. Only publication _try_publication_tick (319-330) temporarily uses timeout=0. Isolated 250ms external writer transaction caused approximately 263ms blocked write and 265ms asyncio heartbeat gap (latest exact numbers in tmp/dd-probes-result.json). Segment close also hashes a potentially large file synchronously at store.py:261-263.
- Root cause: socket receive, synchronous database writes and archive rollover share one event-loop thread.
- Impact: burst/maintenance contention delays heartbeats, increases stale books and reconnect risk; a 30-second worst-case database wait exceeds the comment's 8-second pong budget (collector.py:570). No live outage reproduced.
- Category high-leverage scalability improvement; severity medium; confidence high; effort L; ROI high if expanding feeds.
- Recommendation: bounded single-owner persistence worker with measured backlog, explicit overflow fail-closed behavior, sequencing and publication acknowledgement. Preserve original receipt/availability timestamps and atomic watermark semantics.
- Validation: fault-inject 5/15/30s writer holds and slow-disk rollover under representative feed load; assert websocket responsiveness, bounded memory, no silent lost frames, and explicit publication-delay evidence.

## Broader opportunities and tradeoffs

- **Common evidence kernel (transformational, XL, high strategic value):** unify core replay, lot-scoped adaptive simulation and champion shadow scoring around versioned event/ledger interfaces. Keep research signal flexibility, but make fee, cash, FX, valuation, liquidity and cohort rules common. A 10x reduction in duplicated validation effort is a hypothesis; establish baseline duplicated implementations/repro incidents and target measurable reductions before promising it.
- **Reproducible experiment product (high-leverage, L):** one manifest per hypothesis family with selection history, model/data/code hashes, eligible markets, cost sensitivity, repeated-look counts, and promotion decision. Preserve failed runs and maturity limits. Causal walk-forward research can still overfit a reused historical window through repeated model selection.
- **Execution-calibration program (high-leverage, L):** smart_execution_sim.py:91-118 infers passive fill from later observed ask crossing posted price, and lines 52-59 assign a fixed 25bps residual penalty. These are models, not measured queue/latency/venue execution. Benchmark fill probability and adverse selection over size, freshness, volatility and queue assumptions; retain conservative ambiguous-fill branches and prefunded balances. Do not present the minimum of two venue taker costs as achievable without balance/latency constraints.
- **Storage capacity and recovery SLO (high-leverage, M):** publish raw bytes/hour, days-to-floor, WAL growth, query p95, backup age and restored-observation coverage. Document the separate raw-file/SQLite durability RPO. Avoid adding a distributed database before measured single-host limits justify it; the current transaction model is an asset.
- **Performance hygiene (incremental, M):** whole-package engine digest reads every Python file each journal tick; state/dedup/scoring repeatedly read all JSONL rows. At current tiny cohort sizes these are not urgent bottlenecks. Use immutable release digest cache and indexed journal store when measured growth warrants it.
- **Health tied to decision eligibility (incremental/high-leverage, M):** hourly journal monitoring currently allows 36 hours by default (operational_health.py:126,192-193). Parameterize thresholds by schedule and report required input symbols, model/cohort validity, stale marks, and expected-vs-observed slots.

## Evidence, limits and final recommendation

Directly verified: module inventory/import boundaries; cited code paths; six isolated arithmetic/lock/async probes; current journal cohort identities and bounded quote-age extraction. Full suite execution belongs to the parent and should be reported separately. No broad duplicate tests ran here. Probe script writes only to TemporaryDirectory. Current live market DB was not mutated; no backtest reports were regenerated.

Unknown: actual independent forward edge; causal contribution of each engine revision; exchange real-fill queue behavior; funded transport certification; host crash/recovery under load; production backup availability; actual slow-disk 30-second contention frequency; complete per-experiment multiple-testing denominator. Current source assessment is broad structurally and targeted semantically, not a claim that all 64,354 lines received equal-depth review.

Priorities: fix scoring/quote/lock/watchdog correctness; explicitly mark mixed-engine observations as exploratory; introduce immutable registered execution of a new clean forward cohort; reuse snapshot/ledger controls; then measure collector capacity and simulation calibration. Preserve all historical evidence and existing disarmed authority boundaries.
