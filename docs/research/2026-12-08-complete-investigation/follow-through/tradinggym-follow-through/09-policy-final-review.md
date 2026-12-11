# Portfolio policy follow-through — exact caps and mutation review

**Status: local remediation and review complete, with the verification limits below.** Work is dated 8 December 2026. Production and test files are frozen; root owns whole-project integration and delivery.

## Confirmed defect and bounded repair

The accepted plain-decimal grammar permits 64-character policy limits. The allocator's working precision was 60 significant digits. At a quantization boundary this could publish exposures above an exact limit. For example, the valid cash buffer `0.00000000000100000000000000000000000000000000000000000000000001` and three equal assets produced three weights of `0.333333333333`, exceeding the exact investable budget by **1e-62**. The magnitude is small; the exact cash-budget invariant is nevertheless violated.

Independent Fraction oracles reproduced the same mechanism for a per-asset cap after unit volatility scaling and a correlated-group cap. All three tests failed before repair; the previous 24 independent scenarios passed. The original source, exact probe and failing test receipt are preserved.

Root authorized the source-freeze exception. `PortfolioPolicy` now checks final exposure against exact rational cash, per-asset and existing correlation-group caps, and then floors each target with integer arithmetic at the existing 12-place weight resolution. The final step only reduces the current statistical target. It does not redistribute unused headroom, change correlation membership, increase exposure, add fields or grant order authority.

The existing bounded waterfilling primitive was deliberately not substituted: it redistributes available headroom and would change this policy's semantics. Correlation membership is now shared by the initial capping and final-publication checks. The final published risk-contribution report continues to use the actual rounded target.

For nonnegative input targets, the cap argument is direct: per-asset clipping can only reduce weights; each subsequent global or group factor is at most one; exact downward quantization can only reduce them again. Thus every previously enforced upper bound is preserved while the exact cash and concentration bounds are respected. Fractions avoid a working-precision tolerance waiver.

Changed repository files are `gym-core/src/gym/domain/portfolio_policy.py` and the transferred `gym-core/tests/test_followthrough_policy_contracts.py`. Frozen policy SHA256 is `bf088f183564b885c65c4b7c3cbc3f0a888b5cd1c46fbf30365e747f632972de`.

## Independent verification

The owned test file now has **28 cases**, comprising the previous reviewer's nine plus 19 added here. The full relevant policy cohort passes **121 tests in 2.36 seconds**. Scoped Ruff and whitespace/diff checks pass.

The added cases cover complete zero-exposure reports when a model is unavailable; positive subunit prices and single-market histories; analytic high/low volatility scaling; HRP algorithm metadata and a two-asset analytic allocation; inclusive correlation boundaries; group caps after reserving cash; zero joint variance; infeasible positive equal-risk convergence for perfectly opposed returns; expected-shortfall scaling that cannot add leverage; squared-exposure risk contributions; and the three exact monetary-boundary defects.

The high/low example uses ratios of powers of two so its shared logarithm cancels: the first asset's EWMA variance is `0.8986 × ln(2)` and the second's is `0.25 × ln(2)`. Its expected inverse-volatility weights therefore come from an independent closed-form ratio, without calling the production volatility estimator. Cash, asset and group bounds are checked using exact Fractions.

Receipts include `09-policy-exact-budget-before-pytest.log`, `09-policy-exact-budget-after-pytest.log`, `09-policy-exact-budget-after.json` and the final baseline under `09-policy-postfix-pass-1/`.

## Actual mutation executions

This ledger covers exactly the **193 policy-cohort IDs** handed over from `09-policy-pass-2`. Remaining_ledger owns consolidation of the additional 16 initially killed policy rows and 16 direct exception-message rows; desk_remediation owns the other 114 strategy rows in the same source file. Those cohorts are not silently included in these counts.

The inherited run had 149 killed and 44 surviving mutations. Before the monetary repair, the expanded oracle file killed 25 of those 44 survivors. After the repair and final boundary case, all 193 original logical edits were executed again against the frozen current source:

| Actual result | Count |
| --- | ---: |
| Test failures: killed by a baseline-passing public-contract oracle | 175 |
| Test passes: retained for individual semantic review | 18 |
| Timeout, harness error or un-restored source | 0 |

This adds **26 kills of previously surviving mutations**. It does not turn the remaining passes into a manufactured 100% score.

Every execution records the original patch hash, original source/mutant hash, repaired baseline hash, actual current mutant hash, exact edited lines, command, full log and restoration check. Of the 193 patches, 188 applied with their original context. Four required an unambiguous exact-line context rebase (2492, 2497, 2588 and 2589). ID 2486 required indentation mapping because the shared correlation helper now owns the same `>=` to `>` logical change. No unrelated edit was allowed in a mutant.

`09-policy-final-ledger.json` and its CSV companion contain one disposition for every ID. Original-source and repaired-source executions remain separate.

## What the survivors actually establish

Two survivors have complete invariant proofs. **2212** changes an integer budget threshold from one million to one million plus one, but no accepted integer universe size and lookback can produce the only distinguishing product. A complete divisibility check covers every possible universe size up to 577; larger sizes already exceed the boundary at the minimum lookback. **2369** changes the covariance array's initializer, but every matrix entry is overwritten before any is read.

Thirteen survivors have concrete public differences. A bounded characterization runs 108 accepted or explicitly invalid validation cases, retaining complete inputs and outputs. Diagnostic-name edits change error text. Precision and seed scaling can change quantized targets or risk diagnostics, so mathematical scale invariance is not treated as finite-precision equivalence. Alternative quadratic updates change finite solver paths. Multiplying rather than dividing in the convergence diagnostic also changes targets; a separate deterministic 5,000-case three-asset Gram-covariance search found no example meeting the recorded independent risk-error counterexample criterion. That search is bounded evidence, not proof over all histories.

Two targeted boundary examples deserve explicit treatment:

- **2438:** An accepted two-asset history produces `NO_CONVERGENCE` with 100 iterations and `READY` with 101. The complete input and actual outputs are in `09-policy-boundary-witnesses.json`. The iteration-budget change is not equivalent and is not adopted.
- **2466:** A complete finite history produces a first-sweep error of exactly `0.0001`. The inclusive comparison stops; the strict comparison takes another sweep and publishes different weights. Fixture construction used the existing first-sweep equation to locate the boundary, while the retained comparison executes the actual unmodified public APIs. This is a characterization witness, not a copied economic oracle or a claimed kill.

Three survivors need a narrower statement. **2458** differs only if computed total risk is exactly zero: the original reports unavailable covariance, while the mutant proceeds to a Decimal division exception. **2460** changes only the defensive non-READY status string if nonpositive total risk is reached. Accepted-input reachability of those defensive branches was not established. **2471** is redundant for every `READY` result because publication recomputes risk contributions, but it can change an interim diagnostic if a later model-status failure occurs before publication. None of these three is labeled universally equivalent, successfully killed, or proven reachable.

## Scope and handoff

The known exact-cap defect is repaired and independently reproduced before and after the change. No further actionable production defect was established in this scoped policy review. The 18 actual survivors and the stated boundary-reachability uncertainty remain visible in the evidence; the report does not imply exhaustive mathematical correctness.

This work establishes local paper-allocation contracts, not real-market strategy performance, fill realism, dataset rights, installed-host qualification or funded authority. Root retains the final source-wide test receipts and delivery. No further repository edits are planned for this task.
