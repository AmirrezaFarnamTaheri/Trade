# Four-engine technology assessment

As of 8 December 2026. These are independently verified documentation/source assessments. This assignment did not install or run the current versions of any of the four engines. An earlier pinned NautilusTrader study was reviewed separately. Feature claims and licenses do not establish profit, best execution, operational reliability, eligibility or authority.

| Engine | Useful role and interfaces | Verified constraint | Decision |
|---|---|---|---|
| LEAN / QuantConnect | Multi-asset research, PortfolioTarget/ExecutionModel, order events and configurable reality models; corporate-action event reference | Pre-built backtest fill models assume completion; partial fills require customization. Data normalization and corporate-action cash timing matter. | Integrate a pinned offline benchmark; adapt reality models; defer live migration. |
| NautilusTrader | Event-driven execution/domain/adapters; BacktestEngine/BacktestNode; replaceable execution/fill components | Current docs distinguish live timing/persistence/reconciliation from simulation. Historical replay/queue controls are modeled. Current v2-context docs are not the tested 1.221.0 API. | Experiment with a precisely pinned component. Do not adopt the tested 1.221.0 configuration unchanged. |
| Hummingbot | Crypto controller/executor separation and Gateway Router/AMM/CLMM connectors | Current V2 controller quickstart excludes paper-trade connectors; old/new Gateway docs describe different migration stages. | Adapt patterns/connectors only after an account-free test path is demonstrated; defer live integration. |
| Freqtrade | Crypto candle-strategy, bias checks, exports, detail-timeframe and dry-run research | Documented candle tests assume requested-price fills without slippage; whole-history dataframes create leakage risk. | Integrate as a bounded slower-horizon research comparator; defer queue-sensitive execution use. |

Evidence: LEAN [EXE-S09–S12], Nautilus [EXE-S08, S13–S16], Hummingbot [EXE-S17–S21], Freqtrade [EXE-S22–S24]. Exact URLs, retrieval dates and limitations are in sources.json. Each engine has a detailed machine-readable record in technology-benchmark.json.

## Licenses and version boundaries

LEAN core and Hummingbot core have Apache-2.0 licenses in the observed master files. Freqtrade develop metadata declares GPL-3.0-only and Python>=3.12. Nautilus develop Cargo declares Rust workspace 0.70.0 and LGPL-3.0-only; its README mentions optional HyperSync MPL-2.0 components. The earlier Python 1.221.0 package metadata instead declared LGPL-3.0-or-later. Those are different source/build/version facts. Current Nautilus README explicitly distinguishes stable Python 1.x from newer v2 documentation/development artifacts. A Cargo workspace version is not a Python package release. [EXE-S10, S13, S14, S17, S22; EXE-P08]

No latest stable release was inferred from a mutable branch, search crawl date, feature mention or package name. Adoption must bind the exact release/commit, wheel/container, dependencies, optional features, license texts, interface schemas and conformance receipts. Data and hosted-service rights remain distinct from code licenses. License implications depend on the intended integration and distribution; no claim that an out-of-process boundary automatically settles those obligations is made.

## Why a framework is a component, not financial authority

The project should translate an approved intent into a bounded framework request and translate raw framework/venue events into a separate reconciliation process. A framework-generated portfolio value is not a substitute for confirmed currency balances and obligations. Strategy callbacks must never change budget rules, approve their own orders, reinterpret an ambiguous transport failure as a rejection, or release resources merely because a local executor stopped.

The integration contract must make capability loss visible. Unsupported IOC/FOK/post-only, replacement, fee currencies, net/gross quantity conventions, funding, exercise, settlement or recovery behavior should return a typed unsupported result. Replacing a missing feature with a convenient default would destroy comparability. Backtest and live systems can share code while observing different clocks and external events.

## Prior pinned Nautilus evidence, preserved without generalization

The reviewed earlier experiment selected NautilusTrader 1.221.0, L2_MBP snapshots, the built-in MakerTakerFeeModel, explicit 500 ms delays and queued messages. Its six-case comparison retained 24 successful processes and repeat receipts. The exact native component was SharedMarketReceipt→market_order→CashBook. Gross immediate and partial-IOC quantities/prices agreed in common cases, while received-asset fees in the native policy differed from quote-asset fees in the external policy. Both could conserve under their respective fee rules; fit to the intended venue contract is the issue. [EXE-P08]

The exact cancellation trace filled before queued cancellation processed. That is a scoped result, not a statement that all Nautilus cancellation fails. The selected native atomic component did not support the resting cancel lifecycle. External streaming continuation matched uninterrupted execution; reset returned initial balances and did not establish durable process recovery. The prior source snapshot was reconstructed after the separate CashBook repair, and its hash matches the original frozen hash. Current repaired worktree bytes deliberately differ. [EXE-P08–P10]

This assignment independently inspected those receipts and hashes, but did not rerun that external-engine experiment. No outcome is transferred to current documentation or another model/configuration. No toy runtime ratio is used to infer production speed, maintenance cost, capacity or value.

## Next bounded selection gate

Choose one financial contract and one framework component; freeze exact units, timing, fee and lifecycle expectations first. Include unknown command outcomes, terminal status before full economic detail, corrections, separate account resources, shutdown residuals and crash before/after durable record. Run in an isolated offline process and reconcile against a separate exact oracle. Record semantic mismatches rather than modifying the oracle to obtain parity. A financially correct adapter, independently tested and maintainable, is the useful result; a broad engine migration is not the near-term objective.
