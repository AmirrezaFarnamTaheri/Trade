# Independent workspace activity integration review

## Corrected status

**All 13 final independent cases pass in 10.86 seconds**: the original 12
readback assertions and one new normal-completion control. Author corrections
`85db74ba8bb3472ea06c79c9d6cabfccec2b2c8c` and
`dccc830ba1b94bb3b482c29e9d794148dc32a190` were independently applied as
`980246c` and `1ccb9cd`. `corrected-witnesses.log` retains the final result.

The portfolio correction validates the request identity and scope against the
canonical opening and compares the complete saved source account projection,
including its original clocks. The controller correction verifies result and
parent scope, all native completion references, the prepared operation and
canonical native registration. Non-completed receipts cannot hide a native
operation or claim completion references. The workspace retains its additional
full-account-history ancestry check.

No original readback assertion was changed. The new controller append helper
also rejects foreign scope before storage. Therefore the original rerun
stopped at that stronger guard in two malicious-record fixtures; ten tests
passed (`early-admission-correction.log`). Those two fixtures now append the
same correctly hashed adverse records through the underlying native
`ExperimentRegistry.append`, so the unchanged assertions still exercise saved
readback rather than only testing the new helper guard. Import formatting and
the equivalent `datetime.UTC` spelling were also cleaned up. The correction
receipt records the assertion comparison against baseline commit `9c1ca2c`.

The additional control creates a normal no-action native completion and
confirms that the workspace displays its exact native request, state,
revision and status without appending events or inferring process liveness.
This guards against satisfying the adverse tests by refusing every completed
receipt. All work used disposable local synthetic journals; no network or
connected account operation was performed.

## Baseline status

Review source: `261945ea2eea460161957340b43f95e64a6ca126`. The independent
witnesses produced **9 failures and 3 passes in 9.36 seconds**. All nine
failures are semantic receipt validation failures (`DID NOT RAISE ValueError`),
not fixture setup failures. The implementation author was notified before any
source correction. No implementation files were edited by the reviewer.

The witnesses declare their own opening, controller plan, producer input and
review request; they import no author test fixture. They use the actual native
account, evidence, controller and review journals. The adverse receipts are
appended through the immutable registry with correctly computed identities.
No SQLite retention trigger is disabled and no stored record is edited.
Consequently these are readback integrity tests for semantically wrong
receipts; they do not establish that the normal validated write APIs accept
the same malformed request.

The reviewer authored the underlying holdings review service in an earlier
slice. This review is independent of the new workspace integration author;
the review-service readback finding below is also a self-review finding.

## Confirmed findings

### Completed controller receipts do not fully bind the native operation

`controller_activity` calls `result_summary`, then verifies the native state ID
and native report hash only if a `native_state_id` is present. The workspace
accepts all four of these cases:

| Witness | Actual native record | Incorrect saved/displayed value |
| --- | --- | --- |
| Native request identity | The exact generated controller request | An unrelated operation ID |
| Native revision | Revision 2 | Revision 99 |
| Native status | `NO_ACTION` | `SIMULATED` |
| Missing native identity | No committed native operation for this cycle | `COMPLETED` without native reference fields |

The first three witnesses execute an ordinary no-action native decision and
interpose only at controller receipt publication. Thus the canonical state
remains correct while the workspace misstates its receipt. Completed results
need a complete native reference and exact agreement with every displayed
native operation field. A non-completed result carrying native references
also needs explicit schema treatment.

### Result scope is not bound to the controller cycle

Two cases append a refusal result below a valid local cycle but give the
result a foreign `controller_id` or `account_id`. The workspace accepts both.
`child` filters family, record type, store and SQL parent, while `read_record`
validates the hash and store. Neither compares the result's controller/account
scope with the cycle/plan. The saved scope fields must agree with their
canonical parent, independently of having a valid content hash.

### Review request scope is not revalidated on saved readback

Three cases append a new review receipt with a foreign owner, mandate or
account in its request. They preserve the actual local account source,
record-level account ID and report hash, and recompute the request identity.
The workspace accepts all three because `_response` verifies the canonical
state and selected report source fields but not the request scope or request
identity. The saved request, source account projection and immutable opening
must agree. This underlying review readback omission also affects exact
request recovery and should be corrected at the shared boundary.

## Positive independent witnesses

The newest four controller plans are shown in exact descending insertion
order; the omission flag is true for a fifth/sixth plan. Plans for another
account or another store do not appear. A foreign workspace owner is refused.

A genuinely unresolved acquired cycle appears as `PENDING_RECOVERY`, retains
its original cycle/input IDs, and makes no process-liveness assertion.
Reading it does not start execution, append a journal event or alter the
canonical account response.

An eight-day-old review remains a saved projection even when it still refers
to the current financial revision. Its scope explicitly denies a current
evidence assessment; sources are not reread, review work is not marked
performed, and exact gross exposure is retained as `1/3` (two BTC at synthetic
bid 50 plus 200 USDT). A zero-capacity route keeps the event waiting. The
summary excludes source observations and embedded financial journal payloads,
is under 8,000 JSON characters in this witness, and changes no native events.

## Bounds and UI source inspection

The query deliberately shows four recent plans plus a fifth-row omission
sentinel. Cycles use their native bounded history; review items use their
native bounded request and are projected without source payloads. The UI
escapes controller/event/route identifiers and serialized detail values before
inserting markup. English and Persian copy describe saved reviews and
recorded controller receipts, with an explicit statement that a receipt does
not prove process liveness. No financial allocation or completed review claim
is introduced by these labels.

An older plan can be omitted from this bounded display even if it has an
unresolved cycle. The omission warning does not claim that all pending work
has been enumerated. The full controller reader remains necessary for older
plan history. This is a declared display bound, not a pass/fail witness for
global process discovery.

## Reproduction

Run from the review worktree:

```bash
PYTHONPATH=/workspace/scratch/ccc213fb78bf/Trade-workspace-activity-review/gym-core/src \
TMPDIR=/workspace/scratch/ccc213fb78bf/test-tmp \
/workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q \
docs/research/2026-12-10-continuation-next/workers/workspace-activity-independent-review/witnesses.py --tb=short
```

`baseline-witnesses.log` retains the exact original failure receipt. These
finite readback witnesses do
not qualify a trading strategy, authenticate an external owner, verify source
authenticity or confer funded authority.
