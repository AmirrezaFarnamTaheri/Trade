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

At start, PR #114 is open and unmerged. Validate run `48171732937` failed four jobs: secret scanning, Windows key-file ownership contracts, and the same tracked/ignored publication artifact in Python and kernel suites. These are the first repair targets. Prior local passing receipts do not substitute for CI on the updated head.

See `progress.json` for the machine-readable tracker and each worker's report for exact acceptance evidence and remaining limits.
