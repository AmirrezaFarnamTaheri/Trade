# Dependency-aware implementation roadmap

All items are recommendations, not changes made by this audit. Ranges are uncertain planning estimates. A day means focused engineering effort, not a promised calendar completion. The protocol's February 8, 2027 UTC checkpoint is a decision gate, never automatic arming. Complete fields, exact source areas, dependencies, verification and rollback are in roadmap.csv/roadmap.json.

| ID | Horizon | Workstream | Priority | Objective | Effort | Depends on |
| --- | --- | --- | --- | --- | --- | --- |
| R01 | Immediate / 7 days | Governance | P1 | Contain unsupported checkpoint promotion | 0.5–2 engineer-days | None |
| R02 | 7 days | Financial correctness | P1 | Repair interval exposure and reconcile P&L | 1–3 days plus evidence regeneration | R01 |
| R03 | 7 days | Governance | P1 | One ratified checkpoint contract | 1–3 days plus owner policy decision | R01 |
| R04 | 7–30 days | Quantitative research | P1 | Freeze forward fees and marks | 3–7 days | R03 |
| R05 | 7–30 days | Data engineering | P1 | Complete identity and bar quality | 3–7 days | R04 |
| R06 | 7 days | Product / UX | P2 | Truthful Desk and usable review queue | 2–4 days | R01 |
| R07 | 7 days | Security | P2 | Bound incident export schema | 0.5–2 days | None |
| R08 | 7–30 days | Infrastructure / verification | P2 | Restore current independent scan visibility | 1–3 days; survivor triage additional | None |
| R09 | 30 days | Verification | P2 | Triage meaningful extended mutants | 1–3 weeks, uncertain | R08 |
| R10 | 30 days | Architecture / statistics | P1 | Canonical qualification and DSR | 4–10 days | R03,R04,R05 |
| R11 | 30 days | Financial correctness | P2 | Quarantine and repair advisory planners | 3–7 days if integration is justified | R10 |
| R12 | 30 days | Architecture / hygiene | P2 | Remove hidden reverse facade dependencies | 4–10 days | R05 |
| R13 | 30 days | Documentation | P3 | One current doc owner and historical index | 2–5 days | R03,R06 |
| R14 | 30 days | Infrastructure | P1 | Demonstrate isolated research restore | 2–5 days plus owner policy resolution | R03 |
| R15 | 30–90 days | Quantitative research | P1 | One complete clean research cohort | 2–4 weeks engineering plus predeclared observation horizon | R02,R03,R04,R05,R10 |
| R16 | 30–90 days | Data / execution realism | P1 | Measure matched data and executable economics | 1–3 weeks plus observed data horizon | R04,R05 |
| R17 | 30 days then before scope change | Governance / rights | P2 | Dated data and dependency rights register | 1–4 days plus qualified advice if needed | None |
| R18 | Before any integration | Security | P2 | Fix fencing clock contract | 0.5–2 days plus protocol review | None |
| R19 | 90 days | Architecture / hygiene | P2 | Migrate and retire proven obsolete callers | 1–3 weeks in small batches | R10,R11,R12,R13,R15 |
| R20 | 2027-02-08 UTC — fixed checkpoint, 62 days from audit | Governance | P1 | February 8 evidence decision | 1–3 days review after prerequisites | R03,R08,R14,R15,R16,R17 |
| R21 | 6 months | Product / economics | P2 | Validate observatory or qualification workbench value | Time-boxed 2–4-week product experiment | R15,R20 |
| R22 | 6 months conditional | External benchmarking | P3 | Bounded second-engine comparator | 1–2 weeks maximum initial experiment | R15,R17 |
| R23 | 12 months conditional | Execution / security | P1 | Reconsider constrained funded development | Not estimable until evidence gates pass | R14,R15,R16,R17,R18,R20,R21 |
| R24 | Long term | Scope control | P4 | Reject unsupported expansion until new evidence | Zero implementation until approved experiment | R21,R22,R23 as applicable |
| R25 | 7–30 days | Data engineering | P2 | Enforce diagnostic time and rule validity | 1–3 days | None |
| R26 | 30 days / before integration | Financial correctness | P2 | Repair FX units and bounded exit liquidity | 2–5 days | Canonical unit and depth-result contracts |
| R27 | 30 days / before integration | Numerical verification | P2 | Make covariance repair convergence explicit | 1–3 days | Numerical tolerance and supported dimension contract |
| R28 | Before next updater use | Deployment security | P2 | Bind update approval to one manifest snapshot | 1–3 days plus disposable Windows verification | Protected signing key and script provenance |

## Acceptance and reversibility by batch

### R01 — Contain unsupported checkpoint promotion

**Findings:** SG-02,SG-03,SG-07. **Paths:** `gym-core/scripts/instant_gate_check.py; docs/2027-02-08-checkpoint-protocol.md`.

Mark current diagnostic output exploratory/unqualified; preserve prior reports and owner authority.

**Acceptance / definition of done:** Existing defective fixtures cannot produce an accepted checkpoint claim; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Restore previous display only after policy/evaluator acceptance; never remove historical output.

### R02 — Repair interval exposure and reconcile P&L

**Findings:** SG-07. **Paths:** `gym-core/scripts/instant_gate_check.py:199–229`.

Attribute interval to pre-fill holdings; apply fills/fees afterward; reconcile daily and trade-level economics.

**Acceptance / definition of done:** Entry/exit gaps of both signs, flat paths and fees agree with independent cash/position reconstruction; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep original evaluator/output version; publish corrected new-version results.

### R03 — One ratified checkpoint contract

**Findings:** SG-02,SG-03. **Paths:** `PRODUCT.md; gym-core/docs/roadmap.md; docs/2027-02-08-checkpoint-protocol.md; gym-core/src/gym/services/governance/checkpoint_2027_02_08.py`.

Map each G1–G4 sentence to exact sample window, evidence and predicate; distinguish Instant diagnostics from elapsed operational evidence.

**Acceptance / definition of done:** Two reviewers reach the same decision on fixed packets; stale/empty depth/poor placebo/out-of-window samples refuse; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Retain prior policy and dated rationale; no retroactive threshold relaxation.

### R04 — Freeze forward fees and marks

**Findings:** Q06,Q07. **Paths:** `gym-core/src/gym/services/forward/champion_forward_scorer.py; gym-core/scripts/record_champion_journal.py; gym-core/scripts/record_champion_v2_journal.py; gym-core/src/gym/adapters/candle_reader.py`.

Require registered fee policy and event mark vintage; use canonical valuation or journaled known-at marks.

**Acceptance / definition of done:** Real CLI synthetic fill posts registered fees; later DB revisions do not rewrite original cohort; missing marks block qualified inference/governor input; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Retain old results as superseded and start separately identified corrected cohort.

### R05 — Complete identity and bar quality

**Findings:** Q08,Q09. **Paths:** `gym-core/src/gym/services/forward/champion_forward_journal.py; gym-core/src/gym/services/forward/io_utils.py; gym-core/src/gym/domain/timeframe_panel.py`.

Canonical full configuration/manifest digest; include executable dependencies and child-clock coverage; preserve exact parameter identities.

**Acceptance / definition of done:** Every behavioral change changes cohort or refuses; 55/60, duplicate, incomplete-child and boundary inputs preserve quality flags; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Compatibility reader retains old cohorts without relabeling them qualified.

### R06 — Truthful Desk and usable review queue

**Findings:** ARCH-01,ARCH-02,ARCH-04,ARCH-06,ARCH-07. **Paths:** `gym-core/src/gym/services/trading/desk_projections.py; gym-core/src/gym/services/forward/research_dashboard.py; gym-core/src/gym/api/offline_reviews.py; gym-core/src/gym/ui/operations.js; gym-core/src/gym/ui/desk-workspace.js; gym-core/src/gym/ui/workspace-config.js`.

Show assumed inputs, observed/declared status and implementation-derived modes; translate results; suppress incomparable venue basis and expose timestamps. Return the newest offline previews with stable pagination and show truncation.

**Acceptance / definition of done:** Empty state cannot show verified integration; every advertised mode instantiates; EN/FA results update; mismatched venue clocks refuse comparison; previews 500, 501 and later remain reachable while preserving canonical bytes, hashes and append-only history; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep read-only endpoints and contract versions; UI rollback never reinstates false verification; preserve all stored previews.

### R07 — Bound incident export schema

**Findings:** S01. **Paths:** `gym-core/src/gym/services/trading/desk_projections.py; gym-core/src/gym/api/desk.py`.

Allowlist non-secret server-owned fields; normalize known key/header variants; reject arbitrary hidden fields.

**Acceptance / definition of done:** Synthetic nested credential cases omitted/redacted; free text carries explicit review status; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Disable arbitrary export if schema compatibility is uncertain.

### R08 — Restore current independent scan visibility

**Findings:** O01. **Paths:** `.github/workflows/validate.yml; reviewed scanner fingerprint configuration`.

Review exact false-positive matches; separate dependency scan results; retain history scanning and exact artifacts.

**Acceptance / definition of done:** Fresh same-head pip/cargo audits run even if a separate scan fails; no broad evidence/history exclusion; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Revert narrow allowlist if invalidated; never suppress unresolved alerts.

### R09 — Triage meaningful extended mutants

**Findings:** O01. **Paths:** `gym-core/src/gym/domain/performance.py; gym-core/src/gym/domain/sim.py; gym-core/src/gym/domain/margin.py; gym-core/src/gym/domain/portfolio_policy.py; mutation runner/tests`.

Classify equivalents, meaningful gaps and runner exclusions; write independent economic oracles only where a real behavior is missing.

**Acceptance / definition of done:** Each survivor has exact provenance and semantic disposition; non-equivalent high-risk survivors killed or gated; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Retain previous mutation evidence; no lowering baseline to hide gaps.

### R10 — Canonical qualification and DSR

**Findings:** Q01,Q02. **Paths:** `gym-core/src/gym/domain/performance.py; gym-core/src/gym/domain/quant_v3_gates.py; gym-core/src/gym/services/governance/qualification.py; gym-core/src/gym/services/prospective_inference.py; gym-core/src/gym/services/prospective_release.py`.

Retire/delegate duplicate DSR; adapt multidimensional vocabulary to verified prospective artifacts and correct family benchmark tests.

**Acceptance / definition of done:** NaN/misaligned/empty/dominated evidence refuses; published DSR example agrees; Treasury single-benchmark case supported; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep weak wrapper experimental until migrated consumers and schema tests pass.

### R11 — Quarantine and repair advisory planners

**Findings:** Q03,Q04,Q10,Q11. **Paths:** `gym-core/src/gym/services/treasury/treasury_service.py; gym-core/src/gym/domain/portfolio/meta_allocator.py; gym-core/src/gym/domain/portfolio/multiperiod_challenger.py`.

Use verified valuation and exact budget ownership; decrement aggregate source budgets incl fees; normalize exact weights; keep deferred challenger clearly heuristic until optimized.

**Acceptance / definition of done:** Missing/zero marks never show free exposure; multideficit plans conserve budgets; cash>=0 exactly; costly actions compared with feasible no-trade; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Leave unintegrated helpers quarantined rather than adding new callers.

### R12 — Remove hidden reverse facade dependencies

**Findings:** ARCH-03,Q08. **Paths:** `gym-core/src/gym/services/collector_catalog.py; gym-core/src/gym/services/collector_streams.py; gym-core/src/gym/adapters/segments.py; gym-core/src/gym/adapters/persistence/store_replay.py; gym-core/src/gym/services/portfolio_replay/replay_helpers.py; gym-core/src/gym/services/forward/champion_forward_scorer.py; gym-core/src/gym/commands/account_maintenance.py`.

Move shared constants/pure helpers to explicit leaf ownership and inject IO/clock seams; keep facade re-exports temporarily.

**Acceptance / definition of done:** Intended direct imports work independently; no new cycles/upward imports; golden replay/contract outputs unchanged; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Revert one migrated caller at a time; temporary facade adapter has removal criterion.

### R13 — One current doc owner and historical index

**Findings:** ARCH-05,SG-06. **Paths:** `docs/README.md; executor/docs/service-security-status.md; PRODUCT.md; gym-core/docs/capabilities.md; gym-core/docs/roadmap.md; review indexes`.

Fix current links; distinguish normative/current/proposal/archive; pin historical references to original commits without changing frozen evidence.

**Acceptance / definition of done:** No unexplained broken canonical links; each subject one owner and source version; prior hashes preserved; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Retain redirects/index mappings and original history.

### R14 — Demonstrate isolated research restore

**Findings:** E01. **Paths:** `gym-core/src/gym/services/encrypted_backup.py; gym-core/src/gym/services/research_backup.py; approved backup/restore scripts`.

Run representative isolated restore under existing approval policy; measure retained data, hashes, RTO/RPO and disarmed state.

**Acceptance / definition of done:** Exact source/data/journal receipt, excluded credentials, recovered key path and operator steps verified; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** No automatic off-machine schedule or changed owner exception.

### R15 — One complete clean research cohort

**Findings:** Q05,Q06,Q07,Q08,Q09. **Paths:** `trial registry; canonical prospective paths; fixed strategy and benchmark; data/cost manifests`.

Freeze hypothesis, sample/power, costs, rules, universe, missingness and total trials; collect without adaptation to terminal outcomes.

**Acceptance / definition of done:** Independent same-packet reproduction; adequate preregistered observation/power; net benchmark comparison and capacity stress; honest inconclusive outcome; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Reject/park hypothesis at stopping rule; no threshold relaxation or repeated holdout reuse.

### R16 — Measure matched data and executable economics

**Findings:** Q05,ARCH-06. **Paths:** `collector/adapters; point-in-time instrument/fee registries; L2 replay inputs; offline research dashboard`.

Collect valid synchronized books/rules, mark availability and fee/capacity provenance; show skew/staleness in comparisons.

**Acceptance / definition of done:** Matched samples have declared clock/freshness/coverage; sparse samples refuse inference; all-in costs trace to allowed evidence; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Retain only qualified matched comparisons; no live test orders as audit substitute.

### R17 — Dated data and dependency rights register

**Findings:** SG-08. **Paths:** `data manifests; dependency lockfiles/SBOM; provider terms snapshots; evidence index`.

Bind dataset hash/source/download date/terms version/intended use/agreement; distinguish software and dataset licenses.

**Acceptance / definition of done:** All proposed external/live/commercial reuse has documented applicable rights; unresolved use remains blocked; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep personal research within verified rights; choose alternative licensed data if needed.

### R18 — Fix fencing clock contract

**Findings:** E02. **Paths:** `executor/exec-core/src/fencing.rs; executor/exec-core/tests/spot_lifecycle_c01_c15.rs`.

Specify clock/skew and nonnegative age bounds; review authentication primitive and external anchor custody.

**Acceptance / definition of done:** Future clocks, rollback, exact boundary and overflow tested in native Rust; no presumed service integration; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep helper unused until reviewed; existing distinct store anchor unchanged.

### R19 — Migrate and retire proven obsolete callers

**Findings:** ARCH-03,ARCH-05,Q01,Q02. **Paths:** `02-architecture-file-disposition.csv and consolidation map`.

Use parity baselines, one canonical owner, shadow comparison, compatibility removal and historical archive index. Check internal, dynamic, external notebook, scheduled-task, Windows, CI and frozen-reference consumers before any runtime move.

**Acceptance / definition of done:** No active/dynamic/script/CI/external consumers lost; exact economics/authority and frozen artifacts unchanged; rollback proven; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** One batch revert; retain uncertain runtime paths in place. Archive only after consumers and provenance obligations are resolved; no implementation was proven dead by this audit.

### R20 — February 8 evidence decision

**Findings:** SG-02,Q05,E01. **Paths:** `checkpoint policy; decision receipt; trial/custody and operational evidence`.

Apply agreed gates without retrospective relaxation; incomplete prerequisites imply UNKNOWN/NO-GO or an explicitly ratified policy decision, never a silently moved date.

**Acceptance / definition of done:** Fixed-date review occurs even if prerequisites are incomplete; missing prerequisites block PASS. Decision references the exact commit and evidence packet; funded authority remains zero even after PASS; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Research-only continuation/pause is valid; date cannot force evidence sufficiency.

### R21 — Validate observatory or qualification workbench value

**Findings:** SG-06,Q05. **Paths:** `one owner workflow; evidence packet; effort and usage log`.

Measure decision time, avoided false promotions and operator workload before expanding product breadth.

**Acceptance / definition of done:** Predeclared improvement over manual/simple baseline and acceptable maintenance burden; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Stop experiment or keep minimal observatory if value unproven.

### R22 — Bounded second-engine comparator

**Findings:** Q05,ARCH-03. **Paths:** `fixed event/cost fixture; selected LEAN/Nautilus/Freqtrade adapter in disposable experiment`.

Compare timestamps/fills/cash/fees for one use case; evaluate integration/license/authority cost.

**Acceptance / definition of done:** Explained semantic parity or useful discrepancy with lower measured burden; no uncontrolled rewrite; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Discard experiment if domain/maintenance mismatch outweighs benefit.

### R23 — Reconsider constrained funded development

**Findings:** E01,Q05,SG-08. **Paths:** `native lifecycle; host qualification; venue/account rights; explicit owner capital policy`.

Only separately authorized work on exact-build lifecycle and host/venue qualification after economic feasibility.

**Acceptance / definition of done:** Every independent hard gate passes; new explicit capital authorization and bounded loss budget; no inherited permission; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** No-go/research-only state remains available; never auto-arm.

### R24 — Reject unsupported expansion until new evidence

**Findings:** SG-06,Q05. **Paths:** `proposed ML/RL families, multi-user platform, signal sales, microservices, custody-bearing agents`.

Use value/rights/correctness/capacity/dependency screens and a no-build comparator for each proposal.

**Acceptance / definition of done:** Written hypothesis, owner, evidence budget, benefit, risk, stopping rule and reversibility before build; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep scope contracted if any critical premise is unverified.

### R25 — Enforce diagnostic time and rule validity

**Findings:** D01. **Paths:** `gym-core/src/gym/services/market_quality.py; gym-core/src/gym/api/diagnostics.py`.

Bound quality observations to the declared cutoff, reject negative age and evaluate the full effective rule interval. Reuse the stricter point-in-time contract where practical.

**Acceptance / definition of done:** Future-only quotes cannot be FRESH/ELIGIBLE; expired rules cannot qualify; exact interval boundaries and clock rollback have explicit results; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Preserve recorded inputs and version the diagnostic result; if uncertain, show unavailable rather than eligibility.

### R26 — Repair FX units and bounded exit liquidity

**Findings:** Q12,Q13. **Paths:** `gym-core/src/gym/domain/venue_contracts.py; gym-core/src/gym/domain/tmn_carry.py; gym-core/src/gym/domain/strategies/defensive_macro.py`.

Divide by USD-per-USDT or explicitly migrate a reciprocal field. Carry forward residual position and liability when displayed exit depth is insufficient; separate mark solvency from executable liquidation.

**Acceptance / definition of done:** 100 USD / 0.8 USD-per-USDT = 125 USDT; equivalent currency paths agree; a 19.80198-unit position against one displayed unit cannot receive a full-close receipt; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep helpers unintegrated; preserve old studies as superseded; unlimited-depth scenarios must be explicitly hypothetical.

### R27 — Make covariance repair convergence explicit

**Findings:** Q14. **Paths:** `gym-core/src/gym/domain/async_covariance.py`.

Use a validated eigensolver or converged size-aware iteration with residual checks. Report actual matrix perturbation and refuse unsupported nonconvergence.

**Acceptance / definition of done:** Already-positive-definite 20-asset Gram matrices remain unchanged within a declared tolerance; indefinite cases repair to PSD; residual and perturbation diagnostics agree with independent oracles; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Retain the current separate aligned coarse-bar production path; leave HY unavailable outside its validated dimension range.

### R28 — Bind update approval to one manifest snapshot

**Findings:** RO-01. **Paths:** `scripts/windows/Update-ReadOnlyExecutor.ps1; scripts/windows/ManifestSignature.ps1`.

Read one bounded immutable manifest snapshot and use the exact bytes for parsing, signature verification and retained evidence. Keep current binary handles, ACLs, stopped-service checks and rollback.

**Acceptance / definition of done:** A synthetic staging-file mutation between phases cannot make selected hashes differ from signed or retained bytes; wrong keys and tampering still refuse without production publication; reviewed receipt and current documentation recorded.

**Rollback / compatibility:** Keep service stopped and disabled; use a stable protected staging source until repaired; retain prior approved bundle and update receipts.

## Critical dependency chain

```mermaid
flowchart TD
  A["Contain unsupported claims"] --> B["Correct gate and economics"]
  B --> C["Freeze identity and data quality"]
  C --> D["One clean cohort"]
  E["Rights and recovery evidence"] --> F["Independent checkpoint decision"]
  D --> F
  F --> G["Research-only continuation or pause"]
  F --> H["Separately authorized qualification work"]
```

No estimate assumes that a strategy will pass. Waiting for new evidence is not engineering completion time, and cannot be shortened by changing a statistical label. Use report05 for minimum-viable, evidence-gated-growth and rejected strategic alternatives.
