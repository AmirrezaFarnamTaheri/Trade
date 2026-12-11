# Source and evidence index

Retrieved or inspected8December2026 unless otherwise specified. Primary-source scope and access limitations are retained. The hypotheses and scenario budgets are author assumptions, not facts extracted from these sources.

## ECON-S01 — The Arithmetic of Active Management

[William F. Sharpe / Stanford, Financial Analysts Journal 1991](https://www.web.stanford.edu/~wfsharpe/art/active/active.htm)

Primary author reprint retrieved through search; direct open failed. Supports benchmark/cost arithmetic, not impossibility of individual alpha.

## ECON-S02 — Mutual Fund Flows and Performance in Rational Markets

[Jonathan B. Berk and Richard C. Green; NBER WP 9275 / JPE 2004](https://www.nber.org/papers/w9275)

Primary research abstract retrieved through search; direct open failed. Decreasing returns are a theoretical model, not project capacity data.

## ECON-S03 — Trading Costs

[Andrea Frazzini, Ronen Israel and Tobias J. Moskowitz / AQR](https://www.aqr.com/insights/research/working-paper/trading-costs)

Primary working-paper landing abstract; cost heterogeneity in institutional data. No numerical transfer to TradingGYM.

## ECON-S04 — Cross-platform fee tiers

[Kraken Support](https://support.kraken.com/articles/cross-platform-fee-tier-changes)

Effective change July 9, 2026. Public table Tier1 spot maker0.40%, taker0.80%; exact account and product eligibility unverified.

## ECON-S05 — Commissions Stocks

[Interactive Brokers](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php)

US Pro tiered begins0.0035 USD/share, min0.35; fixed0.005/share, min1; fees and eligibility differ. Not a complete cost quote.

## ECON-S06 — CME Group Fee List, effective June 1, 2026

[CME Group](https://www.cmegroup.com/market-data/files/june-2026-market-data-fee-list.pdf)

Page0 CME/CBOT/NYMEX/COMEX fees assessed per exchange. A1 basic1 app609 USD/month, premium2-3 apps1820, enterprise4+3640. Other pages concern distinct datasets; do not merge tables.

## ECON-S07 — Data Licensing Policy Guidelines: Non-Display Use

[CME Group](https://www.cmegroup.com/market-data/distributor/files/cme-group-data-licensing-policy-guidelines-and-non-display-licensing-faq-october-2024.pdf)

Primary policy distinguishes automated trading, other non-display and applications; applicable categories can coexist. Final current contract review required.

## ECON-S08 — Being On-Call

[Google Site Reliability Engineering; Andrea Spadaccini](https://sre.google/sre-book/being-on-call/)

Eight engineer example derives from two simultaneous on-call roles and25% on-call share. Not generic active-seat minimum nor financial regulation.

## ECON-S09 — Price List - Trading; Physical Connectivity and Co-location

[Nasdaq Trader](https://www.nasdaqtrader.com/trader.aspx?id=PriceListTrading2)

10Gb exchange handoff11000 USD/month plus1100 installation. Space/power, ports, data and hardware separate. Illustrative selected service only.

## ECON-S10 — AI cloud pricing

[Lambda](https://lambda.com/pricing)

PerGPUhour rates vary by GPU/instance size; a oneGPU H100 PCIe row3.79 USD/GPU/hour before applicable taxes. Rates, availability and region can change.

## ECON-S11 — S3 Pricing

[Amazon Web Services](https://aws.amazon.com/s3/pricing/)

Storage, requests, retrieval and transfer have separate charging semantics. Exact regional0.023 rate not verified from primary extraction; no such current quote used.

## ECON-S12 — Pricing / live data licensing

[Databento](https://databento.com/pricing)

Direct extraction only JavaScript instructions; search excerpt includes stale transition language. No exact vendor plan quote accepted; negative source quality finding retained.

## ECON-S13 — Scoped capital arbitration and lease lifecycle

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/accounting/capital.py)

Main source; exact rank-first capital-time baseline and drain-only lease release, not estimated alpha or optimal dated capital allocation.

## ECON-S14 — Pre-registration cost gate

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/cost_gate.py)

Main source; declared round-trip edge must exceed declared cost and two venue fees; no independent truth of gross edge.

## ECON-S15 — Execution cost models

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution_costs.py)

Main source; bounded public-print impact proxy, dated profiles, explicit no funded authority and half-spread double-count guard.

## ECON-S16 — Strategy capacity diagnostics

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/services/strategy_capacity.py)

Main source; modeled impact-eats-half-edge screening, unavailable conditions, explicitly not scalable alpha/funded capacity.

## ECON-S17 — Counterfactual capacity curve

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution/capacity_curve.py)

Main source; per-notional gross edge and scaled replay grid are hypothetical inputs, not annual benchmark-relative edge estimates.

## ECON-S18 — Dual-numeraire accounting

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/dual_numeraire.py)

Main source; incremental operating cost deduction hook exists. Does not itself estimate full annual business cost.

## ECON-S19 — Maker quote planner

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution/maker_quote_planner.py)

Main source; operating_cost_quote and inventory penalty are joint-scenario planner inputs. Need avoid conflating risk penalties and cash costs.

## ECON-S20 — Paper costs and strategy stops

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/docs/paper-costs-and-stops.md)

Main documentation; dated account fee evidence/fallback; start-of-run frozen fees do not reconstruct later tier changes.

## ECON-S21 — Accepted separate local repair verification

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-follow-through/17-accepted-verification.json)

Primary project verification receipt for separate unmerged commit3ffad5a; all_local_gates_pass true, funded_authority false, platform/browser/remoteCI gates open. Not rerun by this specialist.

## ECON-S22 — Independent challenge and amendments

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/N-independent-review-amendments.md)

Primary new investigation cross-review; narrows synthetic mechanism claims and prototype safety. Not empirical market evidence.

## ECON-S23 — Portfolio economics and time-expanded capital findings

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/02-portfolio/report.md)

Peer report read only after release; dated capital and netting conclusions qualified by central review.

## ECON-S24 — Multi-timeframe economics

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/04-timeframes/report.md)

Peer report read only after release; frequency, capacity and HFT prerequisites, no empirically established capital interval.

## ECON-S25 — Execution economics

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/06-execution/report.md)

Peer report read only after release; obligation lifecycle, nonidentified queue, and capacity constraints; synthetic mechanics only.

## ECON-S26 — Adaptive intelligence economics

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/07-adaptive/report.md)

Peer report read only after release; tiny CPU timings are not total research/service cost evidence.

## ECON-S27 — Treasury, risk and operational survival

[TradingGYM project or current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/report.md)

Peer report read only after release; liquidity vs equity, encumbrance, deadlines; synthetic reserve sizes not recommendations.

## ECON-S28 — Independent complete ECON-X01 dollar-ledger/Fraction review

[Independent specialist in current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/10-validation/review-results/economics.json)

Separate specialist10 independently reconstructs1292 retained rows and756-cell grid;16278 checks; no non-rounding discrepancies. Financial and input-validation scope limits remain.

## ECON-S29 — Independent economics headline arithmetic review

[Independent specialist in current investigation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/12-strategy/headline-economics-review.json)

Separate specialist12 reconstructs5 already-reported cases from frozen inputs without importing author code. Arithmetic only, no empirical capital/alpha/demand claim.
