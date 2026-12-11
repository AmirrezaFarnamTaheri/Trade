# Independent review of the thesis lifecycle implementation

Review date: 9 December 2026. Reviewed author code: `5149962df9ab15263bd15738ab88d338749f2f91`. Review worktree: `thesis-lifecycle-review`, branch `rnd/thesis-lifecycle-review-2026-12-09`.

## Result and scope

Four concrete defects were reproduced and repaired in the new lifecycle service and its state projection. The final focused run passed **100 tests**: the lifecycle module's 43 cases plus the existing investment-thesis, evidence-semantics, architecture and import-boundary cases. Configured Ruff and an explicit complexity ceiling of 20 passed. This is independent software review with synthetic fixtures; it does not establish real reviewer identity, source authenticity, custody, a measured monitoring benefit or financial authority.

The review addressed immutable versions, evaluation receipts, terminal transitions, review backlog/capacity, operation retries, native time and read-only queue inspection. The existing evidence and experiment journals were read for integration context. No runtime dependency, lock, CLI, existing journal implementation, financial posting code, protected study or external provider call was changed. The coordinator owns integration and final full-suite/remote validation.

## Confirmed defects and fixes

| Finding | Reproduced behavior | Implemented correction |
| --- | --- | --- |
| Overdue reviews vanished at a terminal transition | An accepted active version became overdue. Retiring or superseding it removed its pending review. With a backlog limit of one, its replacement could admit itself by deleting the old obligation from the projected count. | Projection records the first native time at which each version ceased active monitoring. Deadlines already reached at that transition remain pending until a performed matching review. Deadlines after monitoring ended do not create new obligations. Later retirement of an already superseded version does not move the original boundary. |
| Queue accepted unsupported retention/schema state | A journal missing `retain_event`, or containing an unrelated table, still produced a queue. | The read-only snapshot requires the same table and trigger names as `ExperimentRegistry`, in addition to its version, integrity, content-digest and chain checks. It never invokes the writer constructor. |
| Receipt time refreshed aged evidence | A native evaluation consumed evidence and then took 61 seconds under a 60-second evaluation-age policy. Its later receipt was treated as fresh, and the previously accepted research gate remained eligible. | Freshness is measured from the report's native `consumed_at`. Capacity and the reference gate are projected again at native evaluation completion. The receipt remains a separate immutable recording time. |
| Backward native clocks could commit misleading history | A clock regression during evaluation committed an event dated before the existing history. | Evaluation completion and the final native append receipt may not precede the operation's native cutoff. Violations roll back. Queue/mutation reads also reject backward receipt chronology even when event hashes are valid. Exact retry after an uncommitted clock failure remains recoverable. |

The native-clock tests control the host clock through test substitution, not through accepted request JSON. A caller still cannot submit a report, evaluation time or evidence path in the request object. Native timestamps are local receipts, not independently authenticated trusted timestamps.

## Evidence and validation

Every command receipt was written as `STARTED` before execution, then completed with its exit status, exact command, working directory, `PYTHONPATH`, base head, source-file SHA-256 values, timestamps and log digest. Logs are gzip-compressed without changing their original decompressed bytes. The command harness refuses to overwrite an earlier receipt name.

| Receipt | Observed result |
| --- | --- |
| [before-terminal-and-schema.json](before-terminal-and-schema.json) | Four expected failing regressions before the first fix: two terminal transitions and two unsupported schema cases. |
| [before-overdue-capacity.json](before-overdue-capacity.json) | One expected failure proving replacement admission could erase a pending review. |
| [after-terminal-and-schema.json](after-terminal-and-schema.json) | 39 lifecycle cases passed after the terminal/schema correction. |
| [before-native-clock.json](before-native-clock.json) | Two expected failing clock regressions before the clock correction. The earlier terminal/schema changes were already present; the receipt binds exact source bytes. |
| [after-native-clock.json](after-native-clock.json) | 41 lifecycle cases passed after the clock correction. |
| [final-focused.json](final-focused.json) | 100 passed, zero skipped, exit 0. Includes two additional native append/recovery and saved-history chronology cases. |
| [final-ruff.json](final-ruff.json) | Configured Ruff passed on changed runtime modules, focused tests and the receipt harness. |
| [final-complexity.json](final-complexity.json) | Both lifecycle modules passed C901 with maximum complexity 20. |

The final runtime tests also prove that a supported journal left in DELETE mode retains its bytes and mode after queue inspection, while a committed retirement held in a live WAL is visible. Read-only SQLite may use normal coordination sidecars for a live WAL. The guarantee is no initialization, migration, journal-mode change or data mutation; it is not a claim of zero filesystem coordination artifacts. Immutable snapshot mode is not used for live queues.

Other scoped cases passed: source revision reopens an accepted thesis review; prior review/evaluation identities remain visible; invalidation cannot be accepted as usable research; acknowledgement does not authorize new reliance; terminal unevaluated work remains in the queue; denied registration attempts remain listed; concurrent admission cannot overbook an active slot; stale/expired/unknown inputs fail closed; exact retries do not repeat reviews or spend extra capacity; pre-commit interruption rolls back; historical queue snapshots are repeatable; and digest/chain tampering is rejected. These tests exercise this implementation's finite contracts and do not constitute a repository-wide audit.

## Remaining acceptance and recovery

Original INV-11 acceptance remains qualified. The software now provides traceable local monitoring and review obligations, but actual materiality, owner mandates, source/holder-right authenticity, reviewer identity and capacity are declarations. Prospective false/missed alerts, response times, reviewer burden, and monitoring utility remain unmeasured. A queue is saved-journal inspection; proposed new reliance requires a fresh native evaluation. No order, notification, funding or promotion authority is granted.

If interrupted, read [checkpoint.json](checkpoint.json) and the receipt named by `last_command`. Preserve every existing receipt and original author example. A `STARTED` receipt with no completion is unfinished evidence, not a pass. Inspect the process/worktree and resume with a new receipt name; do not rewrite the earlier record. Before integration, inspect the committed delta with `git diff --check BASE HEAD`; a clean-worktree `git diff --check` alone does not validate a committed patch.

## Committed patch verification

The source/fix commit is `347b413606951f6181afede3e0b4f0bc9b1db96f`. The [commit proof](commit-proof.json) compares its two runtime modules and focused test file against the exact SHA-256 values captured by the passing final test run; all three match. [committed-delta-check.json](committed-delta-check.json) records exit 0 for the actual committed range `5149962df9ab15263bd15738ab88d338749f2f91..347b4136`. The subsequent closeout only appends this proof/receipt and updates the independent review checkpoint; no runtime or assertion changes followed validation.
