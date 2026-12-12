# Review completion and repository consolidation

**Date: 10 December 2026, Asia/Tehran.** This packet answers the two supplied progress reviews and the subsequent request for repository-wide consolidation, stale-code/document cleanup, migration review and component ownership. It supplements the original acceptance registers; it does not rewrite their criteria or mark broad product/research acceptance complete by counting commits or tests.

Current operational guidance is in [PAPER accounts](../../paper-accounts.md), [current ownership](../../current-ownership.md), [storage](../../../gym-core/docs/storage.md) and [maintenance and retention](../../maintenance-and-retention.md). [Research navigation](../README.md) distinguishes those guides from historical evidence.

## Implementation delivered in this continuation

| Area | Implemented result | Evidence and limit |
| --- | --- | --- |
| Published review corrections | New decisions respect predecessor publication and native consumption; workspace inspection uses a supported existing read-only registry | [R1/R2 review](../2026-12-10-continuation-next/workers/published-review-corrections/report.md); historical exact retry remains distinct from a new decision |
| Recurring PAPER control | Native permitted local-market producer, fresh input publication, durable intent, rolling limits and bounded repeated canonical account cycles | [Earlier implementation packet](../2026-12-10-continuation-next/checkpoint.md); installation and long-running intended-host operation remain external acceptance work |
| Native order continuity | Admitted commitments, partial/late observations, cancellation/replacement and terminal settlement retain canonical OMS/accounting and exact recovery | [Order contract](../2026-12-10-continuation-next/workers/order-continuity/contract.md); no external venue execution transport is inferred |
| Treasury lifecycle | Explicit reserve resize/release, due-obligation initiation, settlement/return and changed-access admission | [Treasury contract](../2026-12-10-continuation-next/workers/treasury-actions/contract.md), [independent review](../2026-12-10-continuation-next/workers/treasury-independent-review/report.md); declared USDT PAPER scope |
| Durable history | Explicit per-account page-storage migration; immutable prior IDs; bounded lazy history; atomic page/state publication | [Implementation and measurement](workers/durable-controller/report.md), [independent review](workers/history-independent/report.md); 65,536 revisions/128 MiB current snapshot, history-dependent full verification |
| Broader declared spot | Account/decision `/2` pins instrument precision, lot/tick/notional terms, fee and settlement validity; native source producer uses those terms | [Implementation](workers/spot-instruments/report.md), [independent corrections](workers/spot-independent/report.md); `paper` spot with USDT quote, declared rather than authentic venue terms |
| Paired transfers | Same-owner/same-journal source and destination revisions, protected transit, atomic acknowledgement and exact retry | [Contract](workers/treasury-products/contract.md), [independent marker review](workers/transfer-independent/report.md); multi-currency/cross-journal/real venue settlement remains outside this contract |
| Holdings evidence review | Permitted native observations are bound to verified holdings and exact materiality/routing contracts | [Intelligence report](../2026-12-10-continuation-next/workers/intelligence-routing/report.md); declared association and literal rules do not establish general financial understanding |
| Horizon scenarios | Native capital arbitration protects cash, fees, reserves, holdings and pending commitments across declared objectives | [Contract](workers/horizon-review/contract.md), [review](workers/horizon-review/report.md); observational scenario inputs do not promote a strategy or execute orders |
| Notification outbox | Immutable queue/attempt/outcome/ack history, exact retry, uncertain-outcome reconciliation and explicit HTTPS destination pin | [Contract and validation](workers/notification-outbox/report.md); no real recipient send or human identity verification occurred |
| Public interfaces | One PAPER command owner; CLI financial operations and notification lifecycle; verified account workspace displays history mode, terms, pending transfers and horizon freshness | `test_workbench_account_extensions.py`, `test_workbench_notifications.py`, `tests/ui/paper-workspace.test.cjs`; HTTP/UI read view remains separate from explicit financial writes |

## Repository consolidation

The baseline inventory covered 3,407 tracked files and 477 active Python modules. It found ten deferred-inclusive import groups, no eager top-level import cycles, no exact duplicate active source files, and 42 duplicate file groups dominated by retained evidence. These are diagnostic observations at the recorded baseline, not proof that semantic duplication or unobserved external consumers do not exist.

The cleanup addresses mechanisms with demonstrably shared ownership:

- PAPER parser/dispatch implementation moved into `commands/paper_accounts.py`; public command names remain available.
- Producer source-rights validation has one owner. The execution handler accepts an injected clock instead of importing its dispatcher. These remove two reverse dependency groups.
- SQLite journals share the existing WAL retry and transactional schema primitives. Experiment schema inspection and read-only opening have one owner. Initialization is rechecked under a write lock, and the initial probe limit commits atomically with its schema.
- `gym-arm` and `gym-review` use the same authenticated fixed-size control exchange already used by `gym-submit`, preserving codecs and caller deadlines. Distinct custody, STOP and variable-size readers retain their contracts.
- Receipt FIFO reconstruction, autonomous result/conservation reporting and trial-log parsing have direct shared owners. Sixteen moved functions preserve their computation statements; both historical Decimal and exact rational modes remain. Five deferred dependency groups are retained with explicit process, lineage, diagnostic, factory or typing reasons in the [complete structural disposition](workers/notification-outbox/remaining-structure-dispositions.md).
- Current operating instructions and source ownership are consolidated into active guides. Historical investigations retain dates, source identities, original failures and negative results. Missing historical navigation is repaired through exact restoration or explicit resolution records.

The [persistence review](workers/persistence-consolidation/report.md) inventories 38 modules and 78 direct SQLite connection sites, with explicit retention of separate market, financial, research, job and custody schemas. Its initial fixes address ten reproduced concurrency/partial-initialization failures. The [Windows client disposition](workers/notification-outbox/windows-structure-review.md) explains why only genuinely shared fixed-size exchange code was consolidated.

The final structural disposition, document audit and interface inventory are recorded in this packet after combined validation. `scripts/audit_repository_structure.py`, `scripts/inventory_public_interfaces.py` and `scripts/audit_documentation.py` are reproducible diagnostics. They do not authorize deletion of modules, migrations, pinned reports or external compatibility based solely on age or static reachability.

## Independent findings corrected

Independent checks retained counterexamples before changes and repeated the same witnesses after correction:

1. Invalid immediate settlement terms and fill budgets could register an account before failure; contract preflight now precedes registration.
2. Unsupported base scales and a too-small terminal quantity bound could strand valid high-precision native orders; bounded scale validation and consistent terminal quantities now cover the supported contract.
3. A forged transfer completion marker could hide a real pending paired-transfer barrier; completion now verifies both canonical account effects.
4. Paged history was not bound when verifying saved horizon and transfer records; both now supply the registry to the existing canonical verifier.
5. Concurrent first-time SQLite initialization and transient WAL contention could fail in several journals. An interrupted probe initialization could commit the schema without its immutable budget. Shared transactional initialization fixes these cases.
6. A foreign version-1 fair-price file could be accepted and have its journal mode changed. Public fair-price reads also used a writer, creating missing stores or changing valid DELETE-mode files to WAL. Supported-schema preflight and a genuinely read-only public path correct both findings; the [independent persistence review](workers/persistence-independent/report.md) and [read correction](workers/persistence-consolidation/fair-price-read-correction.md) preserve the evidence.

Worker reports preserve exact source SHAs, test commands, pre-change failures, unchanged corrective witnesses and limits. Focused cohorts overlap and must not be added as independent test totals.

## Validation status

**Recovery addendum:** [Recovered source and historical order lookup correction](workers/order-cutoff-recovery/report.md) records the exact recovered tree, archived native-suite result, the final independent order counterexample, current correction and outstanding validation. The historical status below is retained as originally recorded.

The combined 80-case CLI/workspace/history/notification cohort passed in 21.97 seconds after the migrated-transfer binding fix and SQLite consolidation. It exercises actual parser dispatch, safe payload preview, uncertain delivery/reconciliation, secret exclusion, unchanged financial state, read-only workspace, and historical retry. Notification transport tests use fake adapters and sockets; no real message was sent.

The final combined source is being validated in a separate frozen worktree. Full locked-suite, lint, complexity, coverage, browser, source inventory and publication receipts will be appended with their exact source identities. The [independent outbox review](workers/notification-independent/report.md) covers source binding, concurrency and uncertain delivery recovery; it also retains the disclosed operating-system DNS latency limit. Prior passing CI counts are historical evidence only. The protected coverage floors remain domain 93%, active package 86% and designated forward modules 50%.

On pull-request events the extended mutation job is schedule-only. The Windows SCM/access-control integration job runs on push or schedule and skips pull requests. These are distinct skip conditions; neither qualifies an intended operator host by inference.

## Remaining scope, stated explicitly

The latest user request prioritizes completing the codebase consolidation. The implemented cleanup and finite PAPER additions do not complete every broad product or research goal in the earlier roadmap:

| Remaining area | Current disposition |
| --- | --- |
| Multi-currency treasury, FX, cross-venue settlement and general netting | Software extensions remain; same-journal USDT paired transfers are only the delivered slice |
| Stablecoin issuer/redemption, tokenized gold, equities/ETFs, corporate actions, fixed income, derivatives and DeFi | Each needs distinct product/lifecycle/accounting contracts; adding a ticker is insufficient |
| General macro/footnote/sector intelligence and valuation | [Gap review](workers/horizon-review/intelligence-gap-review.md) separates existing exact review rules from broader semantic/causal capabilities |
| Qualified multi-period allocation, execution fidelity and new ML/DL/RL policies | Require separately registered experiments, meaningful baselines and authentic/prospective evidence; observational horizon review is not runtime adoption |
| External/dynamic compatibility consumers | Repository commands, router, launchers and literal consumers can be inventoried; external notebooks, installed tasks and clients remain unobserved |
| Bulk historical evidence migration to another artifact store | Requires an identified store, independently verified retrieval and retention; page-backed account snapshots do not silently migrate the approved report archive |
| Genuine market data, holdings, liabilities, fee/precision provenance and permitted-use facts | Inputs remain unavailable for the named original source cases; synthetic tests cannot manufacture them |
| Intended Windows host, receiver and sustained unattended operation | Disposable/local tests establish their own scope only; host and real recipient evidence remains required |
| Missing original recovery export | The export anchored at `f37f21b54f80a126f3af8db009e4819220f3844ea55812114fc4b5b5a27022a3` is still unavailable; a newer verified archive is not substituted |

All original 133 recommendation and 28 capability full-acceptance flags remain unchanged. RL0/RL1 **NO_ADOPTION**, external-engine **NO_RUNTIME_REPLACEMENT**, the zero funded-loss budget and protected **8 February 2027** checkpoint are retained. The current overlay tracks delivered behavior without changing those historical decisions.

## Recovery instructions

The root integration branch is `fix/complete-review-2026-12-10`; the remote continuation is PR #123, stacked on PR #114. Worker worktrees and commits retain independent reports. Before resuming, read the latest validation/publication receipts and compare the current source and remote head. Do not infer completion from a stale worker checkpoint.

Run tests in a clean worktree pinned to the source under test. Do not change source or commit while tests use source/runtime identities. Preserve failing observations when making a correction, rerun unchanged witnesses, and append exact source/result evidence. Publication must preserve each reviewed tree and use an expected-head fast-forward check; remote validation must be read back for the new head.
