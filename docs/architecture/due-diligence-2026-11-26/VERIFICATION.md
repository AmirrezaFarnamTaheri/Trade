# Verification ledger — 2026-11-26

Source baseline: a5e4086; refreshed source: 0a947c0a5c7666b77eaac361fcd596c4ce34d563. Tests use the existing local Windows environment, not a freshly recreated lock environment. Python 3.11.9; aiohttp 3.14.5; pytest 9.2.0; NumPy 2.4.6; scikit-learn 1.9.1. Installed Ruff 0.17.5 differs from current lock 0.17.6; lint success is bounded accordingly.

| Check | Result | Evidence / limit |
|---|---|---|
| Baseline full Python | 2349 passed, 5 skipped, 35 subtests | evidence/dd-pytest.log; a5e4086 investigation snapshot |
| Refreshed full Python | 2366 passed, 5 skipped, 35 subtests, 3 warnings; 852.19s | evidence/dd-pytest-current.log; 0a947c0 source |
| Current focused repaired/domain tests | 38 passed in 65.10s | evidence/dd-current-targeted-tests.log |
| Rust workspace/all targets | 264 passed, 0 failed, 1 ignored across 57 test binaries | evidence/dd-cargo-current.log; locked current dependencies |
| Rust formatting / Clippy | Passed | evidence/dd-cargo-fmt-current.log and dd-clippy-current.log |
| Ruff / complexity ratchet | Passed; 16 baseline functions above 20, zero ratchet problems | evidence/dd-ruff-current.log and dd-complexity-current.log |
| Installed Python dependency compatibility | Passed | evidence/dd-pip-check.log |
| All-groups Python advisory audit | No known vulnerabilities found | evidence/dd-pip-audit.log; current locked export including research, point-in-time advisory evidence |
| Rust advisory audit | Incomplete despite exit 0 | evidence/dd-cargo-audit.log; advisory DB loaded and 65 dependencies scanned, but registry yanked-package checks repeatedly timed out |
| Real Edge browser smoke | Passed | evidence/browser-report.json and dd-browser.log; DEMO fixtures, nine routes, 72 mobile route/language/theme combinations at 375/600 px, desktop checks, replay rendering, focus and no JS exceptions |
| Automated accessibility conformance | Not established | Browser report says axe-core not installed; focus/targets/overflow checks do not equal WCAG conformance |
| Targeted negative probes | Defects reproduced | dd-probes-current.log, dd-offline-api-repro.json, dd-watchdog-repro.txt, dd-alert-repro.txt, ../delta-probe.txt |

The ignored Rust test is the one-million-row release startup/audit qualification. No fresh whole-package coverage percentage, mutation run, optional Rust/Python kernel build, hosted CI verification, native installed-host qualification, real order/settlement test, production restore, or independent edge validation was performed. Three Python warnings concern deprecated aiohttp receive_timeout; they are not failed tests.

The actual-route SQLite probe used a temporary database and delayed an unrelated heartbeat by 5.502 seconds. Arithmetic/lock probes used temporary files. Journal and scheduler observations were read-only and dated; they are not continuous monitoring.

Application code and deployment were not modified by this assessment. Existing and concurrent changes were preserved. The audit-project workflow was applied as findings-only: grouped specialist passes, negative-case verification, source freshness checks and consolidation. Its queue records 19 open issues without false-positive flags. Architecture opportunities are in the narrative rather than incorrectly counted as proven defects. Source line/hash inventory is structural coverage; no claim is made that every source branch was exhaustively reviewed.

## Evidence integrity

The evidence directory retains command logs, selected fresh browser screenshots, probe code/results and bounded source observations. file-inventory-current.json records source/reference hashes before external reviews were added. The external-review integration separately records its document scope. Generated report artifacts and live changing forward scoreboards must not be mistaken for immutable source commits.
