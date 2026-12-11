# Extended mutation triage and financial/statistical remediation

**Scope:** audit R09 / research O01. **Date:** 8 December 2026. **Status:** complete ID-level disposition review.

The complete register contains **1,425 distinct historical IDs**: the original 1,421 survivors and four timeouts. Its ID union has no missing, additional or duplicate entries. Each entry preserves its original source/patch hashes, exact changed lines, function, source mapping, observed runs and individual rationale. This is a review of the historical problematic cohort; it is not a claim that 1,425 defects existed or that a full new all-module mutation enumeration has completed.

The primary machine-readable deliverables are `09-final-mutation-ledger.json` and `09-final-mutation-ledger.csv`. `09-final-mutation-summary.json` contains the validated counts. The JSON retains intermediate attempts and independent reviews instead of silently replacing an earlier result with a more convenient label.

## Outcome and boundaries

| Disposition | Historical IDs |
|---|---:|
| bounded iteration change | 1 |
| conditional failure mode difference | 1 |
| conditional status diagnostic difference | 1 |
| decimal representation change | 7 |
| diagnostic argument change | 2 |
| diagnostic text only | 66 |
| diagnostic text or error precedence change | 24 |
| equivalence proved | 5 |
| finite precision output change | 1 |
| finite precision seed scaling change | 2 |
| harmful nontermination observed | 4 |
| iterative algorithm change | 5 |
| killed by contract oracle | 1252 |
| malformed legacy validation change | 2 |
| precision output change | 1 |
| ready path redundant failed path diagnostic | 1 |
| receipt precision output change | 1 |
| scoped equivalence proved | 32 |
| stop tolerance boundary change | 1 |
| superseded by source repair | 1 |
| type metadata change | 12 |
| unused depth validation change | 2 |
| unused depth validation or representation change | 1 |

**1,369 unique IDs received actual behavioral reruns** in this follow-through. The other **56 are exception-message changes reviewed by exact AST comparison**; they are not counted as test kills. The four destructive FIFO loop changes produced controlled 15-second timeouts in isolated processes, with the corresponding unmutated snapshots passing. Those timeouts remain separate from normal assertion failures.

A killed mutation demonstrates a tested contract difference. A survivor can represent unchanged public behavior, a diagnostic difference, a representation change, a numeric-domain boundary, or a remaining gap. The register keeps those distinctions. Scoped equivalence proofs name their caller invariants and input domain; direct private-function counterexamples are retained where a broader equivalence claim would be false.

## Actual defects repaired

### Atomic cash posting

`CashBook.post` previously assigned a candidate balance before checking whether a debit was allowed. A rejected overdraft could therefore change balances without adding a posting; a rejected unknown-currency debit could create a negative asset entry. Nonfinite candidates were also not refused safely. Independent before/after state and next-valid-debit oracles demonstrated five failures in `09-cashbook-before.xml`.

The implementation now calculates and validates the candidate, constructs the posting, and only then assigns the balance and appends the receipt. Accepted posting order is preserved. The new economic/clock/state cases and affected existing/golden tests passed: 146 cases in the saved `09-economic-oracles-results.xml`. No account or funded operation was performed.

### Constant-return statistics and undefined bootstrap Sharpe

For identical observations such as `[0.1, 0.1, 0.1]`, a rounded floating mean previously fabricated a nonzero sample variance and an enormous Sharpe ratio. The bootstrap could then claim positive Sharpe with probability one from an actually constant series. This was an observed source defect, independent of survivor counts.

Exact-constant handling now preserves the observed location and zero dispersion in return moments, Lo scaling and bootstrap sampling. No epsilon erases small nonconstant variation: independent Fraction variance and adjacent-representable-float controls retain positive small spreads. Benchmark/active-return centering also preserves exact constant observations so beta and tracking error do not gain spurious identifiability.

Undefined/nonfinite Sharpe draws are never inserted as zero. If any draw is undefined, the Sharpe interval and positive-Sharpe probability are null; defined/undefined counts and an explicit unavailable status are retained. The compounded-return interval still uses all draws. A distinct nonconstant sample with exactly zero mean has a **defined zero Sharpe** and contributes zero strictly positive outcomes. The saved-run JavaScript renderer displays Unavailable for null intervals and preserves genuine numeric zero. Before/after receipts are `09-constant-series-before.json` and `09-constant-series-after.json`.

### Exact policy caps

The independent financial review found an accepted cash-buffer input for which published decimal weights exceeded the exact available budget by `1e-62`. The repaired policy applies exact Fraction checks for the cash, per-market and existing correlation-group caps, and floors publication at the declared 12 decimal places. It only reduces excess exposure; it does not redistribute headroom or change statistical target selection. The separate review and original/current mutant evidence are `09-policy-final-review.md/.json` and `09-policy-postfix-pass-1/`.

## Source identity and exact mutation application

All original mutations were reconstructed with the pinned mutmut 2.5.1 implementation and verified source/tool hashes. Original source was pinned to commit `3459570ee606ccaf9a794bd7588503891012242f`. The original cache remains unchanged with SHA-256 `312f6555f08c9f937c32027f62f9d2f948c02eaac17c76bde1d97359cc763b91`.

| Source file | Historical IDs | Final source SHA-256 |
|---|---:|---|
| src/gym/domain/performance.py | 360 | `3d8925e272e93138450aa270520229f860b195760b8af14a0581560d524bee86` |
| src/gym/domain/sim.py | 439 | `353e7cd1f7a43bffc72db3a494d93dcf0d487c9d9f259b6e06ed2f808d0a9037` |
| src/gym/domain/portfolio_policy.py | 339 | `bf088f183564b885c65c4b7c3cbc3f0a888b5cd1c46fbf30365e747f632972de` |
| src/gym/domain/margin.py | 287 | `69c0fd1784307ee301296643f2a6c6c3d45778a8f7e2611625eb97ae9c878af2` |

The final mapping accounts for every operation: **1,418 unchanged expressions map exactly**, **five bootstrap operator/key edits have explicitly reviewed successor mappings and actual current-source kills**, **one policy comparison is rebased only for indentation/context and actually killed**, and **one removed undefined-zero default is explicitly superseded by the new null/draw-count contract**. No historical whole-file mutant was copied over current production code and then “killed” by unrelated fixes.

Reruns used separate source/test snapshots, explicit isolated imports, passing unmutated baselines, exact changed-line verification, per-ID log/source hashes, and restoration checks. An unsuccessful patch application is not counted as a behavioral result. The final successor receipts are in `09-performance-successor-final-pass/`; `09-current-operation-map.json` preserves the literal mapping inventory and the consolidated ledger records all successor dispositions.

## Blocking critical cohort

The blocking gate remains separately fingerprinted. The CashBook fix changed its context: 36 fingerprints remained, 13 old fingerprints were individually retired/mapped, and 17 were added and actually killed. Scope and timing thresholds were not relaxed. The runner gained the independent mutation-contract test file. `09-critical-cohort-delta.json` records every added/removed fingerprint and its executed disposition.

The normal final-source gate completed with **53 fingerprints: 52 killed and one previously proved equivalent floor mutation**. The surviving coefficient change in the quantizer leaves the quantization exponent unchanged; its reviewed proof remains in the baseline. This is an explicit reviewed equivalence, not a blanket survivor allowance. Receipt: `09-critical-source-final/results.json`.

## Regression coverage and remaining non-equivalences

The reviewed weekly runner is the union of **38 test files**: 12 original suites plus 26 additional existing consumer/new oracle suites, saved in `09-weekly-runner-tests.txt/.json`. Existing omitted suites matter: the independent shared-target and CostModel reviews demonstrated many meaningful kills without changing their production code. New tests cover atomic state, cash-flow identity, clocks, inclusive boundaries, budget caps, covariance/weight behavior, bootstrap inference and deterministic receipt schemas.

The final owned focused set has **102 passing cases**: 55 performance, 27 execution, 19 mutation contracts and one production Node renderer test. Its final receipt is `09-owned-contracts-final-2.xml`. Broader default/native/coverage and branch integration are parent-owned and reported in their own exact-source receipts.

The non-equivalent residuals are intentionally visible. Examples include invalid postponed type annotations revealed by `get_type_hints`, signed or scaled Decimal zero, extra validation of malformed unused depth, malformed legacy objects missing a valid base identity, and output changes at precision/solver boundaries. Those are not converted into “equivalent” labels, and tests are not added solely to freeze incidental precision. A proposed change to precision, solver convergence or malformed-input policy requires its own explicit compatibility decision; this review leaves the validated baseline behavior in place.

## Recoverable evidence

- `09-reconstructed-mutants.json` and `09-mutation-patches/`: every original ID and exact patch.
- `09-reconstruction-receipt.json`: pinned source/cache/tool identity.
- `09-extended-pass-1/`, `09-performance-pass-*`, `09-execution-pass-*`: incremental per-ID outcomes and logs.
- `09-independent-mutation-review.md/.json`: shared receipt and target-provider 187-ID independent review.
- `09-cost-model-review.md/.json`: CostModel 144-ID independent review.
- `09-margin-final-ledger.json/.csv`: all 287 margin dispositions.
- `09-policy-final-ledger.json`: final independent 193-ID policy review; earlier 16 kills and 16 message rows are consolidated separately.
- `09-residual-characterization/`: exact current-source snapshots, scoped proofs and retained counterexamples for the final 32 owned residuals.
- `09-message-only-proofs.json`: 76 exact diagnostic-expression proofs, including rows also independently rerun.
- `09-final-mutation-ledger.json/.csv`: complete, nonoverlapping 1,425-ID union.

Original checkout and historical audit/research evidence remain unchanged. The changes are in the isolated follow-through worktree. No external writes, account execution, historical-data invention or retrospective qualification were performed by this review. Local integration commits and remote-CI qualification are parent-owned and recorded in the final integration report.
