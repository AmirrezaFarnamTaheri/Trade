# Portable paper report: bounded research decision prototype

Status: TECHNICAL PROTOTYPE COMPLETE; USEFULNESS NOT EVALUATED. Owner: /root/desk_remediation. Date: 8 December 2026.

## Scope

R21 technical portion: make existing same-run evidence legible for deciding whether another bounded research trial is warranted. Own portable_report.py, reports.py paper_summary allowlist only, and narrow tests/fixtures. Root has not edited these areas. Preserve canonical evidence, exact values, first-pre summary JSON, canonical digest, CSP and no script/network/form behavior. Do not invent comparator parity, liquidation/valuation evidence, performance or qualification.

## Recovery checkpoints

- Created scoped checkpoint before source changes. Next: read source/tests and inspect actual available report data.

## Implemented

- Added `paper-review-context/1` within the existing `paper-summary/3` allowlist. Existing performance calculations and accounting semantics are unchanged. Coverage comes from `economic_report`'s existing frozen-bar assessment; liquidation and qualification limits use its existing fields.
- Same-run cash and same-asset reference rows show exact values only when the visible evidence is compatible. Asset references require the known symbol, a current matching terminal mark and a recorded baseline fingerprint. Full input/cost/terminal-position parity is still not independently reconstructable, so parity remains NOT_ESTABLISHED and no uplift is asserted. Mismatch/missing lineage/stale cutoff suppress values.
- Exposed exact modeled costs, observed and qualified counts, bar coverage, remaining base/quote holdings, fee-adjusted bid estimate, mark age and explicit no-depth/no-terminal-sale limits. Synthetic DEMO, claim ceiling and gate ineligibility are prominent. No promotion or automatic decision logic was added.
- Report retains its script-free/no-network/no-form boundary, HTML escaping, exact inline style hash in CSP, first-pre allowlisted summary JSON and canonical summary checksum. New fields reject malformed/free-text numeric values and omit arbitrary baseline/holding metadata.

## Verification

**45 tests passed in 1.50s**, covering portable report, research diagnostics and Desk/nullable forward display integration. New regressions cover positive marked profit with a stronger holding reference, nonzero terminal holdings, stale/missing marks, missing lineage, mismatched symbols/timestamps, private canaries, exact values, source immutability, CSP and first-pre JSON. Ruff passed four owned files; diff whitespace check passed.

Five deterministic synthetic cases have fifteen HTML presentations (previous layout, plain table, enhanced layout), full synthetic source and allowlisted summary JSON, a task protocol and factual answer key. Two generation runs produced identical manifests for all 30 hash-bound files, and all fifteen presentations contain identical per-case summary JSON. This is a technical reproducibility result, not a usability outcome.

The previous-layout control deliberately receives the same expanded summary envelope as the enhanced report, to isolate presentation. It is not a byte-for-byte historical report. Two cases are controlled incomplete-record variants and identify that fact in their hashed fixture inputs. All outputs have a visible synthetic-example banner.

## Artifacts

- `portable-report-examples/index.html` — five cases and three presentations each.
- `portable-report-examples/task-protocol.md` — proposed counterbalanced owner workflow, objective questions, critical errors, predeclared targets, maintenance budget and stopping policy.
- `portable-report-examples/answer-key.md` — exact evidence answers and bounded next-task rationales.
- `portable-report-examples/manifest.json` and `08-portable-artifact-verification.json` — content hashes and reproduced equality checks.

## Remaining evidence boundaries

No actual participants, decision-time/workload/maintenance measurements, browser validation or usefulness improvement are claimed. R21's product acceptance remains NOT EVALUATED until the proposed trial is ratified and performed. Full asset-baseline parity remains unavailable from reduced records; this is presented explicitly rather than invented. No funded action, external write or commit was performed.

- Later root verification installed Chromium141, but native startup failed at process-singleton socket creation with Operation not permitted (exit-6). See root receipt12-browser-startup-probe.json. Browser validation remains blocked; the earlier missing-binary observation describes only the initial attempt.
