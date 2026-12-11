# Continuous local thesis monitoring and report recovery

## Implemented scope

The monitor watch serially invokes the existing native thesis-monitor tick and writes immutable local evaluation reports to an explicitly selected directory. It supports a bounded cycle count or an explicitly requested continuous process. It recovers previously committed evaluations before starting new ticks, so interruption or a delivery failure cannot erase a committed evaluation or require another evaluation just to recover its report.

The existing experiment journal remains the source of truth. This change adds no database, native event type, order path, review approval, financial authority, or external message delivery. The report directory is a reproducible projection of committed `EVALUATION` records. A report file does not establish that a person received or reviewed it.

## Invocation

The callable is `run_thesis_monitor(root, request, *, delivery_root, evidence_root=None, store="demo", wait=None)`. The optional `wait` callable is a test sleeper; it cannot supply a native evaluation clock. The coordinator integrates it into the workbench CLI:

```text
gymctl workbench thesis-monitor-watch ROOT REQUEST --delivery-root REPORT_DIRECTORY --evidence-root EVIDENCE_ROOT --store demo
```

The strict JSON request contains exactly these fields:

```json
{
  "schema": "tradinggym-thesis-monitor-watch/1",
  "policy_id": "<existing native policy event ID: 64 lowercase hex characters>",
  "max_evaluations": 8,
  "interval_seconds": 60,
  "max_cycles": 10
}
```

`max_evaluations` is an integer from 1 through 32. `interval_seconds` is an integer from 1 through 3,600, measured between completed cycle attempts. `max_cycles` is an integer from 1 through 10,000, or explicit JSON `null` to continue until interrupted or an operational failure. Booleans are not integer budgets. A caller-supplied clock or JSON path is rejected. Paths remain explicit function or CLI arguments.

The policy and admitted thesis versions must already exist in the native experiment journal. Missing journals are not initialized by the watch. Missing evidence retains the existing native abstention behavior. No service is installed or started separately by this implementation.

## Ownership and truthful process observations

The watch reuses `ProcessOwner`, with one OS lock per policy and store. Another watch cannot take ownership of the same workload. Its existing heartbeat supports local process inspection; a heartbeat is not evidence that evaluations or delivery succeeded. The result separately records completed cycles, the last returned native tick and the last completed delivery pass.

Known heartbeat failure stops the watch before another tick. Waits are sliced into at most five-second intervals so a heartbeat fault or operator interruption is observed without waiting for the whole configured interval. Native ticks remain serial and retain their existing transaction, capacity, native-clock and consumed-evidence freshness checks. An evaluation already in progress is not retroactively described as rolled back if its commit succeeded.

## Delivery and recovery

Each filename contains the store, policy event ID and evaluation event ID. The UTF-8 JSON content is deterministic, including the complete immutable native event; generated delivery timestamps are excluded from that identity. Existing files are read with a byte bound and accepted only when their bytes exactly match the projection. Different, damaged, oversized or symlinked files are rejected and preserved.

New files are written and fsynced in the selected directory, then published with an exclusive hard link. A concurrent report cannot be overwritten. POSIX directory metadata is also fsynced. The Windows standard-library path retains fsynced file content and exclusive publication; this is not an installed-host power-loss qualification.

Startup verifies and recovers every evaluation for the selected policy in the supported native history. After each tick, delivery runs again. A delivery or temporary-file cleanup failure retains the returned native tick, its committed evaluation count and the failing event ID. A later invocation recovers committed evaluations using the same report identities. If interruption happens after a native commit but before the tick returns, the result records `interrupted_tick_may_have_committed: true`; startup recovery reads the actual journal rather than assuming rollback.

Paths reject parent traversal, symlinks and Windows reparse points, including ancestor directories and the process-owner directory. Reports are limited to 2 MiB each; the selected store's lifecycle history is limited to 64 MiB per delivery snapshot, within the existing 10,000-record lifecycle boundary. These are explicit supported bounds, not an automatic archival or rotation policy. A damaged report must be inspected and preserved elsewhere before its native projection is regenerated; the watch never silently replaces conflicting evidence.

## Exit outcomes

| State | Exit code | Meaning |
|---|---:|---|
| `COMPLETED` | 0 | The requested bounded cycle count completed. Inspect the last tick's deferred count; this does not assert an empty queue. |
| `STOPPED` | 130 | The local invocation was interrupted. Returned commits remain recorded; an interrupted tick with no returned result may have committed. |
| `TICK_FAILED` | 2 | Ownership, native preflight, tick execution or heartbeat failed. Previously returned commits remain in the result. |
| `DELIVERY_FAILED` | 3 | Report creation, verification or cleanup failed. The native journal remains authoritative. |
| `CAPACITY_EXHAUSTED` | 4 | Native journal capacity is zero and due work remains deferred. The watch stops instead of treating zero processed work as health. |

Invalid configuration and initial unsupported journal/path conditions raise their existing validation or I/O errors; the workbench CLI reports those with a nonzero exit. `report_verifications` counts repeated checks, not unique evaluations. `startup_reports_recovered` counts newly written projections recovered before the first tick of this invocation.

## Validation and remaining qualification

The new watch tests and existing lifecycle, lifecycle CLI and process-owner suites passed together: **93 tests**. The 30 watch cases exercise serial cadence, exact report reuse, startup recovery, post-commit delivery failure, failure during temporary cleanup after publication, lost tick return after commit, interrupted delivery, explicit continuous-mode shutdown, heartbeat failure while waiting, during preflight and during a committed tick, exhausted journal capacity, damaged/oversized report refusal, directory and report links, missing journals, destination faults, bounded history, exclusive ownership and strict request budgets. A regression first reproduced heartbeat failure being mislabeled as delivery failure after successful publication; the explicit post-delivery heartbeat check corrected it while retaining both commits. Ruff and the repository's per-function complexity ceiling of 20 passed.

The adjacent [bounded example receipt](thesis-monitor-watch-example.json) records two cycles against synthetic documentary inputs using actual native clocks and a real one-second wait. Both evaluations produced immutable local reports. The receipt includes input declarations, returned results, full report projections and hashes, and the exact implementation file hash. It is local synthetic execution evidence, not proof of an installed continuous service, real source authenticity, human notification, economic materiality or investment performance.

The remaining external qualification includes operating this software on the intended host, actual source rights and authenticity, portfolio-consequence prioritization, measured review usefulness and any separately authorized human delivery channel. Existing negative research decisions and all financial/promotion boundaries remain unchanged.
