# Independent DATA-08 implementation review

Reviewed baseline: `7904e827dc20c41dbf829d3a341a91225950de1b`. Fixes: `eb098ab0ed2701d51137508450fa5cc367520eb0`. Scope is the model provenance domain/service, related tests, their use of the existing native experiment journal, and the preserved synthetic example. This is independent software review by another delegated agent, not external human accounting, model-provider or scientific approval.

## Reproduced findings and fixes

Five new regression cases failed on the unchanged baseline. The original exact output is preserved as `before.log.gz`, with the decompressed hash in `before.json`.

| Finding | Consequence | Implemented correction |
|---|---|---|
| Different local model-version IDs could have the same provider/version/checkpoint binding | An alias could serve as the candidate's own nominal separate baseline | New protocol registration refuses identical served bindings; evaluating a persisted pre-fix protocol emits `BASELINE_CANDIDATE_BINDINGS_NOT_DISTINCT` |
| Variant input hashes could repeat across declared independent units | Known duplicate inputs could inflate the declared independent cohort | New protocols require distinct variant inputs across units; persisted pre-fix protocols receive `VARIANT_INPUTS_REUSED_ACROSS_UNITS`; diagnostics disclose distinct input count and never verify actual independence |
| Cross-protocol overlap checked item/cohort labels but omitted variant input identities | Changing labels and the item hash could hide identical recorded model inputs | Overlap now compares declared independent-unit IDs and content hashes across both item and variant roles |
| Outcome freeze covered only the current attempt | A fresh attempt could submit new forecasts after the same protocol already recorded outcomes | Once any registered attempt in a protocol contains an outcome, every new forecast for that protocol is refused; exact idempotent retry of an already committed request still returns its original receipt |
| Census opened the registry constructor for an absent journal | A read request could create a directory/database before failing on an unknown protocol | Census requires an existing journal before opening the registry; explicitly requested registration writes retain initialization behavior |

The outcome exposure guard runs inside the existing immediate transaction. An outcome and a racing forecast cannot pass independent snapshots. Attempt registration remains visible, and a refused post-outcome attempt stays unfinished until explicitly aborted/evaluated; it is not deleted or silently removed from the budget. Existing terminal records stay immutable. The revision does not authenticate provider names, checkpoints, training data, outcomes or investigator independence.

## Tests and boundaries

The final focused command passed **76 tests** across model provenance, experiment census, architecture and import boundaries. Added tests cover same-binding aliases, duplicate/relabelled input identities, content moved between item and variant roles, legacy persisted protocols, protocol-wide outcome exposure, native census retention, unchanged exact forecast retry after terminal evaluation, and missing-store read refusal. Configured Ruff plus C901 ceiling 20 passed. The actual committed delta from the reviewed baseline to the fixes passes `git diff --check`.

Native receipt order, immutable request/slot handling, complete paired forecast/outcome matrices, retained aborted/incomplete attempts, provider-update binding checks and explicit false scientific/funded authority flags were also reviewed. Existing regression coverage continues to pass. No further material defect was identified in this declared scope. That statement is not a whole-repository audit, external custody verification or proof that callers supplied true metadata.

No model invocation, training, provider call, protected-cohort read, dependency/lock change, security configuration edit or full-suite repetition was performed. Final remote integration/CI and exact disposition of earlier synthetic digest scanner findings belong to the coordinator.

## Correction and preservation of the original example

An intermediate review message incorrectly generalized repeated hashes in the unit-test helper to the saved native example. Inspection of the actual bytes disproved that: `run_example.py` already hashes each unit index, and `example-01` has **six distinct variant inputs across two units**. The saved example is not rejected by the stronger duplicate-input contract. This correction is explicit; the old example was not regenerated to conceal a failing result.

`saved-example-verification.json` records a read-only check against the stricter code. It verifies 22 exact requests/responses, 21 exported/native SQLite events with matching content digests, two distinct model bindings, the complete 12-forecast/two-outcome matrix, the common frozen forecast-set identity and unchanged exact loss diagnostics. The protocol passes the stronger structural validator. Its historical eligibility remains false for its previously documented model-information reasons; actual independent-unit identity remains unverified.

All five original files under `example-01` match the pre-review SHA-256 manifest byte for byte, including its database and journals. SQLite was opened with `mode=ro`. No `example-02`, replacement result or new study was needed. The old unit-test helper now uses distinct declared inputs for valid multi-unit cases; dedicated regressions retain the duplicate-input rejection case. Separately constructed persisted pre-fix protocols demonstrate that actually duplicated/aliased historical records remain visible but cannot be eligible under the reviewed evaluator.

## Recovery

Read the review checkpoint and use only COMPLETE receipts with matching source hashes. Preserve `before.log.gz`; decompression must reproduce its recorded SHA-256. The source fix commit can be integrated independently of this report-only follow-up. Reuse the saved native fixture for review, never modify its original files. A passing metadata/clock contract is not a clean-skill or prospective-performance certificate; external provenance, inference evidence and independent outcome custody remain open.

### Read-only fixture helper amendment

The first `mode=ro` SQLite inspection left an empty WAL and temporary shared-memory index beside the unchanged closed database. Their sizes/hashes are recorded in `sqlite-read-amendment.json`; these newly generated files were removed after the reader exited. The helper now verifies the pinned original manifest before reading and uses `mode=ro&immutable=1` with an explicitly closed connection for this archived fixture only. It refuses a nonempty WAL. Original requests, receipts, export, result and database hashes remain unchanged. This does not change any study event or production guard. The helper's subprocess invocation also states `check=False` explicitly so failure receipts are written before returning the exit code.

### Census initialization follow-up

The coordinator requested a second boundary check for an already existing database. Three focused regressions reproduced additional mutation: an empty SQLite file was initialized, a foreign version-1 schema had its journal-mode header changed before rejection, and a valid current schema in DELETE journal mode was switched to WAL by a census read. Their exact failure output is preserved in `census-readonly-before.log.gz`.

Census now opens the same existing journal through the existing registry reader/census methods, with a SQLite `mode=ro` connection and `query_only=ON`. It requires version 1, the expected table and retention triggers, and an integrity check before observation. It does not invoke the writer constructor, initialize/migrate schema or set journal mode. Explicit registration writes still use the original initialization path. A 79-case model/census/architecture/import run passed after this correction; a subsequent dedicated live-WAL/read-protection case also passed. Configured Ruff and C90120 pass.

The production census deliberately does not use immutable SQLite mode: it must observe committed live WAL frames. The live-WAL regression verifies that a withdrawal present in WAL is visible, while a write attempted through the read-only connection is refused. SQLite may use ordinary coordination sidecars for live WAL readers; the promise is no data/schema/journal-mode mutation, not absence of every filesystem lock/index artifact. The archived, hash-pinned example helper separately uses immutable mode because that fixture is closed and has no live WAL.
