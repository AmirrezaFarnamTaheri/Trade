# Storage ownership

Operational records already use SQLite. Retain this layout: SQL for queries and
transactions, compressed raw segments for original exchange messages, and
individual immutable JSON files for portable research reports.

The repository-level `data/` directory is the single canonical root for
source checkouts, including Windows collector and research tasks. Commands
launched from the repository root or `gym-core/` use it by default; an
explicit `--data ../data` from `gym-core/` still works. Standalone installed
wheels must be given an explicit `--data` path.

### Shared SQLite access and schema ownership

Use the [SQLite access adapter](../src/gym/adapters/sqlite_access.py) for existing-file readers, explicit existing-file writers and committed snapshot copies. Use the [migration primitives](../src/gym/adapters/sqlite_migrations.py) for layout preflight, WAL initialization and transactional DDL; recheck the owned schema while holding the migration lock. The [financial schema owner](../src/gym/adapters/persistence/store_schema.py) retains versions 1 to 4, with no reset or squashing. A read-only live database may expose committed WAL frames; use immutable mode only for separately verified quiescent snapshots. Layout checks do not replace journal replay, domain validation or operator backup and recovery. See the [maintenance checkpoint](../../docs/research/2026-12-10-storage-ownership/README.md) for tested and untested owners.

The [market schema owner](../src/gym/adapters/market_schema.py) retains versions 1–8 and the historical optional extension groups. The [research protocol](../src/gym/services/research_protocol_schema.py), [research ledger](../src/gym/services/research_ledger_schema.py) and [worker queue](../src/gym/services/research_jobs_schema.py) own their distinct historical schemas. The shared layout checker derives expected structures from these owners' DDL; it checks columns, table-level uniqueness and foreign-key declarations, and named index/trigger definitions. It permits extra nonunique performance indexes on owned tables, but rejects foreign tables, changed guards and incomplete extension groups. This does not certify every CHECK constraint, persisted row, storage medium or operator's custom schema. Do not initialize a foreign store to silence an ownership error.

Current read-only research scripts use the literal-path reader; run them from the installed application environment. Raw compression remains a required dependency for archive operations, not for SQLite-only inspection.

### Legacy receipt migration (operator machine only)

Older commands launched from `gym-core/` without `--data` may have written
`gym-core/data/live/backup_status.sqlite3`. This is a **separate** SQLite
receipt journal, not the canonical `data/live/backup_status.sqlite3`.
Stop the collector, research workers, backup commands, and other writers before
migration. Inspect both files and make a recoverable copy of the legacy store.
If the canonical file does not exist, use SQLite's **backup API** to copy the
legacy database to a new canonical file, verify the receipts and immutable
triggers, and only then archive the legacy file. Do not simply copy an open
SQLite database: WAL sidecars can contain committed data. If both journals
exist, **do not overwrite either file or concatenate SQLite files**; reconcile
the immutable receipts with an operator-reviewed migration. Preserve all
other files under the old data root until their owners are identified.
This repository change does not move databases on a running machine.

Tool-cache cleanup must preserve live and DEMO stores, protected Executor
ledgers, credentials, backups, immutable run artifacts and signed recovery
evidence. Tracked design references remain project sources.

Backup/restore receipts are append-only, bounded and sanitized. Current status
selects the latest recorded time, independent of append order. Segment coverage in restore and drill reports counts only closed segments with a stored digest. Open segments are not copied.
A receipt does not
prove current archive availability, independent origin or runtime recovery.

| Owner | Format | Contents |
| --- | --- | --- |
| Market collector | `market.db`, SQLite WAL | Instruments, specifications, quotes, trades, candle vintages, quality, rule history and raw-segment manifests |
| Research services | `research.sqlite3`, `research_protocol.sqlite3`, `experiments.sqlite3` | Hypotheses, jobs, alerts, evaluations, outcomes, observations and experiment events |
| Operator journals | `external_journal.db`, `offline_reviews.db`, `venue_facts.db`, `backup_status.sqlite3` | Account/order observations, ticket reviews, venue facts and backup receipts |
| Trial and fair-price journals | `trial_ledger.sqlite3`, `fair_price.sqlite3` | Research selection attempts and fair-price observations |
| Paper sweep | `sweeps/<from>_<to>.sqlite3` by default | Local sweep results; `gymctl paper-sweep --out` can set another path |
| Probe budget | `probe_budget.db` | Local probe loss limits and budget records |
| Financial PAPER ledger | Service-owned SQLite through `FinancialStore` | Canonical native accounting transactions, lots, order evidence and reconciliation; schema 4 |
| Persistent PAPER workflows | `experiments.sqlite3`, registry schema 1 | Account operations/states, controller cycles, evidence and horizon reviews, paired transfers, notification outbox and embedded financial snapshots |
| Investigation checkpoints | `investigation.sqlite3` | Charter, immutable command attempts, checkpoints and bounded artifact bytes; single-file DELETE journal |
| Protected Executor | SQLite through `exec-store` | Native execution ledger; owned by the protected service |
| Raw collector archive | `raw/YYYYMMDD/*.jsonl.zst` | Original public WebSocket/REST messages with sequence, receipt time and message hash |
| Research artifacts and configuration | Individual JSON files | Immutable run receipts and portable declarative settings; not appendable JSONL journals |

Market schema 4 adds a singleton committed collector-publication watermark.
Each complete multi-market tick, its quality/unit-rule effects and the watermark
commit in one SQLite transaction. A failed tick rolls back its normalized writes
and restores its cached tops/unit state. Prospective readers use one read snapshot
for the watermark, quotes, specifications and rules, and do not infer that a
wall-clock deadline proves the collector has published through that time.
Market schema 6 adds indexes for trade event windows and cross-market quote
windows. Schema 7 adds nullable bid and ask raw-message references. The current
writable schema is 8: it records independent source/receipt clocks, instrument
reality vintages, global reference observations, and archive state and dataset
pins. Legacy clock fields remain unproven where their original provenance was
not stored; migration does not invent receipt or source timestamps.

The read-only `MarketDB` opener accepts schemas 6, 7 and 8 for their explicitly
supported replay paths. Current publication writers require schema 8. Upgrade
older stores through the normal writable open after preserving a consistent
backup; read-only access never runs migrations. Future schema versions are
refused in both modes. Features requiring schema-8 fields must not infer those
fields from a legacy store. An empty publication table still means no committed
watermark; quiet-period scans stay quote-driven.
Quote and candle observations are immutable.
Raw audit segments retain their existing ownership.

### Initialization and inspection ownership

`adapters/sqlite_migrations.py` owns bounded retries for SQLite WAL setup and
execution of fixed schema statements without releasing the caller's transaction.
Market, financial, research, protocol, experiment, offline review, external
observation, trial, fair-price, venue-fact, probe-budget and holdout owners reuse
those primitives. Their schemas, validation, migrations and authority remain
with their individual owners. Initializers decide whether to create or migrate
only after acquiring `BEGIN IMMEDIATE`; probe schema and its immutable initial
loss limit commit together. A failed initialization rolls back its schema work.

Experiment journal structure is defined once in
`services/experiment_registry_schema.py`. `ExperimentRegistry` is the writing
owner; `ReadOnlyExperimentRegistry` performs existing-journal inspection without
initialization, migration or journal-mode changes. PAPER/workspace readers,
model provenance, thesis queue and thesis-monitor delivery share that opener.
Read-only mode retains committed WAL visibility. It must not use SQLite's
immutable-file mode on a journal that can still have a live writer.

The experiment registry's schema 1 and the native `FinancialStore` snapshot's
schema 4 are separate formats. Account reports refer to the verified financial
snapshot; the registry does not become a second balance ledger. Paired transfers
publish both account states and their common result in one registry transaction.
Controller, review and notification records refer to canonical account/state
identities within this journal.

The notification outbox records immutable queued intent, delivery attempts,
outcomes, operator reconciliation and acknowledgement. An unknown delivery
outcome requires reconciliation before another attempt; replaying an exact
attempt does not send again. Notification records do not update financial
balances. The source entry points and operational commands are described in
[the PAPER account guide](../../docs/paper-accounts.md); storing an outbox record or reading
this documentation does not authorize an external message.

Backup receipts and investigation checkpoints deliberately retain their own
transaction and single-file policies. Temporary PAPER snapshots, copied market
inputs and sweep outputs are artifacts owned by their producing services, not
alternative live money stores. Removing duplicate initialization code does not
authorize merging these databases, deleting historical observations, or resetting
any journal's authority or revision history.

### Persistent PAPER history migration

Unmigrated accounts retain the legacy 128-revision and 8 MiB inline snapshot
limits. `paper-history-migrate` explicitly changes storage for one account after
checking owner, mandate, account and expected revision. It adds an immutable
migration record without changing capital, account revision, prior state IDs or
historical receipts. Future snapshots use content-addressed 4 KiB pages and
manifests in the existing experiment journal transaction. The migrated bounds
are 65,536 account revisions and a 128 MiB current financial snapshot. New
admissions require four MiB of remaining snapshot capacity; already admitted
closure paths retain their separate recovery rules.

`paper-history-storage` verifies saved history and reports logical snapshot
bytes, referenced unique pages and manifests, and event bytes. Snapshot page
events are shared within a store, so event-byte totals identify their allocation
scope. Verification still depends on history size. These limits and the retained
130-cycle synthetic continuation witness do not establish unlimited storage or
month-long active trading. Retain existing migrations and historical bytes:
additive compatibility and exact retry are required even after newer storage
formats become available.

Pages can be shared by accounts in the same store. Preserve the whole journal
and its referenced manifests/pages in backup and restore. The inspection's
unique referenced-page counts describe the selected account, while its shared
event-byte allocation includes all snapshot page/manifest events in the chosen
store; that number is not exclusive per-account storage.

The remaining application JSONL is a compressed audit archive, not a query
database. Normalized SQL rows already hold the fields used by the application
and refer back to raw messages through segment/sequence references. Closed
segments have byte counts and SHA-256 hashes in SQL. Rewriting them into SQL
would duplicate that projection and its reference/backup contracts. Keep the
archive and its SQL index together when backing up or restoring.

Collecting every market writes roughly 200 MB of raw archive per hour. The collector
stops with a clear error when its volume has less than 5 GiB free, instead of filling
the disk. Move finished days elsewhere with
`gymctl raw-move --before YYYYMMDD --to <other-drive-folder>`; it never moves the
current UTC day and refuses if a destination day already exists. Segment files are
created exclusively, so two writers in the same hour can never share one file.

Use `gymctl research raw-replay-audit <input.json>` to check stored trades and book
sides against closed frames for a single market and a bounded receipt interval.
The input fields are `symbol`, `from` and `to`, with zoned timestamps and an exclusive
end. Set the optional `archives` array to the directories containing any relocated
day folders. The audit searches the store's `raw` directory first and verifies the
segment hash before comparing referenced rows.

### Research backup

The executor-ledger backup does not cover research data. `gymctl backup-research <folder>`
takes one encrypted snapshot of every SQLite store in the data root (SQLite backup API, one
read transaction, safe while the collector writes), packs the other files (runs, studies,
journals; never `*.dpapi` key files or SQLite side files) into an encrypted archive, and
copies each closed raw segment once, after re-checking it against its manifest hash. A
corrupted segment is reported and not copied. Containers are scrypt + AES-256-GCM with the
name and plaintext hash in the authenticated header, so a swapped or edited file fails.

`gymctl research-restore-drill <folder>` decrypts and verifies the newest snapshot and the
newest segments in a temporary folder; `gymctl restore-research <folder> --to <empty>`
rebuilds a data root that `gymctl doctor` can check. The destination must be on another
drive unless `--allow-same-device` is given for a cloud-synced folder.
`scripts/windows/Install-ResearchBackupSchedule.ps1` schedules backup plus drill nightly
with the passphrase sealed by `gymctl key set-backup`. Keep a copy of that passphrase off
the machine: the sealed copy is lost with it.
