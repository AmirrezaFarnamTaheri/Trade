# TradingGYM quantitative and research audit

**Status: completed for the disclosed assigned scope, 2026-12-08.** Audited commit: `3459570ee606ccaf9a794bd7588503891012242f`.

## Executive conclusion

The strongest part of the inspected system is its canonical financial/research infrastructure: exact scoped accounting, verified persistence and capital leases, mathematical risk bounds, certified portfolio targets, and prospective evidence contracts that explicitly refuse unsupported authority. Preserve and consolidate around those components.

The principal blocker is trustworthy scientific advancement. Ten defects were reproduced in isolated offline fixtures, and the reviewed committed evidence does not establish sustainable independent net trading edge. The defects are **not all on one execution path**: the R01–R18, Treasury, rounded allocator and deferred multi-period helpers have test/export or explicitly deferred reach; the scheduled Champion forward fee, mark, identity and completeness issues have actual journal/scorer callers. The exact canonical financial kernel is not invalidated by an unrelated advisory helper. No funded authority was demonstrated or exercised.

The structured register contains 11 findings: **2 P1, 7 P2, 2 P3**, with Q05 classified as missing evidence rather than a code defect. The strongest independent positive probes cover all58 GRU parameters for each of two loss types,100×64 exact risk corners, four separately formulated optimizer comparisons,22 replay-file hashes and366 internally consistent development parity transitions. These checks support bounded correctness, not live alpha.

## Deliverables and method

- Findings with complete evidence, scope, alternatives and acceptance: `03-quant-findings.json` / `.csv`.
- Eighteen module scorecards covering15 dimensions: `03-quant-module-scorecards.json` / `.csv`.
- Thirty-three strategy/research-lineage decisions: `03-quant-strategy-scorecards.json` / `.csv`.
- Actual read/validation inventory: `03-quant-coverage.csv`.
- Reproducers, result JSON, fixtures and regeneration script are saved alongside this report.

Initial Q01–Q04 conclusions were recorded independently before historical review conclusions were read. Later checkpoints preserve chronology and explain what was actually checked, including superseded intermediate questions. Final synthesis, canonical ownership, historical dispositions, readiness and sequenced repair plan appear in Checkpoint6. Repository review was read-only; only isolated audit artifacts were written. External formula checks used primary papers, not generic trading advice or live account tools.

## Checkpoint 1 — independent code and numerical findings

The findings below were established before reading prior audit conclusions. Reproduction: `.venv/bin/python quant_probes.py`; exact output in `quant_probe_results.json`. The source repository remains unchanged.

### Q01 — R01–R18 qualification can report QUALIFIED for missing, incomparable or invalid evidence

- **Severity:** High for scientific qualification; no direct funded execution demonstrated. **Confidence:** Confirmed by offline counterexamples.
- **Evidence:** `gym-core/src/gym/services/governance/qualification.py:156-237`, especially 168–186, 188–213; tests `gym-core/tests/test_qualification_gates.py:30-85` exercise success and low sample count but not these malformed cases.
- Starting with the test's 120-observation, target-per-period-Sharpe 0.30 scenario, each of these independently returns `QUALIFIED` with no failures: no common timestamps; empty 16/65 bps cost surfaces; benchmark arrays containing only one point; NaN DSR/placebo/queue-bound fields; every benchmark outperforming the strategy by 10 bps every observation.
- The benchmark-dominated case produces SPA `INSUFFICIENT_VARIATION` yet still qualifies; benchmark-length mismatch suppresses SPA without adding a failure. The common sample count is only displayed. Required cost keys are checked but their contents/lengths are not. NaN comparisons all evaluate false.
- The TREASURY family has one declared benchmark, but qualifying it invokes a two-candidate SPA function and raises `ValueError: Hansen SPA requires at least 2 candidates`.
- **Impact/scope:** This helper is not currently called by production orchestration: searches found its definition, exports and tests only. Desk projections remain hardcoded exploratory/disarmed. Therefore this is a false qualification and future integration blocker, not evidence that real funds can be authorized. `funded_authority` remains false in all probe outputs.
- **Remediation:** Validate finite/ranged scalars, allowed estimands, strictly ordered unique common timestamps, equal nonempty aligned curves and cost scenarios; freeze predeclared power/edge thresholds; bind evidence booleans/digests to verified receipts; make benchmark-relative statistical/economic conditions explicit gates. Implement a suitable single-benchmark paired comparison rather than calling SPA with one candidate. Do not equate rejecting one pooled SPA null with beating every family baseline.
- **Acceptance:** All malformed/dominated fixtures fail closed or return NOT_ESTABLISHED with a precise cause; bona fide Treasury evidence evaluates without exception; all 18 requirements map to independently testable checks and persisted evidence references.

### Q02 — parallel DSR implementation crosses the 0.95 threshold on the published failing example

- **Severity:** Medium; scientific result mislabeled, currently test-only helper. **Confidence:** Confirmed against existing canonical implementation and primary paper.
- **Evidence:** `gym-core/src/gym/domain/quant_v3_gates.py:147-167` replaces inverse-normal quantiles with square-root-log approximations and assumes a sample-length-derived scale; its signature has no across-trial Sharpe variance. `gym-core/src/gym/domain/performance.py:184-205` already implements the correct configurable formula.
- Bailey and López de Prado's published example (per-period SR 2.5/sqrt(250), T=1250, N=100, skew=-3, kurtosis=10, trial SR variance .002) returns **0.9003968344493904** in the canonical helper but **0.972476** in the v3 helper. The discrepancy changes a 0.95 decision.
- **Primary source:** https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf (equations 1–2 and numerical example); retrieved 2026-12-08. Formula uses the variance across trial Sharpe estimates and inverse standard-normal quantiles. Search citation `turn864492381search6`; parent should open source itself before citing in chat.
- **Remediation:** Remove or delegate the v3 function to `performance.deflated_sharpe`, require empirical/effective trial variance and declared trial multiplicity, add the published example plus invalid-input/domain tests. Keep annualization units explicit.

### Q03 — Treasury transfer suggestions reuse the same surplus across multiple deficits

- **Severity:** Medium for advisory/planning correctness. **Confidence:** Confirmed numerical counterexample.
- **Evidence:** `gym-core/src/gym/services/treasury/treasury_service.py:205-243`. Each deficit selects `sources[0]`; the stored surplus is never reduced after suggesting a transfer. Suggested transfer totals also do not reduce reported spendable headroom.
- **Probe:** source balance 500, minimum buffer 100, target 200; two destinations each need 200; fee 10 per transfer. The service proposes 200+10 twice (420 total) against a 300 transfer surplus, leaving 80 if executed—below the 100 minimum. Reported spendable headroom remains 400.
- **Scope:** Only tests/re-export currently call this helper; suggestions do not execute external transfers. The per-transaction ledger remains an important final balance guard, but it does not make the aggregate plan valid or preserve the intended buffer.
- **Remediation/acceptance:** Allocate/decrement source budgets including fees deterministically across all destinations, enforce min/target buffer semantics, prefer feasible alternate sources, and distinguish proposed versus reserved balances. Multiple-deficit/multiple-source fixtures must conserve all source budgets and fees.

### Q04 — MetaAllocator exact output can allocate more than 100% and return negative cash

- **Severity:** Low numerical invariant defect; future allocation integration blocker. **Confidence:** Confirmed.
- **Evidence:** `gym-core/src/gym/domain/portfolio/meta_allocator.py:176-199`, particularly converting independently rounded proportions to Fraction at line 188. Existing `meta_combiner.py:76-92` already uses exact proportional division.
- Six equal active engines produce total weight `50000001/50000000` (1.00000002) and cash abstention `-1/50000000`. The magnitude is small, but an exact budget API should never violate conservation.
- **Remediation/acceptance:** Reuse the canonical exact bounded allocator or normalize exact rational scores and distribute residual quanta deterministically. Require exact `sum(weights)+cash == 1`, cash >=0 and every bound for arbitrary engine counts and adversarial weights.

### Preliminary positive evidence

- Per-commodity integer double-entry (`domain/accounting/double_entry_ledger.py:178-212`) rejects unbalanced commodities and negative available/reserved balances; scope enums exclude a live environment.
- Valuation separates spendable, encumbered, liabilities and unresolved reconciliation; stale/unavailable marks make valuation unavailable, and external cashflows are kept separate from P&L (`domain/accounting/valuation.py:50-109,196-212`).
- L2 archive loading verifies segment digests, frame hashes and continuous sequence, brackets receipt windows, rejects declared gaps/compaction, and binds manifests/dataset windows (`services/l2_replay_inputs.py:37-93,132-230`).
- Bitemporal instrument rules use effective and known-at clocks and compare persisted clocks to hashed bundle content (`adapters/market_vintages.py:52-71`).
- Queue replay explicitly exposes conservative/central/optimistic assumptions and private report latency; source labels receipt time as a venue-clock proxy instead of claiming proven exchange matching time.

### Integration/claims question for synthesis

`services/trading/desk_projections.py:153` advertises MVO_SHRINKAGE, HRP, HERC, NCO, EQUAL_RISK, whereas `domain/portfolio/meta_allocator.py:14-18` implements STATIC_EQUAL, EQUAL_RISK_CONTRIBUTION, BLACK_LITTERMAN_UNCERTAINTY and OPPORTUNITY_CONDITIONED. Its covariance is fixed 20% diagonal shrinkage and its named Black-Litterman option is a heuristic mean/variance tilt; source alone does not establish a nested-OOS selection procedure or standard Black-Litterman posterior. Architecture reviewer notified.

### Resume checkpoint

Completed first code probes in qualification, DSR, treasury and allocator; next inspect actual strategy/replay/forward evidence and prospective governance paths. No prior audit conclusions read yet. Scope remains partial, not exhaustive.

## Checkpoint 2 — strategy evidence and stronger prospective governance

### Q05 — sustainable net trading edge is not established by the committed evidence (missing evidence, P1 for advancement; not a claim of negative edge)

The repository preserves significant negative and exploratory results, which is a strength. Its paper reference and challenger labels should remain distinct from scientific qualification. `domain/promoted_strategies.py` declares the slow S1/S5 reference PAPER_ONLY, metals a shadow challenger, and several ignition/acceleration/shorting/Bellman variants retired or parked. `services/trading/promoted_portfolio.py:288-289` explicitly emits `deflated_sharpe_ratio=None` and `multiplicity_status=EXPLORATORY_UNQUALIFIED` for the current historical reference run.

The committed `evidence/forward/champion-v1-forward-score.json` and `champion-v2-forward-score.json` show only five observed days (2026-11-24 to 2026-11-28), respectively 37 and 69 decision slots, zero fills, zero return, and e-process value 1. Both are explicitly `EXPLORATORY_MIXED_COHORT`, with 10/15 cohort IDs and 18/28 engine digests. These are historical operational receipts, not an uninterrupted frozen independent forward test or proof of deployable alpha. This conclusion is limited to these committed files, not a claim that no other private observation exists.

The Nov 26 18-strategy DSR report (`evidence/studies/v3-adaptive-engine/18-strategy-dsr-fx-slippage-audit.md`) reports no strategy clearing 0.95; highest DSR 0.6682 (EMA), Donchian 0.6475, Slow S1 0.6096. Seven zero-signal strategies lack necessary multi-asset/intraday inputs. This is candid evidence against promotion, not grounds for assuming all strategy families economically fail.

The portfolio execution report (`evidence/studies/portfolio-execution/REPORT.md`) itself records substantial limits: only 12/208 symbol/slots have fresh same-slot books on both venues; no historically effective instrument specifications at 17 sampled historical cutoffs; only three matched parent orders, and only one complete fresh timing cohort; large cost sensitivity. Its 515-date reference shows +10.03% at 16 bps, +3.43% at 40 bps, -0.62% at 65 bps. A vol/ER challenger improves the 40 bps total to +5.02% with lower drawdown, but removing its two best weeks changes incremental uplift to -6.07%; this is selection-sensitive exploratory evidence. Historical data files named in manifests must still be checked for local availability before claiming reproducibility.

**Expected evidence for advancement:** a preregistered economic hypothesis and benchmark, immutable candidate/trial census, frozen causal data/model/config cohort, adequate paired observations under predeclared power and stopping rules, realistic measured all-in costs and capacity, cashflow-neutral net results, reconciled actual paper-fill and mark provenance, and independent final custody. Test a simple transparent baseline on the same data and budget before adding new models. Preserve funded authority at zero throughout.

### Confirmed strengths in prospective governance

- `services/prospective_inference.py` checks contiguous ordered decision clocks and sample minimum, derives empirical cross-candidate Sharpe variance and effective trials, labels DSR as an IID approximation, uses HAC, treats SPA as diagnostic, and refuses independent/funded authority.
- `services/governance/trial_multiplicity.py` uses immutable registration/assessment records, trial-budget triggers, exact-rational participation-ratio effective count, ordered common timestamps and return digests; incomplete attempts remain in the denominator rather than disappearing from multiplicity accounting.
- `services/prospective_release.py` binds the one consumed terminal attempt to the configuration, registration, trial set, common returns/timestamps, engine/data/run evidence and full commit. It never turns an all-pass target summary into a funded PASS: final verdict remains NOT_ESTABLISHED, and independent custody remains false until separately established.
- `services/strategy_audit.py` tests six future-data perturbation classes and compares only decisions before the cutoff. Its report explicitly says it does not prove absence of all bias, source authenticity, profitability, or independent final evidence.

**Consolidation decision:** Reuse these stronger causal/digest-bound prospective mechanisms as the canonical qualification path. The Q01 R01-R18 wrapper should not be integrated until it consumes verified artifacts from them, rather than caller-supplied booleans and unaligned arrays.

### Backtest fidelity and ML observations

`services/trading/portfolio_engine.py` settles exact planner deltas to the paper ledger with a before-state consistency check. However, candle-only research builds synthetic bid=ask=mid books with large synthetic depth unless an optional capacity series is provided. That is a model of execution; it cannot demonstrate live spread/queue/capacity realization. The report's capacity sensitivity and missing point-in-time venue rules materially limit retrospective transferability.

`services/forward/gru_engine.py` has explicit NumPy GRU forward and analytical backward passes; train-only normalizer fitting; shape/key/finite-value/std checks when loading model artifacts; finite prediction checks; and optional expiry metadata enforcement. These are meaningful implementation controls. No independent predictive advantage over a cheap baseline is established by implementation correctness alone; a focused gradient check remains to be run.

### Resume checkpoint

Next inspect the rest of `champion_forward_scorer.py`, actual fee/mark callers, and scorer tests; verify archived manifest hashes and raw-input availability; run a small independent GRU numerical gradient check; then compare relevant historical review dispositions. Coverage entries distinguish full reads, partial reads, and mechanical validation. No source was modified and no funded action taken.

## Checkpoint 3 — additional executed counterexamples and artifact verification

Executed `.venv/bin/python quant_evidence_probes.py`; fixture inputs, code and exact JSON results are saved under this audit directory. The first run completed calculations but failed JSON serialization of a NumPy boolean; this audit-script issue was corrected to `bool(...)`, then the entire script reran successfully. No repository code was changed.

### Q06 — scheduled Champion scorer omits trading fees by default

- **Classification:** Confirmed defect in net-economic scoring/integration, P2, verified. The reported NAV includes spread from side-specific fills, but defaults to zero trading fees.
- **Evidence:** `gym-core/src/gym/services/forward/champion_forward_scorer.py:209-218` defaults `leg_fee_bps=0.0`; scheduled runners `gym-core/scripts/record_champion_journal.py:47` and `record_champion_v2_journal.py:37` never override it or expose a fee argument. `champion_v2_journal.py:282-285` uses the same scorer output for its 5% drawdown governor.
- **Reproduction:** One fresh supported quote, 1000 starting cash, 100 mid, 99.99/100.01 spread, full spot target. Default produces NAV 999.90, one fill, fees 0.00. Identical event with an illustrative explicit 16 bps trading fee produces NAV 998.30, fees 1.60. The 16 bps value is a sensitivity probe, not an assertion of the actual venue's fee tier.
- **Impact:** Any filled prospective cohort would have overstated net returns and understated drawdown versus a positive applicable fee schedule. Current committed v1/v2 forward receipts have zero fills, so this does not retroactively invalidate nonzero profits in those two files (none are claimed there). No funded authority involved.
- **Historical disposition:** Prior Nov26 `research-data-review.md:67` already noted default zero-cost scoring. The fee-on-requested-notional and final-event pre-fee-NAV defects were repaired and must not be reopened; the integration default persists.
- **Resolution:** Require a vintage-bound venue fee policy in registration/scoring, distinguish gross versus net output, apply the correct asset and side to fee postings, and use the same validated economics for v2 risk decisions. A separate explicitly labeled frictionless diagnostic may remain. Acceptance: the actual CLI fixture produces the registered nonzero fees, and gross/net returns, drawdown and event accounting reconcile.

### Q07 — unchanged forward journal is rescored against mutable historical candle marks

- **Classification:** Confirmed provenance/causality defect, P2, verified.
- **Evidence:** `champion_forward_scorer.py:263-272` calls `load_keyed_candles` without `knowledge_as_of`; `adapters/candle_reader.py:26-34` then uses mutable `venue_candles`. The fallback at scorer lines 71–77 selects by bar availability only; it has no maximum mark age or bound on the time the candle version became known. Lines 290–313 retain last marks across events.
- **Reproduction:** Buy once on a frozen two-event journal; second event has no fresh quote. Changing only the corresponding historical database candle close from 100 to 200 changes terminal NAV from 999.90 to 1999.80, return from -0.01% to +99.98%, and e-process from 1.0 to 1.4999. Journal bytes/hash are identical. Both outputs say TRACKING and CLEAN_SINGLE_COHORT. `unpriced_symbols` does include BTC, which is a partial warning, but numeric performance remains unqualified.
- **Impact/scope:** Revisions or backfill after an event can rewrite forward evidence and v2 drawdown inputs. Existing tests prove stability under appending future candles, which is narrower than stability under historical revisions. This is separate from the canonical bitemporal prospective valuation path, which already carries stronger controls.
- **Resolution:** Freeze and hash event mark provenance including known-at timestamp, source, venue and age; consume bitemporal vintages at each event's knowledge cutoff or persist marks in the journal. Make unavailable/stale valuations explicit and prevent them from entering inference/governor calculations as qualified values. A restatement should create a new labeled analytical artifact, preserving the original score. Acceptance: post-event revisions cannot change the original cohort's hash or historical net result; stale/missing marks produce a governed unavailable/provisional result.

### Executed positive checks

- Independent finite differences covered **all 58 parameters** of a small GRU for each task (binary and Huber regression). Maximum absolute discrepancies were **1.05e-10** and **4.00e-10**, below a 1e-6 threshold. This supports local derivative correctness, not predictive edge or all extreme numeric regimes.
- All **22/22** entries in `evidence/studies/portfolio-execution/replay_manifest.json` match the committed file SHA-256; no missing files or mismatches.
- The committed development parity receipt contains **366 transitions**, zero unequal paired audit/v1 hashes and zero nonempty recorded differences. This verifies receipt internal consistency, not a new independent execution against original market data.
- The two large raw input archives referenced by `archived_inputs.json` are absent from this checkout. Consequently full historical replay cannot be independently regenerated here; archive hashes and recorded results alone do not authenticate the original venue observations.

### Resume checkpoint

Findings Q01–Q04 and Q06–Q07 are demonstrated code defects with constrained current scope. Q05 is missing independent edge evidence, not proof of no possible edge. Next complete scientific research lineage/ADMM assessment, targeted historical disposition, scorecards/readiness and actionable canonical-ownership recommendations. Parent handles full suites and persistent snapshots.

## Checkpoint 4 — frozen cohort identity, data quality and independent risk/optimization checks

Executed `.venv/bin/python quant_governance_probes.py`; exact inputs and results persist beside the report. The initial result serialization needed conversion of a NumPy boolean to a native bool; the corrected complete run succeeded. These are isolated synthetic tests, not live strategy observations.

### Q08 — a runtime gold-universe change can remain in one allegedly clean frozen cohort

- **Classification:** Confirmed configuration identity defect, P2, verified with a controlled integration probe.
- **Evidence:** `champion_forward_journal.py:45-47` hashes schema/model/package digest and sleeve weights rounded to four decimals, but no gold symbol/universe or complete policy. `record_champion_ensemble_journal:423-455` changes the universe using the `gold_symbol` argument, yet existing registration validation checks only model hash and engine drift. CLI exposes this input at `scripts/record_champion_journal.py:31,45`. Strict scorer cleanliness depends only on cohort/model/engine IDs (`champion_forward_scorer.py:180-205,235-243`).
- **Probe:** Two calls share one real model file, engine digest, journal and registration. Data/optimizer outputs are mocked to isolate registration/identity logic. First emits XAUTUSDT target 0.14; second PAXGUSDT target 0.14. Both return RECORDED; cohort IDs are identical; registration remains unchanged; registration_engine_drift is false. Even `allow_mixed_cohorts=False` returns TRACKING/CLEAN_SINGLE_COHORT.
- **Impact:** A material asset-universe change need not be visible as cohort contamination. This does not show that the owner actually made this change in committed observations or that capital was deployed. It demonstrates that the claimed identity boundary is incomplete.
- **Resolution:** Build a canonical complete registration/configuration object containing effective universe, strategy parameters, weights without lossy identity rounding, venue/fee/fill/mark rules, model and engine hashes. Persist its digest on every event and require exact equality before appending or strict scoring. Treat changes as a new explicit cohort with separate state. Acceptance: changing any behavior-affecting field yields a new cohort or an explicit refusal; same semantics serialize to one canonical identity.

### Q09 — minute-to-hour stitching manufactures completeness and drops child quality flags

- **Classification:** Confirmed market-data quality propagation defect, P2, verified.
- **Evidence:** `champion_forward_journal.py:81-114` accepts 55 minute rows, then unconditionally sets `clock_complete=True` and `entry_eligible=volume>0`; it never checks constituent `clock_complete`. Both v1 and v2 consume this stitcher. `domain/timeframe_panel.py:99-121` correctly requires hourly child completeness but therefore trusts the falsely complete parents. Existing test only distinguishes 60 versus 15 minute inputs.
- **Probe:** Two hours containing only their first 55 minutes each become two complete hourly bars and a complete, entry-eligible 2h bar. An hour with all 60 rows but one explicitly incomplete child also becomes complete.
- **Impact:** Triggers can rely on a substituted earlier close or incomplete highs/volume while their validity flag claims complete source coverage. This is a separate residual from the historically repaired hourly-to-2h child propagation bug. The documented allowance of incomplete/zero-activity native venue series needs an explicit quality state rather than a complete flag.
- **Resolution:** Validate unique expected minute timestamps, child completion/availability and end coverage; propagate quality and missing count. If intentionally allowing 55/60 observations, label coverage separately and predeclare whether such data is admissible. Acceptance: incomplete children remain incomplete at every resampling level; duplicate rows cannot compensate for missing periods; the minute 55/59/boundary fixtures exercise real decisions.

### Stronger current optimization and risk mechanisms

- `domain/target_portfolio.py` is a more defensible current target contract than legacy ADMM alone: finite typed inputs, explicit NAV/currency units, locked inventory floors, issuer/factor/cash/turnover limits, venue-specific gross purchase reserves (simultaneous sells do not pre-fund buys), covariance roots, empirical CVaR and square-root-volume impact. `target_portfolio_planner.py:157-193` requires a KKT certificate and a verified relaxation gap before returning CERTIFIED_TARGET; failure holds or asks for monotone reduction.
- Existing independent CVXPY/CLARABEL oracles (`tests/verification_oracles/test_convex_oracle.py`) compare feasible sets, objective, dual witness, locked holdings, venue cash, turnover, tail losses, 12/20 assets and covariance eigenvalue floors. Parent owns execution of this suite; reading a test does not itself establish that it passed.
- Our four independent legacy ADMM problems with overlapping issuer/underlying groups matched a separately formulated CLARABEL objective within **8.11e-10**. One returned `converged=False` after 400 iterations, with splitting residual 2.22e-7 but an already tiny 8.11e-10 objective gap. This is not a demonstrated harmful allocation. Nevertheless, callers `covariance_models.py:164`, `forward_helpers.py:174`, and `champion_v2_journal.py:341` discard convergence diagnostics; propagate them or move new integration to the certified path.
- Our exact-rational risk-envelope check tested **100 cases × 64 independent fill corners**, finding zero differences between `_worst_ratio` and exhaustive enumeration under positive denominators. The risk design accounts for working and proposed orders together, rejects nonpositive possible denominators, and permits only monotone breach reduction. Preserve this distinction between a supported mathematical bound and uncalibrated shock magnitudes.

### Resume checkpoint

Detailed reads now include normalized target objective/certificate/planner, legacy ADMM/covariance models, exact spot risk/envelope, current forward registrations, and major positive/negative ML/strategy receipts. Next finish reference input/historical causality, shared treasury/account valuation checks, canonical ownership matrix and machine-readable findings/scorecards. No source modification or funded action.

## Checkpoint 5 — treasury valuation failure and financial-kernel strengths

### Q10 — missing Treasury marks and nonpositive NAV are reported as zero issuer utilization

- **Classification:** Confirmed fail-open risk-reporting defect, P2, verified; advisory helper only in scanned callers.
- **Evidence:** `treasury_service.py:172-173` substitutes a zero price for every missing asset mark; `_compute_issuer_utilization:136-143` returns zero utilization and no breach when NAV is zero/negative. Its inputs are unbound to a verified account valuation and lack freshness/provenance.
- **Probe:** 500 units of USDT, NAV 500, issuer cap 50%. With mark 1: utilization 1 and TETHER breach. With the mark absent: utilization 0, no breach. With a valid mark but NAV 0: utilization 0, no breach. These outputs are in `quant_treasury_identity_probe_results.json`; reproduce with `.venv/bin/python quant_treasury_identity_probes.py`.
- **Impact:** Unknown/invalid denominators can look like spare issuer capacity. The current service has no demonstrated capital or transfer authority; scanned callers are exports/tests. This must be resolved before operational treasury or issuer-limit integration.
- **Resolution:** Consume the verified scoped valuation contract, require complete positive finite causal marks and a valid reconciled NAV, or emit explicit unavailable/blocked utilization. Missing data must never become zero exposure. Test missing/stale marks, zero/negative NAV, gross custody versus liabilities, unsettled/in-transit holdings, and consistent scale/environment boundaries. The existing canonical `value_account` already returns unavailable for missing/stale prices.

### Q08 extension — engine digest omits output-affecting dependencies

Architecture review independently flagged this; inspected here after its message. `services/forward/io_utils.py:13-38` hashes all domain files and seven selected forward modules, but excludes `forward_helpers.py`, `adapters/candle_reader.py` and `adapters/snapshot_io.py`. These are imported by the journal/scorer paths. An isolated-copy probe changed each excluded file while the digest remained identical; changing included `gru_engine.py` changed it. No tracked code was edited. This is a confirmed manifest-closure omission, not evidence that any actual deployed event used tampered code. Include the transitive executable dependencies, configuration and resolved dependency versions in a canonical immutable release manifest; do not make unrelated domain changes reset evidence unnecessarily.

### Canonical financial kernel — evidence supporting preservation

`adapters/persistence/financial_store.py` uses `BEGIN IMMEDIATE`, full synchronous writes, scoped sequences and a journal transaction with idempotent economic identities. `store_replay.py:136-188,367-436` distinguishes proposal admission from observed economic facts; a stale proposal is rejected, while an observed invariant failure is recorded as a reconciliation break. Unresolved breaks freeze new admission/buy transmission rather than silently discarding the evidence. Verified reads (`financial_store.py:395-488`) replay transaction hashes, postings, lots, orders, capital ownership and spot risk from one SQLite snapshot, then compare rebuilt balances/lots against projections.

`domain/accounting/capital.py` and `adapters/persistence/capital_leases.py` preserve exact reservations per scope/asset/lease; revocation enters drain-only state and cannot release while linked orders are unsettled. Settlement must return the entire residual to its original lease; third-asset fee allocations are explicitly covered. Tests include concurrent leases competing for one cash pool, ambiguous cancellation with a late fill, expiry before send, process reopen and multi-asset fee reserves (`tests/test_capital_arbiter.py:67-160`). These tests are substantive evidence of intended invariants; execution results belong to the parent's full-suite report.

`services/trading/account_twin.py:40-128` builds from a verified journal, enforces valuation not before its journal watermark, validates per-mark clocks/prices, labels the mark basis SUPPLIED_SCENARIO, and always sets funded_authority false. Its executable/stress values are supplied bid/ask/scenario estimates, not an assertion that the entire portfolio can liquidate at those prices with observed depth and fees.

`services/trading/reference_target_archive.py` requires digest-pinned bounded exact file bytes and prevents symlink/path escape; `reference_target_inputs.py` resolves forecasts and returns on effective/available clocks, aligns the exact instrument order, retains contiguous history and pins the scenario seed and input digest. These are meaningful foundations for reproducible future research. They do not authenticate the upstream exchange or make the chosen expected-return model statistically proven.

### Resume checkpoint

Findings Q01–Q04, Q06–Q10 are reproducible defects; Q05 remains missing edge evidence. Four probe scripts and result sets are saved. Next generate standardized findings JSON/CSV and module/strategy/readiness scorecards, then finalize historical disposition and roadmap. Coverage CSV continues to disclose partial/semantic versus mechanical reads.

## Checkpoint 6 — final quantitative synthesis and recoverable handoff

### Q11 — deferred multi-period challenger evaluates costs after choosing a cost-blind trajectory

**Confirmed defect, P3, verified; explicitly deferred and currently export/test reach.** `gym-core/src/gym/domain/portfolio/multiperiod_challenger.py:27-80` describes solving a multi-period trajectory, but chooses each target from expected return divided by diagonal variance and then glides toward it. Linear and impact costs are computed afterward and cannot affect the chosen weights. There is no joint optimization across the horizon. The existing test (`tests/test_specialists_and_treasury.py:360-371`) checks only shape and horizon.

The saved `quant_multiperiod_probe.py` runs the real helper. With a one-basis-point per-step return forecast, variance .0004, three steps and an illustrative 16 bps trading cost, it returns weights 0.0416667, 0.0833333, 0.125 and utility **−0.000184722**, while holding cash is feasible with utility **0**. Changing the fee to zero leaves every weight identical. An additional large-cost sentinel demonstrates the same independence. These are counterexamples to an optimality claim, not assertions about actual venue fee tiers or traded portfolios.

Either rename this an evaluated glide heuristic and compare it with cash, or implement an independently verified constrained multi-period net objective. The cheaper strategic choice is to defer it until a measured limitation of the certified single-period optimizer justifies horizon complexity. Acceptance requires cost-sensitive decisions, no advertised optimum dominated by a feasible cash control, and independent small-problem objective/feasibility checks. The canonical certified target planner is a separate implementation and is not implicated.

### Additional specialist model assessment — implemented ideas versus demonstrated economics

The specialist sources are substantive prototypes, but their names and parameter fields should not be read as empirical calibration certificates. The following observations are **improvement opportunities or unverified scientific claims**, not new demonstrated funded-execution failures:

- **Maker:** `domain/strategies/maker_quoting.py:56-61` calls its formula a GLFT optimal half-spread, while using a scaled inverse-k term and quadratic volatility adjustment with no arrival-intensity A parameter. Guéant, Lehalle and Fernandez-Tapia's actual asymptotic formula includes logarithmic and square-root terms with A (primary paper, section 4, page 11: https://arxiv.org/pdf/1105.3115). Accordingly, this implementation should be labeled a GLFT-inspired heuristic unless derivation, units and calibration are supplied. The scheduled builder uses fixed volatility, and the AS reservation skew receives a fixed volatility fraction. These constants need registered empirical provenance, not simply more model variants.
- **Maker reach and containment:** The maker controller has an actual `committed_maker_replanner` caller (`services/trading/market_workflows.py:378-436`), which resolves a usable simulated capital lease and pinned L2 windows. The lower maker planner validates leases, scope, lifetime and finite costs. Its full scoring implementation was not semantically read in this subreview; that limitation remains in the coverage manifest. A controller heuristic does not establish that these downstream protections are bypassed.
- **Relative-value arbitrage:** The proposal controller includes depth, timestamp skew, fees and a supplied failure/replenishment estimate. The downstream route planner explicitly checks rule/leg identity, asset-scale consistency and stale/future observations (`domain/execution/arbitrage_route_planner.py:108-145`). This is stronger than treating a two-venue price difference as riskless profit. Independent synchronized fill/failed-leg/replenishment and inventory-capacity evidence is still required; no net live edge was established.
- **Majors swing:** The controller aligns available signals before its diversification multiplier and makes negative spot forecasts flat; short proposals default to no authority (`majors_swing.py:160-224,236-250`). However, expected return uses a fixed .08 coefficient and volatility-scaled intervals, not a demonstrated net-return calibration. The conditioned correlation/FDM construction is a heuristic with caps and sample thresholds; covariance quality and signal scaling must be bound to training-only evidence.
- **Rare alts:** The source has explicit corrupt/out-of-bounds refusal and separate represented-tail/unknown-regime haircuts, probability and expected-net-payoff checks (`rare_conviction_alts.py:102-120,157-210`). Calling a sigmoid output “calibrated” depends on external Platt parameters and a real calibration receipt; the default parameters and a receipt identifier alone do not prove calibration. The eventual sample should distinguish probability calibration, decision utility and net portfolio benefit.
- **Defensive macro:** `defensive_macro.py:45-78` honestly describes single-factor-at-a-time projections. Summing those coefficients is not equivalent to a jointly estimated multivariate factor model when factors correlate. Its default 18% “99.9th percentile” four-hour shock is a supplied stress scenario unless backed by a frozen empirical estimation record. The result explicitly forbids funded authority (`:29-42,132-158`), a positive constraint.
- **Conformal terminology and episode labels:** `forward_signals.py:134-157` calls percentile ranking of recent scores optional conformal scaling. Without an explicit nonconformity score, exchangeability/dependence assumptions and calibrated coverage target, this supports a percentile sizing rule, not a conformal coverage guarantee. Its `simulate_episode_path_pnl` clips returns to [−6%, +14%] (`:160-194`), so callers must distinguish a bounded training target from an unmodified economic return. This review did not infer that every caller misuses those labels.

### Cross-review reconciliation

The outside-in reviewer independently owns **SG03** and **SG07**. Its persisted `05-instant-gate-probe-results.json` was read during final reconciliation. A stale ten-day G1 fixture passes; Candidate B accepts a holdout DSR of .01 and placebo p=.99 when full-sample DSR=.99 and holdout Sharpe is positive. Candidate A applies a newly selected holding to the previous open-to-open interval: entry only after a 100→200 gap produces reported +99.55% while a correctly timed same-cost path is about −0.299775%; closed trades lose the fees. These should be incorporated under the original SG IDs, not counted again as Q findings. They reinforce that helper gate labels are less reliable than the stronger canonical prospective contracts.

Architecture owns **ARCH-06**, the asynchronous/stale cross-venue spread display. The Q08 semantic dependency manifest omission was independently identified by architecture and then reproduced in an isolated source copy by this review. Merge that shared root cause once in the project register.

### Historical finding disposition

Own initial Q01–Q04 conclusions were saved before prior audit conclusions were read. Subsequent comparison with `docs/review-disposition.md` and the Nov26 research review did not treat the old review as a source of ground truth.

| Historical subject | Current disposition within this review | Why |
| --- | --- | --- |
| Fee applied to requested rather than booked notional; last-event pre-fee NAV | Resolved in inspected current scoring path; do not reopen | The current scorer uses filled notional and current event fee effects. Q06 is a different integration default. |
| Stale terminal portfolio valuation | Canonical path improved; do not generalize Q07 to every valuation path | Canonical portfolio marks propagate PROVISIONAL/unavailable status; Q07 concerns the separate Champion fallback. |
| Shared-cash turnover and booked quote postings | Retain resolved status in reviewed performance contract | Modern summaries use actual quote postings/filled notional; no new contrary fixture found. |
| Truncated Lo adjustment | Resolved in inspected implementation | Bartlett taper/finite-horizon distinction exists. |
| Hourly child quality lost in 2h aggregation | Resolved at that layer | Q09 is the earlier minute→hour layer manufacturing a complete parent. |
| Local holdout reuse ledger | Local accidental-reuse protection exists; independent custody still open | A local ledger is useful but cannot certify unseen researchers/trials or independently held final data. |
| Historical venue rules, fee vintages and queue calibration | Still incomplete evidence | Execution report acknowledges missing historical rules and very few fresh matched parent cohorts. |
| Current sustainable net edge | Not established; keep paper/shadow constraints | No complete immutable independent filled cohort in committed evidence; exploratory positives and candid negatives coexist. |

### Canonical ownership and consolidation decisions

| Concern | Preserve as canonical owner | Consolidate or retire | Acceptance condition |
| --- | --- | --- | --- |
| Money, reserves and account equity | Exact double-entry, FinancialStore, scoped valuation and capital leases | Independent Treasury balance/mark arithmetic; float paper state as authority | One verified account/economic transaction receipt; exact source budgets and fee assets; explicit unavailable valuation. |
| Research qualification | Trial multiplicity, prospective inference/release and immutable evidence contracts | Caller-asserted R01–R18 flags and duplicated instantaneous gate decisions | Complete frozen common-clock evidence and no false qualified label on malformed/dominated inputs. |
| Sharpe/DSR/returns | Canonical performance/statistical functions | v3 approximate DSR and independent report formulas | Published formula oracle; explicit units/dependence/trial census; one source of derived metrics. |
| Portfolio allocation | Certified normalized target planner and exact meta-combiner where applicable | Rounded independent weights; optional legacy ADMM callers silently ignoring diagnostics | Feasible certified target or explicit hold/reduce fallback; exact cash conservation. |
| Forward marks/configuration | Bitemporal market vintages plus fully pinned release/config/fee manifest | Mutable historical fallback and partial semantic identity | Immutable event score under later backfill/revision and all behavior-changing parameter mutations. |
| ML and specialist forecasts | Registered training data, calibrators, parameters and frozen evaluation | Unsupported model-name claims and arbitrary priors rendered as measured probabilities/quantiles | Train-only fit, calibrated uncertainty, simple-baseline comparison and positive paired net incremental utility. |
| Replay realism | Pinned L2/queue sensitivity and explicit candle-model labels | Treating synthetic bid=ask/capacity or hindsight maxima as observed fills/alpha | Fresh aligned executable inputs, frozen fee/rules/latencies, exact ledger reconciliation and measured model error. |

No consolidation requires deleting historical evidence or rewriting old trial outputs. Freeze original artifacts; any corrected reanalysis should have a distinct version and explain the original error.

### Readiness judgments for this quantitative scope

These judgments are separate gates, not an average of code scores. PASS refers only to the explicitly bounded intended purpose. Complete project security/executor/host decisions belong to the parent audit.

| Capability | Observed stage | Quantitative gate | Scope and remaining evidence |
| --- | --- | --- | --- |
| Market observation | Source plus committed operational receipts | UNVERIFIED for current external freshness | Canonical readers validate clocks; no live collector was queried or qualified here. |
| Data infrastructure | Implemented and test contracts reviewed | PASS for inspected vintage/L2 contracts; BLOCKED for complete historical regeneration | Missing large raw inputs and limited fresh venue overlap remain. |
| Historical research | Implemented with reports and internal parity receipts | PASS for labeled exploratory use | Raw-source authentication, independent reproduction and all venue economics are not established. |
| Quantitative experimentation | Implemented with numerical oracles | PASS for bounded offline studies | Gradient, optimizer and risk algebra checks are meaningful; they confer no alpha authority. |
| Paper trading | Canonical financial kernel plus separate Champion path | FAIL for Champion net evidence until Q06–Q09 close | Exact kernel can support continued controlled experiments; a filled independent cohort is still needed. |
| Prospective validation | Strong contracts in source; mixed historical forward receipts | BLOCKED | Full frozen configuration, immutable event marks, costs, power and independent custody incomplete. |
| Operator decision support | Implemented projections/helpers | BLOCKED for qualification/treasury decisions using current helper output | Q01/Q03/Q10 and cross-review label/freshness findings must close. |
| Portfolio simulation | Exact ledger and certified target planning | PASS within declared model | Supplied covariance/returns/stresses and candle liquidity remain model assumptions. |
| Margin simulation | Offline controllers and stress interfaces inspected | UNVERIFIED as a complete margin engine | Borrow/rate/rollover/liquidation mechanics not comprehensively reviewed by this subreview. |
| Protected execution infrastructure | Parent-owned security/executor scope | UNVERIFIED here | No host, credentials, arm or send operations performed. |
| Funded execution | Deliberately disarmed in reviewed evidence | BLOCKED | Not authorized or qualified by this audit; intentional constraint is not a missing feature. |
| Autonomous trading | No supported scientific/funded authority | BLOCKED | Cannot be inferred from backtests, zero-loss paper receipts, model names or passing code tests. |

### Strategy decisions and research budget

`03-quant-strategy-scorecards.csv` contains all 18 catalog strategies and 15 additional portfolio/model/execution lineages. The catalog remains PAPER_ONLY. The reported historical DSR numbers are transcribed from the committed Nov26 report and are not represented as a fresh independent calculation. EMA, Donchian and Slow S1 can serve as transparent shadow baselines, with DSRs .6682, .6475 and .6096 below the declared .95 threshold. Seven zero-signal families need appropriate multi-asset/intraday inputs before they can be economically evaluated; zero signals are not proof that their underlying hypothesis fails. The other reported families have no evidence warranting advancement.

The slow S1/S5 reference is the best candidate for a controlled baseline because it is simpler and already carries candid cost sensitivity and fewer trades. This is a research prioritization judgment, not a recommendation to fund it. Compare at most one economically motivated challenger on one new frozen paired cohort after the forward evidence repairs. Separate exposure reduction from alpha by including exposure-matched controls. Require any new feature/model family to justify its trial budget with a distinct economic hypothesis and a prespecified incremental effect.

Volatility GRU forecast accuracy did not establish improved portfolio economics; execution GRU AUC .4831 and the reported cost comparison do not support its current advantage claim. Bellman stopping/entry revival, bear-buy deferral and acceleration variants have preserved negative or negligible incremental results. Their current retired/parked status is sensible. Keep their evidence, remove them from ongoing selection unless the economic hypothesis and new independent data are materially different. A hindsight DP ceiling can be useful for diagnosing whether an opportunity could even exist under a specified execution model; it remains a retrospective upper bound.

### Sequenced repair and validation plan

1. **Repair decision truth first.** Close Q01/Q02 and reconcile SG03/SG07 before any qualification report is trusted. Owner: scientific governance. Exit criteria: adversarial evidence fails closed, published-statistic oracle agrees, returns earn only the interval actually held, and the final displayed verdict is derived from the canonical receipt.
2. **Make prospective economics immutable.** Close Q06–Q09 as one coherent registered fee/mark/config/data-quality contract, preserving old scores as labeled historical artifacts. Owner: data and forward evaluation. Exit criteria: a realistic filled fixture reconciles net fees/cash/NAV, later historical revisions cannot change it, and every behavior-changing mutation creates a new cohort/refusal.
3. **Bind helper capital/risk to the financial kernel.** Close Q03/Q04/Q10; keep the exact financial store, lease and risk-envelope strengths. Owner: financial domain. Exit criteria: source budgets cannot be reused, unknown valuations never become spare exposure, and exact allocations conserve cash across arbitrary engine counts.
4. **Freeze the narrowest justified experiment.** Publish an immutable trial/configuration/economic-hypothesis artifact before collecting the new period. Include cash/simple reference/exposure-matched controls, terminal stopping and power rules, fee/capacity sensitivity and all abandoned attempts. Owner: research. Exit criteria: a complete causal paired net series and independent final custody, not a calendar deadline or desired Sharpe.
5. **Add model complexity only after the control works.** Correct Q11 labeling, model/quantile/calibration terminology and unsupported UI claims; evaluate a specialist only when data quality and an adequate incremental effect justify it. Owner: research and product. Exit criteria: simple-baseline net benefit survives the predeclared multiplicity and robustness checks.

Do not set a fabricated number of days for the final evidence phase: required observations depend on the preregistered economic effect, variance/dependence, opportunity frequency and stopping rule. Repair tasks can be parallelized; an independent prospective period cannot be reconstructed by rescoring already seen history.

### Final artifact inventory, evidence limits and resume state

- `03-quant-findings.json` and `.csv`: **11 unique items — ten demonstrated defects and one missing-evidence finding**, with all requested fields, commit-pinned source locations, active reach, alternative resolutions and acceptance criteria. Severity: 2 P1, 7 P2, 2 P3. Seven positive findings are separately recorded.
- `03-quant-module-scorecards.json` and `.csv`: 18 bounded modules, all 15 requested dimensions (270 rows). Scores use N/A or UNVERIFIED when direct evidence is insufficient; no aggregate authorizes money.
- `03-quant-strategy-scorecards.json` and `.csv`: 33 catalog/research-lineage rows with explicit disposition and reported-versus-recomputed evidence status.
- `03-quant-coverage.csv`: 117 paths — 81 semantic full reads, 11 partial reads, 23 mechanical validations and two search-only entries. These counts apply to this reviewer, not the repository as a whole; parent coverage reconciliation must deduplicate reviewers.
- Five offline probe scripts and result sets: `quant_probes.py`, `quant_evidence_probes.py`, `quant_governance_probes.py`, `quant_treasury_identity_probes.py`, `quant_multiperiod_probe.py`. Each is restartable using the locked audit virtual environment. Fixtures are in `quant-fixtures/` and never modify the tracked checkout.
- `quant_finalize_artifacts.py` regenerates the structured register/scorecards from saved findings. `03-quant-primary-sources.json` records the external primary-paper locators used for formula checking.

**Unresolved evidence:** original large market archives; complete external/current operational state; fee-tier and historical rule authenticity; independent holdout custody; a completed fresh immutable filled forward trial; representative execution/queue/capacity calibration; comprehensive margin/host/security/performance qualification. No broad suite was duplicated by this reviewer; parent owns suite outcomes and independently reruns saved probes.

**Resume checkpoint:** Assigned quantitative review is complete for the disclosed scope. Parent can consume the structured artifacts and rerun any fixture without relying on this conversation. No tracked source was modified, no credentials inspected, and no funded/venue action performed. Further work should respond to a concrete failed acceptance condition or newly supplied evidence, preserving original receipts and this completed baseline.

### Parent-requested final source cross-check

Read all82 lines of `executor/exec-core/src/fencing.rs` and searched verifier callers. At lines78–81, signed `i64::saturating_sub` preserves a negative age for an ordinary future timestamp, so a correctly authenticated matching future-dated anchor passes the sole age upper bound and returns Fresh. Example: now1,000,000,signed_at2,000,000,max_age10,000 gives age−1,000,000. No explicit future/skew bound or nonnegative-age-policy validation exists. Caller search finds the verifier in exec-core tests, not the service; the similarly named exec-store verifier is distinct. Root owns the scoped security finding. This is source-confirmed arithmetic/control flow, not a native Rust execution or a demonstrated live bypass. A legitimate misclocked signer or verifier-clock regression suffices; no signature forgery is assumed. Require explicit admissible clock/skew and max-age domains plus boundary/future/overflow tests before integration.
