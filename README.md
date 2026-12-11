# TradingGYM

Multi-venue market observation, quantitative research and canonical PAPER-account workflows for Wallex, Nobitex and declared research instruments. The long-term goal is an autonomous trading agent with multi-asset portfolio and treasury management.

**Operating boundary:** observation and paper research only. Funded authority is disarmed and the funded-loss budget is zero. Source implementation, a successful test, an installed service and an independently qualified financial workflow are distinct claims. See [product scope](PRODUCT.md), [capabilities](gym-core/docs/capabilities.md) and [authority policy](docs/arming-policy.md).

## Start here

| Task | Guide |
| --- | --- |
| Run the observatory and operator workspace | [Application guide](gym-core/README.md) |
| Initialize and manage a PAPER account | [Account operations](docs/paper-accounts.md) |
| Find the authoritative source module | [Current ownership](docs/current-ownership.md) |
| Review engineering progress and acceptance gates | [Current ownership and remaining gates](docs/current-ownership.md) |
| Maintain, migrate or retire a component | [Maintenance and retention](docs/maintenance-and-retention.md) |
| Find experiments, reports and historical receipts | [Research index](docs/research/README.md) |

## Current implementation

- Market collection, immutable observations, paper simulation, reproducible research and an English/Persian workspace.
- Persistent PAPER accounts, strategy and order continuity, bounded recurring control, declared instrument terms and protected treasury operations.
- Paged financial history, paired same-owner cash transfers, local cross-journal settlement and explicit reciprocal net settlement of new obligations or up to 32 existing in-transit movements per participant in USDT, USD, IRR and TMN, canonical simulated cash FX settlement, coherent multi-currency valuation, read-only exact-state portfolio preflight across local journals, and atomic native spot risk admission under declared policies. Versioned single-quote PAPER accounts can trade, settle, reserve and run recurring controllers in USDT, USD, IRR or TMN. A trading sleeve can retain explicitly marked settled cash of other denominations without spending it.
- Holdings evidence review, horizon arbitration and recoverable notification delivery.
- Source-bound multi-order and checkpoint-series balance comparison, signed financial-statement bridges, explicit bank residual-income scenarios and non-executing reciprocal transfer comparisons. See [research workspace](gym-core/docs/research-workspace.md).

The persistent workflow is still bounded: cross-host and external-venue settlement, multilateral clearing, simultaneous multi-quote trading inside one account, atomic cross-journal risk enforcement, broader products, external execution orchestration and authenticated reconciliation, and empirical qualification remain open. Local source increments may be ahead of [PR #123](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123), stacked on [PR #114](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114). Check the exact revision in each validation receipt before relying on its results.

Historical champions and adaptive research remain in the [forward registrations](evidence/forward/), [study index](evidence/studies/SUMMARY.md) and [trial log](gym-core/docs/trial-log.md). They are not current performance or deployment claims. Data acquisition and usage-rights limitations remain in the [rights register](docs/data-dependency-rights-2026-12-08.md).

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
