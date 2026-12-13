# Python persistence ownership and consolidation

Base: `da8620a`, after durable-history, spot, transfer and command integration.
This work modifies source and current storage guidance; it does not open,
migrate, merge or delete any operator database or historical evidence artifact.

## Inventory and design decision

The retained static inventory finds 38 modules with 78 direct `sqlite3.connect`
sites. `inventory.py` records their source hashes, connection locations and use
of shared migration primitives in `sqlite-inventory.json`. The inventory is
limited to direct Python SQLite calls; it is not a claim that each connection
is a separate owner or a defect. The semantic review distinguishes these roles:

| Role | Owners inspected | Decision |
| --- | --- | --- |
| Live normalized market data | `MarketDB` and market migration definitions | Keep market versioning with its owner; retain legacy readonly schemas 6/7 and current 8 explicitly |
| Canonical native accounting | `FinancialStore` and persistence mixins | Keep financial schema 4, accounting identity and migration authority together; already uses locked shared primitives |
| Research and evaluation | `ResearchLedger`, `ResearchProtocol`, `ResearchJobStore` | Keep separate scheduling, preregistration and job lifecycle schemas; already uses locked shared primitives |
| Shared experiment events | `ExperimentRegistry`, readonly facade, model/thesis/PAPER consumers | One schema contract and readonly opener; fix first-open lock ordering |
| Immutable observations and approvals | External, offline review, venue-fact and fair-price journals | Keep their domain validation and immutability rules; consolidate duplicated initialization mechanics |
| Trial and loss-budget custody | Trial, holdout and probe-budget ledgers | Preserve attempt/budget histories and legacy formats; use bounded shared WAL setup and atomic DDL |
| Recovery metadata | Backup receipts and investigation checkpoints | Retain their existing explicit transaction/single-file policies; do not force WAL |
| Snapshots and exports | Research/encrypted backups, PAPER financial snapshots, market copies and sweeps | Producing services own artifacts; no new live state store or authority |

The implementation reuses the existing
`adapters/sqlite_migrations.py` primitives instead of adding a generic migration
framework. Domain schemas and their acceptance rules remain local. Experiment
schema structure is the one shared contract extracted to
`services/experiment_registry_schema.py`, because the writer and several
read-only consumers previously repeated the same version/table/trigger checks.

## Reproduced defects and changes

1. Concurrent first opens of experiment, fair-price, probe-budget and venue-fact
   journals read version zero before acquiring the migration lock. One opener
   could then run stale creation DDL after the other had committed, producing
   `table ... already exists`. Version inspection now decides DDL under
   `BEGIN IMMEDIATE`, and fixed statements execute without `executescript`'s
   implicit pre-commit.
2. Those four owners and the holdout ledger failed a transient first WAL
   `SQLITE_BUSY` error. They now use the same existing bounded retry helper as
   market, research, protocol and offline review owners. Trial and external
   journals also reuse it, removing two independent retry implementations.
3. Probe initialization committed its versioned tables before inserting the
   immutable initial loss limit. An injected interruption at that insert left
   a version-1 file without its required limit. Schema, limit and validation now
   commit together; a failed initial insert leaves version zero and no tables,
   and an ordinary retry initializes correctly.
4. Thesis queue and monitoring delivery each duplicated the experiment SQLite
   opener/schema check. Both now use `ReadOnlyExperimentRegistry` while keeping
   their own snapshot transactions, chronology, byte budgets and path guards.
   Readonly opening validates structure in one read snapshot. Its caller can
   still start a separate coherent event snapshot.
5. Experiment and fair-price initializers perform a read snapshot preflight
   before changing journal mode, then recheck under the write lock before DDL.
   Unsupported version/unversioned foreign files retain their original bytes
   and DELETE mode. The preflight does not decide initialization or trust a
   cached schema version.

The duplicate external-journal fixed-statement splitter was removed. Its
migration rollback and WAL-deadline tests now exercise the shared owner. Public
classes, request/response schemas and successful historical record identities
are unchanged. Holdout's existing unversioned layout is preserved; this change
does not silently assign it a new schema version or reset look counts.

## Validation

| Retained evidence | Observed result |
| --- | --- |
| First added experiment/fair-price concurrency and WAL cases before source fix | 4 failed, 9 passed |
| Added probe/venue concurrency, WAL and interrupted-budget cases before their source fix | 5 failed, 17 passed |
| Holdout WAL case before its source fix | 1 failed, 1 passed, 26 deselected |
| Final combined affected-owner/reader cohort | 291 passed in 7.90 seconds |
| Full source Ruff and changed tests | Passed |
| Complexity ratchet | Zero functions above 20; zero problems |

The final cohort covers eleven journal owners' concurrent first opens and WAL
fault injection, probe initialization rollback/retry, external v1-to-v2 migration
rollback and deadline behavior, immutable observations, loss limits, trial
custody, fair-price semantics, thesis lifecycle and monitoring, model provenance,
and PAPER readonly inspection. Existing tests verify that supported DELETE-mode
readers preserve database bytes, live WAL commits remain visible, missing or
foreign journals are not initialized by inspection, and readonly handles refuse
writes. Intermediate logs are retained and overlapping cohorts must not be
summed as unique coverage.

## Current documentation and intentional boundaries

`gym-core/docs/storage.md` now states current market schema 8 and the exact
readonly acceptance of schemas 6, 7 and 8, replacing its stale current-schema-6
claim. It identifies financial/PAPER/checkpoint ownership, the shared SQLite
primitives and readonly experiment owner, and additive PAPER storage migration
bounds. Historical review documents and migration DDL remain intact: removing
required old migrations would strand supported files rather than clean the
architecture.

No arbitrary schema pooling, unified money/research database, destructive
retention, funded authority, external venue reconciliation or running-host
migration is introduced. SQLite backup/restore and temporary snapshot creators
retain distinct responsibilities. The review does not use connection-count
reduction as a goal; explicit ownership and preservation of transaction and
inspection contracts determine which code is consolidated.
