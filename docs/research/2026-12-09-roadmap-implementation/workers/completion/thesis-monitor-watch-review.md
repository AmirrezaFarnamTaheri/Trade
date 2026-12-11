# Independent thesis monitor watch review

## Final pinned follow-up

Independently reviewed commits `6bac28555bc2a5abaf2a99e193f667971a33552a` and `0e5e65f9797a10d86d648e265aac75c14fafd18a` in the clean Trade-monitor-watch worktree. The final module SHA-256 is `3c65c61e26d4ec5a9ea128a90f6664c1ee63baccfee3e6b632be7a587206b2c8`; the test-file SHA-256 is `38ad519ea971882866f9a4bb2c3d1b233a9d3eb60fb6b247d8bcd5ac6bb691d7`.

Executed the pinned watch suite independently with that worktree's `gym-core/src` on PYTHONPATH: **30 passed in 0.31 seconds**. This supersedes the earlier watch-only count below; the overlapping runs are not additive. No blocking defect remains in the reviewed service-level scope.

The after-history heartbeat check is present and its regression proves a fault during preflight cannot start a tick. The follow-up commit explicitly switches to the HEARTBEAT phase after successful delivery, then checks the owner error. A heartbeat failure during a committed tick now returns TICK_FAILED / exit 2 while retaining the exact last tick, one delivered report, and known committed count. It no longer incorrectly labels successful delivery as failed. Wait slices remain at most five seconds, and all heartbeat regressions release the OS owner lock. Explicit research-reference eligibility remains false; Python 3.11 Windows reparse attributes are checked as well as symlinks.

This receipt covers the committed monitor service and its 30 tests. It does not certify later root CLI integration, hosted Windows behavior, every filesystem race, external notification delivery, or an installed long-running service. No code was changed by this reviewer.

## Earlier incremental review

Inspected the new uncommitted gym-core/src/gym/services/thesis_monitor_watch.py and gym-core/tests/test_thesis_monitor_watch.py in the Trade-monitor-watch worktree, plus the existing ProcessOwner implementation and lifecycle tick contracts. No source was changed by this reviewer.

## Result

No blocking defect found in the inspected committed-result recovery, local delivery and ownership scope. Initially executed the watch suite: 27 tests passed. The implementing worker then added heartbeat-failure checks before native preflight and during waits split into at most five-second slices. Independently reviewed that delta and executed the updated watch suite plus the six existing workbench lifecycle tests: 34 passed (28 watch, six existing workbench). Returned tick results are retained before any wait or heartbeat failure. The added regression verifies the first committed report survives a heartbeat failure, no later tick occurs, and the OS owner lock is released.

CLI watch wiring was not present at this inspection. The six existing workbench tests do not establish new watch CLI behavior. A further small hardening suggestion was sent to the implementer: recheck the owner error after the potentially lengthy history preflight read immediately before starting the next native tick.

## Semantics checked

- The experiment registry remains the source of truth. Reports are deterministic projections of committed evaluation events; the watcher does not create another decision journal or financial state.
- After a native tick returns, its exact result is retained before delivery begins. Delivery, directory synchronization or staging cleanup failures cannot roll back the committed evaluation. The next invocation delivers prior history before creating new evaluations.
- A lost return after a possible tick commit is explicitly marked interrupted_tick_may_have_committed, without inventing an evaluation receipt. Restart reads committed history to recover the event.
- Startup failure while validating or delivering an existing damaged report stops before new ticks. Existing report identities cannot be overwritten with changed bytes. Exclusive hard-link publication permits identical concurrent projections while refusing conflicting content.
- The existing OS lock serializes this policy/store workload. Its 79-character owner key fits ProcessOwner's limit. Native tick transactions remain responsible for races with separate direct tick callers; each delivery read uses a coherent SQLite snapshot.
- Journal capacity exhaustion with due work terminates the runner with a distinct result; read and report byte limits fail explicitly. Path checks reject symlinks/junctions, and report reads verify regular-file identity after opening.
- Local file delivery, stopped process state and declared ownership remain distinct from an installed service, external notification delivery, authenticated review or financial authority.

## Deliberate limitations

Report verifications count repeated checks across cycles, not unique delivered events. Each cycle rereads native history and validates existing reports; the configured journal/byte limits bound this work. Continuous mode is explicit max_cycles:null and depends on a running host. ProcessOwner heartbeat, existing native registry validation and filesystem race boundaries were inspected but not subjected to a complete operating-system security audit. Future CLI integration and later implementation edits need their own final combined validation.
