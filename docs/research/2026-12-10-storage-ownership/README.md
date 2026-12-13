# Storage ownership and diagnostic consolidation

Starting commit: `5f3704e421eb5c9fc0f48a9310f9166077d7abad`. This is a new bounded engineering increment, not a rewrite of the [prior maintenance checkpoint](../2026-12-10-maintenance-closure/README.md) or an acceptance of every roadmap item.

## Implemented ownership changes

| Boundary | Authoritative owner and change |
| --- | --- |
| Market schema | [Market schema owner](../../../gym-core/src/gym/adapters/market_schema.py): retained migrations 1–8, checked optional extension groups, preflight before WAL and recheck under the write lock. Existing `MIGRATIONS` import remains available. |
| Research protocol | [Protocol schema](../../../gym-core/src/gym/services/research_protocol_schema.py): retained version 1 and version 2 receipt-column migration without manufacturing receipt timestamps. |
| Research ledger | [Ledger schema](../../../gym-core/src/gym/services/research_ledger_schema.py): version 1 ownership and integrity checks before use. |
| Research jobs | [Queue schema](../../../gym-core/src/gym/services/research_jobs_schema.py): version 1 ownership; validation and existing-file-only writes under the transaction. |
| SQLite shape | [Shared migration primitives](../../../gym-core/src/gym/adapters/sqlite_migrations.py): compare owner DDL-derived column layouts, UNIQUE and foreign-key declarations, named guards and optional extension groups; permit nonunique performance indexes on owned tables. Not every table CHECK expression is verified. |
| Research script readers | Fifteen active scripts now use the [literal-path SQLite adapter](../../../gym-core/src/gym/adapters/sqlite_access.py). Frozen experiment copies were not modified. |
| Raw archive dependency | Compression imports are deferred to archive operations in segments, encrypted backup, market provenance and L2 loading. No codec substitution, algorithm, format, checksum or authentication change. |
| Worker deadline | [Worker limits](../../../gym-core/src/gym/services/research_worker_limits.py) owns the shared multicurrency deadline, with previous import names retained. |
| Diagnostic quote and ticket feasibility | [Ticket feasibility](../../../gym-core/src/gym/services/trading/ticket_feasibility.py) owns quote validation, reference-cohort and venue-rule feasibility. Arm, doctor and shadow import one implementation; arm and shadow compatibility names remain. No authority change. |

## Validation and limitations

The [storage owner witnesses](../../../gym-core/tests/test_storage_owner_boundaries.py) verify foreign/malformed layout refusal without journal mutation, versions 1–8 of the market schema, interrupted market/protocol upgrade rollback, same-name trigger replacement, missing uniqueness/foreign-key declarations and existing-file-only queue mutation. The [diagnostic ownership witnesses](../../../gym-core/tests/test_ticket_feasibility_ownership.py) verify shared aliases and quote decisions. The recorder tests cover escaped filenames. Red failures preceded fixes.

The final available cohort ran 214 Python cases: 205 passed, eight failed with missing `zstandard` when raw archive operations were required, and one Windows-specific case was skipped. The isolated worker originally could not import the source package; installing its source path via a disposable local validation environment resolved that packaging issue, without a production-launcher change. This is Python 3.13 validation, not locked Python 3.11 qualification. The repository's offline locked command could not resolve Python 3.11. All 30 UI tests passed from the application directory. Ruff, native runtime and independent end-to-end/host qualification remain unverified.

The expanded structural inventory covers 734 active source files and 496 application Python modules, with no eager import cycle or substantive exact Python body candidates. Forty-one historical duplicate-byte groups are retained. The diagnostic dependency cluster was eliminated; four deferred-inclusive clusters remain:

| Cluster | Disposition |
| --- | --- |
| Accounting capital, ledger, attempts, proposals | Type-only references and domain contracts; verify the runtime direction and financial replay before splitting further. |
| Persistent PAPER history, transfer records and decisions | Deferred validation/restore paths; verify exact snapshot identity and migration compatibility before restructuring. |
| Controller, controller cycle, native controller, worker process | Deferred worker dispatch; preserve isolated subprocess ownership and verify the full controller/native path. |
| Blend strategies and registry | Deferred strategy construction; preserve registry and plugin behavior pending consumer review. |

Exact static matches and import inventories cannot prove semantic deduplication, dynamic callers, all migration contracts or external consumer safety. The previous historical pin limitation remains. No historical migration, archive or report was deleted; no schema version or financial authority changed.

## Roadmap

See the [acceptance overlay](roadmap-overlay.json). All 133 recommendations and 28 target capabilities retain their original acceptance criteria. Broader canonical FX settlement, risk admission for all order lifecycles, external execution reconciliation, specialized financial products, semantic financial evidence and installed-host qualification remain open. RL0/RL1 NO_ADOPTION, external NO_RUNTIME_REPLACEMENT, independent custody and the protected 8 February 2027 checkpoint remain intact. Publish only after review against the exact PR head; no remote merge or financial operation is claimed.
