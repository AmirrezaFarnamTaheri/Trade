# Independent review of three shared-owner extractions

Target: `3bb9dd3292c800e3fc35d45a906babd5e4199773`.
Parent: `c07e28203f785cfad37cd11f42e3f8246b0eb590`.

## Result

No concrete extraction defect was found. The review supports the narrow claim
that the three shared owners change import ownership without changing the moved
calculations, report construction or trial parsing. No application source was
edited by this review.

Independent verification establishes:

- **16 moved function definitions** have identical ASTs after removing exactly
  two former intra-function owner imports. No calculation, branch, field,
  default, exception message or return statement is normalized away.
- **52 remaining caller/consumer definitions** retain their ASTs, with the sole
  explicit normalization of the governance import from `evidence` to
  `trial_catalog`.
- **48 baseline-versus-current behavior comparisons** pass: the 16 receipt
  fixture cases at Decimal precisions 6, 28 and 160. The proof executes the actual
  parent commit's FIFO definitions, rather than trusting the fixture's saved
  outputs alone; both parent and current results also agree with those outputs
  or expected ValueError messages.
- **37 targeted ownership/parity tests pass in 0.58 seconds**, including clean
  subprocess imports, compatibility callable identities and agreement between
  the evidence view and live trial-budget decisions.
- Ruff passes for the retained independent proof script; `git diff --check`
  passes.

## Ownership and compatibility review

`domain/trade_ledger.py` owns receipt reconstruction used by performance and
portfolio diagnostics. It retains the historical 28-digit Decimal path and the
separate Fraction opening-inventory path with 160-digit text conversion.
Combining their location does not merge their arithmetic contracts. Existing
`performance` and `opening_trade_ledger` callable imports remain aliases to the
same implementation. The extraction creates no native account postings and
changes no financial store schema or frozen reference ledger.

`services/autonomous_paper_results.py` owns the already-shared conservation and
result construction functions. Both replay modes now depend directly on it.
The original replay facade retains the names, and its remaining execution
functions are AST-identical. The moved output still distinguishes historical
replay, native Decimal booked notionals and the lack of persistent working
account recovery; it does not grant financial or promotion authority.

`services/trial_catalog.py` owns the same registered-row grammar, verdict and
probability parsing. Its file remains at the same package depth, preserving the
default trial-log path expression. Evidence presentation retains its compatibility
exports, while governance reads the canonical parser directly. The targeted
test exercises both exhausted and superseded trial budgets against the same
temporary catalogue. Repository searches found no existing monkeypatch contract
that the extraction silently moved to another owner.

The extraction changes Python function `__module__` ownership and source identity.
This review does not certify unknown external monkeypatches of old private module
globals, historical pickle identities or pinned old runtime manifests. Existing
source pins remain meaningful and must continue to reject a changed runtime
where their contract requires it.

## Evidence and limits

`verify_extraction.py` reconstructs the comparison from the two exact Git objects
and writes `independent-proof.json`, including normalized AST hashes and each
behavior result hash. `proof.log`, `targeted.log` and `quality.log` retain the
observed results. The author's larger 215-case cohort was not repeated or added
to this independent count. The parent integration/full-suite run remains the
evidence for the combined source tree.

This is a source and local behavioral review. No database migration, external
transport, funded operation or installed-host validation was performed.
