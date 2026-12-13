# Durable PAPER account history

## Result

The native account workflow now supports an explicit migration beyond the legacy
128-revision limit. Migration preserves existing account IDs, state IDs, journal
events, initialization receipts and historical decision results. Future snapshots
use immutable 4 KiB content-addressed chunks and manifests in the same experiment
journal transaction as the account state. No second balance store is introduced.

Implementation: `0299d92`; final decode/inspection refinement: `1eb17d4`.
Baseline: `d6148a96f7b22cd7c5d7832b47784dae272a1373`.

## Public interfaces and behavior

`migrate_paper_history(root, request, store="demo")` accepts schema
`tradinggym-paper-history-migration/1`, an immutable `request_id`, explicit
`owner_id`, `mandate_id`, `account_id`, and `expected_account_revision`.
It returns an immutable migration receipt without advancing the financial
account revision. Retrying the same migration returns that receipt; rebinding
the request or crossing an owner/mandate fails.

`inspect_paper_history_storage(root, account_id, store="demo")` opens the existing
journal read-only, validates the complete account lineage and referenced chunk
hashes, and reports logical snapshot bytes, shared stored event bytes, unique
chunks/manifests, and revision counts. The report distinguishes logical snapshot
size from event-storage overhead. Shared page event bytes are counted for the
whole selected store; they are not claimed as exclusive per-account allocation.

Legacy accounts retain their 128-revision and 8 MiB inline-decode/publication
bounds. Migrated histories have explicit 65,536-revision and 128 MiB current
snapshot bounds. Account/controller/native producer/evidence-review revision
contracts use the shared bound. Each normal controller invocation still has its
existing worker, time and new-cycle budgets.

The lazy history sequence retains four full records plus a bounded list of
identities. It verifies historical transitions rather than trusting a mutable
verification cache. Every strict read remains dependent on history size, native
order lineage work, and SQLite integrity checks. The change removes repeated
full-snapshot storage and unbounded full-history object retention; it does not
claim constant-time reads or eliminate all cumulative verification work.

## Capacity and recovery

Before registering a new decision or new treasury/order admission, the workflow
reserves four MiB of raw snapshot headroom. Already admitted order closure and
treasury acknowledgement retain their own paths. All captures and decodes keep
their exact byte bounds. This is a conservative admission policy, not a proof
that every possible future sequence of external observations fits forever.

Migration is permitted while an exact operation is pending because it changes
storage only. The source revision, predecessor ID, frozen inputs and runtime
identity remain unchanged; pending operation IDs are included in the migration
record. A forced legacy snapshot-cap failure was recovered by migration and
exact retry without reacquiring evidence or repeating the native financial
effect. Paged-cap exhaustion remains an explicit capacity condition requiring
archival/rollover design; no destructive retention policy is installed.

## Validation

| Evidence | Observed result |
| --- | --- |
| Initial persistent account, treasury/order and recovery cohort | 92 passed in 253.29 seconds |
| Additional producer/controller/review cohort | 68 passed; two real workers rejected an inherited environment pointing at the old source checkout |
| Same real worker cases plus storage checks in a private environment pointing at this checkout | 10 passed, one long test deselected, 10.99 seconds |
| Final storage failure, scope, corruption and decode-bound tests | 9 passed, one long test deselected, 3.70 seconds |
| Private >128 continuation witness at `0299d92` | 130 NO_ACTION decisions; revision 131; 123.66 seconds |
| Full-package Ruff | Passed |
| Complexity ratchet | Zero functions above 20; zero problems |

These cohorts overlap and must not be added as unique test coverage. The original
failures and exact follow-up logs remain alongside this report. The isolated
worker mismatch was an environment/source identity refusal; the fix was a
private interpreter environment, not weakening the runtime check. The first
temporary long-run fixture was removed by shared pytest cleanup before copying;
the successful rerun used a private base directory and retained its bytes.

## Measured changing-state continuation

The long witness uses synthetic declared inputs and a patched fixture clock.
It establishes 130 continuing native NO_ACTION decisions and exact historical
retrieval. It is not evidence of 130 active trades or real elapsed service uptime.

A copied revision-131 account was then continued through a BUY, SELL, reserve
increase and reserve release, ending at revision 135 and financial transaction
head 19. The original account and evidence database SHA-256 values were checked
unchanged. Each added operation used the public native financial API.

| Measurement | Revision 131 | Revision 135 |
| --- | ---: | ---: |
| Canonical financial transaction count | 1 | 19 |
| Logical full-snapshot bytes across all revisions | 12,341,248 | 12,828,672 |
| Referenced unique page bytes | 65,536 | 311,296 |
| Referenced unique pages | 16 | 76 |
| Unique manifests | 1 | 5 |
| Account events plus shared snapshot event bytes | 4,115,364 | 4,630,457 |
| Observed verified read latency | 67.0 ms | 67.4 ms |

The four changing snapshots total 487,424 raw bytes and add 245,760 unique chunk
bytes. Their observed API latencies were 0.939, 0.958, 1.043 and 0.994 seconds in
that order. These are single local observations, not a benchmark distribution or
an intended-host capacity guarantee. Metadata and evidence remain material
storage costs even when financial snapshots are unchanged.

The separate BUY-before-migration/SELL-after-migration regression preserves the
original BUY receipt and exact initialization, demonstrating additive migration
with a changing ledger as well as the no-action case. A compact evidence archive
retains both databases, the input evidence, exact action reports, logs, script
and receipt; its identity is in `evidence-archive.json`.

## Remaining acceptance boundaries

The retained evidence does not qualify a month of active trading, unlimited
storage, unattended host operation, authentic source fees/terms, external venue
order reconciliation, or funded operation. Future retention/compaction must
preserve historical retry identities and required accounting evidence. The
negative RL adoption and engine replacement decisions are unchanged.
