# Latest changes review — 2fae24b

Compared with 0a947c0: 71 files changed, including native custody/recovery, API hardening, forward journals, model validation, promoted strategies and quantitative audit. This is a focused review of the new quantitative audit, portfolio gates and API controls, plus execution of the three newly added Python test files. It is not full qualification of all 71 changed files. Earlier FINDINGS.md statuses and full-suite results remain historical until individually revalidated against this revision.

## Findings

### L01 — High: promotion statistics omit trading costs

`gym-core/src/gym/services/quant_v3_audit.py:70` appends gross close-to-close held returns. Fees are subtracted only from episode returns at lines 81 and 85. Sharpe and DSR at lines 88–92 therefore describe a different, gross economic series from the fee-adjusted episode diagnostic. Tier selection then combines those incompatible statistics. Frequent trading can receive a favorable statistical score despite costs erasing the edge.

Use one self-financing ledger to derive net daily returns and episodes, including entry/exit costs and terminal policy. Test a high-turnover path with positive gross but negative net returns; the reported DSR must consume the net series.

### L02 — High: one strategy is promoted irrespective of evidence

`quant_v3_audit.py:95` assigns `PROMOTE_REFERENCE` whenever the ID is `slow-s1-trend`, regardless of DSR, deleted-episode result, number of bars or errors. Even empty history satisfies this branch. A manually selected benchmark must be a separate role from an evidence-earned promotion tier.

Return `INSUFFICIENT_DATA` when appropriate, preserve a separate `reference_role`, and apply the same qualification rules to any promotion verdict. Test empty, negative, failed and normal runs for the reference strategy.

### L03 — Medium: strategy exceptions are silently scored as abstentions

`quant_v3_audit.py:71–74` catches every Exception and converts it to ABSTAIN without an error counter or invalid-run state. A strategy incompatible with the synthetic daily snapshots can be scored, retired or promoted as if it ran correctly. This compounds L02.

Record explicit failed/incompatible runs with sanitized diagnostics; distinguish expected readiness abstention from execution errors. Inject a strategy exception and require the audit to refuse a valid statistical verdict.

### L04 — Medium: reported OFI gate uses a candle proxy

`gym-core/src/gym/services/promoted_portfolio.py:90–92` fabricates buy and sell volumes from the candle's close location within its high/low range. This is not observed signed trade flow. Calling it an OFI toxicity gate can make an experiment appear to incorporate orthogonal microstructure data when it only transforms OHLCV.

Label it explicitly as a close-location proxy and validate against a simple candle baseline, or use causally available aggressor-classified trades. Do not claim order-flow validation from the present wiring.

## Verification and repaired-work scope

The new tests `test_due_diligence_2026_11_26.py`, `test_promoted_strategies.py`, and `test_quant_v3_and_hardening.py` pass: **29 passed in 1.35s**, log `D:/GitHub/Trade/tmp/latest-review-tests.log`. These passing tests do not cover the semantic defects above.

The diff includes substantive responses to prior findings: journal identity/locking/pricing changes, watchdog validation, threaded offline reads, GRU validation/expiry, native recovery decomposition and custody simulation, among others. Their presence is acknowledged; this focused review does not declare every prior issue closed. Full current Rust/browser/regression checks and individual counterexample replay remain required for a complete repair disposition. Earlier 2,366 Python/264 Rust results apply to 0a947c0, not this revision.

The external reviewer documents have been absorbed into EXTERNAL-REVIEW-INTEGRATION.md. Their historical allegations and suggested mechanisms must likewise be interpreted against the source revision identified in that document.
