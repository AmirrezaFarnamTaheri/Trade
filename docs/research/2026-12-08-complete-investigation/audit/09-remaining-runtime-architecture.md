# Remaining runtime architecture review

Status: COMPLETE (bounded additional runtime pass). Reviewer: architecture. Date: 2026-12-08. Pinned commit: 3459570ee606ccaf9a794bd7588503891012242f.
Scope: bounded systematic expansion into runtime files not semantically covered by the reconciled team inventory, prioritizing authentication, mutation, IO, cancellation, process/resource and entrypoint boundaries. Audit-only; no tracked source changes, live actions or redundant broad suites.

## Recovery checkpoint

Final checkpoint: 44 unique runtime files inspected in full, with exact paths and purpose notes in `09-coverage.csv`. One additional verified finding, ARCH-07, is preserved in `09-findings.json`, together with an isolated reproduction script and exact output. No further investigation is pending in this pass. Parent should union these paths into the team inventory and integrate ARCH-07 as a bounded offline workflow defect; do not infer fresh browser/native execution or funded impact.

## Findings

One additional confirmed P2 defect, ARCH-07, is documented below and in `09-findings.json`. Prior ARCH-01 through ARCH-06 remain in report 02 and are not counted again.

## Checkpoint 1 — API and command boundary expansion

Read 10 previously mechanical-only runtime files in full; exact paths are in `09-coverage.csv`. No new significant defect is established in this batch.

Confirmed design strengths: `api/__init__.py` checks loopback Host, browser Origin/Sec-Fetch-Site and per-run token for nonpublic API routes; non-ASCII token input returns false; API responses receive no-store/security headers. `finish()` shields an in-flight durable operation and waits for completion before propagating cancellation. The research action route uses this mechanism while holding its lock and distinguishes oversized response delivery from whether the operation committed. The native operator relay separately requires exact same-origin POST, typed bounded review envelopes, and refuses automatic retry after uncertain completion. Offline review writes remain OFFLINE_ONLY and use the canonical journal. Read-only account/manual evidence commands return unverified/funded_authority=false metadata. These are source-confirmed control semantics, not an installed-host or adversarial-network test.

Qualified observations: normal guard accepts only IPv4/localhost listener forms, matching the daemon's 127.0.0.1 bind. Diagnostic pages are explicitly modeled/read-only, so stored-run display alone is not being promoted to verified economic evidence here. No public/native authority bypass or cancellation defect was reproduced. Startup exceptional cleanup and asynchronous job-delivery ambiguity deserve ordinary characterization, but no current material failure was established and they are not findings.

Next: process/journal ownership and update/restore gates; read-only native adapters and credential container boundary (read code only); storage/run publication and UI request/cancellation behavior.

## Checkpoint 2 — ownership, protected helper, storage and recovery boundaries

Twelve additional full-file reads (22 cumulative) inspect process locks, journal locks, paper entry locks, raw-writer ownership, update/restore policy, release signing, native helper adapters, per-user secret container, immutable run publication and positioned-feed continuity.

Positive evidence: process status distinguishes a held OS lock from heartbeat recency and does not equate either to fresh data/work completion. Durable run creation uses a synced unique temporary file plus exclusive hard-link publication and rejects differing results for an existing identity. `load_verified_run` applies a 16 MiB bound, source/store/type constraints and input/output digest checks; record-only operator decisions are separately immutable. Native helper selection resolves the Windows known folder through the OS, rejects altered resolved paths and checks installed bundle hashes when present; replies are bounded and correlation/resource/body digest validated. Missing old-install manifests explicitly fall back to the installation ACL boundary, so this is not a new verification of installed ACLs. Python `secret_store` refuses trade roles, applies a user DACL before ciphertext and rejects linked paths; actual Windows DPAPI behavior remains outside this runtime.

Update and restore helpers explicitly label themselves admission/inspection only. Restore requires a quiescent regular staging file, refuses WAL/SHM sidecars and existing destinations, checks sequence/hash/structure and returns trusted_origin=false even with caller-provided matching digests. These are source-confirmed honest boundaries. Source hash verification remains distinct from independent authenticity. No credentials, native helpers, signing keys, update or restore mutation was invoked.

No new significant finding established. Secondary issues such as the phrase “only via this code” in DPAPI entropy commentary should not be read as same-user isolation; fixed public entropy is a purpose discriminator and installed service-principal separation remains a separate requirement already handled by report 04. No new security claim is made from the comment.

Next: UI request/authentication/cancellation handling and remaining command/action dispatch; then bounded backup/store lifecycle and journal boundary reads if time permits.

## Checkpoint 3 — UI behavior and action ownership (38 cumulative full reads)

Expanded into six UI request/event modules, populated operations/research controls, socket batching/lag monitors, declarative action metadata and all six action-handler files. Initial large UI output was truncated; missing ranges were explicitly reread before recording full-file coverage.

Positive source evidence: common UI formatting preserves money as decimal strings and retains exact values in tooltips; request helper applies timeout, token and no-store and suppresses raw server 5xx text. The common table supplies column scopes and a keyboard-focusable region; focus preservation and RTL tab navigation exist in source. The main operations safety view refuses any response that diverges from its declared DISARMED/unverified/no-autopilot contract and switches to unavailable on error. Ticket and comparison outputs are bound to captured input revisions, preventing older responses from replacing changed inputs. Native review controls disable concurrent submissions, do not auto-poll/retry approval, and display uncertain completion. These findings do not constitute fresh browser/accessibility verification.

Action handlers generally validate exact fields, past cutoffs, row/window limits and explicit modeled/funded_authority=false scope, with DB closure in finally blocks. Leaf handlers preserve a shared dispatcher but still have the already-recorded facade helper coupling. Canonical action metadata (`actions/catalog.py`) and diagnostic action manifest (`api/diagnostics.py`) compute browser availability differently: the latter uses membership in WORKSPACE_ACTIONS, whereas the catalog uses absence from CLI_ONLY_ACTIONS. Some CLI_ONLY reasons mean only “no browser form yet,” so this inconsistency is not being inflated into a security/authority bypass. It is an additional truthful-capability maintenance observation related to ARCH02; exact metadata comparison can be captured without invoking any action.

Root's new D01 data-quality finding was scope-checked: active authenticated read-only diagnostic routes pass server now into calendar/preflight helpers, with no route-level upper timestamp or instrument-valid_to repair. This is diagnostic eligibility/causality, not funded admission. Root owns the finding and fixture; it is not duplicated here.

Next: maintenance entrypoint paths and backup metadata/rotation/receipt boundaries; then stop after a useful bounded batch and preserve explicit remaining unknowns.

## Checkpoint 4 — backup boundaries and offline-review end-to-end trace (44 full reads)

Backup/restore/signing commands and three backup metadata/rotation owners were read in full, together with ledger anchors and the offline review journal. Backup status explicitly reports local historical receipts only and off-machine availability UNKNOWN; rotation verifies an isolated restore and prior anchors before deleting narrowly named old bundles. CLI receipt failures say the operation completed and must not be automatically repeated. No restore/retention/signing action was invoked by the audit.

New candidate under bounded reproduction: `OfflineReviewJournal.tickets()` returns ascending insertion order. `api/offline_reviews.py` returns `tickets[:limit]` with a maximum/default 500. `ui/operations.js:offlineReviews()` then takes the last 100 and reverses that already truncated prefix. Thus after ticket 501, the newest ticket appears unavailable in the queue UI, with no offset/continuation endpoint. This could block normal review of newly saved paper previews despite successful save. Scope is offline paper review, not protected native review. A 501-preview synthetic fixture is being prepared to verify the actual authenticated GET behavior. Do not treat this candidate as confirmed until the result is recorded.


## Checkpoint 5 — ARCH-07 reproduced against the actual authenticated route

**ARCH-07 / P2 / confirmed defect / verified:** offline review queue omits every newly saved preview after the first 500. This affects the active paper preview workflow and carries no funded authority.

The canonical journal returns `ticket_previews ORDER BY rowid` in ascending insertion order (`gym-core/src/gym/services/offline_review_journal.py:235–244`). The API clamps limit to 500 and returns `tickets[:limit]`, with no offset/cursor/get-single-ticket route (`gym-core/src/gym/api/offline_reviews.py:17–39,76–77`). The UI then selects the last 100 rows of that already truncated prefix, reverses them, ignores `truncated`, and creates acknowledgment/rejection buttons only from those rows (`gym-core/src/gym/ui/operations.js:61–65`). Successful saves refresh that same queue (`gym-core/src/gym/ui/operator-events.js:9–27`). Consequently, ticket 501 and later are never returned by the normal queue request, despite a successful save. This is a persistent pagination contract defect, not loss of the underlying immutable records.

### Exact isolated reproduction

Command (exit0):

```sh
PYTHONPATH=/workspace/scratch/d0ff2123179f/Trade/gym-core/src /workspace/scratch/d0ff2123179f/tradinggym-audit/.venv/bin/python /workspace/scratch/d0ff2123179f/tradinggym-audit/09-offline-review-probe.py
```

Exact output saved in `09-offline-review-results.json`:

```json
{
  "kind": "actual aiohttp route with synthetic canonical SQLite fixture",
  "created_previews": 501,
  "previews_unexpired_during_request": true,
  "ui_slice_method": "Python equivalent of current JS slice(-100).reverse(); not browser validation",
  "http_status": 200,
  "returned_tickets": 500,
  "truncated": true,
  "oldest_in_response": true,
  "newest_in_response": false,
  "newest_in_current_ui_slice": false,
  "response_first_matches_insertion_1": true,
  "response_last_matches_insertion_500": true,
  "authority": "OFFLINE_ONLY",
  "state": "OFFLINE_ONLY"
}
```

The probe uses original canonical preview generation, isolated synthetic SQLite fixture data, the actual aiohttp installed route, original journal verification and original token/loopback middleware. All 501 previews were valid and unexpired at GET time. Direct fixture insertion avoids repeated verification while constructing the history; the read route still independently verifies that history. No network venue, credential, service helper, protected native review or funded operation is involved. The UI slice check is the Python equivalent of its current JavaScript and is not fresh browser validation. Actual API exclusion proves that the frontend cannot display the newest record from this response. No installed/deployed store exceeding 500 records was observed.

Expected behavior: newest/pending paper previews remain reviewable through the normal UI, with bounded stable continuation over retained history. Recommended fix: define one ordering/pagination contract, return newest or pending previews with a stable cursor, align UI ordering, and visibly offer continuation. A newest-window change is useful immediate containment but does not alone restore access to all old history. Preserve canonical bytes, append-only history, integrity verification and OFFLINE_ONLY flags; do not delete records to regain room. Test 501+ mixed reviewed/unreviewed previews, newest visibility, stable traversal during append, correct review state and unchanged authority. CLI/direct review by known hash remains a workaround. Implementation complexity: low-medium; concurrency and full-history verification cost remain separate characterization concerns.

The final pass stops here at the parent’s requested bound. The suggested additional export/manual-observation reads were not undertaken and are not counted as coverage.


## Final bounded coverage and disposition

The pass completed **44 full-file semantic reads**, with no targeted-only or search-only rows added to its coverage file. These include six API modules, four command modules, six adapters, eight UI JavaScript modules and twenty service modules. The exact unique paths, inspection level and boundary notes are in `09-coverage.csv`; a machine-readable count/limitations record is in `09-coverage-summary.json`. These are inspection counts, not a correctness certificate. Parent must reconcile by exact-path union with all team files instead of adding counts blindly.

One additional defect is promoted: **ARCH-07, P2**, the reproduced offline queue pagination failure. Source observations about capability metadata are related context for existing ARCH-02, not an additional security finding. Root D01 helper cutoffs were scope-checked only at their active authenticated diagnostic callers and are not recounted. No new mutation/authority bypass, signing/restore flaw or native account-read flaw was established in the inspected source. Actual installed Windows ACL/DPAPI/helper execution, deployed store sizes and current visual/assistive-technology behavior remain unverified.

Source integrity checks after all review/probe work:

```text
$ git -C /workspace/scratch/d0ff2123179f/Trade status --short
<empty output; exit 0>
$ git -C /workspace/scratch/d0ff2123179f/Trade rev-parse HEAD
3459570ee606ccaf9a794bd7588503891012242f
```

Coverage validation output:

```text
rows 44
unique_paths 44
missing_paths []
inspection_counts {'full': 44}
structured_findings [('ARCH-07', 'P2', 4)]
```

Artifacts for recovery: this report; `09-coverage.csv`; `09-coverage-summary.json`; complete `09-findings.json`; `09-offline-review-probe.py`; and `09-offline-review-results.json`. All durable findings were written before this final checkpoint. No source modifications, credential reads, external publication, native service invocation or actual financial operation occurred. The actual probe result is sufficient for the new finding; no broad suite expansion was needed.
