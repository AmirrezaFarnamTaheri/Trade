# Adaptive expert weights and offline RL in TradingGYM

## What changed

The adaptive blend consumes cash and three actual strategy targets. It starts with equal weights and gives an expert more influence after its matured simulated returns justify it. Each expert pays the same fees and spread on its own simulated account. The blend reads those account values at the decision clock, before the next modeled execution price becomes available. The final target goes through a 15 percentage point rebalancing band and a shared, cash-constrained execution function.

The RL allocator takes the aggregate strength of the strategy targets, recent momentum, and current exposure. Its four actions are hold, go to cash, target half exposure, and target full exposure. A tabular model estimates the reward and next state of those actions from chronological development prices. Reward is the change in logged wealth after simulated costs, with an optional downside penalty tested in validation. Weakly observed states hold the existing position. This estimates counterfactual fills through a bar simulator. Recorded exchange orders and queue outcomes are unavailable.

The benchmark implements the simulator/state/action separation documented by Qlib, the inventory and transaction-cost mechanics illustrated by FinRL, and the future-data perturbation check used to expose look-ahead bias in Freqtrade. Multiplicative expert weights take inspiration from Helmbold et al. The offline RL support rule responds to the overestimation problem identified in research on Conservative Q-Learning. [Qlib](https://github.com/microsoft/qlib/blob/main/docs/component/rl/quickstart.rst) · [FinRL](https://github.com/AI4Finance-Foundation/FinRL/blob/master/finrl/meta/env_stock_trading/env_stocktrading.py) · [Freqtrade](https://www.freqtrade.io/en/stable/lookahead-analysis/) · [Multiplicative updates](https://doi.org/10.1111/1467-9965.00058) · [Conservative Q-learning](https://arxiv.org/abs/2006.04779)

## Evaluation

Training ended in 2022. The 2023 validation selected a learning rate of 1 for the expert blend and led both RL versions to flat exposure when starting in cash. Buy-and-hold won the 2023 return-minus-drawdown objective on both clocks. The frozen test runs January 2024 through October 2026 on BTC/ETH/XRP, SOL/LINK, and additional ADA/LTC archives. ADA and LTC had no part in training or validation and were new to this series of backtests. These assets share dates and market regimes.

The weekly and hourly comparisons each use the same fill engine and their own sampling clock. The hourly policy can keep a position overnight. Weekly marked drawdown can miss intraweek losses, so compare drawdowns within a clock. Opening trades, prior turnover, fees, and an estimated spread support a scenario comparison at 30, 60 and 100 basis points round trip. They cannot establish order-book fill quality.

[Frozen experiment design](adaptive-allocation-protocol.md) · [All validation configurations](adaptive-frozen.json)

## What earned money in the frozen test

The table gives weekly simulated net return and largest weekly marked drawdown at 30 basis points round trip. Each portfolio starts in cash in January 2024. The ADA/LTC transfer added 92 verified monthly archives and 806,368 five-minute candles including a warm-up year. Each panel has 148 weekly or 24,816 hourly decision slots per asset.

| Weekly policy | BTC/ETH/XRP return / drawdown | SOL/LINK return / drawdown | ADA/LTC return / drawdown |
|---|---:|---:|---:|
| Cash | 0.00% / 0.00% | 0.00% / 0.00% | 0.00% / 0.00% |
| Buy and hold | +61.04% / 62.17% | −14.69% / 71.55% | −45.79% / 78.51% |
| Weekly trend consensus | +66.88% / 32.43% | −5.53% / 47.68% | −12.47% / 48.78% |
| Equal expert blend | +52.02% / 19.69% | −2.03% / 36.24% | −9.17% / 40.60% |
| Adaptive expert blend | +52.21% / 20.04% | −3.71% / 36.70% | −8.13% / 38.91% |
| Offline RL | 0.00% / 0.00% | 0.00% / 0.00% | 0.00% / 0.00% |

The hourly adaptive blend underperformed its equal-weight control in all three panels at the base cost. At 100 basis points round trip the weekly adaptive blend lost 6.06% in SOL/LINK and 10.42% in ADA/LTC. The selected RL policies earned zero because they stayed in cash. The hourly policy had supported states throughout the scored decisions. The weekly policy had 241, 138 and 114 unsupported decisions across its respective asset panels, where it carried the current position. The synthetic rising-market test confirms that the implementation can choose to buy when supported observations favor that action. [All policy and cost results](adaptive-allocation-results.json) · [ADA/LTC archive checksums](bars-adaptive-assets.json)

## What the papers changed at each step

| Step | Evidence-based choice and how it was checked |
|---|---|
| Data and universe | Verify archive files against official exchange checksums. Compare the same periods across fixed asset panels and reserve ADA/LTC from fitting. Published OHLC identifies trades and volume. Realistic claims about queue position, market impact and fills require more detailed data. A panel of long-listed assets has limited generality. [Binance archive](https://github.com/binance/binance-public-data) · [Briola et al. on forecasting and actionable trades](https://arxiv.org/abs/2403.09267) |
| Timestamps and features | Compute every input from information available at the decision clock. Allow warm-up from earlier observations. Mutate the future execution data and assert that earlier actions are invariant. Where an expert is fitted, produce its combining-model predictions with fits that predate each prediction's label. [Freqtrade's look-ahead test](https://www.freqtrade.io/en/stable/lookahead-analysis/) · [Wolpert on stacking](https://doi.org/10.1016/S0893-6080(05)80023-1) |
| Data splits | Preserve time order and split the whole asset panel at the same clock. Rolling-origin tests recompute models on expanding past data and measure variability across multiple later periods. The added validator checks that the training transition's second arrival matures before the next validation decision. Autoregressive cross-validation can work under assumptions about the errors. With changing crypto conditions and an allocation policy driven by trading costs, chronological testing is a better match for intended use. [Tashman](https://doi.org/10.1016/S0169-2070(00)00065-0) · [Cerqueira, Torgo and Mozetič](https://arxiv.org/abs/1905.11744) · [Bergmeir, Hyndman and Koo](https://robjhyndman.com/papers/cv-wp.pdf) |
| Modeling and selection | Keep a simple fixed blend. Learn adaptive weights using only expert returns already observed at that time. Fit RL transitions and rewards on development bars, compare settings in validation and include all trials. Use the same costs and cash limits for each arm. [Multiplicative updates](https://www.schapire.net/papers/HelmboldScSiWa98.pdf) · [Conservative Q-learning](https://arxiv.org/abs/2006.04779) · [Gu, Kelly and Xiu](https://www.nber.org/papers/w25398) |
| Rebalancing and execution | Use a trading band to limit small adjustments, then charge fees and spread on actual simulated trades. The band is a fixed heuristic tested against the same benchmarks, with no mathematically optimal width claimed. Delay the fill and stress costs. A volume cap and assumed spread cannot measure the market impact of a much larger order. [Davis and Norman on no-trade regions](https://doi.org/10.1287/moor.15.4.676) · [Almgren and Chriss on impact and timing risk](https://doi.org/10.3905/jpm.2001.319105) |
| Evidence and uncertainty | Pair weekly wealth changes on the same calendar. Resample common blocks with expected lengths of four and eight weeks. Regime changes can weaken the stationary-bootstrap assumptions. The exploratory intervals are descriptive. A confirmatory search over many strategies would need a multiplicity-aware test and unused confirmation data. [Politis and Romano](https://doi.org/10.1080/01621459.1994.10476870) · [White's Reality Check](https://www.ssc.wisc.edu/~bhansen/718/White2000.pdf) · [Dwork et al. on holdout reuse](https://arxiv.org/abs/1506.02629) |
| Reproducibility | Preserve model, code and input digests before scoring, record trial results, and compare reproduced machine-readable outputs. Document what the simulator assumes so another person can replicate the result or vary it deliberately. [Pineau et al.](https://www.jmlr.org/papers/v22/20-303.html) |

## Expanding splits changed the conclusion from validation

The original validation treated all of 2023 as one window, where buy-and-hold won on both clocks. I added four expanding development folds. They start in January and July of 2022 and 2023. Only previously available data enters each fit. The observed gap between the last training outcome and the first validation decision was 6 days 23 hours 55 minutes at the weekly clock and 24 hours 55 minutes at the hourly clock. These gaps come from the aligned cadence and exclusion of the partial boundary day. The validator checks outcomes rather than assuming a universal embargo duration.

On the weekly clock, buy-and-hold returned **−63.79%, +0.80%, +60.85%, +27.13%** across the four folds. The equal blend returned **−11.32%, −10.30%, +21.94%, +10.68%**. The adaptive blend returned **−11.32%, −10.18%, +21.87%, +10.51%**. No stable improvement from updating expert weights appeared. The 2024–2026 models stayed frozen. These development folds did not retune them.

Relative terminal wealth from adaptive weighting versus equal weights was +0.13% for BTC/ETH/XRP, −1.71% for SOL/LINK, and +1.14% for ADA/LTC. The paired resampling ranges spanned zero for every panel at both block lengths. The result supports keeping the equal blend as a research control and weekly consensus as a separate higher-exposure comparator. The RL policy, despite functional action learning, did not provide a profitable alternative in this test. [Split audit and uncertainty results](adaptive-validation-results.json)

## Verification

Re-scoring all three panels from the frozen allocation artifacts reproduced the results file byte for byte. The study and targeted causality, journal, and daily replay suites passed 55 tests. These include checks that later fill prices cannot change earlier decisions and that training outcomes cannot reach the first validation decision.

Run `adaptive_allocation.py evaluate --base <bar-cache> --work <frozen-model-directory> --out <result.json>` from the study directory with the project's Python environment. The input directory holds the normalized bar archives and their manifests. The model directory holds the fitting manifest and serialized policies. Run `adaptive_validation.py --base <bar-cache> --work <frozen-model-directory> --out <validation.json>` for the development splits and paired wealth comparisons.
