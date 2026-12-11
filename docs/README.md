# TradingGYM Documentation Index

Top-level governance, architecture decisions, and system specifications. Start with [current ownership](current-ownership.md) for the dated authority map and the distinction between source, tests, installation and qualification. For `gym-core` application, research contract, and runbook documentation, see [gym-core/docs/README.md](../gym-core/docs/README.md). For dated quantitative study reports and forward tracking records, see [evidence/README.md](../evidence/README.md) and [evidence/studies/SUMMARY.md](../evidence/studies/SUMMARY.md).

## Governance, Safety & Checkpoints

| Document | Role |
| --- | --- |
| [current-ownership.md](current-ownership.md) | Dated documentation and source-owner map, including the December 10 persistent portfolio/treasury continuation |
| [2027-02-08-checkpoint-protocol.md](2027-02-08-checkpoint-protocol.md) | Frozen funded-path stop/go gate (`G1–G4`) and decision ownership matrix *(path pinned by contract tests)* |
| [checkpoint-diagnostic-contract.md](checkpoint-diagnostic-contract.md) | Current diagnostic behavior and unresolved policy reconciliation; does not amend the frozen protocol or grant qualification |
| [data-dependency-rights-2026-12-08.md](data-dependency-rights-2026-12-08.md) | Software declarations, retained license evidence, dataset acquisition/use gaps and dated supporting registers |
| [secret-scan-review-2026-12-08.md](secret-scan-review-2026-12-08.md) | Exact historical scanner-fingerprint review and current scan evidence boundaries |
| [arming-policy.md](arming-policy.md) | Owner arming policy schema, limits, and fail-closed custody preconditions *(path referenced by CLI & preflight)* |
| [operator-rebinding.md](operator-rebinding.md) | Elevated operator account and custody rebinding procedure |
| [review-coverage.md](review-coverage.md) | Audit review coverage matrix across Python, Rust, and host boundaries |
| [review-disposition.md](review-disposition.md) | Master disposition tracker for integrated audit findings |
| [onboarding.md](onboarding.md) | Developer environment setup, safety boundaries, and evidence conventions |

## Roadmaps & Architecture

| Document | Role |
| --- | --- |
| [profitable-system-plan.md](profitable-system-plan.md) | Historical engineering and quantitative plan; proposals and runtime-data references do not certify installed capability |
| [architecture/tradinggym-v5.1-implementation.md](architecture/tradinggym-v5.1-implementation.md) | November 29 supplied specification and local implementation status, with an open platform acceptance matrix |
| [whole-market-research-plan.md](whole-market-research-plan.md) | Whole-market coverage, residual-inventory, and liquidity research framework |
| [adr/README.md](adr/README.md) | Architecture Decision Records (`ADR 0001`–`ADR 0009`) covering authority, custody, executor contracts, and margin/liability boundaries |
| [architecture/README.md](architecture/README.md) | Index of system architecture specs, ensemble gateway designs, and v3 dynamic resolver specifications |
| [historical-source-index.md](historical-source-index.md) | Verified commit-pinned navigation for historical source references; original reviews remain unchanged |
| [venues/README.md](venues/README.md) | Canonical Nobitex OpenAPI YAML & Wallex Swagger JSON specs, WebSocket v2 channels, and execution guardrails |

## Runtime & Evidence Docs

- [gym-core/docs/README.md](../gym-core/docs/README.md) — Capabilities, trial log, roadmap, storage, metrics, and operational runbooks
- [Current source owners](current-ownership.md#current-source-owners) — Collection, storage, trading, portfolio, forward evidence, governance, and compatibility boundaries
- [executor/README.md](../executor/README.md) — Rust protected executor (`DISARMED / NOT CERTIFIED`)
- [evidence/README.md](../evidence/README.md) — Dated quantitative studies, forward records, offline dashboard, and archive

## Completed independent investigations

The [8 December 2026 report collection](research/2026-12-08-complete-investigation/README.md) contains the full audit, external research and RL, local repair follow-through, autonomous-finance investigation, complete evidence archives, and accepted verification receipts.

## Persistent portfolio and treasury continuation

The [10 December continuation](research/2026-12-10-continuation/README.md) documents the prepared runner, canonical accounts, opening inventory/shared capacity, treasury protection, allocation bridge, read-only reassessment and exact validation limits. The [public workbench guide](research/2026-12-09-roadmap-implementation/workbench.md), [current tracker](research/2026-12-09-roadmap-implementation/progress.json) and [qualification record](research/2026-12-10-continuation/qualification.md) connect the source, evidence and remaining work.
