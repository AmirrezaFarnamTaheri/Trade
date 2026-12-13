# Repository maintenance and persistence ownership checkpoint

Continuation from `997e4717ddbd00cb9d4e919b7af4a7bdb9dd5101`, tree `8d2e409a2b98a2c76b85691261c59adbd026a7f6`. This is a scoped maintenance checkpoint, not a declaration of full roadmap acceptance.

## Consolidation and behavior

| Previous mechanism | Current owner | Disposition |
| --- | --- | --- |
| Individually assembled SQLite URIs and creating financial readers | [SQLite access adapter](../../../gym-core/src/gym/adapters/sqlite_access.py) | Literal paths, explicit read-only/live-WAL or immutable snapshot semantics, and existing-file-only mutation. Caller-specific timeout, trust and artifact policies remain. |
| Financial DDL distributed among contracts, lifecycle audit and store | [Financial schema owner](../../../gym-core/src/gym/adapters/persistence/store_schema.py) | One migration owner, unchanged schema version 4, explicit historical upgrades; retain compatibility import names and journal verification. |
| Repeated preflight and write transaction plumbing | [SQLite migration primitives](../../../gym-core/src/gym/adapters/sqlite_migrations.py) | Reject foreign layouts before WAL changes in the financial, external, venue-fact, offline-review, probe, trial and holdout owners. Reuse shared primitives without merging separate authorities. |
| Three legacy forward JSONL readers | [Snapshot and record I/O](../../../gym-core/src/gym/adapters/snapshot_io.py) | One fail-fast legacy parse contract; the corruption-counting modern reader remains distinct. |
| Two PAPER snapshot copy loops | [SQLite access adapter](../../../gym-core/src/gym/adapters/sqlite_access.py) | Shared backup primitive; both callers retain their own head/reconciliation checks, artifact metadata and bounds. |
| Independent and shared-capacity replay intent limits | [Replay results owner](../../../gym-core/src/gym/services/autonomous_paper_results.py) | One 4096-intent limit; independent and shared-capacity execution remain different. |
| Market-report and execution-research store opening | [Market store adapter](../../../gym-core/src/gym/adapters/store.py) | One existing-store, read-only constructor; private handler names remain available. |
| Bybit and Nobitex text receive loops | [Socket batching](../../../gym-core/src/gym/services/ws_batches.py) | One timeout/terminal-frame/text-filter implementation; venue-specific subscription, reconstruction, heartbeat, timeout and reconnect policies remain. |
| Unreferenced private dashboard JSON loader | [Dashboard](../../../gym-core/src/gym/services/forward/research_dashboard.py) | Removed after tracked Python consumer scan; current evidence loader is unchanged. |
| Import and duplicate inventory blind spots | [Structural audit](../../../scripts/audit_repository_structure.py) | Active application scripts and root task entry point included; nested module/class imports examined; shorter substantive cross-module AST matches listed separately. |

## Evidence and validation limits

The new [maintenance boundary witnesses](../../../gym-core/tests/test_maintenance_boundaries.py) cover escaped filenames, missing-store refusal, foreign schema rejection without persistent modification, legacy upgrades, WAL-visible copying, parsing and replay limits, and terminal-frame/timeout behavior. The available Python 3.13 regression cohort passed 139 tests (including 43 of the new parameterized cases); the one work-estimator witness failed to import because `zstandard` is absent. All 30 Node UI tests passed. The repository's offline locked Python 3.11 command fails at interpreter resolution; Ruff, the full dependency-backed suites, native toolchain, Windows host, and full independent review remain unavailable. New tests are not disabled in the repository. Earlier counts overlap and do not qualify this source.

The expanded tracked-source audit counts 729 active code files, 491 application Python modules, no eager import cycle, no exact duplicate groups containing active code, and no long or substantive short exact Python body candidates at the stated thresholds. Five deferred import clusters remain for explicit semantic/consumer review. Forty-one historical duplicate-byte groups remain deliberately retained. This is static, exact-match evidence, not proof of no semantic duplication, unused code, dynamic callers or undocumented external consumers. It does not substitute for Rust/PowerShell/browser runtime qualification.

No existing migration was squashed, no financial or market data was deleted, no schema version was bumped, no historical report was rewritten, and no protected authority or acceptance criterion changed. Some other schema owners (market, research protocol, research ledger and worker jobs) still need complete ownership-preflight and failure/recovery review under their locked dependencies. Legacy schemas are distinct contracts, not parallel financial engines. Review actual operator files and external consumers before retirement. The [maintenance policy](../../maintenance-and-retention.md) and [local historical staging receipt](../2026-12-10-roadmap-closure/README.md) require independent custody and recovery evidence before pruning. Local staging alone cannot meet this gate.

## Remaining roadmap

See the [current overlay](roadmap-overlay.json) and prior [scoped risk checkpoint](../2026-12-10-scoped-risk/README.md). All 133 original recommendation and 28 capability full-acceptance flags remain unchanged. Mandatory all-scope controller risk, capital-lease/contingent/protective/multi-leg risk, external order saga, canonical multi-currency settlement and cross-venue netting, specialized product lifecycles, document semantics and sector valuation remain engineering work. Authentic permitted data, owner facts, prospective validation, independent custody and actual installed-host/financial authority are separate requirements. RL0/RL1 NO_ADOPTION, external NO_RUNTIME_REPLACEMENT and the protected 8 February 2027 checkpoint remain intact.

The local commit and external bundle preserve the existing ancestry. Publication and exact-head CI remain pending; old hosted validation applies only to its own head. No merge or financial operation is claimed.
