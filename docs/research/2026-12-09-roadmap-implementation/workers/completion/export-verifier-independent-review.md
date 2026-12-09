# Independent investigation export verifier review

## Follow-up result: reported integrity defects repaired

The coordinator revised the verifier to reject duplicate artifact identities and deserialize the captured database bytes into an isolated SQLite connection. Header bytes establish the supported single-file rollback-journal format; the in-memory connection is query-only with trusted_schema disabled. Independent follow-up inspection found both reported defects closed. The new duplicate-artifact and actual replace/restore witnesses retain the original anchor and reproduce the risks described below.

This worker independently ran the updated test suite: 12 passed. It then ran the standalone verifier against the committed earlier recovery-02 export with external anchor 47d77bce3e52fa3d7f9fcd7ef07722fcbb4e0511fadfcf0dca1b4744f2c18194. Verification passed for three records, 15 unique artifact snapshots, and 15 artifact references. Baseline: 8f66cfeb0b6f6840718a6f274c2640f9177a9714. Database SHA-256: 4f9900d77982c4e9bf3573125707f9dee555fa0446babcb94df8b972c4ad3c2a. History SHA-256: 6fa63188f19b1339a5559fa4a5f86a5743a8f9d9e6bb076b379e5badb9359740.

The earlier checkpoint's unfinished IDs remain final-publication-readback and final-required-ci. This confirms that particular earlier export, not the unavailable later continuation export with a different anchor. No claim is made of independent human review, custody, financial authority or truth of historical self-reported test outcomes. No remaining blocking defect was found in the repaired verifier's stated byte/history-integrity scope.

## Inspected source

Uncommitted coordinator files inspected in Trade: scripts/verify_investigation_export.py and gym-core/tests/test_investigation_export_verifier.py, compared with gym-core/src/gym/services/investigation_checkpoint.py. No coordinator file was edited by this worker.

## Confirmed blocking integrity defect: duplicate artifact rows are silently collapsed

The verifier checks table names and exact immutable triggers, but does not check the artifact table's primary-key constraint. It then builds snapshots with dict(SELECT sha256,content FROM artifacts). A changed SQLite schema can contain two rows with the same hash: corrupt bytes first, valid bytes last. The dict drops the corrupt row, so the verifier returns PASS_SCOPED despite a stored snapshot with a mismatching digest.

Reproduction used a normal native export with a STARTED command and one valid artifact. The original externally retained head and history.json were kept unchanged. With the immutable triggers temporarily removed, the artifacts table was rebuilt with the same columns but no primary key; a corrupt duplicate was inserted before the original valid row, then the exact expected trigger SQL was restored. The verifier returned PASS_SCOPED. Native records.resume on the same export and same expected head rejected it with CheckpointCorruption: missing or changed artifact snapshot.

Required repair: inspect every artifact row and reject duplicate hashes before creating a map. Checking the expected table column/type/primary-key constraints would also make the schema check match its stated purpose. Regression must keep the original head and history unchanged; recomputing the external anchor would weaken this witness.

## Same-byte verification requirement

The current implementation hashes a byte read before SQLite opens the path, verifies SQLite via a separate path open, then compares a final byte read. That detects ordinary concurrent changes, but an A-to-B-to-A replacement can pair verified records from B with a reported database hash from A. Prefer deserializing the already captured database bytes into an in-memory SQLite connection and running the same query-only/schema/record checks there. The digest then necessarily describes the bytes actually verified. The final filesystem read can remain as a best-effort changed-file check.

## Positive findings and scope

The external head is mandatory and well-shaped. Record sequence, predecessor links, canonical JSON encoding and SHA-256 identities are checked; JSON rejects duplicate keys, explicit nonfinite constants and exponent overflow. Exact history fields are compared against reconstructed database state, command STARTED-to-terminal sequencing is retained, and unfinished commands remain visible. Exact immutable triggers and single-file DELETE journal mode are checked. The verifier performs no extraction and returns false for financial authority and independent custody; it does not treat self-reported statuses as independent evidence. python -O cannot disable its require checks.

The reader validates selected lifecycle structure rather than every native charter/request field constraint. If PASS_SCOPED is documented as cryptographic history/byte integrity only, retain that boundary explicitly. It should not be described as proof that qualification claims are true, that all original acceptance criteria are met, or that the exact unavailable later continuation export was recovered.

## Test evidence

- Coordinator suite previously reported ten passing cases; this worker read all ten.
- Additional actual-module adversarial witness: corrupt duplicate artifact under unchanged external anchor/history was accepted by the independent verifier and rejected by the native reader.
- No changes to historical exports were retained; witness ran in a temporary directory.
- No root code edits or remote mutations were made by this worker during this review.
