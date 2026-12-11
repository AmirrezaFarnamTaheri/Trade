# TradingGYM — Independent project investigation and strategic due diligence

**Review date:** 8 December 2026, Asia/Tehran  
**Repository:** [AmirrezaFarnamTaheri/Trade](https://github.com/AmirrezaFarnamTaheri/Trade)  
**Audited source:** [`3459570ee606ccaf9a794bd7588503891012242f`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/3459570ee606ccaf9a794bd7588503891012242f), default branch `master`  
**Mandate:** independent, audit-only review; no source changes or funded actions  
**Decision:** retain and improve the research observatory; block scientific promotion through the defective paths; retain zero funded-loss authority.

## 1. Executive judgment

TradingGYM contains a substantial, valuable research and financial-engineering foundation. It is not supported by the evidence reviewed as a production-qualified autonomous trading system, or as a demonstrated source of sustainable net trading returns. Its most defensible near-term product is a local research observatory that produces trustworthy, reproducible decisions about whether a strategy merits further investigation.

The strongest parts are concrete: exact per-commodity accounting; scoped capital reservations; conservative handling of uncertain execution outcomes; causal data and immutable research mechanisms; independent optimization oracles; an explicit distinction between observation, simulation and funded authority; and a sizeable test system. These should be preserved.

The central weakness is inconsistent ownership of economic and evidentiary truth. Strong canonical implementations coexist with newer evaluators, forward helpers and dashboard projections that apply weaker rules. Some return polished qualification or readiness labels while omitting the conditions those labels imply. That creates a risk of **confidence advancing faster than evidence**, even though the protected executor itself remains restricted.

This audit reproduced a particularly clear example: the Instant checkpoint evaluator credits a position with a price jump that occurred before its entry. A synthetic flat-after-entry investment losing fees is reported as a **99.55% gain**. Other probes show a stale feed passing G1, Candidate B passing despite poor holdout DSR and placebo, unchanged forward journals receiving different returns after historical candle revisions, incomplete bars becoming complete, and behavior-affecting configuration changes remaining within one supposedly clean cohort. These are specific defects in identified paths; they do not justify dismissing the stronger financial and research core.

**Recommended decision:** selective consolidation and evidence repair, followed by one frozen end-to-end research cohort. Do not start a broad rewrite, add strategy families to compensate for weak evidence, or advance capital authority because unit tests pass or a calendar checkpoint arrives. The February 8, 2027 gate needs one internally consistent policy and a correct evaluator. Its own documented purpose is an advancement decision, never automatic arming.

No funded order, actual credential compromise, capital loss or native custody bypass was demonstrated. No production authorization is granted by this report. P1 findings are consequential for scientific claims and advancement; their exact reachability is recorded below. A P0 event was not established by the available evidence.

## 2. Package, scope and independence

The package contains the frozen outside-in model, detailed architecture, quant, execution/security and strategy reports; all-file inventory; a normalized finding register; module scorecards; capability/domain coverage; consolidation/disposition plans; roadmap; commands; reproducible synthetic probes; and selected CI receipts. `DELIVERABLES.md` maps each of the mandate's 46 requested outputs to its location. `08-executive-questions.md` answers all 40 executive questions.

Four concurrent reviewer workstreams were used. The outside-in reviewer first received a neutral objective and **no repository or detailed audit prompt**, then saved and froze its independent requirements. Its v1.0 SHA-256 is `9ff9d9a008077afd33209745edbc126c913e90f0051cbb16af27d0d88ab668fc`. Only afterward was it allowed to compare the implementation. Architecture and quantitative reviewers recorded initial findings before historical review conclusions. Root traced execution/security, obtained exact-commit CI evidence, and independently repeated the major numerical counterexamples and positive oracles. These are independent review passes by AI agents, not a claim that human specialists signed off.

Every delegated reviewer was instructed to create a report at the start and update it incrementally. Working checkpoints, raw outputs and recovery instructions are retained. The final synthesis distinguishes independent discovery, peer corroboration, historical evidence and inference; agreement between reviewers does not create independent market observations.

The complete tracked tree contains **1,651 files, 53,806,672 bytes and 689,327 physical text lines**. Generated research evidence dominates those lines, so this is not a code-LOC claim. All files were mechanically inventoried and hashed; **1,016 Python/JSON/TOML files parsed successfully**. Reconciled manual inspection covers **214 full-file reads and 70 targeted reads: 284 unique files**. Another 13 have search-only inspection and 1,354 have mechanical inventory/validation only. Whole-tree inventory is not whole-tree semantic verification. Large historical experiments, actual Windows installation, private receipts, raw archives and live venue behavior remain partly or wholly unverified.

The final register contains **32 distinct findings: seven P1, 21 P2 and four P3**. It includes missing capabilities, evidence gaps and conditional advancement risks as well as confirmed defects. No P0 event was established. Corroborating aliases are merged instead of counted as separate discoveries. The package also records eight consolidated strengths, 44 overlapping module assessments, 28 domain records and 28 proposed roadmap items; these are coverage aids, not an aggregate safety score.

## 3. Evidence that changes the decision

| Finding | What was demonstrated | Scope and consequence |
| --- | --- | --- |
| SG-07 — checkpoint timing | Five equal-weight assets jump from 100 to 200 before entry, then remain flat. Closed trades lose fees, but the original evaluator reports +99.55%; consistent same-cost compounding is about −0.299775%. | Original event loop and metrics exercised with synthetic signal/data. Invalidates this evaluator's curve; the fixture does not establish a complete G2 pass or funded bypass. |
| SG-03 — incomplete checkpoint gates | G1 accepts 864,000-second lag and empty `{}` depth. Candidate B accepts full DSR .99, holdout DSR .01 and placebo p .99. | Gate-decision tests; Candidate B diagnostic outputs are deliberately mocked to isolate the actual final predicate. Cannot treat these PASS labels as the stated evidence. |
| Q07 — forward mark revision | Changing a historical candle from 100 to 200 changes a frozen two-event journal's reported return from −.01% to +99.98%, while its bytes/hash remain unchanged. | Scheduled Champion scoring uses mutable marks without the event's knowledge cutoff. TRACKING/CLEAN_SINGLE_COHORT does not establish immutable economic evidence. |
| Q06 — forward fee omission | Scheduled scorers use `leg_fee_bps=0`. On one synthetic fill, NAV is 999.90 by default versus 998.30 with an illustrative 16 bps fee. | Filled cohorts and the v2 drawdown governor would omit applicable fees. The two committed zero-fill scores do not contain hidden profitable fills. |
| Q08 — incomplete frozen identity | XAUT→PAXG changes targets without changing cohort ID/registration; strict scoring remains clean. Changes to three omitted source dependencies do not change the semantic digest. | Controlled real registration/hash/scorer logic with mocked market/optimizer outputs; actual tampering or owner behavior is not alleged. |
| Q09 — false bar completeness | Two hours with 55/60 minute rows become complete and entry-eligible at 2h; one incomplete child in 60 rows is also lost. | Active shared v1/v2 resampling path. Source quality becomes stronger during aggregation without evidence. |
| Q01 — weak qualification wrapper | Absent common timestamps, empty stress curves, unequal benchmarks and NaN statistics can independently return QUALIFIED. | Currently exports/tests only in the scanned callers. `funded_authority=false`; scientific integration blocker, not live authorization. |
| Q02 — parallel DSR drift | Published failing example: canonical probability .9003968; alternate helper .972476, crossing .95. | Currently test-only alternate helper; consolidate with the existing canonical formula and multiplicity evidence. |
| Q03/Q10 — advisory treasury | Two transfers reuse one surplus; missing marks/nonpositive NAV become zero issuer utilization. | No transfer authority demonstrated. Aggregate advisory plan is invalid despite correct transaction-level ledger primitives. |
| ARCH-01/02 — Desk claims | Empty Twins input returns 12 bps assumed baseline; absent collector/rules still yields readiness assertions; advertised allocator modes differ from accepted modes. | Read-only presentation/metadata defect. Stronger lineage-bound reference scenario path already exists. |
| O01 — current CI assurance | Weekly run has 1,421 surviving mutants plus four timeouts; secret-scan failures skip dependency-audit steps. | Survivors are not 1,421 confirmed defects. The scanner matches reviewed digest/prose false-positive candidates, not an established plaintext-key leak. |
| E01 — funded lifecycle incomplete | Native transport implements restricted GET/POST; cancellation policy types are not native cancellation transport. Actual host qualification is unavailable. | Funded advancement remains blocked. STOP/reject-new-orders is not demonstrated portfolio liquidation. |
| D01 — diagnostic time validity | Twenty quotes timestamped after the cutoff produce FRESH with age −1,200 seconds and ELIGIBLE. A separately expired instrument rule also remains eligible. | Active authenticated read-only diagnostic path. Future import or clock rollback is a precondition for the first case; no funded admission or actual incident was demonstrated. |
| ARCH-07 — offline review queue | The actual authenticated route returns previews 1–500 from a 501-preview fixture and omits the newest. The UI shows the last 100 of that old prefix. | Offline paper review workflow becomes incomplete after the lifetime cap. Records remain stored; no native review or funded operation is involved. |
| Q12 — reversed FX units | A 100 USD underlying at 0.8 USD per USDT becomes 80 USDT rather than 125; the consuming NAV guard accepts the incorrect reference. | Quoting/adapter guard helper; all discovered reference constructors are tests. No production NAV feed or funded bypass established. |
| Q13 — invented exit depth | A 19.80198-unit position fully closes against one displayed bid unit; the remaining 18.80198 units are assumed filled at the last price. | Offline carry/macro simulator. The separate canonical margin path is more conservative; actual proceeds beyond displayed depth are unknown. |
| Q14 — silent covariance distortion | A synchronized, already positive-definite 20-asset covariance changes by 15.8947% in relative Frobenius norm while reported repair is zero. | HY helper has only a two-asset test caller in the repository. The active forward path uses a separate aligned coarse-bar implementation. |
| RO-01 — manifest byte binding | Expected hashes, signature verification and retained manifest use separate reads of a mutable path. A synthetic signing model accepts B while selecting earlier A hashes. | Source-supported risk during an elevated update of a stopped/disabled service. Requires staging-file mutation; no PowerShell race or installed-host exploit was executed. |

Exact source ranges, pinned links, inputs, expected/actual results, mitigations and acceptance criteria are in `findings.json` and reports 02–05 and 09–12. Reproduction code is outside the source tree. Root independently repeated SG-03/07, Q01–Q04/Q06–Q10, ARCH-07, Q12–Q14 and the RO-01 model, and created the D01 original-source fixture. A repeated fixture corroborates code behavior; it is not an independent profitability trial.

### Why the strongest finding is not merely a labeling issue

In `instant_gate_check.py`, entry/exit changes `holding` at the current open before the code attributes the preceding open-to-open return. The interval therefore belongs to the wrong exposure. This can both credit a pre-entry jump and omit an exit-interval return. The repair must reconstruct cash/positions and reconcile trade-level and daily P&L, including entry and exit gaps. Relabeling the output is immediate containment; it is not the accounting repair. Previously produced outputs from this function need a preserved superseded status and regeneration from retained inputs. [S1]

The forward-journal problem has a different cause. The journal freezes decisions, but its scoring fallback reads the current candle database without a historical knowledge cutoff. An unchanged decision record can therefore be rescored using a later revision. Correctness requires freezing the economic inputs, including mark vintage, source, timestamp, cost schedule and availability. Merely hashing the journal or adding more test cases that append future bars does not cover historical revisions. [S2]

## 4. What deserves preservation

### Financial kernel and capital ownership

The newer double-entry and financial-store paths separate commodities, scope/environment, available and reserved balances, liabilities, reconciliation breaks and cashflows. Transactions must balance per commodity; uncertain observed facts are retained as reconciliation breaks and block new admission instead of disappearing. Capital leases cannot release unsettled obligations, and residuals return to their source scope. These are meaningful protections against fictitious buying power and double-spending in a shared paper portfolio. [S3]

That strength does not automatically transfer to every helper with “treasury” or “portfolio” in its name. Q03/Q04/Q10 demonstrate exactly why canonical ownership matters. Keep one verified scoped valuation and reservation model; make planners consume it. Do not merge currencies or funded/research authority merely to reduce duplication.

### Optimization, risk and ML implementation

The normalized target-portfolio path requires certificate/relaxation evidence before a certified result. Existing independent CVXPY/CLARABEL oracles ran in the passing suite. Additional four-case legacy ADMM comparisons had a maximum objective difference of about **8.11×10⁻¹⁰** from an independently formulated oracle, including overlapping groups. One case reported nonconvergence despite near-optimal objective; callers should propagate that status, but the probe did not show a harmful allocation.

Exact rational risk bounds matched exhaustive enumeration in **100 cases × 64 fill corners** under positive denominators. Finite-difference checks covered all **58 parameters** in each of two small GRU tasks, with maximum error below **4.1×10⁻¹⁰**. These support the tested mathematics. They do not prove calibrated shocks, scalable performance, live execution realism or predictive advantage. Exact probe outputs are in `quant_governance_probe_results.json`, `quant_evidence_probe_results.json` and the independent repeats under `root-reproductions/`; the certified target source is separate evidence. [S4]

### Research evidence discipline

The stronger prospective pipeline binds configuration, registration, trial census, common timestamps/returns, data and engine identity. It retains failed/incomplete trials and refuses to equate a passing target summary with independent custody or funded authority. The future-perturbation audit discloses what its six tests do and do not establish. These mechanisms should own future qualification. [S5]

All **22 replay-manifest files** matched their committed hashes. A recorded **366-transition** development parity receipt contains matching paired hashes and no recorded differences. That is useful integrity evidence. The two raw archives needed to regenerate the historical replay are absent, so neither result is a fresh independent market-data replay or proof of authentic upstream data.

### Protected execution and honest boundaries

The Rust native path durably records intent/reservation before sending, checks admission immediately before bytes, retains ambiguous holds, disables automatic retries and disarms after one submit attempt. Dedicated STOP identity/transport handling is separate from the money loop. Fixed-origin network restrictions, bounded input/response handling and SQLite integrity checks are substantial engineering assets. Exact-commit Linux/Windows CI supports source contracts; actual deployed principal, credential isolation and venue reconciliation remain open. [S6]

The root product documents say the application is observation/paper software, that autonomous trading is a goal, and that paper results do not authorize capital. This honesty is a competitive strength worth making consistent throughout the newer UI and reports. [S7]

## 5. Scientific and economic judgment

**Sustainable net trading edge is not established by the reviewed committed evidence.** This is a missing-evidence conclusion, not proof that no strategy could work.

The committed Champion v1/v2 score files cover five observed days, November 24–28, 2026; 37/69 decision slots; zero fills, zero return and e-process value 1. Both identify mixed cohorts, with 10/15 cohort IDs and 18/28 engine digests. They are operational research receipts, not an uninterrupted frozen independent forward test. Private later data might exist; it was not inspected. [S8] [S12]

The committed 18-strategy DSR report shows no candidate above .95. Its highest values are approximately .6682, .6475 and .6096. Several zero-signal strategies lack required inputs. A 515-date portfolio report changes from +10.03% at 16 bps to +3.43% at 40 bps and −.62% at 65 bps. Its challenger improves one 40 bps result to +5.02%, but removing two strong weeks reverses the incremental uplift. Those reports disclose sparse fresh cross-venue books, missing historically effective specifications and very small matched-order evidence. These figures are reported historical exploratory results, not independently regenerated returns in this audit. [S9] [S13]

The right next experiment is not “try enough models until one passes.” It is one registered economic hypothesis compared with a simple baseline on a fixed causal sample, with complete trial accounting, realistic measured costs/capacity, explicit missing-data policy and independent final custody. Gate thresholds, sample windows and the stopping rule must be frozen before examining terminal outcomes. Statistical evidence should express power and uncertainty; a DSR label alone is insufficient.

For project economics, owner time and operating burden belong in the denominator. A planning model is:

`annual value = deployable capital × independently supported net excess return − fixed data/infrastructure cost − supervision cost − opportunity cost − risk reserve`.

No reliable value can be assigned to the net-excess-return input from this audit. This is an analytical framework, not a forecast. A research observatory can still be worthwhile through learning, avoided false promotions and better data quality, even if automated trading never earns a viable edge. Make that objective explicit and give it a capped time/cost budget.

## 6. Actual capability and readiness

Readiness is a set of separate claims: conceptual, source-implemented, unit-tested, integration-tested, operationally demonstrated, independently validated, production-qualified and authorized. A higher stage cannot be inferred merely from a name, status field or successful lower-stage test. There is deliberately no blended “overall safety score.”

| Capability | Supported stage | Remaining gate |
| --- | --- | --- |
| Public-data collector and local research UI | Implemented and tested; synthetic browser/collector integration in exact-commit CI | Representative current host continuity, freshness/coverage and operator usability |
| Canonical accounting/capital/target planning | Strong source/tests and bounded independent numerical validation | Full-system operational calibration and intended production qualification |
| Historical candle research | Implemented and tested, with disclosed synthetic execution assumptions | Raw inputs, point-in-time rules and empirical fee/spread/capacity fidelity |
| L2 replay | Implemented manifest/sequence/causality checks and conservative scenarios | Representative source data and real venue execution calibration |
| Champion forward journals | Scheduled source path and historical receipts | Q06–Q09 repair, complete frozen identity and a clean prospective cohort |
| Prospective final release | Stronger source/test evidence binding | Authorized independent custody and actual terminal evidence |
| Instant checkpoint report | Implemented but scientifically unreliable in demonstrated cases | SG-02/03/07 policy and evaluator repair; no promotion from current labels |
| Desk Twins / capability projection | Read-only assumed calculator and metadata | Honest field provenance, implemented-mode consistency, actual replay if claimed |
| Generic R01–R18 qualification/Treasury/MetaAllocator | Experimental or tested helpers, limited current consumers | Q01–Q04/Q10 validation before integration |
| Native Rust submission | Source and CI-tested restricted path | Signed installed build, Windows isolation and real allowed lifecycle receipts |
| Native cancellation / protective exit | Policy concepts without verified native transport | Implementation plus independent venue/recovery qualification if ever authorized |
| Autonomous funded trading | Neither qualified nor authorized | Economic, operational, security, legal/data-rights and explicit capital gates |

The private `.pi` receipts listed in `evidence/INDEX.json` are absent in the clean checkout. The index verifier reports 12 missing/mismatched paths for that reason. It is incorrect to convert this into a tampering accusation or into a passing installed-host qualification. Issue [#13](https://github.com/AmirrezaFarnamTaheri/Trade/issues/13) remains the explicit release-acceptance boundary for credential isolation, active STOP and an external manually initiated Wallex lifecycle. [S10]

## 7. Architecture: retain boundaries, unify truth

The repository is a local modular system, not an inherently inappropriate monolith. Python domain code has no measured static imports upward into services/adapters/API/commands. There are 374 runtime Python modules, 1,640 internal static import edges and six nontrivial strongly connected components. Some cycles are deliberate local/type-only relationships; counts are inspection guides, not automatic defects.

The more consequential coupling is hidden: seven extracted helper files reach back to their owner facade through `sys.modules`. A direct helper call fails in a fresh process until its facade is imported. Existing entrypoints usually satisfy that order, so the observed issue is reuse/change fragility, not proof that the normal CLI is broken. These hidden dependencies also complicate executable identity closure.

### Current relationship map

```mermaid
flowchart TD
  V["Venue observations"] --> D["Archives and SQLite vintages"]
  D --> C["Canonical research and financial core"]
  D --> F["Forward journals and scoring"]
  D --> G["Instant checkpoint evaluator"]
  C --> E["Bound evidence and prospective release"]
  F --> U["Reports and local UI"]
  G --> U
  E --> U
  H["Declared Desk metadata and scenarios"] --> U
  O["Explicit operator review"] --> X["Protected Rust admission"]
  X --> J["Durable intent and reservations"]
  J --> N["Restricted native venue transport"]
  S["Independent STOP listener"] --> X
```

The diagram intentionally contains no funded-authority arrow from a research report or UI. Actual semantic overlap and consumers are detailed in report 02 and its consolidation matrix.

### Recommended target

```mermaid
flowchart TD
  A["Versioned observations and rights"] --> B["Causal data and instrument contracts"]
  B --> C["Registered strategy decisions"]
  C --> D["Canonical paper economics and valuation"]
  D --> E["Immutable evidence assembler"]
  E --> F["Qualified report and read-only UI"]
  I["Independent oracles and custody"] --> E
  P["Versioned owner policy"] --> E
  O["Separate operator authorization"] --> R["Protected Rust custody"]
  R --> L["Native lifecycle and reconciliation"]
```

This is a responsibility map, not a recommendation to split processes or introduce new infrastructure. Existing implementations should own these roles wherever they already meet them.

| Responsibility | Canonical direction | Preserve separately |
| --- | --- | --- |
| DSR and multiplicity | Existing `performance.deflated_sharpe`, trial census, prospective inference | Independent paper/oracle examples; frozen historical outputs |
| Qualification | Bound prospective release artifacts and one versioned gate policy | Human custody/owner decisions; no auto-funding |
| Financial state, cash and issuer utilization | Verified scoped ledger, valuation and capital leases | Venue-specific settlement/liability semantics |
| Target construction | Certified target planner for new current workflows | Frozen legacy research paths until parity/migration is proven |
| Forward economic scoring | Shared cost/mark/accounting contracts and complete event identity | Genuine research cohorts with different registered semantics |
| UI readiness | Evidence-backed capability descriptor plus observed health | Declared capability, hypothetical scenario and actual measurement as distinct fields |
| Python/Rust exact-money rules | Versioned shared contracts and parity fixtures | Protected custody implementation and independent oracle isolation |
| Venue adapters | Common normalized contracts and validation | Wallex/Nobitex fees, clocks, order IDs and settlement differences |
| Backup/recovery | Explicit snapshot/manifest/restore contracts | Secret custody and owner-approved backup policy |

Three options were compared. Incremental label/bug fixes are fast and reversible but leave competing truth paths. A broad rewrite creates unnecessary financial/causal/operational regression risk and would discard knowledge without proving a better product. **Selective consolidation** is preferred: fix demonstrated invariants, select owners, characterize behavior, migrate one caller at a time, then retire only proven unused paths. Do not turn another wrapper into a third implementation.

## 8. Testing, security and operations

### Verification result

| Check | Result | Interpretation |
| --- | --- | --- |
| Locked Python suite, local | 2,562 passed; 28 skipped; 35 subtests; 3 warnings | Substantial regression evidence; Windows/native-kernel skips disclosed |
| Ruff and complexity ratchet | Passed; zero functions over 20 and zero ratchet problems | Style/complexity control, not semantic proof |
| Initial full test attempt | 100 failed/error outcomes attributable to small temp filesystem; rerun passed | Safety guard preserved; not reported as code defects |
| Exact-head push CI | Applicable jobs passed | Historical same-commit evidence |
| Exact-head scheduled CI | Failed | Current assurance includes unresolved scan/mutation work |
| Critical mutation | 49 complete fingerprinted mutants passed | Narrow declared cohort only |
| Extended weekly mutation | 3,482 total: 2,057 killed, 1,421 survived, 4 timeouts | Requires semantic/equivalent-mutant triage; no blanket defect count |
| Local Rust / real browser | Not executed successfully | Missing toolchain/browser binary; remote CI clearly attributed |
| Actual Windows host / account | Not inspected | No installed-host or real-venue certification |

The weekly gitleaks matches inspected were digest/prose false-positive candidates. They should receive narrow, reviewed dispositions; never disable history scanning broadly. Separate dependency-audit reporting so a scan failure does not hide current dependency results. A newer passing push does not erase a later failed scheduled job. The exact CI URLs and artifacts are in `ci-evidence.json` and report 04. [S11]

The threat model focuses on browser-to-loopback requests, research-to-custody separation, durable uncertainty, same-user versus separate-principal secrets, STOP under a blocked money loop, hash-chain trust, backup restore and evidence rewriting. Source controls are strong in several of these areas. The audit does not assume resistance to an administrator controlling the host and all trust anchors. It does not claim a tested complete native cancel/liquidation path.

The incident scrubber (S01) accepts arbitrary dictionaries but recognizes too few secret keys. Synthetic `client_secret`, `access_token` and `X-API-Key` values survive. The current authenticated route returns the caller's payload, and current UI sends a static note: no actual leak or exfiltration was observed. A versioned allowlisted export schema is the appropriate repair.

The additional update review found a narrower integrity risk: binary handles are pinned, but the manifest supplying their hashes is parsed, verified and retained through separate path reads. Parse, verify and retain the same bounded immutable bytes. Existing elevated-operation, stopped-service, destination ACL and rollback controls reduce exposure but do not establish that all three reads see the same source. The executed model demonstrates the binding problem; Windows scheduling and staging-file permissions were not tested. See RO-01 and report 11. [S14]

## 9. Product, UX and documentation

The user needs to know what a value means, where it came from and what decision it permits. The strongest product change is therefore provenance in the ordinary workflow: observed/assumed/calculated/verified status, timestamp, source artifact, model/configuration identity and limitation. It should be possible to inspect exact values behind rounded summaries.

Desk's assumed 18 bps gross and 6 bps cost inputs are currently hidden behind a counterfactual label; the same UI hardcodes status fields and some English result text despite a bilingual English/Persian product. The repair is not a visual redesign first. Show assumptions, derive supported modes, label unavailable state honestly and run populated-result checks after language switching. The local browser limitation means this audit has source/Node-contract evidence and exact-commit browser CI, not a fresh full visual/accessibility assessment.

Two additional current workflows need bounded repairs. Preflight must apply both a known-at upper cutoff and the full effective interval of instrument rules; a negative quote age cannot qualify a feed. Offline review needs stable pagination or an explicit newest-first limit, with truncation visible to the user. These defects affect decision quality and workflow completeness without establishing funded authority. See D01, ARCH-07 and reports 09 and 12. [S15] [S16]

Documentation needs one current owner per subject: product/capabilities; normative contracts; operating instructions; ADRs; experiment registry; immutable research evidence; historical audits. The root product, roadmap, new v5.1 implementation notes and checkpoint protocol currently make competing scope/gate statements. The newer implementation note records a supplied specification, so expansion must not be accused of being unauthorized. The substantiated issue is unresolved current-source-of-truth and acceptance, not proof that an owner instruction was ignored.

Two current navigation links are demonstrably stale. Most mechanically flagged links are historical file/line citations or runtime data locations; they need historical commit pinning or an explicit external-evidence classification. Do not rewrite old audits as if they concerned today's source, delete failed trials, or alter frozen hashes during cleanup.

## 10. External alternatives and legal/data considerations

The appropriate benchmark is equivalent workflow and evidence burden. LEAN provides configurable fill, fee, slippage, buying-power and settlement models; its own documentation cautions that liquid-market defaults need customization for illiquid/high-volume conditions. NautilusTrader emphasizes shared core components across historical and live event processing. Freqtrade provides a specific lookahead-analysis workflow. These are useful sources of contracts and independent comparisons; none proves correct Iranian-venue economics or justifies a wholesale migration. Report 05 compares these with Hummingbot, Backtrader, vectorbt and QuantLib, including fit and license/integration costs. [W1] [W2] [W3]

The best replacement experiment is bounded: one fixed strategy/data/cost fixture in a second engine, with timestamp, fill, fee and cash reconciliation. Adopt a component only if it reduces a measured correctness/maintenance burden and preserves local custody, exact contracts and frozen research provenance. A vectorized research engine can be a fast hypothesis tool without becoming the ledger or protected executor.

Dataset rights require a provenance record separate from software-code licensing. The currently published Binance Vision terms distinguish personal non-production research from specified commercial/live uses, and preserve rights associated with previously downloaded datasets under the terms then in effect. Exact downloaded bytes/date, applicable terms, intended reuse and any separate agreement were not available. This is a conditional rights-verification gate, **not a finding of violation**. Review it before commercialization or live-use expansion. [W4]

Similarly, venue API documentation is not the entirety of account eligibility, automation permissions, tax, privacy or jurisdictional obligations. Account/entity location, services offered to others and exact data/license dependencies are unresolved. Do not infer the user's nationality or legal status from timezone, venue choice or repository. A jurisdiction-specific professional determination would require those facts. The audit neither recommends nor performs circumvention.

## 11. Priorities and stopping rules

The dependency-aware plan is in `07-roadmap.md` and `roadmap.csv`. Effort ranges are planning estimates, not measured commitments.

**Immediate / next 7 days:** contain unsupported checkpoint and Desk evidence claims; repair SG-07 and SG-03; establish one ratified checkpoint policy; require forward fees, frozen marks, complete cohort identity and honest bar quality. Keep funded authority unchanged. Complete narrow CI scan dispositions and expose current dependency scans independently. Fix localized export and UI metadata defects where bounded.

**Next 30 days:** select canonical qualification/accounting/valuation/target owners; build one end-to-end frozen cohort and command-level acceptance packet; migrate current callers, retain explicit gross/illustrative alternatives, and quarantine inactive helpers until their invariants pass. Add historical-revision, entry/exit-gap, missing-mark and behavior-identity tests. Triage meaningful mutation survivors. Conduct an isolated restore and data-quality continuity measurement under the existing owner policy.

The supplemental repairs have explicit prerequisites in R25–R28: enforce diagnostic cutoffs and rule expiry; correct FX unit conversion and insufficient-depth outcomes before integrating those helpers; validate covariance solver convergence and actual repair size; and bind the update manifest before its next use. The offline review queue is included in R06. These should preserve the stronger canonical margin/covariance paths and existing deployment controls.

**Fixed February 8, 2027 checkpoint — 62 calendar days after this audit:** review the fixed evidence packet under the ratified policy on that date. R15/R16 and other prerequisites govern whether the result can PASS; they do not postpone the review. Missing prerequisites produce the applicable BLOCKED or UNVERIFIED result. A calendar date cannot make insufficient evidence sufficient, and any later evidence belongs to a separately identified evaluation.

**Next 90 days, through March 8, 2027:** subject to the checkpoint decision, evaluate one transparent strategy and cheap benchmark with a complete trial census, realistic cost/capacity bounds and independently controlled terminal evidence. Reduce competing workflows only after parity has been shown. Research-only continuation or a pause in funded ambition remains a valid outcome.

**Six months:** consider a validated read-only shadow monitor or repeatable research qualification workbench if it demonstrably saves time or prevents false decisions. Broader strategy/venue work needs positive value from a bounded experiment. No “more strategies” milestone should substitute for the clean-cohort milestone.

**Twelve months:** reassess the autonomous-execution ambition against independently measured edge, capacity, supervision cost, operational recoverability and data/venue rights. A research-only observatory is a legitimate terminal product. Funded development remains conditional on separate explicit authorization and every hard gate, not a weighted score.

Reject for now: a big-bang rewrite, microservice decomposition without measured need, new autonomous agents with custody, commercial signal distribution without rights/demand evidence, broad ML/RL sweeps without a complete trial budget, new advanced allocators while current accounting/qualification paths disagree, or irreversible cleanup of historical evidence.

## 12. What would change the judgment

The technical judgment would improve with corrected command-level economic fixtures, a single canonical evidence path, independently triaged current CI, and preserved parity across migrations. The scientific judgment would improve with accessible immutable raw inputs and a preregistered clean cohort showing stable net benchmark-relative results under plausible cost/capacity stress, adequate power, complete failed-trial accounting and independently controlled final release. The operational judgment would improve with exact-build Windows principal/DPAPI/ACL evidence, active STOP under load, actual allowed venue lifecycle/reconciliation and an independently repeated restore.

None of these can be substituted by more documentation, another source enum, a passing illustrative scenario, a higher aggregate score or a new strategy name. Conversely, the absence of these receipts does not erase the demonstrated engineering strengths.

## 13. Three concluding perspectives

**Strongest optimistic interpretation.** The project has already invested in difficult foundations that casual trading prototypes often postpone: exact money, scoped reservations, evidence custody, known-at data, bounded uncertainty and a protected execution boundary. With a narrower product and canonical semantics, it could become a useful specialist research and verification workbench even before any alpha claim succeeds. The test corpus and preserved negative results give it a credible base for improvement.

**Strongest pessimistic interpretation.** Repeated research branches and polished claim surfaces can consume large amounts of owner effort while the decisive evidence stays sparse, mixed, cost-sensitive or unreproducible from the available checkout. New wrappers are weaker than existing mechanisms. If expansion continues before a clean economic evidence chain exists, the likely output is a complex system whose apparent sophistication does not produce justified decisions or sustainable returns.

**Balanced evidence-based interpretation.** Preserve the observatory and its strongest financial/security primitives. Repair the active evidence-corrupting paths and converge on one current, reproducible research lifecycle. Give that lifecycle a finite time and cost budget and accept an inconclusive/negative result. The next valuable milestone is a trustworthy answer about one strategy, including a trustworthy “no,” with funded authority still zero.

## Primary evidence references

[S1]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/scripts/instant_gate_check.py#L105-L264
[S2]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/forward/champion_forward_scorer.py#L209-L313
[S3]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/adapters/persistence/financial_store.py
[S4]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/target_portfolio_planner.py
[S5]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/prospective_release.py
[S6]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/executor/exec-svc/src/native_effect.rs
[S7]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/PRODUCT.md
[S8]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/evidence/forward/champion-v1-forward-score.json
[S9]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/evidence/studies/portfolio-execution/REPORT.md
[S10]: https://github.com/AmirrezaFarnamTaheri/Trade/issues/13
[S11]: https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/47811604209
[S12]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/evidence/forward/champion-v2-forward-score.json
[S13]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/evidence/studies/v3-adaptive-engine/18-strategy-dsr-fx-slippage-audit.md
[S14]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/scripts/windows/Update-ReadOnlyExecutor.ps1#L79-L159
[S15]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/market_quality.py#L218-L481
[S16]: https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/api/offline_reviews.py#L17-L39
[W1]: https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/key-concepts
[W2]: https://nautilustrader.io/docs/latest/concepts/backtesting/
[W3]: https://www.freqtrade.io/en/stable/lookahead-analysis/
[W4]: https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md

External primary pages were retrieved on December 8, 2026. They may change; the source commit above remains the boundary for repository findings. These references complement the exact path/line/probe evidence in the detailed register rather than substituting for it.
