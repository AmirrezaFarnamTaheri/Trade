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

After the full local pin, the only application-source change is truthful preflight wording distinguishing the existing native approval implementation from unobserved workspace/host readiness; its seven focused tests pass and all blocking conditions remain unchanged. Additional changes correct the CI dependency profile, move the unchanged optional property oracle out of ordinary developer tests, and make evidence regeneration use verified public source objects. The minimal developer profile passes 23 ordinary liquidity tests with one explicit optional-module skip; the full verification profile passes all 24 liquidity tests and 21 external checks without skips. No financial guard, test assertion, protected threshold, runtime dependency or lockfile was weakened. Check the current PR's checks and the living roadmap Page for the latest provider-reported final-head result; immutable earlier receipts intentionally retain their original pending/failed statuses.

Commits are published incrementally to the existing PR through the authenticated GitHub connector, using exact local/remote tree equality and an expected-head fast-forward lease. `Local-Source-Commit` trailers preserve the relationship when authenticated remote commit metadata changes the commit ID. No force-push, merge, deployed service or financial operation is part of this implementation pass.

### Source amendment and research decisions

The receipt-matching executive PDF is 64,619 bytes. The supplied 89,605-byte PDF contains that complete original plus a 24,986-byte incremental Content Credentials attachment. All eight decoded page streams, layout text and 72 DPI RGB renders agree. The receipt combined the post-augmentation size with the original digest; that narrow inconsistency is now explained. Credential signer trust and the augmentation actor remain unverified. The original archive's 855 members and all 854 payload-manifest records were rechecked successfully.

The RL and external experiments are completed research records with negative or mixed results. Their stopping rules prevent automatic escalation to more elaborate learning or replacement frameworks. Real offline action support, market calibration, prospective efficacy and a justified new decision question would be needed for further research stages. Neither a toy result nor a catalogue entry grants operational or financial readiness.

### Explicit external dependencies

The owner/task selection, actual liabilities/accounts/currencies, permitted data and claim rights, real costs and budget, prospective outcomes, independent authorized review/custody, installed Windows host/operator/venue evidence and financial scope approval remain unknown or blocked. Specialized derivative, DeFi, tax and broader-market semantics require their own product dossiers. The roadmap can stop at useful read-only research or evaluation capability; financial operation is not an inevitable milestone.

The crosswalk deliberately does not mark the broad recommendations fully qualified. It records 71 partial implementations, nine preserved boundaries, nine completed bounded experiments, 18 externally blocked items, 23 conditional deferrals and three explicitly unimplemented broader features: general financial-statement extraction/adjudication (`INV-04`), a full legal-claim/common-dependency registry (`RISK-03`), and a comprehensive model-knowledge/contamination assay (`DATA-08`). These counts are dispositions, not a completion percentage. Their prerequisites and stopping rules remain visible rather than being replaced by synthetic examples or path-existence checks.
