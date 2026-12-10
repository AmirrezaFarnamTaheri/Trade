# Independent review: canonical paper treasury reassessment

## Result

**No remaining blocker found in the finite read-only reassessment contract at `06a2e7d2a5413da054105ca3bf2fee3646662a71`.** The final independent run passed 20 repository cases and 15 separately written witnesses, **35 passed in 15.00 seconds**. Scoped Ruff also passed. This is a focused review, not a full-project or hosted-validation claim.

The reviewed public API is `gym.services.paper_treasury_reassessment.reassess_paper_treasury(root, request, *, store="demo")`. It verifies an existing persistent canonical PAPER account revision and appends an immutable observational receipt. It leaves canonical financial state, reserve, account revision and pending financial decisions unchanged. Current obligations, minimum buffer and access declarations remain caller-supplied facts with declared clocks, not authenticated financial facts.

Reviewed source tree: `e99b3be3767d2fab20e6e62138a18e331d105416`. The implementation source paths are `gym-core/src/gym/domain/paper_treasury_reassessment.py`, `gym-core/src/gym/services/paper_treasury_reassessment.py` and `gym-core/src/gym/services/paper_treasury_projection.py`. The review used an isolated worktree and made no runtime edits.

## Independent accounting witnesses

The independent fixtures create actual canonical accounts through their public initialization API. Expected amounts are calculated directly with integers in the witness file; no author-owned treasury projection helper or reassessment fixture supplies the expected result.

Let `C` be canonical available USDT plus the exact protected treasury hold, `R` be that hold, and `N` be the newly declared minimum buffer plus outstanding liabilities. The witnesses require:

| Reported quantity | Independent expectation |
| --- | --- |
| Physical quote-cash backing | `C` |
| Physical backing shortfall | `max(0, N - C)` |
| Additional reserve needed | `max(0, N - R)` |
| Reserve surplus for review | `max(0, R - N)` |
| Canonical available quote | `C - R` |

The tested cases include fully reserved cash, increased obligations, decreased obligations, odd micro-USDT amounts and a zero-quote account with large BTC inventory. They run under a hostile outer Decimal context with precision 2, narrow exponents, upward rounding and an inexact-operation trap. The service preserves the caller's context and returns the same exact integer results.

For `C = R = N = 300 USDT`, the report correctly shows zero physical backing shortfall and zero additional reserve. Its separate available-cash ladder still leaves a 200-USDT liability unpaid because it cannot spend the protected hold. This does not constitute a loss of backing. The report explicitly distinguishes physical backing, available cash, and a projected payment deadline gap.

Frozen, unconfirmed-deposit and expired-access cases leave factual cash intact while reporting zero currently accessible available cash. A one-micro-USDT backing shortfall remains exactly one micro-USDT, even when unavailable access produces a much larger accessibility gap. BTC holdings and cost basis do not fund liability cash. No inventory sale, reserve release or payment is inferred by assessment.

The existing opening buffer remains protected in the named hold. The available-cash ladder applies only the declared increase in that buffer to free cash. This is an explicitly labeled conservative scenario; its hypothetical outcomes do not alter the canonical reserve or settle liabilities.

## State, provenance and continuation witnesses

The review compares the complete encoded canonical account-event rows before and after each assessment, including embedded financial snapshot bytes. They remain unchanged. Exact repeated assessment requests return the same receipt and append once. Reports retain the exact account-state ID, journal identity and financial head.

A separate witness sells an odd-quantum BTC opening position through the real persistent decision service. The account advances to a new financial head and revision. A new assessment uses the exact post-sale USDT balance, while replaying the old assessment after its expiry returns its original result without reverting the latest account. A new request with the old revision is rejected without appending an event.

The review also verifies:

- Same account IDs and request IDs in `demo` and `live` research namespaces select their own canonical state and cash. Both financial scopes remain PAPER with false funded authority.
- A valid outer registry digest cannot hide corrupted embedded financial snapshot bytes. The assessment fails before appending a receipt.
- UTC and `+03:30` representations of an equal instant are ordered correctly. Even one microsecond of future declared knowledge is rejected.
- An assessment cannot precede publication of its canonical source state, even when the underlying financial postings are older.
- An assessment cannot precede the previous private simulated settlement time. This protects the canonical financial chronology rather than relying only on wall-clock return time.

## Reproduced clock defect and correction

The first source pin, `f855e15c8063e38b2c984a16b3119cd074246461`, passed the first 13 independent witnesses and its 15 repository cases: **28 passed in 11.96 seconds**. Static review and the author's parallel self-review identified a remaining receipt/publication-clock seam.

Two additional independent witnesses failed at that exact pin:

1. A prior assessment declared cutoff `T+60s`, was consumed and published at `T+90s`, then a new request used cutoff `T+75s` and consumption `T+80s` after clock rollback. It was incorrectly accepted.
2. A prior assessment declared cutoff `T+60s`, was consumed at `T+90s` and published at `T+95s`, then a new request used cutoff `T+92s` and consumption `T+96s`. It was incorrectly accepted despite preceding the prior publication.

The original guard compared only the previous declared cutoff. Commit `06a2e7d` adds the prior actual consumption and publication times to that chronological bound. The same two independent witnesses then passed unchanged in the final 35-case run. Exact historical receipt retrieval still succeeds and does not become a fresh assessment.

The retained initial failure log and final passing log preserve this result. This review does not conceal the failing initial version or count its results as final validation.

## Scope and remaining boundaries

This operation is an explicit read-only invocation that records an assessment. It is not an installed recurring monitor, an automatic scheduler or an automatic response to account events. It does not update the canonical hold, pay liabilities, send transfers, submit orders, liquidate inventory, grant permissions or recover an unfinished financial decision. Pending financial decisions are disclosed as pending IDs while the verified authoritative account remains the assessment source.

Changed liabilities, buffer and access conditions are declared scenario inputs with bounded freshness. Their authenticity, ownership and legal entitlement are not established by the software. The available-cash ladder projects hypothetical local cash feasibility under those declarations; it is not evidence that a liability has been paid or that reserved cash is spendable.

The implementation limits remain explicit: 1,024 assessments per account/store, a 64-KiB request, a 256-KiB report, facts aged at most one day, expiry within one day, and liability horizon at most 366 days. Persistent account limits and scope remain unchanged. Current-head CLI integration, full-project coverage and hosted checks belong to root integration and are not replaced by this receipt.

## Reproduction

Run the retained witness file against the pinned source with the locked runtime and the unchanged workspace temporary directory. The exact commands, source pins, durations and file hashes are in [receipt.json](receipt.json). The logs are [initial checks](initial-checks.log), [initial clock failures](initial-clock-failures.log), and [corrected final checks](final-checks.log). All test facts are synthetic.
