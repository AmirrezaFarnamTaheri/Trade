# C. Market–asset–timeframe–strategy matrix

## Coverage and interpretation

The machine-readable matrix combines **30 market-specialization records** with **25 representative instrument–strategy–horizon combinations**. They serve different purposes: the first resolves what the instrument is and what obligations it creates; the second asks what a particular strategy would need to operate at a particular horizon. This avoids implying that every market and strategy combination is equally meaningful.

The full records include intelligence requirements, observation and decision clocks, costs, capacity, data, operating prerequisites, abstention conditions and source references. All combinations retain **no financial authority from this investigation**. Suitability for research is distinct from faithful simulation, lawful access, economic feasibility and operational permission. No return forecast, available account or universal minimum capital is inferred.

Files: [combined JSON](C-market-asset-timeframe-strategy-matrix.json), [market specialization CSV](C-market-specializations.csv), and [strategy/horizon CSV](C-strategy-horizon-combinations.csv). The underlying specialist matrices preserve the complete field definitions and source context.

## 1. Market families and appropriate specialization

| Market family | Financial intelligence and lifecycle required | Plausible research emphasis | Material condition before financial use |
|---|---|---|---|
| Liquid native crypto spot | Network/supply/security thesis, venue custody, chain identity, depth and continuous operations | Intraday through multi-year; execution and risk can observe faster than portfolio decisions | Exact venue/account permission, reconciled inventory, legal custody and credible executable exits |
| Governance, utility, new and speculative tokens | Actual holder rights, value accrual, concentration, unlocks, admin controls, migration and sell feasibility | Discovery, event analysis and tightly bounded hypotheses | Unknown control, transfer or liquidation mechanics prevent admission; reported volume is insufficient |
| Stablecoins and stablecoin claims | Issuer/reserves, redemption terms, eligibility, native versus bridged representation, currency and venue dependencies | Treasury, liquidity, relative-value and stress analysis | Parity must not be assumed; redemption and exchange sale are different routes |
| Tokenized securities, gold and other real-world assets | Legal claim, custodian, beneficial rights, default hierarchy, distributions and redemption | Investment analysis and relative-value monitoring | A token's price exposure does not by itself establish ownership of its reference asset |
| Listed equities, ETFs and REITs | Business/accounting/valuation, corporate actions, fund holdings/fees, benchmark and dealing mechanics | Daily to multi-year investment, systematic allocation and event strategies; faster execution where justified | Point-in-time universe and corporate actions, entitlements, taxes and execution assumptions |
| Bonds, bills and money markets | Dated cash flows, accrued interest, calendars, curves, credit/recovery, duration, optionality and dealer liquidity | Liability matching, treasury, income, strategic/tactical allocation and relative value | The correct instrument/price/yield convention and available settlement cash must be known |
| FX | Pair conventions, relative macro/monetary conditions, funding, roll, convertibility and settlement | Macro/hedging, carry and tactical research across hours to years | Currency liquidity, account/venue access, financing and liability mismatch must be modeled |
| Commodities | Physical supply/demand, storage, seasonality and distinction among spot, futures, funds and synthetic claims | Macro, term-structure/carry, trend and strategic real-asset exposure | Roll, delivery, storage, margin and wrapper risks cannot be omitted |
| Futures, options and other derivatives | Precise payoff, multiplier, expiry, exercise/assignment, margin, collateral, financing, nonlinear stress and liquidation | Hedging, carry, volatility and specialized execution/control | Product-specific valuation, accounting, access and operational competence precede expansion |
| DeFi, staking and protocol lending | Yield source, collateral/oracle/liquidation, utilization, bad debt, governance, contract/bridge dependencies and exit queues | Protocol research, treasury comparison and scenario testing | A displayed yield is not a guaranteed cash flow or a complete risk-adjusted return |
| Illiquid alternatives, local/frontier and private assets | Documents, title, valuation uncertainty, locks/gates, capital calls, sparse data and local rules | Strategic research and goal/capital planning | Analysis may be useful when automated execution cannot be represented or accessed reliably |

These are proposed analytical requirements, not classifications of an owner's actual assets. Current official sources reinforce the need to inspect actual rights: the SEC staff's tokenization taxonomy describes materially different structures and expressly states that it has no legal force; ESMA distinguishes different registration categories and warns that listed whitepapers are not authority-approved. Those sources do not establish any particular user's eligibility. [MKT-S01–S03, MKT-S40]

## 2. Eight clocks, with execution latency explicitly nested

| Clock | Question it answers | Example of a mistake to prevent |
|---|---|---|
| Observation frequency | When can a new fact become available? | Treating a revised macro value or later order-book update as contemporaneous |
| Feature lookback | How much past information is used? | Equating a long lookback with a long holding period |
| Prediction horizon | What future outcome is the model forecasting? | Combining one-minute and one-year forecasts as interchangeable returns |
| Decision cadence | When may the controller reconsider its action? | Assuming every observed price requires a portfolio trade |
| Execution horizon | How long is allowed to implement the approved change? | Confusing a fast order acknowledgement with completion of the investment |
| Holding period | How long is exposure expected or actually retained? | Erasing inventory because the intended holding period elapsed |
| Settlement horizon | When and where does an obligation become final and spendable? | Reusing unsettled proceeds for an incompatible commitment |
| Rebalancing cadence | When are strategic/tactical targets reset? | Allowing a fast execution model to redefine a slow investment mandate |

Execution also needs a measured latency distribution: observation-to-decision, decision-to-send, venue acknowledgement, fill and cancellation timing. A budget for order completion is not a guarantee about tail latency or queue position. Fast observation and monitoring can improve a slow investment process without raising turnover.

## 3. Frequency is an economic choice

| Frequency/horizon family | Potentially useful role | Required evidence and economic hurdle |
|---|---|---|
| Subsecond/event-driven | Market making, routing, inventory control and microstructure relative value | Direct and sequenced data, matching/queue semantics, measured tail latency, adverse selection, message/venue limits, capacity and complete infrastructure cost |
| Seconds to minutes | Bounded execution, short-lived signals, liquidation/risk monitoring | Signal decay must exceed end-to-end delay; fills and costs require venue-specific evidence |
| Intraday | Execution-aware tactical strategies, event handling, relative value and risk overlays | Session/auction/financing semantics, realistic turnover, partial fills and intraday data rights |
| Days to weeks | Trend, reversal, event/factor and tactical allocation hypotheses | Chronological evidence, turnover and market-state sensitivity; strong simple comparators |
| Months to years | Fundamental and macro theses, strategic allocation, liability/goal planning | Financial statements and revisions, cash flows, valuation uncertainty, taxes, corporate actions and investment-goal fit |
| Mixed horizons | Slow strategic positions with faster tactical, hedge and execution controllers | Shared capital and attribution, protected objectives, independent admission and conflict resolution |

None of these rows establishes profitable opportunity. HFT is a conditional institutional program whose feasibility depends on access, data, infrastructure, operating coverage, capital and measured advantage. It is not created by setting a smaller bar interval. Lower-frequency research generally reduces some data and operating demands, but it does not eliminate poor forecasts, valuation risk, taxes, illiquidity or fixed costs.

For a declared one-way proportional cost rate `c` and annual one-way traded notional divided by capital `T`, the modeled variable-cost hurdle is `c × T`. A further fixed annual operating cost `F` contributes `F / K` when supported by capital `K`. These are accounting relationships under their stated definitions, not expected returns. Financing, nonlinear impact, taxes and discrete fees require additional terms. An estimator's before-cost edge must not be compared with an after-cost baseline or annualized over an assumed number of repeatable opportunities.

## 4. What the local cadence experiment establishes

TF-CAD-01 evaluated five synthetic signal conditions, 24 paired seeds, six one-way friction levels and seven policies: cash, buy-and-hold, half exposure, three fixed decision cadences and hysteresis. That is **5,040 policy/scenario/seed/cost cases on 120 generated paths**, not 5,040 independent market observations. The model starts with 1,000 synthetic dollars, a 100-dollar price and bounded exposure. Its 480 steps have no claimed real-world annualization.

At the registered five-basis-point one-way cost, the slow-edge case gave mean net PnL of −0.862692 for the every-step sign policy, +0.368168 for the 24-step sign policy and +0.443698 for hysteresis. These are small finite-model scores, not forecasts of attainable returns. Hysteresis still lost −0.793090 under the wrong-sign case and −0.089932 under the structural break. In one fast-edge one-basis-point sample, buy-and-hold exceeded abstention.

The result supports measuring turnover and adapting the decision rule to the economics and signal model. It does not show that slower trading always wins, that a threshold creates alpha, or that the chosen model represents a venue. Separate exposure-PnL and high-precision cash-flow calculations checked the registered arithmetic; independent central challenge addresses interpretation and implementation separately. Full protocol, paths, trade tape and outcomes are preserved in the timeframe specialist's experiment directory.

## 5. Practical admission sequence

Begin with a broad research universe and a narrow, explicitly supported simulation slice. Resolve instrument identity and rights; acquire entitled contemporaneous evidence; implement payoff, valuation, lifecycle and cost semantics; verify common capital/ledger contracts; compare simple and complex policies; then run the separately approved prospective and operational gates. Add markets through complete instrument lifecycles rather than through a count of exchange symbols.

The current project already separates several information and horizon concepts, including `ts_start`/`ts_avail`, EWMAC horizons, paper hysteresis, forecast horizon/decay, and slow target versus fast overlay roles. The extension should make these contracts consistent across the new instrument families. Historical `MultiHorizonBook` lineage must not be presented as a currently instantiated class where the source inspection did not find it. The timeframe reconciliation supplies exact paths and distinctions between main and the unmerged repair.
