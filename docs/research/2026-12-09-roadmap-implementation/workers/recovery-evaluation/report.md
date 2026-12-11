# W08 recoverable delegated investigation checkpoints

## Implementation and scope

`gym.services.investigation_checkpoint` adds an investigation-evidence store alongside the existing ExperimentRegistry and TrialLedger. It does not duplicate their trading, paper execution, research selection or protected-cohort semantics. It does not execute recorded commands, contact services, access credentials, or grant financial authority.

Every write uses a SQLite `BEGIN IMMEDIATE` transaction with `synchronous=FULL` and the single-file DELETE journal mode. The frozen charter, checkpoint chain and content-addressed artifact BLOBs have immutable update/delete triggers. A checkpoint and all its artifact bytes become visible together. The complete chain, request identities and referenced snapshots are verified before every read or append; a missing charter, mismatched digest, missing snapshot or disabled retention guard blocks operation. Reinitialization never repairs corrupt history silently.

Requests use an expected previous hash for compare-and-swap and a caller-supplied idempotency ID. An identical retry returns its original record plus the current head even if later checkpoints exist or working artifacts were subsequently changed. Conflicting reuse is refused. Frozen protocol comparison uses canonical JSON identity, preserving the difference between `false`, `0` and `0.0`.

Command attempts are registered as STARTED before terminal PASSED/FAILED/ABORTED observations; command identity cannot change and terminal results cannot be replaced. Resume lists unfinished attempts and leaves process liveness UNKNOWN. Historic failures remain visible when later work succeeds.

Implementation, tests, review, CI, host and authority each have a separate status. ACCEPTED_SCOPED requires implementation/tests/review PASSED, at least one snapshotted evidence artifact and no unfinished attempts at that checkpoint. These are **reported qualifications**, not independent identity, review or authority verification. All service receipts explicitly keep funded authority and independent custody false. A later new attempt does not rewrite a previous scoped acceptance.

## Public API for CLI integration

```python
from gym.services import investigation_checkpoint as investigations

first = investigations.start(root, charter)
written = investigations.checkpoint(root, request, artifact_root=source_directory)
state = investigations.resume(root, expected_baseline_sha=baseline_commit,
                              expected_head_sha256=external_head_anchor)
receipt = investigations.export(root, new_destination,
                                expected_head_sha256=state["head_sha256"])
restored = investigations.restore_artifact(root, artifact_sha256, new_file)
```

Charter fields are exactly: `initiative_id`, `run_id`, `actor`, `baseline_sha`, `branch`, `purpose`, `protocol` (nonempty JSON object), and `acceptance_criteria` (nonempty list). Baseline/head commits must be lowercase 40- or 64-digit hexadecimal identities. An identical start is idempotent; a changed charter needs a new investigation directory and explicit amendment linkage in its protocol.

Checkpoint fields are exactly: `request_id`, `expected_previous_sha256`, `actor`, `head_sha`, `status`, `last_completed`, `next_action`, `dimensions`, `artifacts`, `commands`, `open_questions`, `blockers`. `artifacts` contains `{path, sha256}` entries relative to the explicit artifact root. Paths reject traversal, links and nonportable Windows names; their declared hashes must match the bytes read. Up to 16 artifacts of 8 MiB each and 64 KiB of request metadata are accepted.

Each command observation has `attempt_id`, `command`, `outcome`, `exit_code`, `result`. Outcomes are STARTED, PASSED, FAILED or ABORTED. PASSED requires exit 0; FAILED requires a nonzero integer; STARTED requires null. Record actual process results, not assumed completion. The invocation itself remains external to this service.

`dimensions` must contain exactly implementation/tests/review/ci/host/authority. Each value is UNKNOWN, NOT_STARTED, IN_PROGRESS, PASSED, FAILED, BLOCKED or NOT_APPLICABLE. Overall checkpoint states are IN_PROGRESS, CHECKPOINTED, BLOCKED, FAILED, REVIEW_PENDING, ACCEPTED_SCOPED, SUPERSEDED, REJECTED or DEFERRED.

Start/checkpoint receipts expose `record`, `record_sha256`, `head_sha256`, `head_sequence`, `idempotent`, and the authority/custody limitations. Use **head_sha256**, not an old idempotent record's hash, when preparing the next request. Resume returns charter, latest, complete history, attempts, unfinished attempt IDs and scope limitations.

Export creates a new directory containing a separately resumable SQLite copy and verified JSON history. It never overwrites an existing destination, including a partial failed export. Its `durable_upload_verified` remains false: the caller must copy/commit/upload the result to approved persistent storage, read it back, verify its digest and preserve an external head anchor. A standalone local hash cannot detect a valid-prefix rollback unless the caller supplies the previously recorded head. Restore writes a new file only; it cannot overwrite current working evidence.

## Validation and independent reconstruction

- **40 targeted tests passed**: frozen charter and typed identity; request conflicts; prior-head CAS; interrupted writes; missing/changed artifacts; rejected traversal/symlinks; failed/aborted and unfinished attempts; immutable schema; concurrent first-open and identical retries; competing processes; export and restoration; scoped-acceptance refusals; independent qualification dimensions.
- Actual child processes exit at three boundaries: after snapshots but before event insert, after event insert but before transaction commit, and after commit before a response. Retry recovers exactly zero or one published checkpoint as appropriate.
- Eight concurrent initialization/retry threads produce one identity. Two competing processes on the same expected head produce one accepted write and one explicit stale-head conflict.
- A deliberately rolled-back valid history prefix fails against its externally retained head anchor.
- Python lint and the C901 maximum-complexity-20 check pass.

`drill/receipt.json` records an independent synthetic interruption run against application commit `0518d27229ee12e24e040539c732cf48ce523a8b`. The original store and working files were deleted after verified export. A second interpreter then reconstructed the exported SQLite records and snapshot using `verify_store.py`, which imports no application code: **3 records, 1 snapshot, STARTED followed by FAILED, exact head match**. The restored result bytes match their declared SHA-256. The exported SQLite file, its JSON history and the restored bytes are retained here so another investigator can repeat the readback. The subsequent scoped-acceptance strengthening is covered by the 40-test run; it does not change the stored schema or the synthetic drill's failed-attempt scope.

The first implementation review caught a Python equality ambiguity (`False == 0`) in charter retries. This was corrected in the separate `0518d272` commit and regression-tested; its existence is retained rather than represented as initial correctness.

## Reproduction

From `gym-core`, run:

```sh
uv run --no-sync pytest -q tests/test_investigation_checkpoint.py
uv run --no-sync ruff check src/gym/services/investigation_checkpoint.py tests/test_investigation_checkpoint.py
```

From the repository root, independently verify the committed copy:

```sh
python docs/research/2026-12-09-roadmap-implementation/workers/recovery-evaluation/verify_store.py docs/research/2026-12-09-roadmap-implementation/workers/recovery-evaluation/drill/export/investigation.sqlite3 2f4a6b3c81d6f4849cd11801f1fc050750fa1fb2e48c210b57477341d8ac5695
```

Run `recovery_drill.py` with the package on PYTHONPATH and a **new output directory** to generate another interruption run. The independent verifier is intentionally a bounded checker for that drill, not a second production checkpoint engine. Preserve its negative result and external anchor.

## Remaining gates

Root CLI integration, independent code review and remote CI must validate the integrated branch. Actual durable remote readback, reviewer identity, protected holdout custody, operational host qualification and financial authority remain external. This completes the bounded recoverability implementation and synthetic validation; it does not claim the entire W08 scientific/operational workstream is finished.
