# Independent finance, mathematics, and scientific-validation baseline

Frozen first-principles assessment, 2026-12-08. Author: independent quantitative research track. **Prepared before inspecting repository files, prior audit findings, or project-specific implementation.** This is a target capability model and falsifiable prior, not a judgment of the project. Its SHA-256 is recorded separately before reconciliation.

## Fundamental problem and preferred target

A credible financial research system should estimate whether a precisely specified, executable decision improves an investor's outcome relative to a simple implementable alternative, conditional on known data, costs, risks, and uncertainty. Profit discovery is one possible use; preventing false discovery, identifying infeasible trades, evaluating capital opportunity cost, and teaching financial reasoning may be more tractable products.

The system should make three quantities explicit: the economic exposure being held; the information actually available at each decision; and the distribution of attainable net outcomes under plausible execution and stress. A price forecast alone is not a decision, a backtest is not independent confirmation, and a simulated fill is not evidence that a counterparty would have filled it.

## Target capabilities and simplest admissible comparators

| Capability | First-principles requirement | Simple comparator / audit falsifier |
|---|---|---|
| Economic identity | Instrument, quote/base currency, payoff, issuer, collateral, trading venue, settlement, funding and corporate actions explicit point in time | Cash in each relevant currency; passive fully funded exposure. Reject a return comparison whose unit or exposure changes without accounting. |
| Data and causal time | Event time, availability time and ingestion time distinguishable; immutable data vintages; listings/delistings and stale states retained | Delayed OHLCV baseline. Falsifier: a feature or tradable universe uses information unavailable at the decision. |
| Net-edge accounting | Fees, spread, impact, borrow/funding, FX conversion, inventory and capital reservation included once and consistently | Buy-and-hold, no-trade, calendar rebalance, simple momentum/mean reversion where economically defensible. Falsifier: the entire apparent edge lies inside uncertainty in costs or exposure. |
| Portfolio allocation | Diversification, concentration, liquidity and currency constraints; trade costs in decision objective; robust covariance | Equal weight, capped equal weight, inverse volatility, shrinkage minimum variance. Advanced allocation must improve a preregistered risk/turnover objective across estimation windows and shifts. |
| Position sizing | Funding, leverage, drawdown and ruin implications stated; conservative estimation uncertainty | Fixed fractional risk and position caps; cash buffer. Full Kelly is inadmissible absent known odds and stationarity. |
| Execution and capacity | Market/limit semantics, tick and lot rules, queue uncertainty, partial fills, adverse selection, order age and latency | Cross-spread immediate execution bounded by observed depth; pessimistic limit-fill model. Falsifier: profitability requires unobserved queue priority or infinite depth. |
| Financial risk | Exposure aggregation by currency, issuer, factor, liquidity bucket; stress, expected shortfall and reverse stress | Explicit deterministic shocks and exposure caps before estimated correlations. Falsifier: nominally diversified tokens collapse under the same underlying/issuer/FX shock. |
| Scientific inference | Trial census, frozen hypotheses, blocked chronological evaluation, overlap-aware splits, selection adjustment and independent holdout | Out-of-sample comparison against a frozen simple strategy with paired uncertainty. Falsifier: the winner is picked after repeatedly inspecting its final holdout. |
| Nonstationarity | Changes in volatility, dependence, liquidity, data generation and costs monitored separately | Rolling robust estimates and conservative abstention. Falsifier: an adaptive detector cannot beat a fixed rule at the same false alarm budget. |
| Uncertainty | Distinguish parameter, observation, model and operational uncertainty; coverage measured by regime | Historical/block bootstrap intervals with explicit dependence limitations. Falsifier: predictive coverage claims rely on exchangeability while applied across shifts. |
| Research-to-operation | Same accounting, timestamps, order and risk semantics; replayable decisions; fail-closed data states | Deterministic reference ledger and simulator; reconciliation after every event. Falsifier: research and execution disagree on balances under a shared event trace. |

## Model complexity ladder

1. Economic identity and deterministic accounting before prediction.
2. No-trade/passive exposure before timing; equal weights before optimized weights.
3. Shrinkage/robust summaries before high-dimensional dependency models.
4. Simple transaction-cost-sensitive rebalance bands before dynamic control or learned allocation.
5. Explicit stress scenarios before fitting extreme-value or copula models to a small sample.
6. Predeclared finite experiments before automated strategy search; hypothesis validity before p-value sophistication.
7. Roll-forward validation and current data quality before regime detectors, causal models or neural forecasts.
8. Queue-aware execution research only after appropriate event/depth data and latency measurements exist.

## Independent experiment hypotheses

**E1: covariance uncertainty and turnover.** In controlled correlated return generators with constant or changing covariance, covariance shrinkage should be more stable than raw sample covariance when assets are numerous relative to observations. It need not beat equal weights in every distribution. Compare equal weight, inverse volatility, sample and shrinkage minimum variance with and without a no-trade band, common returns and multiple seeds. Report risk, turnover, net outcome sensitivity, weight concentration and estimation-window dependence. No market alpha inference.

**E2: sequential selection and calibration.** Repeatedly examining fixed-horizon significance should increase family false discoveries under the null; a properly constructed sequential method should retain its stated bound only under its assumptions. Compare fixed endpoint, repeated testing, Bonferroni control and an anytime-valid statistic under a specified synthetic null, then deliberately violate its assumptions. Separately test a fixed calibration window through volatility shift, with rolling baseline. Distinguish guaranteed time-average calibration from conditional coverage.

**E3: depth and capacity.** A strategy with positive gross edge can become uneconomic after fees, spread and consumption of finite depth; the boundary depends on depth shape and uncertainty. Compare flat percentage slippage to mechanical order-book walking with common synthetic books; vary size, spread, depth and adverse selection. Show partial-fill and infeasibility regions. Do not claim a realistic market-impact model from a synthetic book.

## Unanswered questions that constrain all adoption decisions

- What instruments and venues are actually in scope, with what payoff and ownership rights?
- Which currencies define accounting, household purchasing power, strategy evaluation and collateral?
- How large are fees, spread, taxes where applicable, funding and data-quality uncertainty relative to plausible gross edges?
- Is point-in-time depth/event data available, licensed and sufficiently continuous? Can filled order and balance states be independently reconciled?
- Are tokens substitutable with their underlying assets, and can conversion or withdrawal be delayed, capped or suspended?
- What capital, leverage and liquidity horizon is realistic? Does the system require trading for value, or can research/risk decision support justify it?
- How many strategies, hyperparameters and user decisions have already been tried, including failed/unrecorded runs?
- What evidence would cause developers to abandon a strategy family, reduce complexity, or keep the project as an educational research system?

## Falsifiers and stop rules for the program

- Halt net-edge claims when required economic metadata or causal market history is unavailable.
- Reject a complex model if it cannot beat its simple comparator after uncertainty, turnover and complexity are accounted for across predeclared variations.
- Reject a proposed market-neutral opportunity if residual issuer, FX, basis, settlement or funding exposure explains it.
- Defer execution optimization if the venue's fill/depth/latency mechanism cannot be identified; simulator attractiveness cannot repair unidentifiability.
- Do not deploy a statistical monitor because it has an elegant theorem if its assumptions cannot be mapped to actual data.
- Treat synthetic experiments as tests of mechanisms and software, never as evidence of strategy profitability.

## Alternative valuable futures

A small trustworthy exposure-and-cost research laboratory is a strong default. A comparative simulator for financing, execution and research validity could be useful even if no tradeable alpha exists. A portfolio and treasury decision-support tool may have more value than automated trading when fees, concentrated issuer risk or market access dominate. A scientific execution laboratory is a later option if event data and venue mechanics justify it. Large-scale autonomous strategy discovery is a conditional, expensive research direction, not the default destination.
