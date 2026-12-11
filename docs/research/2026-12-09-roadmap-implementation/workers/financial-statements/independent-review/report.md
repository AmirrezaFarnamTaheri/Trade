# Independent financial-statement implementation review

**9 December 2026. Separate agent context, same model family and shared workspace.** This is implementation challenge and independent arithmetic, not institutional independence, accounting adjudication or source authentication.

The review used the stable author bundle `1cb171ad`, including the previously corrected synthetic fact-ID collision and low-precision rounding comparison. Two additional defects were reproduced, preserved, repaired and tested:

| Finding | Before | Repair and verification |
|---|---|---|
| FS-REVIEW-01 — derived amounts reused the source token bound | A valid 96-digit amount with accepted `+1` then `-1` raised `ValueError` at its 97-digit intermediate. The reverse order succeeded. Adding a small fractional delta could also widen a valid derived value beyond the source spelling limit. | Source facts and deltas still use the original 96-character and 32-fractional-place bounds. Internal derived values use a separately bounded 160-character parser. Exact offset, fractional and normalized-residual regressions pass. |
| FS-REVIEW-02 — arithmetic inherited the caller's exponent range | With ambient `Decimal` exponent limits of `-2..2`, a valid 1,000-unit input raised `decimal.Overflow`, despite a local precision of 256. | Both adjustment accumulation and reconciliation use a fresh calculation context with precision 256 and explicit exponent bounds. Hostile ambient precision, exponent limits and an inexact trap no longer affect the supported exact calculations. |

The before witnesses remain in `arithmetic-witness-before.json`; corrected outputs are in `arithmetic-witness-after.json`. No source input, concept, context, rights, revision, reviewer or authority guard was relaxed. The implementation changes are confined to the two financial-statement domain modules. A new independent test module exercises the fixes and additional boundaries.

## Other boundaries reviewed

The supplied XML parser retains finite byte, element, depth, attribute, text and namespace limits. DTD/entity declarations and processing instructions are rejected. Independent no-I/O tests replace file and network primitives with failures while supplying local schema and remote footnote links; the parser reports these as unloaded or unreviewed and opens neither. This remains a bounded standalone numeric subset, with no DTS or full filing validation.

Selection still requires exact entity, period, dimensions, expanded namespace and unit. A lookalike namespace cannot become a GAAP fact. Conflicting values in semantically equivalent but differently named contexts abstain. EUR-only facts reconcile in EUR, while unsupported money units remain unavailable; no FX conversion was added. The generated-ID correction already present in the author bundle keeps generated identities outside the accepted explicit XML-ID spelling space.

Disputed adjustments with actual nonnumeric support remain visible and unapplied. Reported values are unchanged. Source-fact presence and a declared reviewer remain separate from expert adjudication; the review does not claim to have established the economic relevance or completeness of a proposed adjustment. Existing tests continue to verify current rights expiry, receipt-aware evidence handoff, document and observation supersession, and no backdated installation knowledge.

## Original-source and excerpt comparison

The reviewer independently read, hashed and reparsed the previously retained original SEC instance and the committed six-fact numeric excerpt. The original bytes matched SHA-256 `e1076735f1c81bc96d5c1ff6e1a9d23515d6eacf52b405cb1f7da3e379ac533b`; the excerpt retained its different digest. Each source fact, expanded concept, value, accuracy, context, entity, period, dimensions, unit and mapped locator matched the manifest. Independent `Fraction` arithmetic confirmed the selected balance and cash identities. Supplying the original digest with excerpt bytes is explicitly refused.

This comparison did not newly retrieve or authenticate the filing and did not establish licensing, publication timezone or accounting correctness. The original file and the excerpt remain distinct artifacts. `primary-source-comparison.json` records the exact comparison and its limitations.

## Validation and recovery

The committed-source invocation passed **119 focused financial tests**: the author's 106 cases plus 13 independent review cases. One independent test reconstructs **128 signed adjustment sequences** with a `Fraction` oracle under hostile ambient decimal settings. These are synthetic test cases, not financial observations or a real filing gold set.

The two domain modules retain **100% statement and branch coverage** in the focused measurement: 216 statements and 92 branches. Configured lint and complexity ceiling 20 pass. No whole-repository suite, runtime dependency change or remote CI qualification was performed by this reviewer. The coordinator owns integration and publication.

Resume from `checkpoint.json` and verify its artifact hashes before reusing a result. `validation.json` binds the final test receipt to exact source-file hashes; local commit IDs are provenance, not mandatory unpublished objects for runtime reproduction. Preserve both before and after witnesses. Re-run the targeted financial tests after a relevant change, then append a new receipt. Actual source authenticity, rights, expert accounting review, sector coverage, real restatement gold sets and prospective usefulness remain unqualified.
