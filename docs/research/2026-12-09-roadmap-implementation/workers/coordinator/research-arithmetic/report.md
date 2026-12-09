# Caller-independent research arithmetic

## Verified defect and correction

At source `1d880cc07b4e2f13e3bf338d163cce2bad3cf33d`, seven of nine new regression cases failed: caller Decimal exponent limits, rounding, or traps could change or interrupt task-value, typed-evidence/thesis, and paired Brier calculations. The cases compare complete results and independent rational arithmetic, and verify that the caller's context is preserved. These are arithmetic contract checks; they do not establish economic value, calibrated forecasts, or valid investment decisions.

`research_decimal_context` creates a fresh context with the original bounded precision for each calculation (80, 160, or 256 digits), half-even rounding, explicit exponent bounds, and the standard invalid-operation, division-by-zero and overflow traps. It does not modify global state. Financial statements reuse the same helper at their existing 256-digit precision. Repeating Brier means are finite-precision Decimal results; finite binary-probability losses remain exact within the input bounds.

## Retained validation history

| Receipt | Observation |
| --- | --- |
| `before.json` / `before.log.gz` | 7 failed, 2 passed against the pre-fix source with the new witness file. |
| `after.json` / `after.log.gz` | First integration attempt: 30 failed, 255 passed because one `scaled_value` context conversion was missed, leaving a `NameError`. Retained rather than overwritten. |
| `after-corrected.json` / `after-corrected.log` | 285 passed across the new witnesses and task value, thesis, evidence, model provenance, statements and lifecycle suites. The receipt binds every changed runtime/test file by SHA-256. |
| `static.json` / `static.log` | Ruff and the C901 complexity threshold, recorded separately. |

The two failed raw logs are losslessly gzip-compressed; their decompressed SHA-256 values are the original `output_sha256` values in the corresponding receipts. This focused pass precedes the final integrated full-suite and hosted-CI receipts. No protected experiment was retuned or reclassified.
