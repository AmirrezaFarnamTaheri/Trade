# Checkpoint and statistical follow-through

Updated 8 December 2026. Source base: `3459570ee606ccaf9a794bd7588503891012242f`; implementation in the isolated `Trade-follow-through` worktree. Original frozen protocol and audit probes remain unchanged.

## Implemented and exercised

- Raw qualification validates finite/ranged/aligned evidence, exact attribution/counts and benchmark membership. It can return exploratory checks, never independent qualification from caller booleans. One-benchmark families no longer require a multi-benchmark SPA call.
- Duplicate DSR entry points delegate to the canonical implementation and require empirical cross-trial Sharpe variance for multiple trials. No variance is invented from the trial count or sample length.
- Joint power counts simultaneous DSR/e-process successes; 80% marginal success in each gate no longer implies 80% joint success. The result remains a conditional IID block-scenario diagnostic.
- Instant feed checks require zero health lag plus recent, ordered event/availability clocks, valid ordered depth5 and positive noncrossed Nobitex quotes. Historical row counts cannot pass.
- The historical evaluation end is enforced before the SQL latest-row limit and again at candidate assembly. Candidate B checks holdout DSR, holdout placebo, finite/ranged criteria and the complete fixed window.
- Candidate A uses a self-financing cash/unit ledger, prior-close decisions at next opens, per-side scenario fees, compounded daily marked equity, explicit opening/terminal holdings and no invented terminal liquidation. Synthetic independent cases show no pre-entry windfall, ownership of an exit-open jump, and retained final inventory.
- The report is explicitly unqualified. The separate L1 order-book probe cannot qualify without executable depth and shared cash feasibility. Caller-supplied G3 status is unverified and cannot establish installed-host state.
- Follow-on edits clarify raw score percentiles versus conformal coverage and demote the overlapping meta-label IID approximation from a qualified PASS. The final root regression receipt covers these edits.

## Validation receipt

First integrated root run: **69 passed, 1 Windows-only test skipped in 2.19 seconds**. Exact receipt: `root-regression-tests.xml`. This includes governance/DSR fixtures, synthetic instant diagnostics, pre-existing quant contracts and release signing checks. Earlier narrow governance run: 41 passed. The root run predates the final score-rank/meta-label label corrections and added placebo input checks; the subsequent final root run passed 60 tests in 3.16 seconds, recorded in `04-final-root-tests.xml`. The first full integration run passed 2,762 tests and 35 subtests with 29 skips, before the later CashBook mutation fix. Final integration validation is recorded separately and must cover that source movement.

## Scope and dependencies

No original held-out market data, accounts, remote authority or installed executor was accessed. The November 24 owner-directed zero-wait statement is not silently reversed; competing policy definitions require an actual owner decision and canonical reconciliation. Frozen protocol bytes are retained. The February 8, 2027 decision is not completed in December 2026. The code cannot supply independent custody, an actual trial-census variance, venue fee entitlement, matched executable books or a fresh prospective sample.

## Final independent integration correction

The independent reviewer reproduced nonzero constant-series false Sharpe/power, a pre-cutoff interval in the hourly holdout denominator, and omission of the final owned hour from terminal marking. Root corrected them and captured106 focused passing cases. Independent re-execution then passed117 scoped cases and reproduced the exact economic endpoints: the cutoff fixture now shows only−15bps exit cost; the final-close fixture marks owned inventory at the declared endpoint without liquidation. Robust mean/sample dispersion preserves adjacent-float variation without an epsilon. Power records undefined DSR draws explicitly and cannot accept them. A related shortfall guard now refuses nonfinite inputs and overflowed cost arithmetic with unavailable numerical output. See15-independent-integration-review.md/.json and the immutable before/after probe receipts.
