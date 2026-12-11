# TradingGYM: persistent paper portfolios and treasury continuation

**10 December 2026 · Asia/Tehran.** The owner selected autonomous trading with multi-asset portfolio and treasury management, approved the reviewed public evidence package, and asked for the remaining implementation work. This continuation adds working-account persistence, opening inventory, modeled shared liquidity, a bounded runner, canonical treasury protection, an allocation bridge and changed-facts treasury assessment to the existing native components.

The source is on [PR #123](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123), stacked on [PR #114](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114). The original reviewed 43-file package is published at `e561097c81826bcf780c8f7f6849464e76d5350e`; [its own hosted receipt](evidence-publication-ci.json) records all ten applicable Validate jobs passing. The subsequent persistent-account/opening-inventory/shared-capacity/runner checkpoint is `267870508def71846c0d01bbdcaed65c1d2d32e7`, whose [own hosted run passed all ten applicable jobs](checkpoint-ci-2678705.json). Each checkpoint has a separate source identity; earlier passes are not evidence of later code.

## Delivered contracts

| Capability | Implemented behavior | Acceptance limit |
| --- | --- | --- |
| Persistent canonical PAPER account | Explicit once-only opening cash/holdings, verified predecessor snapshot, expected revisions, FIFO lots, native capital leases, OMS simulation, reconciliation and attribution. Exact retries retrieve the original result. | BTC/ETH-USDT spot at `paper`, six quote decimals and eight base decimals, bounded history; unresolved external commitments reject. |
| Nonempty research portfolios | Explicit opening lots and acquisition/knowledge provenance, fresh strictly prior valuation, exact rational FIFO disposal and no fictitious opening BUY. | Declared holdings and native booked-notional research accounting; real custody is not inferred. |
| Shared modeled capacity | Autonomous `/2` coordinates accounts against one gross best-level receipt budget per venue, symbol and side. Every account run includes the entire group source identity. | Deterministic account priority, immediate market fills, no queue or impact model, and unverified real replenishment. `/1` remains independent cash-only replay. |
| Prepared-request runner | Immutable finite plan, frozen request/source/runtime pins, isolated child execution, existing process ownership, exact result recovery and immutable local delivery. | Executes predeclared historical requests; it does not fetch new inputs, roll account capital between jobs or install a recurring trading service. |
| Canonical treasury reserve | Initialization places declared liabilities plus buffer in a named native quote hold. Full NAV includes it; available cash and the target investable-equity denominator exclude it. | Immutable declaration; no reserve resizing, release, liability payment or transfer. |
| Autonomous allocation bridge | Verified historical READY allocation plus fresh explicit evidence/books becomes a new canonical account proposal under the current mandate, independent risk and OMS. | `POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS`: historical strategy orders, fills, balances and fees are not imported. |
| Treasury reassessment | Fresh declared liabilities, buffer and access facts are compared with the verified current account, using the existing liquidity ladder. Results are immutable and idempotent. | Read-only observation; no financial journal/revision change, automatic trading block, release/payment, inventory liquidation or installed schedule. |

## Public commands and reproducible inputs

Run the commands from `gym-core` using the locked environment. Uppercase arguments below name explicit input files or directories; they are not supplied account facts.

```text
uv sync --locked --group dev --group research --group verification
uv run --no-sync gymctl workbench autonomous-prepare RUN_ROOT RESEARCH.json --market-root MARKET_ROOT --store demo
uv run --no-sync gymctl workbench autonomous-runner RUN_ROOT PLAN.json --delivery-root REPORT_DIRECTORY --store demo
uv run --no-sync gymctl workbench paper-account-init ACCOUNT_ROOT OPENING.json --store demo
uv run --no-sync gymctl workbench paper-account ACCOUNT_ROOT ACCOUNT_ID --store demo
uv run --no-sync gymctl workbench paper-account-decision ACCOUNT_ROOT DECISION.json --evidence-root EVIDENCE_ROOT --store demo
uv run --no-sync gymctl workbench paper-account-bridge ACCOUNT_ROOT BRIDGE.json --autonomous-root RUN_ROOT --evidence-root EVIDENCE_ROOT --store demo
uv run --no-sync gymctl workbench paper-treasury-reassess ACCOUNT_ROOT ASSESSMENT.json --store demo
```

`autonomous-prepare` accepts either an existing native market directory or `--adapted-manifest PATH --adapted-manifest-sha256 SHA256`. Preparation freezes source and request before execution. Use the returned registration ID, request digest and source digest in each runner job. Plans use `tradinggym-autonomous-runner/1`, a unique runner ID, 1–16 distinct jobs with `not_before`, and explicit job/time/worker budgets. All pins are checked before any job starts. Uncertain worker outcomes and report-delivery failure remain distinct from completion; retry uses the same identities.

For complete field contracts and retained examples, use:

- [Runner contract and recovery behavior](workers/runner/report.md).
- [Persistent account contract](workers/persistent-accounts/report.md).
- [Opening inventory/shared-capacity contract](workers/portfolio-capacity/report.md) and [full `/2` request](workers/portfolio-capacity/shared-opening-example.json).
- [Treasury reserve and allocation bridge](workers/persistent-accounts/treasury-and-allocation-bridge.md), [complete bridge request](workers/persistent-accounts/bridge-example/bridge-request.json) and [fresh synthetic demonstration script](workers/persistent-accounts/bridge-example/run.py).
- [Treasury reassessment contract](workers/treasury-reassessment/report.md), [request](workers/treasury-reassessment/example/request.json) and [observed result](workers/treasury-reassessment/example/result.json).
- [Existing data-adaptation and workbench guide](../2026-12-09-roadmap-implementation/workbench.md).

Saved example requests with historical clocks are receipts. They cannot be made fresh by replacing their dates. The bridge demonstration creates new separately identified synthetic evidence and books while retaining the historical allocation's original time. `store=live` selects a research namespace only; these commands still require PAPER financial scope.

## Financial and temporal evidence

Canonical balances, holds and lots remain in `FinancialStore`; research registrations/results remain in `ExperimentRegistry`; evidence remains in its existing native journal. These increments do not introduce a competing ledger. Unfinished registered decisions replay frozen inputs against their exact prior state, while new decisions require current clocks and revisions. Retrieval of a completed historical result can succeed after clock rollback without rewinding the latest account.

Independent review found and reproduced no-action clock rewind, opening-basis precision loss, malformed empty inventory acceptance, unknown opening instrument terms and reassessment consumption/publication chronology defects. Corrective commits retain the original failures and pass the unchanged witnesses. The capacity author also repaired the missing group-source contribution to per-account run identity. [Independent acceptance overlay](workers/remaining-review/continuation-acceptance-overlay.md), [bridge capital review](workers/portfolio-capacity/bridge-review/report.md) and the reassessment review package document their exact pins; focused counts overlap.

Treasury reports separate **cash backing** from **spendable liquidity**. An account with 300 USDT wholly reserved against 300 USDT of obligations/buffer has zero physical backing shortfall and zero additional reserve requirement, while a no-release payment scenario has no free cash. Another retained example has 1,000 USDT physical backing, a 300-USDT existing hold and a new 1,050.000001-USDT requirement: the physical shortfall is 50.000001 USDT and additional reservation needed is 750.000001 USDT. Neither result spends or releases the protected cash, and noncash holdings do not become cash by assumption.

The independent bridge oracle also retains a one-fill fee of 2.209305 USDT versus 2.209306 USDT over two fills for the same gross sale. The extra fee quantum is preserved, alongside exact principal rounding, remaining inventory and FIFO basis. Settled sale proceeds are available only to a later decision.

The final [actual-clock public CLI integration](workers/cli-integration/report.md) executed ten subprocesses successfully: a fresh synthetic generator and nine real command invocations. It initialized a separate canonical account, executed a new bridge decision, recovered exact retries/readback without resetting capital, and recorded a fresh changed-facts treasury assessment. The original source bytes remained unchanged. [The receipt](workers/cli-integration/receipt.json) records exact runtime manifests, command hashes, canonical event preservation and integer-quanta arithmetic; it does not claim authentic market/account facts or installed operation.

## Validation and publication identity

Combined runtime source: `21b64c7d9c103107937532878344675d3a3f78ce`. [Local integrated validation](validation/local-default.json) records the exact clean tree, interpreter, commands, results, log hashes and unchanged coverage floors. Independent worker receipts identify their own earlier source pins; their test totals must not be added together or promoted to an untested later tree.

The final public commit/tree, provider-reported hosted jobs and PR readback are recorded in the [PR's validation section](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123) and [exact-head checks](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123/checks). This repository report is written before its publication: it does not predict its own commit hash or CI outcome. The final delivery receipt and living R&D Page record the subsequent observation. No test threshold, freshness constraint, financial guard or protected research protocol was relaxed.

## Closure and remaining work

The original review requested eight closure tasks: remaining publication, exact remote/local tree identity, 133+28 crosswalk regeneration, exact historical export verification, final-head CI, independent review, documentation synchronization and merge qualification. The current [qualification record](qualification.md) distinguishes those outcomes and identifies rollback and residual risks.

The original crosswalk retains 133 recommendations and 28 capabilities, with all original full-acceptance flags unchanged. Those counts describe broad original acceptance conditions, not a percent-complete score. This continuation closes finite software contracts; it does not mark the entire financial-intelligence roadmap fulfilled.

Remaining **software** includes a recurring controller that obtains fresh permitted evidence and continues the same canonical account under an explicit signal/allocation contract; strategy-gated order and external-order-saga continuity; rolling aggregate limits; explicit reserve resizing/payment/transfer operations; broader currencies, products, settlement and tax lifecycles; validated multi-stream/horizon arbitration; materiality, event/footnote intelligence; and the integrated product workspace and remaining API/evidence migrations. Their original task, compatibility and validation prerequisites still apply.

Remaining **external evidence** includes the user's actual local data bytes, authentic owner/account/holdings/liability facts, permitted fee and execution terms, prospective usefulness, intended installed-host/operator identity, source entitlements and financial scope. The historical Windows data paths are documented but not mounted in this workspace. Prior Wallex/Nobitex calibration and explicit synthetic examples do not supply those missing facts.

The old continuation export anchored at `f37f21b54f80a126f3af8db009e4819220f3844ea55812114fc4b5b5a27022a3` is still unavailable. The verified newly approved export is retained separately and is not substituted for that exact identity. Frozen RL0/RL1 **NO_ADOPTION**, failed external-engine conformance/**no runtime replacement**, and the protected **8 February 2027** checkpoint remain unchanged. The PRs remain unmerged; installed and funded operation is not claimed.

## Recovery and evidence ownership

Use separate worker worktrees, disjoint edit scopes, incremental commits, exact runtime pins and source-bound command receipts. Preserve failed attempts. Resume from the latest public PR head and current [progress tracker](../2026-12-09-roadmap-implementation/progress.json), then verify the local/remote tree and worker checkpoints before running a new operation.

The [storage ADR](workers/remaining-review/evidence-storage-adr.md) preserves all already approved evidence and reports in Git. Future bulk-data storage requires an explicitly selected versioned backend, committed hashes/manifests, exact retrieval and restore verification. It records a decision; no artifact migration or deletion occurred.
