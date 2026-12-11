# Remaining dependency groups: disposition and bounded consolidation

## Result and scope

The structural inventory at `c07e28203f785cfad37cd11f42e3f8246b0eb590`
contained eight deferred-inclusive import groups, no eager import groups, and
no exact duplicate Python function-body candidates. This review traced the
imports in all eight groups against their actual callers and the existing
architecture decisions. It repaired three reverse ownership relationships and
retained five groups with the reasons below. Reducing the graph to zero cycles
is not an acceptance condition.

The source is in a separate worktree branched from that commit. The parent
worktree, ongoing CLI work, historical research receipts, registered studies,
checkpoint protocol, frozen `domain/paper_ledger.py`, native wire formats,
account schemas and migration versions were not edited by this change.

The controlling design records remain
`docs/current-ownership.md`,
`docs/architecture/codebase-structure-review.md`, and
`docs/research/2026-12-09-roadmap-implementation/architecture-decisions.md`.
In particular, OV-02, OV-08 and OV-11 preserve distinct economic conventions,
source identities and compatibility interfaces. This review does not convert
source tests into installed-host, financial or custody authority.

## Disposition of every observed group

| Observed group | Finding | Disposition and retained contract |
| --- | --- | --- |
| `accounting.capital`, `accounting.double_entry_ledger`, `accounting.order_attempt`, `forecasts.proposals` | The returning edge from `capital` to `CapitalBudgetRequest` is inside `if TYPE_CHECKING`, with postponed annotations. `JournalPosting`, lease terms and order events are otherwise owned by their existing accounting modules. | **Retain.** There is no runtime import cycle to repair and no duplicate capital or posting engine. Moving the request merely to erase a type dependency would obscure the separation between unprivileged proposals and canonical ledger effects. Exact quanta, lease lifecycle and rank semantics stay unchanged. |
| `paper_account_transfer_records`, `paper_history_storage`, `paper_order_records`, `persistent_paper`, `persistent_paper_decisions` | Account history calls order and transfer lineage checks. Transfers call canonical snapshot verification before considering both account legs complete. Migration calls the same account history and verification under the existing transaction and journal lock. The facade delegates continuation to its decision owner. | **Retain the canonical verification composition.** These are not parallel financial journals or competing migration systems. The shared family string is an immutable record contract. This review does not rename it, rewrite old states, bypass paired transfer barriers, change explicit migration admission, or duplicate snapshot replay into a new helper. Durable-history review remains with its implementation owner. |
| `paper_controller`, `paper_controller_cycle`, `paper_native_controller`, `research_process` | The parent controller owns worker lifetime, heartbeats and deadline bounds; the isolated process dispatcher calls the requested cycle or native-producer action. The native convenience entry point composes an ordinary controller plan. The cycle checks the producer's exact plan binding before accepting a source. | **Retain process-boundary composition.** A static graph includes imports that execute in separate parent and child paths. No duplicate scheduler or native execution engine was found. Moving generic worker ownership or introducing plugin dispatch to remove these edges would broaden a security-sensitive seam without changing a demonstrated defect. Worker bounds, saved receipts and pending-recovery barriers remain explicit. |
| `opening_trade_ledger`, `performance`, `portfolio_diagnostics` | Performance contained shared receipt FIFO routines, portfolio diagnostics imported them, and performance called the aggregate diagnostics. The exact opening-lot routine also imported fee classification back from performance. | **Consolidate into `domain/trade_ledger.py`.** The common receipt owner now holds the existing historical Decimal FIFO, exact rational FIFO, booked gross-amount resolution and fee-currency classification. Performance and diagnostics import it directly. `opening_trade_ledger.py` remains a compatibility export. This is report reconstruction only; it creates no postings and does not replace `FinancialStore`, `WorkflowOMS` or the frozen reference ledger. |
| `arm_preflight`, `doctor`, `trading.shadow_portfolio_journal` | Preflight composes doctor checks; doctor includes the existing ticket-feasibility diagnostic. Shadow reads and validates the declared owner policy and uses the same feasibility diagnostic. The quote validator has one implementation, used with the caller's explicit freshness bound. | **Retain the existing diagnostic composition.** The import graph does not show recursive execution of full preflight or a second policy/feasibility implementation. The shared quote rule checks event and availability clocks, positive finite depth, spread and flags. Native service-side authority remains separate. No change is made to reference-cohort manifests, shadow policy interpretation or the deliberately different 2-second preflight and 30-second shadow quote bounds. |
| `blend_strategies`, `registry` | The registry constructs a blend; the blend requests registered default constructors only for names in its closed `MEMBERS` allowlist. That list excludes `signal-blend` and context-dependent strategies. | **Retain bounded factory composition.** This is deliberate construction through the canonical parameter validator, not unbounded nested-blend recursion or a duplicate registry. Signal members still use their dedicated adapters. Parameter validation, default values, volume policy, version and configuration hash remain unchanged. |
| `autonomous_paper_replay`, `autonomous_paper_shared` | The replay dispatcher selected the shared-capacity path, which imported conservation and report construction back from that dispatcher. | **Extract `services/autonomous_paper_results.py`.** Both paths now import the result owner directly, while the original dispatcher still exposes the old imported names. Independent `/1` scenarios and shared receipt-budget `/2` replay remain separate execution contracts. Treasury partition conservation, native artifact serialization and authority disclaimers retain their previous statements. |
| `evidence`, `trial_governance` | The dashboard evidence service composed trial-budget information, while registration imported that dashboard service solely for the trial-log parser and path. | **Extract `services/trial_catalog.py`.** Dashboard and governance now read the same parser directly. `evidence` preserves its original path, parser and private parsing exports. Registered-row grammar, probability precedence, verdicts, packaged missing-log fallback, passive monitors and trial-budget limits remain unchanged. No historical log is rewritten. |

## Changes and compatibility

The three added owners are cohesive calculations or readers. They introduce no
new persistence, transport, plugin registry, application service or dependency.
The old callable signatures and import paths remain available. Existing public
entry points continue to compose the same results. No recorded artifact is
retagged with the new source identity.

The receipt owner deliberately retains two arithmetic paths. Cash-only legacy
receipts use the existing 28-digit Decimal context; declared opening inventory
and explicit exact reconstruction use the existing Fraction calculations and
160-digit text conversion. A common module is not a claim that the two historical
contracts are interchangeable. The optional opening lot, fee/rebate currency,
booked quote posting, FIFO cost allocation and rejection behavior are unchanged.

All sixteen moved function definitions were compared with the baseline AST.
They match after removing only the old intra-function owner imports. Ten are
receipt-ledger definitions, three are replay result definitions and three are
trial-log parsing definitions. All computation and report construction
statements are retained.

Existing import names are preserved, but unknown external consumers and
monkeypatches of private module globals cannot be certified from repository
tests. The existing source-identity contracts still detect package changes.
Historical cohorts and pinned checkpoints must use their retained source; this
change does not weaken those checks.

## Verification

The pre-change behavioral set passed **156 tests in 19.97 seconds**. The final
focused set passed **215 tests in 22.46 seconds**. It includes:

- Both autonomous replay modes, treasury partitioning, immutable source capture
  and shared receipt-capacity behavior.
- Opening inventory, performance, Decimal/rational FIFO, booked notional and
  portfolio attribution/error handling.
- Trial evidence, registration budgets, passive forward monitors and alert
  behavior.
- Existing architecture/import-boundary checks, including frozen source hashes.
- Sixteen full pre-extraction receipt outputs or rejection messages, compared
  at ambient Decimal precisions 6 and 160, covering empty and partial inventory,
  full flattening, rebates, base fees, legacy received-asset fees, rounded
  receipts versus booked amounts, exact thirds, overdraws, duplicate/missing
  postings, unsupported fee currency and a fill preceding the opening lot.
- Clean-process imports proving the three shared owners do not import their
  former dispatch/presentation facades, retained import identities, and a
  dashboard/registration trial-budget agreement case.

The final test command was:

```sh
env PYTHONPATH=src:tests /workspace/scratch/3774ab1f4c05/Trade/gym-core/.venv/bin/python -m pytest -q tests/test_structure_owner_parity.py tests/test_trial_evidence.py tests/test_trial_governance_and_alerts.py tests/test_autonomous_paper.py tests/test_autonomous_paper_shared.py tests/test_opening_inventory.py tests/test_performance.py tests/test_followthrough_performance_contracts.py tests/test_portfolio_token_and_fault_recovery.py tests/test_architecture.py tests/test_followthrough_architecture.py tests/test_import_boundaries.py
```

Ruff passed on every changed Python source and test file. `git diff --check`
passed. The repository structure inventory reports **five deferred-inclusive
groups, zero eager groups and zero errors** after the extraction. Its tested
active-source manifest is recorded in `structure-validation.json`.

This is scoped source and local Python validation. The parent integration run
must validate the combined source tree. This change adds no assertion of a
Windows build, installed controller, real notification delivery, market
performance, funded authority or live venue activity.
