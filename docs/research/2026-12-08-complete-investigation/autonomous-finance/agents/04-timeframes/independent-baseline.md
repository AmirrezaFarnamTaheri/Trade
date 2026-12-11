# Independent target capability baseline: multi-timeframe financial intelligence

Status: Phase A frozen baseline. This file is established from the user brief, first-principles reasoning and primary external evidence. TradingGYM source code, project history, earlier investigations, the attached report and other agents' findings have **not** been inspected. This baseline describes an independent design target, not a finding about the project. Source IDs refer to sources.json. Literature findings are author-reported and were not replicated here.

## 1. Financial problem and design objective

An autonomous financial system must allocate scarce attention, liquidity, risk and operating capacity across opportunities whose information and cash flows evolve on different clocks. The objective is mandate-specific incremental net utility with uncertainty, funding and survival constraints. Maximizing trade count, prediction accuracy or a gross-return backtest is not an adequate objective. Cash, existing holdings and no new action are genuine candidates.

A long-term thesis and a short-term execution plan can concern the same instrument without issuing contradictory asset ownership instructions. The system needs explicit ownership of objectives: portfolio authorities set economic exposure and limits; specialized strategies propose conditional exposure changes; execution chooses feasible child orders inside an approved mandate; deterministic risk and financial accounting remain independent. Faster observation is not permission to increase financial authority.

## 2. At least eight independent clocks

| Clock | Meaning | Required contract |
|---|---|---|
| Observation frequency | When information is sampled or an event is received | Source, event time, receipt/knowledge time, sequence, delay, missingness and maximum usable age |
| Feature lookback | Historical support used to calculate a feature | Window in time/events, minimum coverage, publication vintage and warmup |
| Prediction horizon | Interval over which a conditional forecast has meaning | Target, units, start/end, uncertainty, horizon-specific calibration and decay |
| Decision frequency | Times at which a policy may reconsider its desired exposure | Schedule/events, authority, minimum dwell, opportunity expiry and override rules |
| Order/execution horizon | Time budget to complete an approved exposure change | Arrival benchmark, deadline, participation/risk bounds, cancellation and incomplete-fill treatment |
| Holding horizon | Planned or realized period of economic exposure | Thesis invalidation, stop/exit logic, carry, expiry and gross exposure attribution |
| Settlement/funding clock | When securities/cash/claims and collateral become usable or payable | Instrument calendar, pending receivables/payables, margin, redemption, withdrawal and finality state |
| Rebalance cadence | When portfolio targets or allocations are reviewed or restored | Drift bands, liability events, mandate review, tax/friction budget and capital reservation |

These fields must not be inferred from a candle label. A monthly allocation may observe daily prices, calculate a multi-year covariance, forecast multi-year outcomes and execute over hours. A multiweek carry position may require second-level margin surveillance. A minute-level order-book predictor may be useful for filling a multi-year investment without changing its strategic horizon. Expiry and funding add event calendars; they are not substitutes for prediction horizons. U.S. T+1 securities settlement, daily futures variation and continuously accrued funding at a specific crypto venue demonstrate why generic settlement assumptions fail [S14–S18]. These examples do not establish user access.

## 3. Information and causality architecture

Store instrument identity and economic denomination independently of ticker spelling. Maintain event-time and knowledge-time views, corporate actions, session/auction state, historical contracts, listing/delisting and expiry calendars. Forecast labels must start after inputs are available; multi-horizon labels overlap and cannot be treated as independent samples. A feature using a daily close cannot trigger a fill at that same close without a stated information and order protocol. Mixed-frequency joins must be backward/as-of joins with staleness and market-calendar rules, not nearest-neighbor joins that borrow future releases.

Observation, transformation and decision pipelines should be separately replayable. Store raw events when marginal value justifies their cost, but test whether coarser sufficient statistics preserve the relevant decisions. Microstructure noise makes naive high-frequency statistics unreliable; explicitly modeling noise can make fine observations useful, which is an estimation result, not a trading-frequency prescription [S02]. Data licensing, feed reconstruction, sequence gaps and operational load enter feasibility alongside predictive benefit.

## 4. Strategy families need economic and horizon-specific hypotheses

Trend and momentum need a persistence hypothesis, a decay estimate and a whipsaw/cost budget. Published multi-asset futures time-series momentum evidence concerns explicit historical horizons and cannot justify moving the same rule to minute bars [S07]. Reversion and statistical arbitrage need temporary dislocation or relative-value convergence, a reason the relationship survives, borrow/hedge feasibility and an exit when it breaks; a historical equity pairs paper supplies a baseline family, not a riskless-arbitrage label [S09].

Carry and basis positions require a decomposition of accrual, expected price changes, financing, collateral, roll, liquidity and tail loss. Quoted carry is not expected total return; historical carry studies identify broad risk exposures [S08]. Event, fundamental and macro strategies require release-time/vintage integrity, causal thesis and catalyst horizons, scenario valuation and uncertainty. Market making requires queue-aware fills, adverse-selection controls and inventory limits, not merely a spread target; idealized inventory models omit production features [S05]. Options and volatility strategies need a surface, Greeks, nonlinear stress, expiry/exercise, financing and hedge-friction model [S19]. Strategic allocation needs liability and mandate objectives, robust simple benchmarks and turnover control.

The target should support specialized instrument/strategy models behind shared financial contracts. A universal scalar signal with a generic holding period cannot represent these economics faithfully.

## 5. Economics of frequency, latency and capital

Compare incremental forecast benefit over its useful horizon with entry/exit friction, adverse selection, impact, financing, borrow, carry, tax if applicable, operational cost and opportunity cost of committed collateral. Cost components must be explicitly defined to prevent counting measured implementation shortfall and its spread/impact decomposition twice. Gross edge and fee quotes alone are insufficient. Execution risk, incomplete fills and stale orders can dominate a small expected opportunity.

Maintain transaction-cost curves by instrument, size, urgency, venue, time and state, with uncertainty. Institutional execution studies support heterogeneity, not a transferable universal cost coefficient [S10]. Capacity is the largest exposure/trade size meeting net-benefit, participation, unwind and stress constraints; historical traded volume is not automatically executable depth. Fixed infrastructure costs may overwhelm low capital, while nonlinear impact may overwhelm high capital. No capital amount or profitable capacity can be inferred without measured inputs.

For fixed planned trades in a proportional-cost experiment, net P&L is gross P&L minus cost rate times absolute traded notional. Extra decision opportunities do not force turnover; extra realized trades need incremental value. A threshold/hysteresis controller can observe rapidly and act infrequently. Proportional-cost control models can produce a no-transaction region [S03]; quadratic-cost dynamic models motivate partial adjustment and weighting slower-decaying signals [S01]. These are distinct assumptions and do not prove any chosen threshold optimal. Urgent constraint violations and invalidated theses may justify costly exits.

## 6. Cross-horizon coordination

A portfolio controller sets total factor exposures and reserves liquidity/capital. Strategy sleeves propose typed intents containing horizon, expected net-benefit distribution, confidence, resource reservation, expiry and invalidation. An arbiter combines intents in common units, checks shared exposures and resolves conflicts against mandate utility. A short recommendation may be a reduction in a tactical sleeve, a hedge, or an incompatible proposal; it must not silently liquidate strategic holdings. Netting should reduce unnecessary external turnover while preserving shadow positions, attribution and gross obligations. One authoritative ledger tracks actual cash, holdings, pending orders, settlement and collateral. Execution reports cannot be manufactured by a research policy.

Slow horizon forecasts can condition fast exposure/urgency; fast liquidity measurements can improve a slow order schedule. They should not become circular confirmations: correlated features and shared data do not constitute independent evidence. Risk monitoring may be event-driven even when exposure decisions are daily; independent controls can reject a policy's proposed order or halt admission without interpreting alpha.

## 7. Genuine HFT as a conditional business and engineering case

HFT is not synonymous with algorithmic trading or a one-minute strategy. SEC staff describe typical high-speed infrastructure and short-lived opportunities [S06]. CME's co-location/connectivity and Nasdaq's order-event feed illustrate the operational ecosystem [S11–S13]. Required evidence includes lawful venue/broker access, suitable direct feeds and historical message data, matching/queue rules, measured clock synchronization and end-to-end latency distributions, exchange protocol certification where applicable, market-data gap recovery, order/cancel state reconciliation, deterministic independent risk controls, realistic adverse selection/fill models, and sustained incident support. Co-location may be necessary for a particular competitive latency target; it is not sufficient for profitability, and not every automated microstructure application requires it.

Evaluate p50 and tail latency against measured signal decay and competing queue behavior, including market-data transit, feature/model compute, risk checks, network, gateway and exchange acknowledgement. Timestamp resolution is not achieved latency. Capital must cover margin, inventory, losses, data/infrastructure and staff independently of an unvalidated forecast. API order limits, cancellation behavior, outages and venue-specific limits must be tested. Until these are evidenced, only research/replay should be asserted. General-purpose LLM calls must not sit in a subsecond execution path.

## 8. Required validation and acceptance gates

Every market/horizon pair needs an eligibility specification, an economic hypothesis, causal data contract, cost/capacity model, appropriate simple baselines and a falsification plan. Compare cash/no action, buy-and-hold or instrument-appropriate total-return exposure, fixed rules, fixed cadence, cost-aware thresholds/partial adjustment, and classical constrained optimization where relevant. Report gross and net results, exposures, turnover, holding distributions, decision counts, fills, drawdown/tail outcomes, uncertainty and operational expense. Preserve failed trials and multiple-testing history.

Synthetic mechanisms establish arithmetic and possible causal pathways only. Historical studies require chronological development/confirmation splits, purging/embargo where overlapping labels demand it, point-in-time universes, realistic fee/financing/roll/borrow and delayed executable prices. Paper/shadow evidence needs execution reconciliation, known limitations in simulated fills and prospective frozen protocols. Neither backtest nor paper evidence grants financial execution authority. Stop or redesign if realistic costs remove net benefit, results depend on fragile execution, confirmation fails, or authority/capital/eligibility remains unresolved.

## 9. Priority decisions independent of current project

1. Build explicit clocks, versioned financial intents, point-in-time data and one reconciled ledger first.
2. Start hypothesis comparisons at horizons where data/latency/operating needs are measurable and cost uncertainty does not dominate; daily to multiweek candidates are often operationally simpler, without being inherently profitable.
3. Add cost-aware no-trade/partial-adjustment baselines and measure the incremental value of observation separately from action.
4. Allow intraday/execution research only with matching-frequency data and operational replay; keep fast surveillance available to slow strategies when justified.
5. Defer funded HFT, generic cross-venue arbitrage and autonomous leverage until venue-specific engineering, net economics, capital and authority are separately established.
6. Preserve ambitious multi-market and multi-horizon scope through explicit contracts and specialized engines; do not make a universal model or monolithic learned controller a prerequisite.

## 10. Unresolved before any project reconciliation

Actual infrastructure, connectivity, rights, permission, costs, funds, staffing, user mandate, jurisdiction and acceptable drawdown are unknown. No source establishes current TradingGYM capability, current profitable opportunity or user eligibility. Which frequencies add net value is an empirical question for each opportunity. A small frozen synthetic experiment will test turnover/cost mechanisms using identical causal observations; it cannot resolve these real-market questions.
