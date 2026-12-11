# Remaining domain and quantitative coverage expansion

Status: completed 2026-12-08. Audited commit 3459570ee606ccaf9a794bd7588503891012242f. Scope: systematic high-risk Python domain/strategies/accounting/risk/replay/statistics files not already semantically covered in reconciled repository inventory. No tracked-source mutation, live calls, credentials, arming or broad expensive tests.

## Findings

Three additional confirmed P2 findings: Q12 (reversed FX-unit conversion), Q13 (invented carry-exit liquidity), Q14 (unconverged HY covariance repair). Each was reproduced with an isolated offline fixture and has narrowly stated caller reach; none establishes a current funded execution bypass. Final coverage is 23 full semantic reads totaling 4,049 source lines and 7 targeted ancillary reads. This is a systematic extension of the earlier review, not a claim that the entire remaining repository is semantically audited.

## Coverage and method

`10-coverage.csv` records full versus targeted semantic reads. Mechanical inventory and search-only hits are not counted as semantic review.

## Checkpoint history

The entries below were saved incrementally during the audit. The final completion and artifact manifest appear at the end. Remaining unreviewed paths retain their existing inventory status; a search hit alone was never counted as a semantic read.

## Checkpoint1 — accounting economic lifecycle (five full files)

Read all350 lines of `order_attempt.py`,136 of `lot_projection.py`,68 of `settlement_buy.py`,57 of `sale_proceeds.py`,89 of `arbitrage_exposure.py`. Actual imports/callers include FinancialStore replay, WorkflowOMS, maker/arb workflows and settlement-buy CLI. No additional material defect established in this batch.

Positive controls: ambiguous sends cannot retry; a positively unsent first attempt permits one retry; cancel acknowledgement remains separate from terminal settlement; late economic fills are bounded by requested/terminal quantity; settlement requires matching quantities and two distinct nonzero receipt digests. Lots cannot change identity/reopen after closure, closed lots cannot retain basis, and internal transfers conserve physical units/original basis. Sale-dependent buys pin identities, cash budget, price ceiling, deadline and sale IDs; sale fill quote cash stays encumbered until settlement. Arbitrage exposure clamps historical event clocks to receipt order and retains the first breached limit. These are source-confirmed contracts, not proof of authenticity of supplied receipts or all downstream enforcement.

Open scope: helper-level inputs are trusted to be constructed through typed/store contracts; full economic transaction audits and future-time handling remain to be inspected before assigning stronger end-to-end conclusions. Next read venue feasibility/contract and offline margin/carry semantics; no source mutation or live calls.

## Checkpoint2 — two confirmed contained domain defects

`10-domain-probes.py` executed successfully; exact inputs/results persist in `10-domain-probe-results.json`. `10-findings.json` contains complete Q12/Q13 records, caller reach, alternatives and acceptance criteria.

### Q12 — reversed USD/USDT basis conversion (P2, verified)

`venue_contracts.py:138-150` declares `usdt_usd_basis` as USD per1USDT but multiplies the underlying USD value by it. Unit-consistent valuation divides.100USD underlying at0.8USD/USDT is125USDT; code returns80USDT. The actual RWA `KillSwitchEvaluator` accepts80 as fair with no halt, despite36% deviation from correctly converted value. The existing financial-engine test at1.0002 explicitly expects the same wrong direction, so a passing test does not resolve it. `quoting_policy.py:154-161` and `adapters/abantether.py:126-132` consume this value. All in-repository NavReference construction sites found are tests: no production feed/live bypass is asserted. Resolve with typed units, finite positive conversion inputs, dimensional below/above-peg oracles and an explicit schema migration if the reciprocal was intended.

### Q13 — invented carry-exit liquidity (P2, verified)

`tmn_carry.py:50-67` executes all remaining units at the last displayed bid when depth runs out, and returns best bid without a depth bound when depth is absent. A 19.80198-unit holding with only 1 unit shown at 100 is reported fully closed at 100. Of the 1,980.198 TMN modeled gross proceeds, 100 TMN is supported by displayed depth; the remaining 18.80198 units and 1,880.198 TMN are extrapolated. `CLOSED_AT_HORIZON` and980.198TMN terminal equity are produced; `defensive_macro.evaluate_tmn_borrow_stress` still returns maintenance survival true, funded_authority false. True executable liquidation beyond visible depth is unknown; the audit does not claim it equals zero. Existing regression accepts this extrapolated fullVWAP. Callers found are the offline macro/FX-scenario helpers, tests and planned research docs, not funded execution. Reuse the conservative depth result with partial fills/residual debt, or label unlimited-depth behavior as an explicit hypothetical sensitivity.

### Additional positive findings and limits

`margin.py` is a separate, more conservative observed-quote simulator: validates venue-preview side/currency/protection echoes; orders availability clocks; marks whole-position liquidation unavailable when depth is insufficient; retains CLOSED_WITH_DEBT when sale cash cannot repay liabilities. Its input previews are caller-provided, so neither their authenticity nor current venue rules was newly verified here. `execution/feasibility.py` bounds fees including multiple partial-fill ceilings, exact lot/cash reservations, book age, post-only behavior and received/third-asset fee denominations. `dual_numeraire.py` distinguishes asset/liability bid/ask conversion and preserves booked/executable/residual fields. No additional confirmed defect from these reads.

Resume:13 new full-file domain reads plus4 targeted ancillary reads saved. Continue a bounded causal-bar/forecast-input batch; then close this coverage expansion with explicit unreviewed scope. No broad suite or source mutation.

## Checkpoint3 — causal input contracts and contained HY numerical defect

Seven further domain files were read in full: bars (346 lines), periods (89), decision_frame (103), proposals (186), safe_model_weights (255), async_covariance (212), target_linear_program (169). Coverage now records 20 full files and 4 targeted ancillary files. The executed HY counterexample is saved with the earlier two fixtures; no broad additional test suite was run.

### Q14 — unconverged covariance repair silently changes a valid matrix (P2, verified; helper/test reach)

`async_covariance.py:50-98` permits only 80 Jacobi rotations regardless of dimension and reconstructs from the diagonal without checking whether off-diagonal residuals converged. For 20 synchronized symbols and 32 returns, seed 20261208, the independent raw Gram matrix is already positive definite: minimum eigenvalue 0.00022817852446707675. Calling the public `hayashi_yoshida_covariance` changes it by 15.894695% in relative Frobenius norm; maximum entry change is 0.0004079633936762443. The returned `repair_trace_norm` is zero, while the actual difference trace norm is 0.010312568728554235. The reported metric counts clipped diagonal values but omits discarded residual covariance. The output remains PSD: this is distortion and false diagnostics, not a demonstrated non-PSD result.

Whole-repository exact-name searches find only `tests/test_quant_modeling.py:84` calling the HY public function outside its definition. The existing test has two symbols. Current `services/forward/forward_helpers.py:134` and `domain/covariance_models.py:120` use `coarse_bar_shrunk_covariance_aligned`, which never invokes this repair. No current service or funded path is demonstrated for Q14. Fix with a dimension-aware convergent eigensolver or explicit residual/refusal contract; measure actual reconstruction changes. Acceptance needs an already-PD 20-asset identity oracle, independent indefinite-matrix projection, convergence diagnostics, and dimension/conditioning/permutation cases.

### Positive causal/model controls

Bar construction uses availability watermarks and publication lag, emits explicit forming/complete flags, anchors Tehran daily periods, confirms directional-change bars at the confirmation clock, and rejects late observations under an explicit event-clock completion watermark. The separately named event-time cross-check function is not itself evidence of decision-time leakage. Decision frames copy immutable scoped inputs into content-addressed contracts. SafeModel inference accepts bounded data-only JSON, rejects duplicate keys/nonfinite values, validates tree/GRU shapes and feature order, requires preprocessing/training cutoffs before the decision, enforces event <= availability <= decision, and uses bounded deterministic Decimal inference with funded authority false. These validate representation and causality contracts; they do not prove training-data authenticity, calibration or profitable forecasts.

The target LP has bounded deterministic phase-I/phase-II simplex logic, while the target planner checks its final certificate/fallback contract. No new LP oracle sweep was run in this expansion, and no new solver defect was established. Complete causal integrity of every data adapter remains outside this batch.

Resume: Q12–Q14 are saved in machine-readable form with precise reach. Three small remaining execution-cost/capacity/unit files were requested for reading but tool output was truncated; they are not yet counted as semantic review. Complete those reads or explicitly leave them unreviewed, then finalize this expansion and send paths/counts to root.


## Final completion — costs, capacity and unit semantics

The last three files were read in full after the truncated output: `execution_costs.py` (243 lines), `execution/capacity_curve.py` (125), `units.py` (73). Targeted reads of `services/execution_market_models.py:135-220` and `services/l2_depth_replay.py:128-160` establish real caller boundaries; `tests/test_quant_modeling.py:68-91` establishes the narrow HY test case. Final coverage is **23 full files (4,049 lines) plus 7 targeted files**. Previously full-read paths appearing as targeted context are to be deduplicated by the root inventory reconciliation, not counted as wholly new audit scope.

The cost fitter is explicitly a public-print proxy with chronological 80/20 residual evaluation, bounded coefficients and funded authority false. Its actual service caller uses observations strictly before the registered endpoint and prior quote availability, a consistent read snapshot, explicit synthetic-store provenance and opt-in profiles. Model cutoffs are checked before replay use; quote half-spread already present in observed bid/ask is not charged twice. This is useful cost sensitivity, not authenticated realized execution quality or independent profitability evidence.

Capacity evaluates each NAV point with a fresh queue replay, exact rational lot scaling, explicit volume limits and unit-normalized modeled costs. The service labels it `COUNTERFACTUAL_CAPACITY_SENSITIVITY` with `CALLER_SUPPLIED_COST_AND_EDGE_ASSUMPTIONS`; a positive modeled edge does not establish a viable funding size. UnitWatch detects cross-asset implied FX jumps near powers of ten and produces an inferred entry freeze requiring a new currency epoch and operator review; it is a detector rather than automatic accounting rescaling. No additional material defect was established in these final reads.

### Reproducibility and saved outputs

- `10-domain-probes.py`: three isolated, deterministic counterexamples using the pinned source. Run `/workspace/scratch/d0ff2123179f/tradinggym-audit/.venv/bin/python /workspace/scratch/d0ff2123179f/tradinggym-audit/10-domain-probes.py`. It writes `10-domain-probe-results.json`; the saved execution completed successfully, including all assertions.
- `10-findings.json` and `10-findings.csv`: Q12–Q14, severity/confidence, exact source lines and pinned URLs, observed/expected behavior, scope, caller reach, existing mitigations, fixes, alternatives and acceptance criteria.
- `10-coverage.csv`: 30 unique paths with full versus targeted scope. All paths and finding line ranges were checked against the checkout; JSON files parse successfully.
- `10-summary.json`: machine-readable counts and scope. `10-register-findings.py` reconstructs structured finding records and coverage updates.

The review used source reads, exact-name whole-repository call searches, source-contract algebra and one independent NumPy covariance oracle. It did not rerun the broad Python suite, install packages, alter tracked source, execute live orders, arm a component or claim access to private market evidence. No external market or scientific claim is required for these three algebraic/implementation findings.

### Remaining uncertainty and resume boundary

The three findings must remain scoped to their observed construction/caller paths. A public helper can be imported by untracked external software; this review only establishes repository reach. Thin data-only constructors and standalone helpers cannot be treated as funded authorization without tracing their service gates. Full adapter/feed authenticity, private venue/account facts, complete economic transaction auditing, every statistical helper and the rest of the mechanical-only inventory remain outside this bounded expansion. The root's other reviewer streams cover some of those areas separately.

Completion checkpoint: final artifacts are saved; no further broad testing or source edits are pending for this batch. The parent can merge Q12–Q14 with the earlier Q01–Q11 findings, reconcile path coverage conservatively, and persist the canonical package.
