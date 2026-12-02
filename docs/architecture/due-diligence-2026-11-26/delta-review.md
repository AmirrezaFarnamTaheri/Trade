# Freshness review of concurrent research changes

Assessment date: 2026-11-26. Baseline reviewed by the main assessment: `a5e4086`; concurrent-change comparison: `0a947c0`. This is a read-only source assessment; the only writes are this report and `delta-probe.txt`. Paths and line numbers below refer to the current working tree at review time. Full-suite verification belongs to the main report.

## Scope and conclusion

Read all 786 lines of `gym-core/src/gym/services/experiments/strategy_promotion_and_revival_study.py` and its launcher. Reviewed the complete changes to `rare_micro_signal_portfolio_study.py`, `remaining_cross_layer_suite_study.py`, `treasury_liquidity_and_fx_study.py`, and `test_audit_p1_counterexamples.py`; mapped the 14 broad behavioral tests and assertions in the new 1,101-line `test_domain_research_coverage.py`. The latter is an assertion-level coverage review, not exhaustive branch-by-branch semantic verification.

The changes repair several concrete accounting and causal-evaluation errors, but the new promotion study does not establish a valid independent out-of-sample promotion result. It contains a leaky per-state split, repeated early-exit counting, an unsupported invariant assertion, and a sparse-data report failure. Its constrained hindsight recurrence also permits reinvesting proceeds before they exist. These are evidence-quality and research-reliability issues; no funded execution or credential access occurs in this study.

## Verified repair dispositions

| Area | Current evidence | Assessment |
|---|---|---|
| Forward rebalance | `champion_forward_journal.py:523` onward; `test_audit_p1_counterexamples.py:708` | Sells now precede proportional buys, and fees use actual purchased notional. Parent independently reproduced the repair. This closes the alphabetical-rotation and partial-fill fee-basis defects, but not final pre-fee NAV reporting, stale quote selection, cohort drift, or orphan locks. |
| Treasury inventory | `treasury_liquidity_and_fx_study.py:102`, `:106`, `:143`, `:157`, `:173`; counterexample test `:670` | Inventory is keyed by `(venue, symbol)` and terminal marks are per symbol. Default-side replay sorts events chronologically. This fixes cross-asset unit substitution. Explicit-side input still preserves caller order; callers must maintain temporal ordering and side alignment. |
| Rare micro portfolio | `rare_micro_signal_portfolio_study.py:65`, `:75`, `:124`; counterexample test `:732` | Missing current bars no longer silently remove held positions from NAV. Last-known prices are retained and stale-mark steps counted. A retained stale mark remains a valuation assumption, not executable liquidity or refreshed evidence. |
| Recovery detector | `remaining_cross_layer_suite_study.py:141` onward; counterexample test `:773` | Spread quantiles now use only trailing observations, and the thinned scanner reruns independently. This fixes future full-sample quantile contamination. Comparing raw counts across separately sampled detectors is still not event-matched recall. |
| Passive markout | `remaining_cross_layer_suite_study.py:183` onward; counterexample test `:773` | Future markout is anchored to `filled_j + 5`, rather than five snapshots after order placement. This fixes measuring an outcome before the modeled fill. The fill remains an ask-crossing simulation, not measured queue execution. |
| Domain coverage | `test_domain_research_coverage.py` | Additional tests exercise inventory conservation, strategy branches, numerical constraints, model fallback, quoting, covariance, regime and flip behavior. This is useful behavioral coverage. No direct test reference to the new promotion-study module, `_run_bellman_exit_fork`, or `_run_standalone_internal_netting` was found in the test files searched. |

## D01 — Bellman evaluation is neither purged nor a first-disagreement lot fork

**Evidence.** In `strategy_promotion_and_revival_study.py:539–561`, each trade creates multiple state records. Each record's target uses the eventual incumbent exit (`inc_net - close_net`), but the record stores only the state timestamp, features and outcomes; there is no lot identifier or label-maturity timestamp. Lines `563–571` sort these states and split the array halfway, then fit one ridge model. No purge or embargo checks whether a training label's eventual exit occurs after the first test timestamp. Different states from one lot can straddle the split. Lines `575–582` evaluate every remaining state independently, counting each negative prediction as a disagreement. They neither stop at the first disagreement for a lot nor simulate the resulting replacement exit path. Nevertheless lines `530`, `567`, `585`, `743` and `745` describe causal/purged walk-forward, first-disagreement forks and OOS states.

**Root cause.** A state-level regression diagnostic is presented as a lot-level causal policy evaluation; feature time is conflated with label availability.

**Impact.** Technical/statistical: training can consume outcomes unavailable at test start, and correlated states from the same economic trade inflate the disagreement sample. Business/governance: promotion or revival decisions based on this result can select an unqualified policy. Reliability/scalability: additional history increases the apparent sample without solving its dependence. Security: no direct authority bypass demonstrated.

**Category / severity / confidence / effort / ROI.** High-leverage improvement; **High**; **High** for the missing purge and repeated-state contract, with actual leakage magnitude on the stored run unmeasured; **M–L**; **High**.

**Recommendation.** Retain a stable lot ID, decision timestamp, incumbent exit/maturity timestamp and state sequence. At each evaluation fold, include only labels whose outcomes matured strictly before its cutoff, then purge overlapping episodes. Evaluate a frozen model on held-out lots, fork once at the first policy disagreement, and carry the resulting lot to termination with a consistent fee/fill contract. Relabel existing output as an exploratory state diagnostic until recomputed; preserve its original receipt.

**Validation.** A synthetic lot spanning the cutoff must contribute no future-matured label to training. Mutating post-cutoff outcomes must not change model parameters used at the cutoff. Multiple qualifying states in one held-out lot must produce one fork. Record fold boundaries, training lot IDs and label maturity, then compare realized policy P&L per lot rather than mean repeated-state counterfactuals.

## D02 — Internal-netting exposure verification is a constant, not a checked invariant

**Evidence.** `strategy_promotion_and_revival_study.py:370–430` simulates separate sleeve state and derives signed flows. Lines `432–441` calculate `abs(slow_flow) + abs(fast_flow)` versus `abs(slow_flow + fast_flow)` fee arithmetic. Line `449` returns `"exposure_invariant_verified": True` unconditionally. There is no independently evolved netted ledger, cash conservation assertion, or comparison of holdings and cash after every event. The report repeats “invariant verified” at line `726`. Fast entry flow also uses fee-inclusive collateral at `408`, while slow flow derives executed asset notional at `430`, so the two sides do not use an identical fee/notional convention.

**Root cause.** An algebraic estimate of fees avoided is promoted into execution-ledger verification.

**Impact.** Technical: the estimate cannot establish compatible settlement, cash conservation, unchanged exposure or future sizing after fee savings. Business/governance: readers may mistake a hypothetical cost bound for a verified implementation benefit. No live netting implementation or monetary authority is established.

**Category / severity / confidence / effort / ROI.** Incremental claim correction followed by high-leverage ledger validation; **Medium**; **High**; **M**; **High**.

**Recommendation.** Rename the current result to a theoretical matched-flow fee estimate, use consistent executed-notional units, and omit the verified flag. To substantiate it, run two explicit ledgers with deterministic internal-transfer price, fee owner, venue/account/asset compatibility and settlement rules. Declare whether saved cash is reinvested or quarantined so the exposure comparison has a precise meaning.

**Validation.** Per event, assert aggregate units, internal cash transfers, external cash, fees and residual orders reconcile. Include incompatible venues/accounts, partial matches, asymmetric fees, same-symbol exits and entries, and zero external fill. The verification field must derive from actual checks and fail on a deliberately corrupted ledger.

## D03 — Sparse Bellman history crashes report generation

**Evidence.** `strategy_promotion_and_revival_study.py:564–565` returns an insufficient-data object without `oos_evaluated_states`; `_write_markdown_report` unconditionally accesses that field at `745`. An isolated call to `_run_bellman_exit_fork({}, [])`, followed by rendering a minimal receipt, produced `KeyError('oos_evaluated_states')`; see `delta-probe.txt`. The outer runner writes the JSON receipt at `692` before attempting Markdown at `693`, so this path can leave a new receipt paired with an older or absent report.

**Root cause.** Inconsistent result schema for insufficient observations and non-transactional publication of the report pair.

**Impact.** Reliability/operations: legitimate small universes or short data windows fail the study. Data/governance: receipt/report generations can disagree. No account or funded-execution impact.

**Category / severity / confidence / effort / ROI.** Incremental improvement; **Medium**; **High**, reproduced; **S**; **High**.

**Recommendation.** Return the same schema in every branch with explicit `INSUFFICIENT_DATA`, zero evaluated count, and unavailable performance values; render that state directly. Stage both outputs, bind them to one run identity, and publish with an explicit completion receipt.

**Validation.** Empty data, 39 states, 40 states and no test disagreements must all render coherent evidence. Inject report-write failure and ensure consumers can distinguish incomplete publication from a complete matching pair.

## D04 — The constrained hindsight ceiling reuses capital before it is available

**Evidence.** `strategy_promotion_and_revival_study.py:607–617` defines `dp[i]` from liquidation at `bars[i].close`, but candidate entry at line `613` multiplies `dp[j]` by `bars[i].close / bars[j].open`. `dp[j]` may contain gains earned only at bar j's close; they are reinvested at the earlier open of the same bar. The report calls this a constrained 24-hour feasibility ceiling at `784`.

**Root cause.** State time in the dynamic program is not aligned with the trade's entry time.

**Impact.** Technical/statistical: the calculated bound can chain overlapping positions despite the intended capital constraint. Business: an overly generous “feasibility” ceiling can encourage research into gains no admissible schedule could earn. This is explicitly hindsight research, so ordinary prediction lookahead is not the defect; infeasible capital chronology is.

**Category / severity / confidence / effort / ROI.** Incremental correctness improvement; **Medium**; **High** from recurrence; **S–M**; **Medium**.

**Recommendation.** Define wealth at open and close separately; only capital available before entry can fund the candidate. Store predecessor trades and reconstruct a nonoverlapping schedule, including the maximum holding horizon and fees. Preserve the offline-hindsight label.

**Validation.** Compare the dynamic program against brute-force enumeration on tiny bar sets; assert every reconstructed entry follows the previous exit and uses available cash. Include a large intrabar gain that must not finance an earlier entry in the same bar.

## Additional interpretation limits and improvement opportunities

- `strategy_promotion_and_revival_study.py:669–671` calibrates the equal-exposure control using average exposure across the complete evaluation window. This is an ex-post attribution comparator, not a deployable causal strategy. Label it accordingly rather than describing it as an independently selected control.
- The “1-bar” bear deferral condition at `490–492` has no pending-order/expiry state. It can defer again on every qualifying day. If one-bar deferral is the research question, preserve each deferred intent and execute or explicitly expire it after one bar; otherwise rename the arm to repeated bear-regime buy suppression.
- Offset sensitivity at `632–641` counts whether each baseline signal has any nearby counterpart. It does not impose one-to-one matching, compare net outcomes, or assess inference uncertainty. The 50% “STABLE” label is a heuristic timing-overlap label, not demonstrated profit robustness.
- `run_strategy_promotion_and_revival_study` loads multiple series without an explicit read transaction at `648–654`; it does not record code/model/data snapshot digests, frozen trial identity, or selection history in the receipt at `678–690`. Apply the common reproducible-research manifest and snapshot recommendations from the main report.
- The capital-sharing and netting experiments rebuild manual float cash/lot engines while the daily variants use `SelfFinancingLedger`. Reuse one versioned event/ledger kernel and shared execution policy rather than allowing these study-specific implementations to accumulate divergent economics.
- The script and output expressly say paper-only/disarmed, which is a useful boundary. Those strings are declarations of intended scope; they are not a measurement of installed executor state. Nothing in this review promotes historical replay, the OOS-state label, the hindsight bound, or a passing test suite into independent forward edge or capital authorization.

## Verification performed and limits

The sparse-result crash was reproduced using the existing virtual environment and only an operating-system temporary output directory. No live database was opened or changed for the probe. Other new findings are supported by full source tracing and lack of the required state/invariant checks; no historical study was rerun, no claimed profit impact was estimated, and no full test suite was duplicated. Parent owns the fresh aggregate test result and current lockfile validation.
