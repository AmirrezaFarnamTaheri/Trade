# Current findings and opportunities

Current disposition at `0a947c0`, 2026-11-26. Paths below are relative to repository root. Line numbers identify the inspected source; the evidence inventory hashes bind the reviewed content. See REPORT.md for decisions, peer references, roadmap and qualification limits. Severity measures the impact on the current research/operating contract, not hypothetical funded losses. All findings remain recommendations; this assessment made no application fixes.

## Research governance and accounting

### F01 — A frozen model is not a frozen forward experiment

**Description/evidence:** `gym-core/src/gym/services/experiments/champion_forward_journal.py:400` computes the engine digest but compares only model SHA with registration. `champion_v2_journal.py:241` does the same. The scorer pools records without a cohort compatibility check. `scripts/windows/Install-ChampionJournals.ps1:61` and `:85` execute the mutable checkout. At 08:15:36 UTC, read-only observation found v1 13 records/seven engine digests (12 differ from registration), v2 22/11 (19 differ). See `evidence/dd-journal-cohort-observations.json`.

**Root cause:** model identity substitutes for the identity of the whole decision policy. Whole-package hashing can also change for unrelated edits; digest diversity proves unenforced identity, not that every change altered economic behavior.

**Impact:** data lineage and attribution weaken; silent deployment drift contaminates prospective comparison; governance cannot call the pooled result one frozen policy. Security/funded impact is not demonstrated. Longer journals compound ambiguity instead of automatically improving confidence.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / High / High / L / High.

**Recommendation:** pin a semantic manifest of transitive engine code, feature schema, model, parameters, universe, costs, quote policy and environment. Execute immutable release directories. Mismatch must reject or create an explicitly new cohort. Preserve current records as exploratory evidence; never rewrite their original identity.

**Reference/validation:** adapt immutable versions and lineage from the MLflow registry without requiring a server. Mutate each bound field; assert refusal or cohort fork. A scorer must reject implicit pooling and expose compatible/incompatible record counts.

### F02 — Terminal NAV precedes the last rebalance cost

**Evidence:** `champion_forward_journal.py:629` computes NAV before `_rebalance_forward_event` at `:644` and returns that pre-event value at `:657` from `score_champion_forward_journal`. Current probe in `evidence/dd-probes-current.log`: a single $1,000 all-in event at 100 bps returns `paper_nav=1000`, `cum_ret_pct=0`, and fees of approximately $9.90. Cash plus purchased units is approximately $990.10. The concurrent fee-basis repair does not recompute terminal NAV.

**Root cause:** the reported mark and the accounting state describe different points in the event lifecycle.

**Impact:** the last cost is omitted from displayed return/peak; short cohorts are particularly misleading. Research comparisons and operator trust suffer. This is paper scoring, not a native cash-ledger failure.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / Medium / High, reproduced / S–M / High.

**Recommendation/validation:** define before/after-event NAV explicitly, mark again after mutations, and assert cash + inventory value equals reported final NAV. Test one event, full liquidation, partial buys, zero fees, multiple rebalances and unpriced holdings. Do not solve it by subtracting a fee twice.

### F03 — Stale and route-inconsistent prices enter forward economics

**Evidence:** `_latest_live_quotes`, `champion_forward_journal.py:182–201`, applies an upper timestamp cutoff but no maximum age or required quote quality. `_resolve_event_prices` around `:499` prefers positive Nobitex midpoint irrespective of `recommended_venue`. A current isolated fixture with Nobitex timestamp in 2020/midpoint 1 and fresh recommended Wallex midpoint 100 selects 1. Historical extraction found 22 v2 Wallex observations older than an hour, worst about 210,678 seconds; that fact alone does not prove those Wallex prices were selected, since Nobitex is preferred.

**Root cause:** observed telemetry is treated as an eligible economic price without a separate quality/route contract.

**Impact:** implausible valuations/fills, distorted strategy comparisons, and hidden unavailable data. More venues increase inconsistent-mark risk. No measured profitability impact is claimed.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / High / High / M / High.

**Recommendation/validation:** bind mark and fill policies to cohort identity. Require fresh ordered positive two-sided books, receipt cutoff, correct market/units and route. Distinguish last-known valuation from executable bid/ask. Reject stale data or retain explicit stale/unpriced holdings. Test disconnected venues, crossed/zero quotes, future receipt times, route changes and missing held-asset marks. QuantConnect's documented stale-fill/reconciliation distinctions are the relevant peer mechanism.

### F08 — Forward decisions lack one consistent input snapshot

**Evidence:** `champion_forward_journal.py:428` reads multiple series/quotes through sequential SELECTs without a surrounding read transaction. The mature portfolio path already has a snapshot pattern. The concurrently added promotion study similarly loads multiple series without a transaction (`strategy_promotion_and_revival_study.py:648–654`).

**Root cause:** each SELECT is valid individually, but one multi-asset decision lacks a defined common knowledge boundary.

**Impact:** concurrent candle refresh can mix generations; exact replay becomes difficult and data lineage weakens. Cross-database reads need an explicit freshness envelope even after each connection gets a transaction. This is a source-confirmed risk; no production mixed-generation incident was measured.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / Medium / High in structure / M / High.

**Recommendation/validation:** transact each read snapshot, record committed publication watermark and input hashes, and define acceptable inter-store skew. Hold a decision read open while a test writer commits replacement data; every input must belong to the original snapshot or the entire decision must restart under a new identity.

## Reliability, operations and observability

### F04 — A crashed journal writer can strand the lock indefinitely

**Evidence:** `champion_forward_journal.py:324` uses exclusive file creation and removes the file in `finally`. Process termination can bypass cleanup; the next invocation times out on the surviving file. Current temporary-directory probe reproduces `TimeoutError`. The repository already supplies OS-released locking in `gym-core/src/gym/services/_journal_lock.py`.

**Root cause:** file existence is used as ownership without crash-safe lease semantics.

**Impact:** a single interruption can stop every later scheduled observation; the current generous journal-age thresholds may delay detection. This destroys prospective continuity and adds manual recovery toil.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / High / High / S / High.

**Recommendation/validation:** reuse the native OS-released lock and serialize read/decide/append. Define torn-tail detection and quarantine without deleting valid history. Kill a subprocess during append and demonstrate that the next invocation acquires the lock, diagnoses any partial tail, preserves valid rows and avoids duplicate slots.

### F05 — Model health can be green without a verified registration or model

**Evidence:** `operational_health.py:197` uses `champion-registration.json`; the actual v1 registration is `champion-v1-registration.json`. Lines `152–167` accept missing registration (`registration_match=None`) and trust schema plus declared `n_models`. A payload with `models=[]`, `n_models=3` and no registration returns OK. Lines `209` also emit `executor_state='DISARMED'` as a constant rather than an observed service state.

**Root cause:** existence/metadata checks are mistaken for model loadability and verified operational state.

**Impact:** operators receive false assurance; broken or drifted models remain hidden. This is a monitoring defect, not proof that model inference or native admission accepts an invalid model.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / High / High, reproduced / S / High.

**Recommendation/validation:** canonicalize registration ownership, require a valid bound hash, load/shape-check actual model content, and emit UNKNOWN for unavailable evidence. Label disarmed as declared policy unless actual native status was measured. Tests must cover missing registration, wrong hash, empty/invalid model and unavailable service status.

### F06 — Missing input coverage and future timestamps can pass health

**Evidence:** `operational_health.py:47–64` loops only over rows returned by SQL; missing expected symbol/resolution combinations never enter the stale list. `trade_age` is returned but not used in status. A fresh book with zero candles and zero trades produces OK. At `:142`, a journal dated ten days ahead passes because age −240 hours satisfies the upper-bound-only test. Default journal allowance is 36 hours (`:126`) despite hourly/two-hourly jobs.

**Root cause:** “none of the present rows are stale” is conflated with complete usable inputs; cadence and clock plausibility are omitted.

**Impact:** absent data looks healthy; forward-slot loss can remain invisible; operator intervention occurs late. More markets amplify the gap because one fresh book cannot establish whole-universe health.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / High / High, reproduced / M / High.

**Recommendation/validation:** define expected universe × resolution, minimum history and stream-specific cadence. Require plausible nonnegative age with explicit clock tolerance. Distinguish quiet markets from missing feed. Test each absent series, empty DB, unavailable trades, future timestamp, overdue slot and partial universe. Use measurable SLIs for usable decision inputs, not only process liveness.

### F07 — One failed health check can prevent a fresh failure receipt

**Evidence:** `operational_health.py:132` parses the last JSONL line without per-check error handling. A partial tail raises JSONDecodeError. The aggregate at `:188–203` constructs all checks before `:212–213` writes a report. Parse/schema/database errors can leave the previous report untouched.

**Root cause:** diagnostic dependency failure propagates as total diagnostic publication failure.

**Impact:** a stale green report can outlive the process it describes; concurrent writes make transient partial tails plausible. Data corruption and an actively incomplete tail should have distinct meanings.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / Medium / High / S / High.

**Recommendation/validation:** isolate each check, always publish a timestamped report with FAIL/UNKNOWN and reason, and require freshness at every consumer. Preserve malformed bytes for diagnosis. Fault-inject malformed JSON, locked/corrupt SQLite, missing tables, unreadable model and output-write failure; verify that no previous report is accepted as current.

### F09 — Collector persistence still blocks the shared event loop

**Evidence:** `gym-core/src/gym/services/collector.py:268` and websocket persistence paths perform synchronous writes on SQLite configured with a 30-second busy timeout. The tick's temporary `busy_timeout=0` does not cover trade/segment/quality writes. A 250 ms competing writer caused approximately 263 ms synchronous wait and 265 ms heartbeat gap; current rerun is similar (`dd-probes-current.log`).

**Root cause:** synchronous durability work shares the ingestion event loop.

**Impact:** delayed heartbeats/reconnects and ingestion under contention; load growth, slow disk and rotation can cascade into freshness failures. The probe establishes blocking, not its production frequency or a 30-second observed outage.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / Medium / High / L / High if contention is material.

**Recommendation/validation:** prototype a bounded single-owner writer worker with ordered messages, explicit acknowledgements, queue metrics and a fatal overflow policy. Preserve raw/normalized order and committed watermark. Measure p95/p99 loop lag, queue depth and data-loss behavior under sustained input, locked SQLite, slow disk and process death. WAL does not eliminate single-writer contention.

### F10 — Offline-review GET can stall all API work

**Evidence:** `gym-core/src/gym/api/offline_reviews.py:22` constructs `OfflineReviewJournal` on the event loop. `services/offline_review_journal.py:86–103` opens an immediate write transaction with a five-second busy timeout. The actual route returned 503 after 5.503 seconds while a separate 50 ms heartbeat was delayed 5.502 seconds. Successful reads also perform repeated full integrity scans and return unbounded lists.

**Root cause:** a read endpoint invokes mutation-capable initialization and complete-history verification synchronously.

**Impact:** one read can degrade unrelated UI/API requests; growing history increases work and memory. No remote authentication bypass was demonstrated.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / Medium / High, reproduced / M / High.

**Recommendation/validation:** move the full connection lifecycle into a worker, create a read-only verified-snapshot path, verify once per snapshot and paginate with a stable cursor. Under write contention, independent requests must remain responsive; test large histories without skipping integrity verification or mixing cursor snapshots.

### F13 — Desktop alerts miss loss of connectivity

**Evidence:** `gym-core/src/gym/ui/workspace-alerts.js:9` emits stall only if `health.connected` is true. A disconnected feed without `fatal` emits nothing. The hidden-page poll at `:29` discards API rejection. An isolated Node VM probe emitted zero notifications for both cases (`evidence/dd-alert-repro.txt`).

**Root cause:** positive health payloads are the only source of notification state, so absence of health becomes absence of alarms.

**Impact:** unattended detection is unreliable; operators may assume browser notifications cover server/feed loss. Browser/session suspension remains an independent limitation.

**Category / severity / confidence / effort / ROI:** Incremental Improvement, followed by operational integration / Medium / High / S–M / High.

**Recommendation/validation:** track disconnect/unreachable transitions with time thresholds, deduplication and recovery. Expose browser dependency explicitly. An independent heartbeat receiver is a design option, not an installed capability. Test hidden window, API failure, feed disconnection, recovery and repeated flaps.

## Engineering, deployment and supply chain

### F11 — Dependency audit scope omits scheduled research packages

**Evidence:** `.github/workflows/validate.yml` pip-audit step exports default groups without `--group research`/`--all-groups`. Research jobs and scheduled GRU journal code use NumPy; CI test installation explicitly includes research. Default export omits NumPy, SciPy, scikit-learn and their supporting packages. This review's separate all-groups pip-audit found no known vulnerabilities; that point-in-time success does not repair the CI coverage gap.

**Root cause:** dependency profiles follow package labels rather than actual operational entry points.

**Impact:** an installed package family can escape recurring advisory checks and SBOM attribution. No vulnerability is asserted merely from missing audit coverage.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / Medium / High / S / High.

**Recommendation/validation:** audit each deployed profile or all groups, retain runtime/research SBOMs, and test expected package coverage. Fresh advisory services can be unavailable; surface incomplete scans rather than green results. Keep the optional Rust kernel lockfile in scope separately.

### F12 — Scheduled journal installation lacks a complete dependency preflight

**Evidence:** `scripts/windows/Install-ChampionJournals.ps1:37` checks for pythonw and recommends ordinary `uv sync`, while imports reach `gru_engine.py:10` (NumPy), an optional research dependency. Current local success can depend on extras installed by earlier research work.

**Root cause:** developer environment state substitutes for a declared operational runtime profile.

**Impact:** fresh installations or environment rebuilds can register jobs that fail at import time. Operational reproducibility and recovery are weaker than the existing workstation suggests.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / Medium / High / S / High.

**Recommendation/validation:** define a locked forward profile, preflight imports and bound model/registration before task registration, and document the exact command. Test a clean temporary environment with no inherited optional packages. Keep training-only dependencies separate where inference permits it.

### F14 — Coverage boundaries exclude operational research code

**Evidence:** current `.github/workflows/validate.yml:106` applies the 86% floor with `--omit='src/gym/services/experiments/*'`. The directory contains offline studies but also champion journals, the forward scorer and operational watchdog. The overall report is still printed; this is a narrower enforced denominator, not absence of coverage collection. Separately, `tests/test_smart_execution_and_health.py:119` accepts health OK with missing registration and `models=[]`, encoding the wrong readiness contract.

**Root cause:** directory placement substitutes for operational criticality, and fixture convenience substitutes for semantic validity.

**Impact:** the expanding deployed research path can regress without affecting the enforced package floor. A large passing suite can coexist with the concrete accounting/health defects above.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / Medium / High / M / High.

**Recommendation/validation:** separate core, scheduled inference/forward and offline exploratory coverage budgets. Move or explicitly include operational modules; require negative-case behavioral gates for evidence identity, cash conservation, freshness, locks and failure publication. Report all denominators and skipped areas. Coverage percentage alone is not the acceptance criterion.

### F15 — UI load-order coupling increases maintenance cost

**Evidence:** `gym-core/src/gym/ui/index.html:196` loads 19 deferred classic scripts sharing mutable globals across roughly 4,345 UI lines. Consumers depend on manually maintained execution and event order. Fresh browser smoke passed; this is not a demonstrated current rendering defect.

**Root cause:** view extraction retained implicit shared state and helper ownership.

**Impact:** refactoring and parallel feature work can create order-sensitive regressions; review burden grows. No security breach or throughput failure is inferred from script count.

**Category / value / confidence / effort / ROI:** Incremental Improvement / Low severity, Medium strategic value / High structural, Medium projected benefit / M / Medium.

**Recommendation/validation:** introduce native ES modules, explicit API clients and narrow shared-state ownership one route at a time. Preserve zero-CDN, RTL/theme, focus and disabled-authority contracts. Run the nine-route browser matrix on each migration; a framework rewrite is unnecessary for this benefit.

## Concurrent new research findings

Full evidence and repair dispositions are in [delta-review.md](delta-review.md).

### F16 — Bellman labels can cross the evaluation cutoff

**Evidence:** `strategy_promotion_and_revival_study.py:539–582` creates multiple state rows per lot, uses eventual incumbent exit in targets, splits state rows halfway and fits a model without lot IDs or label-maturity timestamps. One lot can span training/test; labels can mature after test begins. Every negative state prediction is counted, rather than one first-disagreement fork per lot. “Purged”, “walk-forward” and OOS labels overstate this diagnostic.

**Root cause/impact:** feature timestamp is mistaken for outcome availability; correlated states are mistaken for independent policy decisions. Promotion conclusions can be biased even though no funded execution occurs. Actual leakage magnitude on the saved run was not measured.

**Category / severity / confidence / effort / ROI:** High-Leverage Improvement / High / High / M–L / High.

**Recommendation/validation:** relabel current output exploratory. Carry lot ID, state time, exit/maturity and fold identity; train only on labels available before cutoff; purge overlapping episodes; fork once per held-out lot. Alter future exits and confirm the earlier fitted model does not change. Require realized lot-level alternative paths and preserve selection counts.

### F17 — A netting invariant is asserted without verification

**Evidence:** `strategy_promotion_and_revival_study.py:432–449` compares gross versus net signed flow fee arithmetic and returns `exposure_invariant_verified=True` unconditionally. No independently evolved netted ledger or per-event reconciliation establishes the claim. Fast/slow flows also differ in fee-inclusive/notional convention.

**Root cause/impact:** a theoretical fee estimate is presented as an execution invariant. Business readers may infer verified cash/exposure conservation that has not been tested.

**Category / severity / confidence / effort / ROI:** Incremental claim correction, then High-Leverage Improvement / Medium / High / M / High.

**Recommendation/validation:** rename as an estimated fee bound and omit the verified flag. Evolve matched and unmatched ledgers with explicit compatible venue/account/asset, transfer price, fee ownership and saved-cash policy. Assert units/cash/fees/residual orders per event; intentionally corrupt one ledger and require verification failure.

### F18 — Insufficient history crashes study publication

**Evidence:** `strategy_promotion_and_revival_study.py:564–565` omits `oos_evaluated_states` on insufficient data; rendering at `:745` indexes it unconditionally. A temporary-directory reproduction raised KeyError. JSON is written before Markdown (`:692–693`), allowing mismatched publication generations.

**Root cause/impact:** result schema changes across branches, and paired artifacts lack a completion boundary. Legitimate sparse data fails the study and may leave stale report text alongside a new receipt.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / Medium / High, reproduced / S / High.

**Recommendation/validation:** one result schema with explicit INSUFFICIENT_DATA, unavailable metrics and zero evaluated states; stage both artifacts with a shared run ID and completion receipt. Test 0, 39, 40 states, no disagreements, and write failure.

### F19 — Hindsight capital is available before its modeled sale

**Evidence:** `strategy_promotion_and_revival_study.py:607–617` uses `dp[j]`, including wealth realized at bar j close, to fund entry at bar j open. This violates the claimed constrained-capital timeline. Hindsight prediction is intentional; impossible reinvestment is the defect.

**Root cause/impact:** DP state time and trade entry time disagree. The “feasibility ceiling” can overstate gains achievable by any nonoverlapping funded schedule, distorting research priorities.

**Category / severity / confidence / effort / ROI:** Incremental Improvement / Medium / High from recurrence / S–M / Medium.

**Recommendation/validation:** separate open/close wealth and reconstruct predecessor trades. Compare against brute-force tiny histories; every entry must follow its funding exit and respect fee/horizon constraints. Retain the explicit hindsight label even after repair.

## Important risk acceptances and opportunities

**Single-host loss/recovery:** `gym-core/docs/roadmap.md:61–63` records owner cancellation of off-machine scheduling and second-host restoration. Keep the accepted exposure visible and bind it to operational scope. Local backups, hashes and restore tests cannot remove correlated host/disk/key loss. Any change to that policy is a future owner decision, not an unperformed fix disguised as a recommendation.

**Installed-host qualification:** native source safeguards and local tests do not prove SCM/ACL identity, current binaries, actual venue key permissions, response compatibility or settlement. Build an exact-release evidence manifest and supervised drills; do not infer qualification from build success. The execution scope remains a one-shot LIMIT path without cancel/protective-exit transport.

**Maintainability:** extract pure native event codecs/reducers from the large recovery authority, while retaining one transaction coordinator. Validate old fixtures and corruption/replay semantics byte-for-byte. Source size is a change-cost signal, not proof of a correctness failure.

**Research product:** replace repeated manual accounting engines with one evidence kernel and paired replay/forward traces. Measure experiment reproducibility, anomaly explanation time and duplicate economic implementations before claiming 10x improvement.

**Governance/IP:** named technical owners, release signers, review independence, customer requirements, business viability, venue/data licensing and rights to downloaded reference assets were not established. Maintain an ownership/rights register before redistribution or acquisition decisions. This assessment makes no legal compliance determination.
