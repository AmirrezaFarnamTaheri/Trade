# Architecture dependency remediation — recoverable work log

Status: scoped implementation and verification complete, 8 December 2026. Agent: financial_remediation, second bounded assignment from root. No commit or runtime-path retirement performed.

## Scope and ownership

Read R12/ARCH-03 hidden reverse-facade dependency findings and R19 retirement evidence, inventory all listed reverse lookups, and migrate bounded real dependencies to explicit leaf ownership or dependency injection while preserving public compatibility seams. Assess retirement only with proof; do not delete possible external callers.

Work only in `Trade-follow-through`; historical `Trade`, `tradinggym-audit` and `tradinggym-research` stay immutable. Root reserved collector catalog/streams, adapters segments, store replay, portfolio replay/helpers, account maintenance and necessary explicit leaf modules/direct callers/tests. Coordinate overlap before source edits. Do not edit forward, Desk, governance, instant-gate, operations or root report areas.

## Checkpoint

- Created recovery log before reading sources. Financial first assignment is complete: `02-financial-remediation.md`, original/final probe receipts and 134-test pass log are available.
- Next: read exact architecture findings/roadmap, map listed reverse facade lookups, inspect existing golden/parity tests, then choose bounded migrations.
- Read ARCH-03, related Q08, R12/R19 roadmap rows, architecture consolidation guidance and the synthesis correction forbidding retirement of uncertain runtime paths. The original 1,651-row disposition register contains 1,645 generic retain decisions, one frozen-byte retention, three reversible corrections, one checkpoint retention and one external-consumer review; **no runtime implementation was proven dead**.
- Reproduced the exact public-import failure in an isolated Python process: importing `collector_catalog.parse_asset_count` and calling `"2"` raises `KeyError: gym.services.collector`. Saved traceback and seven-module source-hash inventory to `07-architecture-before.json`.
- Root confirmed the companion facade files are unowned and approved bounded compatibility-preserving edits. Existing tests dynamically replace facade clocks, pending-write limits, reference intervals, disk floors, observation budgets and `_write_lots`; these seams must continue to work after eliminating back-pointers.
- `remaining_ledger` reports the seventh module, `forward/champion_forward_scorer.py`, already lost its reverse lookup when Q07 removed score-time candle reads. That migration belongs to its separate evidence receipt and will be included in the unified seven-module inventory.
- Implemented the six owned migrations and retained every existing runtime module path. Extracted `collector_policy.py` and `storage_policy.py` as leaf constant owners; library dependencies are now ordinary imports. Facades pass narrowly scoped dependencies or override documented hooks without a helper looking up its facade.
- Existing compatibility and parity verification: **188 passed in 17.22 seconds**, including import boundaries, frozen source/checkpoint hashes, frozen paper run/output identity, single-engine parity, all known clock/limit/fault-injection seams, transaction rollback, raw hashes, portfolio budget checks and CLI workflow callbacks. Receipt: `07-architecture-pytest-01.log`. Three existing aiohttp receive-timeout deprecation warnings remain; no failures.
- Fresh-process regression first run: 11 passed and 3 failed solely because new fixtures expected `+00:00` whereas the unchanged canonical timestamp format is six-digit microseconds plus `Z`. Corrected those assertions; no production clock or receipt formatting changed. Receipt: `07-architecture-pytest-02.log`.
- Final fresh-process/regression verification: **14 passed in 0.87 seconds** (`07-architecture-pytest-03.log`). Six helpers execute without importing their former facade; an AST guard covers all seven named modules, and an injected Collector clock controls persisted publication time independently of facade-clock replacement. Owned-file Ruff and scoped `git diff --check` pass.

## Seven-module disposition

| Audit module | Final dependency owner | Disposition and compatibility |
|---|---|---|
| `services/collector_catalog.py` | `collector_policy`, Wallex adapter, direct standard libraries; supplied actor clock | Migrated; direct `parse_asset_count`, `select_universe`, `RestRate` work without Collector import. Facade public exports and rate-clock seam remain |
| `services/collector_streams.py` | Direct venue/event/library imports and explicit actor clock/interval/queue-limit methods | Migrated; reference normalization independently importable; live supervisor and existing post-construction monkeypatch tests pass |
| `adapters/segments.py` | `storage_policy`, `hashlib`, narrow archive-store protocol | Migrated; standalone forecast works without store facade. Store retains thin writer/forecast adapters for historical disk-floor injection |
| `adapters/persistence/store_replay.py` | `store_order_audits._write_lots` through `_persist_lots` hook | Migrated; FinancialStore explicitly forwards its old lot-write fault-injection seam. Existing atomic rollback regression passes |
| `services/portfolio_replay/replay_helpers.py` | Explicit positive observation-limit argument passed through request/setup/reporting | Migrated; portfolio facade limit overrides remain honored, with no imported-module state lookup |
| `services/forward/champion_forward_scorer.py` | Immutable journal observations after Q07 correction | Migrated by `remaining_ledger`; no direct edit by this agent. Unified seven-file guard confirms lookup absence |
| `commands/account_maintenance.py` | Explicit callable clock, defaulting to leaf `domain.model.now_utc` | Migrated; maintenance facade keeps its public functions and dynamically forwards the historical clock seam |

## Compatibility removal criteria

Facade imports, class adapters and command wrappers are retained because internal CLI/service/test callers exist and external consumers are not fully inventoried. Removing a facade later requires an explicit versioned migration, internal/dynamic/script/Windows/CI consumer checks, external notebook/API evidence, frozen-lineage/checkpoint review, parity receipts and a reversible compatibility decision. Reaching a calendar date alone does not satisfy those conditions.

## Verification commands

All pytest commands use the isolated-worktree `PYTHONPATH`, worktree `gym-core` cwd, audit virtualenv interpreter, `OPENBLAS_NUM_THREADS=1`, and a dedicated `tradinggym-follow-through/test-tmp/architecture-*` base directory. The broad command selects:

```text
test_import_boundaries.py test_architecture.py test_collector_catalog.py test_rest_rate.py
test_collector_maintenance.py test_collector_websocket.py test_collector_publication.py
test_bybit_reference_collector.py test_historical_metadata.py test_storage_guards.py
test_financial_store.py test_portfolio_workflow.py test_portfolio_fx_risk.py
test_portfolio_venue_portability.py test_portfolio_mixed_route.py test_portfolio.py
test_portfolio_rules.py test_run_identity_golden.py test_single_engine_parity.py
test_account_workflows_callbacks.py test_market_workflows.py test_regressions_safety_boundaries.py
```

The focused command selects `tests/test_followthrough_architecture.py`. The structured receipt contains source hashes and the exact selected files.

## Migration design

- Collector constants become a leaf policy module; catalog/stream helpers import libraries directly. Collector supplies explicit clock/monotonic and bounded queue/reference interval methods, preserving facade monkeypatch behavior. Public catalog exports remain.
- Segments use direct hashing, a narrow archive-store protocol and leaf disk floor. The store facade retains a thin class/function adapter for its historical disk-floor seam.
- Financial replay calls a narrow lot-persistence hook; its default owner remains `store_order_audits`, and FinancialStore keeps the old public fault-injection seam through an explicit override.
- Portfolio request/setup/reporting carry an explicit observation limit; the facade supplies its existing limit without leaf lookups into imported modules.
- Account maintenance functions accept an explicit clock; the maintenance facade forwards its clock through compatibility wrappers.

## Retirement decision so far

Retain all existing runtime module paths and public facade exports. Only the hidden lookup mechanism is being removed. R19's external notebooks, scheduled tasks, Windows consumers and February 8 continuity constraints do not have sufficient new evidence for additional module deletion or moves.

## Remaining

No scoped R12 implementation task remains. Root integration remains separate. The forward owner's final Q07 receipts are now attached below. R19 is assessed with no additional runtime retirement justified by available evidence; uncertain paths and public seams stay in place. R13/R17 documentation and rights follow-through is the next assigned task, with its own `10-documentation-rights.md/.json` recovery files.

## Forward owner final receipt

`remaining_ledger` completed Q07 and related forward/data checks with **100 integration tests passed (including 38 new tests)**, scoped Ruff and diff checks clean. The seventh facade removal is documented in `05-forward-data-remediation.md` and `05-forward-data-results.json`, with JUnit in `05-forward-test-results.xml`. Their hashes are recorded in the architecture JSON. The architecture regression also independently guards all seven modules against the old reverse lookup.

### Forward receipt refresh

The forward owner refreshed its three evidence files after scorer refactoring and virtual-paper metadata: 100 tests passed in 2.66 seconds; scoped checks passed. The JSON checkpoint retains previous receipt hashes and adds the refreshed hashes and the owner engine manifest. That 449-file engine snapshot predates later microstructure corrections; root must use a final-source snapshot for whole-project integration claims.

### Final forward snapshot refresh

The final forward-owner receipt passes100 tests in2.17 seconds and includes the frozen policy/microstructure sources. The JSON checkpoint retains prior receipt history and the current three artifact hashes, final engine-manifest hash and449-file digest9f6751bd80fb98afe668f36b086c5e18068a09438bab682ce590f44a5ba93325. Historical journals and cohorts remain unchanged.
