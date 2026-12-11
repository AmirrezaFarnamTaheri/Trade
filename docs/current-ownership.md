# Current documentation and implementation ownership

Status clarification: **8 December 2026**. The current user-directed follow-through covers local audit-driven repairs, verification, research synthesis and documentation. It establishes no new funded authority or externally marketed product. [PRODUCT.md](../PRODUCT.md) retains the research and custody boundaries, including a zero funded-loss budget. The [frozen checkpoint protocol](2027-02-08-checkpoint-protocol.md) and historical research evidence are preserved byte for byte.

## Continuation scope — 10 December 2026

The owner subsequently selected autonomous trading with multi-asset portfolio and treasury management, authorized implementation and ordinary-provider/local-data adaptation, and approved public disclosure of the exact reviewed 43-file evidence package. The [current continuation](research/2026-12-10-continuation/README.md) records new finite source contracts, independent review and validation identities. This adds research/paper source ownership below; it does not infer a live account mandate, installed service, merge approval or financial authority.

## How to read the records

The November 25 [roadmap](../gym-core/docs/roadmap.md) records a scope freeze. The November 29 [v5.1 implementation document](architecture/tradinggym-v5.1-implementation.md) records a later supplied specification and an open platform acceptance matrix. Those records support a documentation-divergence finding; they do not prove that the expansion lacked owner authorization. This dated index makes their roles explicit without rewriting either record or treating the later date as automatic certification.

| Record | Owns | Evidence limit |
| --- | --- | --- |
| [PRODUCT.md](../PRODUCT.md) | Product goal, present research scope, custody separation, funded-loss budget and research-policy boundaries | A product goal is not a shipped or qualified capability |
| [Frozen checkpoint protocol](2027-02-08-checkpoint-protocol.md) | Pinned checkpoint definitions and decision responsibilities | Its bytes and historical owner directions remain unchanged; competing acceptance definitions still require explicit reconciliation |
| [Checkpoint diagnostic contract](checkpoint-diagnostic-contract.md) | Corrected diagnostic behavior, source owners, invalidation and unresolved policy decisions | A raw score, local test, digest or caller-supplied array does not establish independent qualification |
| [Capabilities](../gym-core/docs/capabilities.md) | Source-versus-installed stages and venue coverage descriptions | Each operational claim requires a dated receipt for the named host, configuration and source |
| [Trial log](../gym-core/docs/trial-log.md) and [forward registrations](../evidence/forward/) | Preregistered identities, parameters, scored windows, historical outcomes and continuity | Model/configuration changes require a new identity; historical output does not become fresh holdout evidence |
| [Roadmap](../gym-core/docs/roadmap.md) | Dated work priorities, research budget and owner exceptions | Historical completion language does not establish present uptime or eliminate remaining acceptance work |
| [v5.1 implementation status](architecture/tradinggym-v5.1-implementation.md) | Supplied specification, local source stage and open acceptance matrix | Local implementation and simulated tests do not establish live venue, custody or installed Windows acceptance |
| [Historical source index](historical-source-index.md) | Exact source versions cited by older reviews | Restored links do not revalidate historical findings or make an old path the current owner |
| [Data and dependency rights](data-dependency-rights-2026-12-08.md) | Dated license evidence and acquisition/use-rights gaps | A software declaration or checksum does not grant rights to the underlying market data |

Use the following terms consistently when recording a new result:

- **Implemented:** the behavior exists at an identified source revision.
- **Tested:** named tests ran against identified source, dependencies and configuration in a stated environment.
- **Integrated:** the intended callers and artifact contracts use that behavior, with a reproducible integration receipt.
- **Installed:** a named host has the identified release and configuration; this requires host evidence.
- **Qualified:** the applicable, independently supported acceptance criteria are satisfied for the stated scope.
- **Authorized:** the responsible owner has granted the specific action and limits. A test or qualification field cannot grant that authority.

## Current source owners

This map replaces the removed `services/experiments/README.md` entrypoint. Source paths describe implementation ownership, not a promotion or deployment decision.

| Concern | Current source owner | Boundary and compatibility |
| --- | --- | --- |
| Public collection and supervision | [collector.py](../gym-core/src/gym/services/collector.py), [collector_catalog.py](../gym-core/src/gym/services/collector_catalog.py), [collector_streams.py](../gym-core/src/gym/services/collector_streams.py), [collector_policy.py](../gym-core/src/gym/services/collector_policy.py) | Leaf helpers import their direct owners; the actor supplies clocks and bounded collection policy. Public Collector/rate seams remain |
| Raw segments and storage guards | [segments.py](../gym-core/src/gym/adapters/segments.py), [storage_policy.py](../gym-core/src/gym/adapters/storage_policy.py), [store.py](../gym-core/src/gym/adapters/store.py) | Direct hashing and explicit archive-store contracts; the public store adapter retains disk-floor compatibility |
| Financial persistence and lot replay | [financial_store.py](../gym-core/src/gym/adapters/persistence/financial_store.py), [store_replay.py](../gym-core/src/gym/adapters/persistence/store_replay.py), [store_order_audits.py](../gym-core/src/gym/adapters/persistence/store_order_audits.py) | Explicit lot-persistence hook preserves atomic rollback and the existing fault-injection seam |
| Simulated trading, shared cash and workflows | [trading/](../gym-core/src/gym/services/trading/), [workflow_oms.py](../gym-core/src/gym/services/trading/workflow_oms.py), [accounting/](../gym-core/src/gym/domain/accounting/) | Simulated financial effects and exact accounting; separate protected-executor authority remains disarmed |
| Portfolio replay | [portfolio.py](../gym-core/src/gym/services/portfolio.py), [portfolio_replay/](../gym-core/src/gym/services/portfolio_replay/) | Explicit observation limit passes through request, setup and reporting; the public facade stays available |
| Autonomous research and prepared runner | [autonomous_paper.py](../gym-core/src/gym/services/autonomous_paper.py), [autonomous_paper_shared.py](../gym-core/src/gym/services/autonomous_paper_shared.py), [autonomous_runner.py](../gym-core/src/gym/services/autonomous_runner.py), [research_process.py](../gym-core/src/gym/services/research_process.py) | Immutable prepared sources, finite plans and isolated internal worker. `/1` independent replay and `/2` modeled shared receipt capacity retain distinct contracts; no installed recurring controller |
| Opening inventory and shared receipt budgets | [opening_inventory.py](../gym-core/src/gym/domain/opening_inventory.py), [opening_trade_ledger.py](../gym-core/src/gym/domain/opening_trade_ledger.py), [shared_execution_capacity.py](../gym-core/src/gym/domain/shared_execution_capacity.py) | Declared initial lots, exact rational basis and modeled gross best-level budgets; native booked-notional replay is not canonical settlement or observed real replenishment |
| Persistent canonical PAPER account | [persistent_paper.py](../gym-core/src/gym/services/persistent_paper.py), [persistent_paper_decisions.py](../gym-core/src/gym/services/persistent_paper_decisions.py), [persistent_paper_snapshots.py](../gym-core/src/gym/services/persistent_paper_snapshots.py) | Canonical FinancialStore snapshots, expected revisions and once-only promotion through the existing OMS. No competing ledger or external-order saga |
| Allocation bridge | [autonomous_paper_bridge.py](../gym-core/src/gym/services/autonomous_paper_bridge.py) | Verified policy-allocation provenance becomes a fresh explicit canonical proposal; historical strategy orders, fills, fees and balances are not copied |
| Protected cash and treasury observations | [persistent_paper.py](../gym-core/src/gym/domain/persistent_paper.py), [paper_treasury_reassessment.py](../gym-core/src/gym/services/paper_treasury_reassessment.py), [paper_treasury_projection.py](../gym-core/src/gym/services/paper_treasury_projection.py), [liquidity_io.py](../gym-core/src/gym/services/treasury/liquidity_io.py) | Native named hold and existing liquidity ladder; observations separate backing from spendable cash and do not release, pay or automatically alter admission |
| Local R&D command contract | [workbench.py](../gym-core/src/gym/commands/workbench.py), [workbench guide](research/2026-12-09-roadmap-implementation/workbench.md) | Strict bounded inputs and explicit roots, stores and source pins. Internal runner action is not added to HTTP heavy-action admission |
| Account maintenance commands | [maintenance.py](../gym-core/src/gym/commands/maintenance.py), [account_maintenance.py](../gym-core/src/gym/commands/account_maintenance.py) | Explicit clock injection with retained command wrappers |
| Forward identity, recording and scoring | [forward/](../gym-core/src/gym/services/forward/), [evidence_contract.py](../gym-core/src/gym/services/forward/evidence_contract.py), [champion_forward_scorer.py](../gym-core/src/gym/services/forward/champion_forward_scorer.py) | Versioned immutable evidence contracts; scoring uses recorded quotes. Historical journals retain their historical status |
| Diagnostic qualification and checkpoint math | [governance/](../gym-core/src/gym/services/governance/), [quant_v3_gates.py](../gym-core/src/gym/domain/quant_v3_gates.py), [instant_gate_check.py](../gym-core/scripts/instant_gate_check.py) | Corrected exploratory checks with explicit unavailable evidence; owner/custody release remains separate |
| Treasury, allocation and carry research | [treasury_service.py](../gym-core/src/gym/services/treasury/treasury_service.py), [portfolio/](../gym-core/src/gym/domain/portfolio/), [tmn_carry.py](../gym-core/src/gym/domain/tmn_carry.py) | Advisory budgets, exact residual cash, dated valuation and finite executable depth. Bounded challenger heuristics are not optimality or economic certificates |
| Desk and portable reports | [desk_projections.py](../gym-core/src/gym/services/trading/desk_projections.py), [portable_report.py](../gym-core/src/gym/services/portable_report.py), [reports.py](../gym-core/src/gym/services/reports.py) | Present observed and unavailable evidence explicitly; reports do not silently supply missing comparators or permissions |
| Protected native executor | [executor/](../executor/README.md), [contracts/](../contracts/), [arming policy](arming-policy.md) | Native custody, admission and wire contracts; installed-host qualification and owner arming are independent of research results |

The seven reverse-facade lookups named in ARCH-03 have been replaced with explicit owners or injected dependencies. Public compatibility imports remain where callers or historical seams still need them. The scoped regression receipts cover both direct leaf imports and existing facade monkeypatch behavior; undocumented external consumers remain an evidence limit.

## Validation and operational status

The December 8 remediation environment ran native Linux Rust workspace/all-target tests with an isolated Rust 1.96.0 toolchain. Initial audit statements that Rust was unavailable describe the initial environment only. They are not the current validation result. This local execution still does not establish Windows Service Control Manager, LocalService identity, ACL, DPAPI, named-pipe or installed-release acceptance; those depend on the appropriate [CI and host checks](../.github/workflows/validate.yml).

Chromium 141 was installed and reported its version, but startup aborted before CDP because the sandbox denied a required `socket()` call. No real-browser success is claimed for this environment. JavaScript contracts, static checks and native Linux tests each retain their own scope. The dated follow-through validation packet records exact commands, outputs and source identities; do not copy a pass count onto a different source revision.

The November 25 README's collector/journal scheduling and candle-freshness claims remain historical observations. Current operator state requires a fresh host receipt. [Historical secret-scan review](secret-scan-review-2026-12-08.md) similarly distinguishes exact false-positive dispositions from the result of a complete current scan.

## Compatibility and retirement

No additional runtime path was proved safe to retire in the audit follow-through. Keep public facades, historical reproduction interfaces and frozen forward continuity paths until their consumers are accounted for. A removal decision needs an explicit replacement, internal and dynamic-call checks, CLI/scheduled-task/Windows/CI coverage, external notebook or API review where relevant, checkpoint and evidence-retention review, parity results and a rollback path. A calendar date or an absence of static imports alone does not establish safe retirement.

## Owner decisions and retained exceptions

Checkpoint policy reconciliation remains explicit in the [diagnostic contract](checkpoint-diagnostic-contract.md); this document does not resolve it by inventing an instant threshold or restoring a retired wait. Future real-market accumulation, calibration, independent release, economics, installed acceptance and the February 8 decision retain their own completion conditions.

The owner canceled automated off-machine backups and second-machine restoration on November 16, 2026. Preserve that accepted exception in the [roadmap](../gym-core/docs/roadmap.md) and [disaster-recovery runbook](../gym-core/docs/disaster-recovery.md). Local drills establish only their tested local properties. This follow-through does not create remote schedules or reinterpret that cancellation.

Data-rights gaps remain visible in the dated register. Existing evidence is retained; no broader live, commercial, training or redistribution permission is inferred from API accessibility, a checksum, an installed package or this documentation update.
