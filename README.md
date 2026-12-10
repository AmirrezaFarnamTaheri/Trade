# TradingGYM

A multi-venue quantitative research and paper-trading observatory for **Wallex** and **Nobitex** (TMN and USDT spot & isolated-margin markets).

## Current state (2026-12-08)

- **Observation and paper research only.** Funded execution is **DISARMED** and the funded-loss budget is zero.
  A one-shot LIMIT order path exists in source behind an owner arm step; it is not installed, not qualified and
  not armed. There is no cancellation or protective-exit transport. Stages are defined in
  [capabilities](gym-core/docs/capabilities.md#stages).
- **Registered paper lineages; no funded edge established.** The retained registrations identify historical
  research and prospective tracking definitions. Their existence does not establish current host uptime,
  untouched evidence, successful qualification, or economic value:
  - **v1 Champion:** `70% BASE_13_S1_S5 (1d ADMM) + 30% 2h Frozen GRU-Ignition` ([v1 registration](evidence/forward/champion-v1-registration.json))
  - **v2 Champion (Parallel):** `70% 1d ACCEL_BLEND_20 + 11A Metals Reserve + Joint ADMM + 30% Twin-Phase 2h GRU11 Path-PnL (Conformal/DD)` ([v2 registration](evidence/forward/champion-v2-registration.json))
  - Standalone `BASE_13_S1_S5` ([leader registration](evidence/forward/s1-s5-leader-registration.json)), `btc-daily-trend`, `breadth-trend-forward`, and `mix-journal-v2`.
  - **v3 Adaptive Research Lineage (Offline Replay Only):** True lot-scoped `MultiHorizonBook`, Nonlinear Bellman Optimal Stopping (`E3_V2`), and Calm Daily `S1 + Accel` Bear-Majors Shorting (`evidence/studies/v3-adaptive-engine/`).
  Paper results cannot authorize capital; see the [trial log](gym-core/docs/trial-log.md), [studies summary](evidence/studies/SUMMARY.md), and [evidence index](evidence/README.md).
- **Source implementation and installed operation are distinct.** The November 25 status described Windows
  schedules for a 40-market Wallex collector, 20 Nobitex pairs, hourly candles and forward journals. Those dated
  statements are not a December 8 service or freshness receipt. The later [v5.1 implementation record](docs/architecture/tradinggym-v5.1-implementation.md)
  describes additional local implementation with open acceptance work. Current audit follow-through is local
  corrective research, verification and documentation; installed-host and funded acceptance remain separate.
- **Offline research cockpit and health tools.** Interactive zero-CDN HTML5 dashboard at
  [research-dashboard.html](evidence/research-dashboard.html) and read-only operational watchdog at
  `gym-core/scripts/check_operational_health.py`. A rendered report or a snapshot diagnostic does not establish
  sustained service reliability; see the [checkpoint diagnostic contract](docs/checkpoint-diagnostic-contract.md).
- **Dated documentation and rights inventory.** Start with [current ownership](docs/current-ownership.md) for
  document authority, source owners and unresolved acceptance boundaries. The [data and dependency register](docs/data-dependency-rights-2026-12-08.md)
  separates software licenses from dataset permissions and records missing acquisition evidence explicitly.

The product goal is an autonomous trading agent. The finite paper capabilities delivered so far are described below;
[PRODUCT.md](PRODUCT.md) retains the operating and custody constraints.

## Persistent portfolio and treasury workflow — 10 December 2026

The [current continuation](docs/research/2026-12-10-continuation/README.md) adds persistent canonical PAPER accounts, declared opening holdings, shared modeled market capacity, a recoverable bounded research runner, protected treasury reserves, a verified allocation bridge and read-only treasury reassessment. The [workbench guide](docs/research/2026-12-09-roadmap-implementation/workbench.md) lists exact public commands and field contracts. Native historical replay and canonical financial accounting keep their separate semantics.

The implementation and reviewed evidence are published incrementally on [PR #123](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123), stacked on [PR #114](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114). Its validation section identifies the final public source and hosted checks. Broader recurring control, financial-product lifecycles and prospective/installed-host qualification remain explicit. The dated December 8 observations above remain historical; these additions do not assert current host uptime or grant funded authority.

## Layout

| Path | Runtime | Owns |
|------|---------|------|
| [`gym-core/`](gym-core/README.md) | Python, aiohttp, SQLite | Public observation, exact storage, simulator, paper research, forward journals, EN/FA workspace |
| [`executor/`](executor/README.md) | Rust (Windows service) | Admission policy, credential vault, hash-chained ledger; DISARMED / NOT CERTIFIED |
| [`contracts/`](contracts/) | | Wire contracts and golden fixtures shared by Python and Rust |
| [`docs/`](docs/README.md) | Markdown | Governance policies, checkpoint protocol, ADRs, master plans, and architecture reviews |
| [`evidence/`](evidence/README.md) | Markdown, JSON, HTML | Dated quantitative studies (`studies/`), forward registrations and receipts (`forward/`), historical archive (`archive/`), offline dashboard, SHA-256 index |
| [`scripts/windows/`](scripts/windows/) | PowerShell | Collector, multi-venue recorder, forward journals, service registration, workspace start, backups |

## Run

```powershell
cd gym-core
uv sync
uv run --no-sync gymctl --data ../data run --depth-levels 5 --assets 19 --add-symbols SLVONUSDT,COPXONUSDT
```

On Windows, `scripts/windows/Start-Workspace.ps1` starts the collector and the paper scheduler as limited-user
tasks (preview with `-WhatIf`). Details are in [gym-core/README.md](gym-core/README.md).

## Check

These are the commands CI runs ([validate.yml](.github/workflows/validate.yml)):

```powershell
cargo fmt --all --check
cargo test --locked --workspace --all-targets
cargo clippy --locked --workspace --all-targets -- -D warnings
./tasks.ps1 python
```

Further reading: [decisions](docs/adr/README.md), [disaster recovery](gym-core/docs/disaster-recovery.md), [architecture](gym-core/docs/architecture.md), [capabilities](gym-core/docs/capabilities.md),
[storage](gym-core/docs/storage.md), [design](DESIGN.md), [historical source index](docs/historical-source-index.md).
