# L. External technology benchmarking and reuse decisions

## Decision

Preserve TradingGYM's financial and authority boundaries, and reuse selected external components behind versioned adapters. No evidence supports a wholesale engine replacement or adopting all the packages below together. A practical stack needs one authoritative financial history, one coherent portfolio interface, a small number of needed analytics and at most one initial RL interface/learner pair.

This matrix covers 15 external components. It is an independently sourced capability, semantic, version and license assessment. It is **not** a new throughput, reliability, security or profitability benchmark of their current releases. The earlier NautilusTrader 1.221.0 experiment remains an explicitly pinned historical receipt and a scoped negative unmodified-adoption result. Its findings are not transferred to current v2 documentation or another configuration.

## Comparative roles

| Component | Decision | Useful role | Principal acceptance issue |
|---|---|---|---|
| LEAN / QuantConnect | integrate | Candidate research and multi-asset lifecycle benchmark, with separately qualified adapters. No replacement of authority, reservations or reconciliation. | Pin one engine commit/container, data schema and brokerage model; run frozen unit/currency/partial-order/lifecycle cases and reconcile every mismatch without rewriting expected economics. |
| NautilusTrader | experiment | Strong event-driven execution research candidate, conditionally adapted behind the existing financial boundaries. The tested 1.221.0 configuration is not an unchanged replacement. | Pin a release, wheel/container, optional features and source hashes; explicitly define fees, sequencing and persistence-before-send; challenge crash and ambiguous-order recovery without real accounts. |
| Hummingbot | adapt | Candidate crypto connector and bounded execution-controller patterns; preserve a separate portfolio authority and economic ledger. | Pin exact Hummingbot/Gateway/connector builds; demonstrate account-free offline replay for selected executor, ambiguous cancellation, residual exposure and token/gas accounting. |
| Freqtrade | integrate | Isolated crypto candle-strategy and dry-run research comparator, especially slower hypotheses; not a microstructure simulator. | Pin runtime/data; confirm information timing and cost assumptions; compare same hypotheses to no-action and simple rules, then evaluate execution separately. |
| QuantLib | integrate | Needed instrument cash flows, pricing and independent valuation references. | Analytical cash flows, calendar/day-count, accrued interest, settlement, curve and sensitivity fixtures for each selected instrument. |
| Cvxportfolio | integrate | One cost-aware multiperiod control research comparator. | Match dated cash flows and costs; compare small problems with exact certificates; inspect numerical failure and external admission. |
| Riskfolio-Lib | adapt | Selective risk/portfolio estimators and independent baselines. | One estimator at a time, equal/cash/current baselines, covariance/forecast sensitivity and solver-specific feasibility. |
| skfolio | integrate | A coherent portfolio-estimation/model-selection interface if it replaces maintenance. | Chronological preprocessing and selection, lag/holding overlap, transaction-cost capability and hand-calculated feasible targets. |
| Gymnasium | integrate | Thin pinned research environment interface. | Hand-computed economic transitions, finite-horizon time state, true terminal versus external truncation and reproducible reset. |
| Stable-Baselines3 | adopt | A maintained reference learner for isolated challengers after classical baselines. | Frozen normalization, termination/timeout bootstrap, action projection, training-seed and selection census, same-data classical comparators. |
| TorchRL | defer | Selective advanced replay/collector/loss support if a defined task needs it. | Demonstrate an unmet offline/recurrent/model-based requirement and independently test batch/trajectory boundaries before adoption. |
| FinRL | adapt | Financial-environment examples and isolated research comparison patterns. | Exact fee/inventory/cash/reward telescoping, missing-data and terminal transition cases with independent oracle. |
| Qlib | adapt | Selected quantitative research/PIT components and reproducible workflow references. | Exact source/version/units, known versus estimated availability, restatement/conflict fixtures, chronological pipeline and data-license evidence. |
| OpenBB | integrate | One normalized provider-access facade if it reduces bespoke connector cost. | Pin exact version/provider, inspect packaging breaks and entitlements; test units, timestamp/vintage and raw-source lineage. |
| OR-Tools | integrate | Discrete resource/research scheduling where the declared optimization problem fits. | Exact small enumeration oracle, units/scaling, deadline/dependency constraints and explicit solver statuses/optimality gaps. |

## Detailed evidence and version boundaries

### LEAN / QuantConnect

**Verified scope.** QCAlgorithm and order events/tickets; Algorithm Framework ExecutionModel and PortfolioTargetCollection; Configurable fill/slippage/fee/brokerage models; Corporate-action events and data-normalization conventions

**Limitations.** Pre-built backtest fill models assume complete fills; partial fills require customization.; Corporate-action timing/cash handling and normalization differ across backtest, paper and live contexts.; A shared strategy API does not make modeled fills true venue facts.; Broker/account eligibility, settlement, cash reservations and cross-strategy authority must be qualified independently.

**Version evidence.** Official v2 docs and mutable master license observed 2026-12-08. No current release/commit installed or runtime claim.

**License evidence.** Core source Apache-2.0 at observed master LICENSE; data, cloud service and dependency terms are separate.

**Acceptance.** Pin one engine commit/container, data schema and brokerage model; run frozen unit/currency/partial-order/lifecycle cases and reconcile every mismatch without rewriting expected economics.

**Sources.** EXE-S09, EXE-S10, EXE-S11, EXE-S12.

### NautilusTrader

**Verified scope.** BacktestEngine / BacktestNode; actors, strategies, execution algorithms and adapters; Fill models, historical data streams and configurable consumption behavior in current docs; Live routing, event/cache state and reconciliation interfaces

**Limitations.** Historical books are immutable; consumption/queue controls have explicit modeling assumptions.; Current live docs distinguish simulation from transport/timing/reconciliation and say persistence capture does not itself gate dispatch on durable commit.; Multiple clients for one venue do not automatically provide complete account isolation.; Current documentation controls cannot repair or characterize the old pinned experiment retrospectively.; A fee-convention mismatch may be correct for another venue; it is a semantic fit failure, not proof the engine is intrinsically wrong.

**Version evidence.** Current /latest docs describe newer v2-context APIs; official README says stable Python remains 1.x. Develop Cargo0.70.0 is a Rust workspace declaration, not a Python release. Prior runtime evidence applies exactly to nautilus-trader==1.221.0.

**License evidence.** Observed develop Cargo workspace declares LGPL-3.0-only; README notes optional HyperSync MPL-2.0 code. Prior pinned 1.221.0 package metadata declares LGPL-3.0-or-later. These component/version declarations must not be conflated.

**Acceptance.** Pin a release, wheel/container, optional features and source hashes; explicitly define fees, sequencing and persistence-before-send; challenge crash and ambiguous-order recovery without real accounts.

**Sources.** EXE-S08, EXE-S13, EXE-S14, EXE-S15, EXE-S16, EXE-P08, EXE-P09, EXE-P10.

### Hummingbot

**Verified scope.** ControllerBase / MarketDataProvider / ExecutorActions; ExecutorOrchestrator and position/TWAP/arbitrage/XEMM/LP executors; Gateway Router/AMM/CLMM interfaces

**Limitations.** Current client quickstart says V2 controllers do not support paper-trade connectors.; New Gateway connector page and older exchanges/gateway migration page diverge in migration status.; Controller multiplicity does not prove shared capital isolation, portfolio-level arbitration or authoritative PnL.; Stopping an executor is not evidence that an external order, on-chain LP claim or inventory is closed.; Connector support/maintenance is specific to exact exchange/chain and version.

**Version evidence.** Current unversioned docs and mutable master source observed 2026-12-08; no latest-release assertion or installed runtime. Pages reference multiple v2 feature milestones.

**License evidence.** Core Hummingbot master LICENSE is Apache-2.0. Gateway/connector/dependency/build licenses must be checked separately.

**Acceptance.** Pin exact Hummingbot/Gateway/connector builds; demonstrate account-free offline replay for selected executor, ambiguous cancellation, residual exposure and token/gas accounting.

**Sources.** EXE-S17, EXE-S18, EXE-S19, EXE-S20, EXE-S21.

### Freqtrade

**Verified scope.** IStrategy dataframe populate methods and callbacks; Backtesting, finer timeframe-detail and dry-run workflows; Lookahead/recursive analysis utilities and strategy/result/config export

**Limitations.** Candle tests assume requested-price fills inside high/low without slippage and prescribed intrabar event order.; populate methods receive full backtest history; strategy authors must prevent future-data leakage.; Smaller detail timeframe mitigates aggregation assumptions but does not recover hidden queue events.; Dry-run observations do not prove market impact, funding realism or live queue completion.; The bot database/report is an analytical projection unless independently reconciled against actual facts.

**Version evidence.** stable docs and develop pyproject observed 2026-12-08; source requires Python>=3.12. No current release/commit installed; branch metadata is not package-release evidence.

**License evidence.** Observed develop metadata declares GPL-3.0-only; intended distribution/linking and dependencies need license review. Process separation is not asserted to remove obligations.

**Acceptance.** Pin runtime/data; confirm information timing and cost assumptions; compare same hypotheses to no-action and simple rules, then evaluate execution separately.

**Sources.** EXE-S22, EXE-S23, EXE-S24.

### QuantLib

**Verified scope.** Quantitative-finance library with C++ and language bindings.

**Limitations.** Does not supply mandate, licensed data, economic ledger, market access or execution permission; actual binding/instrument support must be checked.

**Version evidence.** Official reference observed1.44; no installation in this assignment.

**License evidence.** Modified BSD, per official project reference.

**Acceptance.** Analytical cash flows, calendar/day-count, accrued interest, settlement, curve and sensitivity fixtures for each selected instrument.

**Sources.** PORT-S17, PORT-S18.

### Cvxportfolio

**Verified scope.** Single/multiperiod optimization, trading/holding costs, constraints and terminal conditions; executes first proposed planned step.

**Limitations.** A holdings model is not a full dated liability/multi-account ledger. Solver tolerance, cash/settlement assumptions and forecast quality remain independent.

**Version evidence.** Official docs observed1.5.0; exact release and solver remain to be pinned.

**License evidence.** GPLv3 declared in official repository; solver/data/dependency and intended distribution requirements remain separate.

**Acceptance.** Match dated cash flows and costs; compare small problems with exact certificates; inspect numerical failure and external admission.

**Sources.** PORT-S13, ROOT-S07.

### Riskfolio-Lib

**Verified scope.** Mean-risk, CVaR, risk parity, HRP, robust/Bayesian/factor and related portfolio methods.

**Limitations.** Method proliferation increases selection and maintenance cost; some cone/integer formulations need particular solvers, potentially commercial. Weights do not establish dated settlement feasibility.

**Version evidence.** Official docs observed7.4; no current package runtime study.

**License evidence.** Library BSD3-Clause; individual solver/data terms separate.

**Acceptance.** One estimator at a time, equal/cash/current baselines, covariance/forecast sensitivity and solver-specific feasibility.

**Sources.** PORT-S16, PORT-S23, ROOT-S08.

### skfolio

**Verified scope.** Scikit-learn-style estimators/priors and chronological WalkForward/purge facilities.

**Limitations.** Purge alone does not establish causal execution. Documented DistributionallyRobustCVaR does not support transaction costs or regularization; select a compatible formulation.

**Version evidence.** Observed official documentation; exact installed version not tested.

**License evidence.** BSD3 per official source.

**Acceptance.** Chronological preprocessing and selection, lag/holding overlap, transaction-cost capability and hand-calculated feasible targets.

**Sources.** PORT-S14, PORT-S15, PORT-S19, PORT-S22.

### Gymnasium

**Verified scope.** Observation/action spaces, reset/step API, seeding, terminated/truncated conventions.

**Limitations.** API validity does not establish financial semantics or Markov sufficiency. Remaining liabilities and positions require explicit terminal treatment.

**Version evidence.** Official release observed1.4.0; not installed for the new toy study.

**License evidence.** MIT observed official license.

**Acceptance.** Hand-computed economic transitions, finite-horizon time state, true terminal versus external truncation and reproducible reset.

**Sources.** S07-05, S07-10, S07-14, S07-28.

### Stable-Baselines3

**Verified scope.** Selected RL algorithms and training/evaluation scaffolding.

**Limitations.** VecEnv auto-reset/four-tuple and terminal_observation need explicit adaptation; wrappers and normalization affect targets. Not all offline/constrained/hierarchical variants are supplied.

**Version evidence.** Observed stable2.9.2 versus master docs2.10.0a0; no runtime qualification.

**License evidence.** MIT observed official license.

**Acceptance.** Frozen normalization, termination/timeout bootstrap, action projection, training-seed and selection census, same-data classical comparators.

**Sources.** S07-06, S07-11, S07-13, S07-27.

### TorchRL

**Verified scope.** TensorDict interfaces, replay buffers, collectors and modular environment/loss tooling.

**Limitations.** Beta/breaking-change caveats; key, padding, masking, collector lag and reset/bootstrap semantics increase maintenance.

**Version evidence.** Stable documentation observed0.15; no integration or cross-package compatibility test.

**License evidence.** MIT observed official license.

**Acceptance.** Demonstrate an unmet offline/recurrent/model-based requirement and independently test batch/trajectory boundaries before adoption.

**Sources.** S07-07, S07-12, S07-29.

### FinRL

**Verified scope.** Example financial action/reward and stock-environment implementations.

**Limitations.** Rounding, sell-before-buy, missing prices, flat costs, close marks and terminal reward require explicit executable conformance. Reject unmodified use as ledger, authority or realism certificate.

**Version evidence.** Moving master inspected; introductory documentation versions are not exact runtime pins.

**License evidence.** MIT observed official license.

**Acceptance.** Exact fee/inventory/cash/reward telescoping, missing-data and terminal transition cases with independent oracle.

**Sources.** S07-08, S07-09, S07-26.

### Qlib

**Verified scope.** Modular research platform and publication-date/report-period version storage.

**Limitations.** Documented PIT database targets quarterly/annual factors. Collector fallback dates can be inferred 45/90-day offsets; inferred availability cannot become verified observation time. No universal intraday semantic store or model-memory contamination cure.

**Version evidence.** Official release observed 0.9.8; latest docs 0.9.8.dev11 and versioned collector distinguished.

**License evidence.** MIT observed official repository.

**Acceptance.** Exact source/version/units, known versus estimated availability, restatement/conflict fixtures, chronological pipeline and data-license evidence.

**Sources.** DATA-S03, DATA-S04, DATA-S05, DATA-S06, DATA-S19.

### OpenBB

**Verified scope.** Provider-specific namespaces/connectors; data originates with external providers.

**Limitations.** Provider coverage, rate limits, point-in-time semantics and rights remain separate. API convenience does not authenticate data or supply historical vintages.

**Version evidence.** Official V5 release observed 5.0.0, September 2026; older V4 remains a distinct artifact family.

**License evidence.** V5 Apache 2.0; V4 AGPL-3.0-only per official release/docs. Provider-data licenses separate.

**Acceptance.** Pin exact version/provider, inspect packaging breaks and entitlements; test units, timestamp/vintage and raw-source lineage.

**Sources.** DATA-S07, DATA-S08, DATA-S09.

### OR-Tools

**Verified scope.** Constraint, integer/linear programming, routing and flows with backend-specific capabilities.

**Limitations.** CP-SAT constraints need integer representation; FEASIBLE is not OPTIMAL, UNKNOWN is not INFEASIBLE. A solver does not estimate task value, encode rights or prove real-world objective validity.

**Version evidence.** Official release observed 9.15/build9.15.6755; exact chosen solver pin still required.

**License evidence.** Apache 2.0 core; backend/dependency licenses separate.

**Acceptance.** Exact small enumeration oracle, units/scaling, deadline/dependency constraints and explicit solver statuses/optimality gaps.

**Sources.** DATA-S10, DATA-S11, DATA-S12, DATA-S23.

## Conformance before adoption

The contract must fix units, rounding, side and fee currency, information/decision/event times, order types, partial fills, cancellation and uncertain outcomes, dated cash/collateral, terminal inventory/debt, restart and external reconciliation. Unsupported behavior returns an explicit unsupported result. Matching an immediate marked NAV while leaving different spendable inventory is a semantic mismatch to resolve, not acceptable equivalence by default.

Current Nautilus documentation explicitly distinguishes its v2 release-candidate API from stable 1.x wheels. OpenBB V5 and V4 have different license declarations. Qlib's publication-date/PIT support does not turn inferred publication offsets into observed timestamps. These are concrete examples of why an adoption record needs exact code, build, adapter, dependencies, licenses, data and conformance receipts.

Code licensing, solver licensing, market-data rights and hosted-service terms are separate. A process boundary is not asserted to settle every distribution obligation. The appropriate final assessment depends on the exact artifact and intended use; this investigation does not approve an owner's legal access or distribution plan.

## Build, integrate and replace boundaries

Build or adapt the domain-specific mandate, claim identity, dated-liability, admission, reconciliation and evidence interfaces around existing project foundations. Integrate mature mathematics and data connectors where they demonstrably reduce maintenance. Use external backtest and RL engines as challengers with declared realism. Replace a custom component only after a pinned candidate passes the same financial contract, improves a measured need and has a credible migration/recovery plan.

The underlying specialist matrices and source records preserve more detail: `agents/02-portfolio/technology-matrix.md`, `agents/06-execution/technology-benchmark.json`, `agents/07-adaptive/framework-benchmark.md`, and the data specialist's verified assessment. These scoped decisions are implementation hypotheses subject to cost and integration evidence, not instructions to install every package.
