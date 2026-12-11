# TradingGYM current CI and review receipt

## Live checkpoint, 9 December 2026

Read-only GitHub connector inspection confirmed both PR heads are unchanged from the inherited checkpoint.

| PR | Exact head | State | Validation |
|---|---|---|---|
| [114](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114) | ce898683bb47588738cfdf31ad31dddbf11c030b | Open, not draft, mergeable, unmerged | [Validate 48363363449](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48363363449): SUCCESS; 10 successful jobs, two skipped |
| [123](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123) | 455ad4f84d5a47fc77138e5ecb432946f76b15a2 | Open, draft, mergeable, unmerged | [Validate 48363911599](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48363911599): SUCCESS; 10 successful jobs, two skipped |

PR114 base: master at 3459570ee606ccaf9a794bd7588503891012242f. PR123 base: research/complete-investigation-2026-12-08 at ce898683bb47588738cfdf31ad31dddbf11c030b.

The successful jobs on each head are Python (including tests with coverage, coverage report, Chrome synthetic UI smoke with axe), Linux Rust, Windows Rust, full Python suite using the Rust kernel, Windows Edge UI smoke, critical-cohort mutation gate, secrets/dependency audit, SBOM, Linux synthetic-ledger encryption, and independent Windows restore/decryption. The skipped jobs are the weekly extended mutation assessment and disposable Windows SCM/access-control integration. A skipped installed-host integration does not establish installed-host qualification.

The [traceability reproduction 48363363491](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48363363491) also completed SUCCESS on PR114's exact current head.

## Review state

Both PRs returned zero inline review threads. PR123 returned zero review submissions. PR114 has one Graphify COMMENTED review, explicitly stopped early at bab3ffb: 75 of 174 changed source files inspected, 99 not inspected, plus 1150 non-source files omitted. Its safe-to-merge badge is not complete semantic review or approval of either current head. No actionable inline review comments were present in the returned lists.

No remote mutation, merge, CI rerun or deployment was performed by this review worker.

## Hosted logs and exact source identities

Run metadata confirms the exact PR heads above. Run 48363363449 completed at 2026-12-09T17:44:02Z; run 48363911599 completed at 2026-12-09T17:43:25Z. Both are pull_request attempt 1 runs. Fresh decoded job logs establish:

| Head | Default Python profile | Rust-kernel Python profile | Domain coverage | Active-package coverage | Designated forward coverage |
|---|---|---|---|---|---|
| PR114 ce898683 | 3,989 passed; 29 skipped; 35 subtests passed; 3 warnings | 4,007 passed; 11 skipped; 35 subtests passed; 3 warnings | 94.02% (14,754 lines, 883 missed) | 89% displayed (47,723 lines, 5,321 missed) | 73% displayed |
| PR123 455ad4f8 | 4,060 passed; 29 skipped; 35 subtests passed; 3 warnings | 4,078 passed; 11 skipped; 35 subtests passed; 3 warnings | 94.00% (14,781 lines, 887 missed) | 89% displayed (47,831 lines, 5,321 missed) | 73% displayed |

These are overlapping profiles, not additive unique-test totals. The 18-test difference between default and native profiles explains why the historical local profile counts must not be blindly copied to hosted default results. No test failures or errors occurred. The configured coverage floors remain domain 93%, active-package 86%, forward 50%.

Job log IDs: PR114 default 148515855936 and native 148515856378; PR123 default 148517802275 and native 148517802660. Structured observations and exact log summary lines are retained in ci-review-receipt.json beside this report.

Current-head check-run API reads show no failures or pending checks. PR114's separate CodeRabbit check was skipped with reason “manual review required for this OSS repository”; the successful 10-job Validate count excludes that third-party review check and the independent traceability workflow. Combined commit-status endpoints returned no legacy status entries on either head. This does not substitute for checking repository merge rules.

## Concrete remaining gates

No current CI failure or actionable inline review thread is left to repair at these heads. Full independent semantic review remains a distinct requirement, because the sole historical Graphify review explicitly stopped early, PR123 has no submitted reviews, and CodeRabbit did not run. Draft-to-ready and merge decisions belong to the coordinating agent under the current user authorization. No remote mutation, merge, CI rerun or deployment was performed by this worker.
