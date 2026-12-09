# TradingGYM roadmap implementation

## Mandate and baseline

The owner requested: “Execute/Implement the roadmap completely. Keep updating pr and commiting gradually.” Work continues on PR [#114](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114), branch `research/complete-investigation-2026-12-08`.

The implementation baseline is `8f66cfeb0b6f6840718a6f274c2640f9177a9714`, with master at `3459570ee606ccaf9a794bd7588503891012242f`. The live roadmap is [the R&D Page](https://chatgpt.com/space/page_67bc1f5a5fd4819187ec824310d74f26); `roadmap-source.md` preserves its initial complete text. Source research is under `../2026-12-08-complete-investigation/` and remains historical evidence, not current validation.

## Execution order

1. W01: repair publication/CI failures, preserve security invariants, review exact changes, and qualify the updated branch.
2. W02/W03: close demonstrated financial and evidence-contract defects; consolidate only where active consumers and semantics are verified.
3. W04–W08: implement the allowed research/paper workflow and validation tooling; retain unknown owner facts and prospective evidence as explicit external dependencies.
4. W09/W10: implement bounded reproducible challengers and external-method comparisons under frozen protocols, preserving negative results.
5. W11/W12: prepare executable qualification and authority checks; an actual Windows host, account rights, funding, operator facts and owner decisions cannot be synthesized from source code.

Implementation, local validation, independent review, remote CI, merge, installed-host qualification and financial authority are separate statuses. No financial operation, merge or deployment is implied by implementing the research roadmap. Protected evaluation cohorts and the 8 February 2027 checkpoint remain governed by their existing protocols.

## Recovery protocol

- Every worker owns a separate Git worktree and a disjoint file scope. Read existing source and tests before editing; preserve unrelated changes.
- Before implementation, create `workers/<worker>/checkpoint.json` with the baseline SHA, intended files, acceptance conditions and exact next action. Update it after each meaningful result, failure, commit and handoff.
- Record commands, exit codes, test counts and limitations in a concise `report.md`; preserve raw decisive failures in redacted artifacts when useful. Never copy secrets or private account data into reports.
- Commit coherent, tested increments. The coordinator reviews and cherry-picks worker commits, then publishes them on the PR branch with a normal fast-forward push. Never force-push over concurrent work.
- A checkpoint must distinguish `IN_PROGRESS`, `CHECKPOINTED`, `BLOCKED`, `FAILED`, `REVIEW_PENDING`, `ACCEPTED_SCOPED`, `SUPERSEDED`, `REJECTED` and `DEFERRED`. A partial test pass is not workstream completion.
- A resumer reads this file, `progress.json`, the latest worker checkpoints, Git status/log and the current remote PR head. Verify artifact hashes and branch ancestry, then resume the recorded next action. Do not overwrite failed experiments, close external gates by assumption, or rerun already sufficient tests without a concrete reason.

## Current evidence

The implementation provides executable research workflows, financial-contract repairs and recoverable investigation records. It does not close the owner, rights, prospective, installed-host or authority gates by assumption. [progress.json](progress.json) is the current machine-readable tracker; individual worker checkpoints are retained historical observations, including failures and unfinished attempts.

| Work delivered | Evidence and usage |
|---|---|
| Exact fill validation, canonical posting construction, immutable unsupported-fill quarantine and preserved reconciliation holds | [Financial contracts and liquidity report](workers/financial-contracts/report.md), [independent finance/evidence review](workers/independent-review/report.md) |
| Source-scoped revisions, conflict quarantine, receipt/public-information clocks, current per-use rights and scaled evidence consumers | [Evidence and thesis report](workers/evidence-vertical/report.md); documented compatibility behavior and remaining authenticity/entitlement limits |
| Bounded offline XBRL selection, exact statement reconciliation and auditable proposed/disputed/accepted adjustments | [Statement implementation](workers/financial-statements/report.md), [independent review](workers/financial-statements/independent-review/report.md); primary SEC bytes and a separately identified excerpt retain exact source provenance without accounting approval |
| Versioned claim/issuer/custodian/dependency graphs and combined-failure exposure without repeated-path double counting | [Claim dependency report](workers/claim-dependencies/report.md); existing financial/evidence journals remain the source of balances and facts; legal approval and ownership adjudication stay unknown |
| Model/provider knowledge clocks, immutable paired protocols and forecasts, native receipts, complete attempt census and limited contamination probes | [Model provenance](workers/model-provenance/report.md); historical cleanliness and prospective benefit remain unproven, including after a declaration-level check passes |
| Eight-clock owner/mandate/purpose context in existing forecast/target paths and exact capability proposal review | [Timing/capability implementation](workers/temporal-capabilities/report.md), [independent review](workers/temporal-capabilities/independent-review.md); UTC elapsed time, pre-mutation source checks and complete currency/asset scales; every effect/financial permission output remains false |
| Source-backed synthetic thesis scenarios, dated liquidity scenarios, paired task-value calculation and bounded RL command interface | [Workbench guide and runnable examples](workbench.md), [owner task cards](task-cards.json) |
| Atomic research checkpoints with artifact snapshots, CAS, interruption recovery, exact typed protocol identity and retained command outcomes | [Recovery report](workers/recovery-evaluation/report.md), [independent reconstruction](workers/independent-rl-recovery/report.md), coordinator exports under `workers/coordinator/` |
| Correct registered-attempt census without discarding orphan, repeated or negative observations | [Trial census report](workers/trial-census/report.md) |
| Frozen RL0/RL1 liquidation study with exact DP oracle, matched-observation controls, simple baselines, halts, partial fills and explicit hypothetical debt diagnostics | [Registered RL study](workers/rl-challenger/report.md); all nine fits, 640 independent path units and 8,960 policy/path observations retained; no adoption on negative/mixed evidence |
| Fifteen pinned external candidates and a bounded solver comparison | [External assessment](workers/external-innovation/report.md); 15/17 frozen checks pass and two weight-tolerance checks fail, so runtime replacement is not justified |
| Twelve architecture decisions and all thirteen study-to-regression mappings | [Architecture decisions](architecture-decisions.md), [research-to-test map](research-to-test-map.md) |
| Individual dispositions for all 133 recommendations and 28 target capabilities | [Complete traceability crosswalk](workers/qualification-traceability/recommendation-traceability.md); each row preserves its delivered scope, original acceptance reference and remaining gate |
| Native host/authority qualification dossier with exact existing scripts and explicit missing evidence | [Host dossier](workers/host-authority/dossier.md), [unobserved evidence template](workers/host-authority/evidence-template.json) |
| Corrected source-file identity reconciliation | [Source-integrity amendment](workers/source-integrity/report.md); original PDF and archive recovered and verified without rewriting historical receipts |

### Validation and publication

At the original baseline, Validate run `48171732937` failed four jobs. The first implementation tranche repaired the secret-scan/publication findings, tracked-ignore conflict and Windows key-file ownership contracts. On published head `6271daa0acaf99051b8069613b89395afc9a01fc`, Python tests/coverage, the native-kernel suite, Windows Edge, security/dependency audits, Rust Linux/Windows, critical mutation, SBOM and cross-runner encrypted restore passed. The overall run failed at the Chrome accessibility harness because a page reload discarded the injected audit library. The fix and original failure are preserved in the independent review package; qualification requires the subsequent final-head CI receipt.

Local full-suite validation is pinned separately from ongoing documentation so edits cannot change the code under test. Both default and Rust-kernel profiles passed **3,369 main tests plus 35 subtests**, with 11 Windows-only skips and zero failures per profile. Coverage passed unchanged floors: domain 93.9132%, entire active package 88.5365%, designated forward modules 72.9133%. The [full validation report](workers/full-validation/report.md) identifies exact source tree, interpreter/native environment, commands, logs and count basis. These are overlapping runs, not twice as many distinct tests. A skipped Windows SCM or installed-host test stays open.

Hosted run 48187019224 subsequently exposed a kernel-job environment mismatch: its `dev + research` install omitted the existing Hypothesis verification dependency, so collection stopped before tests ran. The workflow now installs the same locked verification group as the default job. A clean environment reproduced the failure; the repaired profile passed 45 liquidity/property and external-conformance tests without skips. The [before/after receipt](workers/kernel-ci-profile/report.md) preserves the failure and the narrow validation. Final-head hosted execution is authoritative; it is not inferred from that local repair.

The first fully green published checkpoint is `38698d7e7e9573a06d9c620e3438286bfd99b284`: [Validate run 48190352934](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48190352934) passed all ten applicable jobs, with two scheduled-only skips. Its hosted default Python result is 3,351 main tests plus 35 subtests and 29 skips; the native-kernel profile is 3,369 plus 35 subtests and 11 skips. The different skip counts reflect the installed native kernel and Windows-only cases, not a lowered test gate.

The continuation adds statement, claim, model-provenance, timing and capability contracts beyond that earlier source. The combined focused suite at local `ef9a3c50` passes **582 tests**; [the coordinator receipt](workers/coordinator/continuation-validation/combined-focused.json) records the exact invocation. Independent reviews retained and repaired decimal exponent/accumulation defects, direct typed daylight-saving/causality defects, monetary-unit mismatches and model input/outcome reuse. A coordinator collection error named a nonexistent review-test file; its zero-test failure is preserved before the corrected successful invocation. Three original temporal failure logs are gzip archives with verified lossless decompression because raw pytest whitespace failed the integrated diff check. These focused results require a new full combined-source validation and hosted run; the thesis lifecycle/review queue is still in progress at this checkpoint.

No financial guard, test assertion, protected threshold, runtime dependency or lockfile was weakened. Check the current PR's checks and the living roadmap Page for later provider-reported results; immutable earlier receipts intentionally retain their original pending/failed statuses.

Commits are published incrementally to the existing PR through the authenticated GitHub connector, using exact local/remote tree equality and an expected-head fast-forward lease. `Local-Source-Commit` trailers preserve the relationship when authenticated remote commit metadata changes the commit ID. No force-push, merge, deployed service or financial operation is part of this implementation pass.

### Source amendment and research decisions

The receipt-matching executive PDF is 64,619 bytes. The supplied 89,605-byte PDF contains that complete original plus a 24,986-byte incremental Content Credentials attachment. All eight decoded page streams, layout text and 72 DPI RGB renders agree. The receipt combined the post-augmentation size with the original digest; that narrow inconsistency is now explained. Credential signer trust and the augmentation actor remain unverified. The original archive's 855 members and all 854 payload-manifest records were rechecked successfully.

The RL and external experiments are completed research records with negative or mixed results. Their stopping rules prevent automatic escalation to more elaborate learning or replacement frameworks. Real offline action support, market calibration, prospective efficacy and a justified new decision question would be needed for further research stages. Neither a toy result nor a catalogue entry grants operational or financial readiness.

### Explicit external dependencies

The owner/task selection, actual liabilities/accounts/currencies, permitted data and claim rights, real costs and budget, prospective outcomes, independent authorized review/custody, installed Windows host/operator/venue evidence and financial scope approval remain unknown or blocked. Specialized derivative, DeFi, tax and broader-market semantics require their own product dossiers. The roadmap can stop at useful read-only research or evaluation capability; financial operation is not an inevitable milestone.

The crosswalk deliberately does not mark broad recommendations fully qualified. The former unimplemented rows (INV-04, RISK-03, DATA-08) now describe their bounded implementations, with original acceptance conditions retained. The append-only thesis lifecycle and review queue (INV-11), lifecycle CLI and caller-independent arithmetic are published; continuous delivery, broader product/market coverage and calibrated prioritization remain open.

### Public-source recovery and refreshed traceability — 9 December 2026

The exact previously recorded validated local tree `35b04398939b7f97e7a62c31b44edc21efc7225c` was recovered from retained Git objects and published at [272aeff297256](https://github.com/AmirrezaFarnamTaheri/Trade/commit/272aeff297256138195ae89772679a202967df73). The original local commit objects were unavailable; the recovery preserves the exact tree, not their metadata. Nine source/test changes and 21 retained evidence/documentation changes were recovered without deletions. The reported historical local full-profile outcomes remain source-pinned, but the missing later raw local full-validation and continuation-export receipts must not be reconstructed from their summaries.

The [updated crosswalk](workers/qualification-traceability/recommendation-traceability.md) covers 133 recommendations and 28 capabilities with 143 pinned evidence paths. [Hosted regeneration](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48362567449) produced identical SHA-256 results on two invocations. The committed-output drift gate subsequently passed in [run 48362844539](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48362844539). See [public refresh receipt](workers/qualification-traceability/public-refresh-receipt.json). Counts are 74 PARTIAL, 23 DEFERRED, 18 BLOCKED, nine EXPERIMENT and nine BOUNDARY; capabilities are 25 PARTIAL, two BLOCKED and one EXPERIMENT. No original acceptance condition is declared fulfilled.

The [stacked audit PR #123](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123) separately corrects liquidity/claim/market clocks, journal integrity, statistics and native empty-key fencing; its earlier exact head passed all ten applicable Validate jobs in [run 48320828618](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48320828618), with two scheduled-only skips. Its combined recovered-source head requires fresh CI. The original final continuation export with external anchor `f37f21b54f80a126f3af8db009e4819220f3844ea55812114fc4b5b5a27022a3` remains unavailable; earlier recovery exports are not interchangeable. No PR was merged, no authority was granted, and the negative RL and external replacement decisions are retained.

The next acceptance boundaries are the exact latest-head hosted checks, independent semantic review, bounded continuous thesis orchestration, broader product/instrument contracts and the actual owner, rights, prospective and installed-host evidence. Conditional research studies are not automatically authorized or qualified by software tests.
