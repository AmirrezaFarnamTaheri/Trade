# Lower-turnover trend and strategy-fed GRU experiments

**Weekly consensus improved the trade-off between return and drawdown on both panels over the full replay. No rule beat cash and buy-and-hold across every regime. The strategy-fed GRU learned a forecast from actual strategy outputs. Adding those signals to raw market inputs worsened the cost-gated result.**

## Daily comparison

The continuous portfolio results cover 1,765 days between January 2022 and October 2026, following a 2021 warm-up. The transfer panel uses 140 checksum-verified monthly archives containing 1,226,454 five-minute candles. Each return below pays the 30-basis-point round-trip cost assumption. Drawdown is the largest decline from a prior daily equity peak.

| Policy | BTC/ETH/XRP return | BTC/ETH/XRP drawdown | SOL/LINK return | SOL/LINK drawdown |
|---|---:|---:|---:|---:|
| Cash | 0.00% | 0.00% | 0.00% | 0.00% |
| Buy and hold | +25.90% | 66.25% | −42.32% | 85.02% |
| Start half invested and hold | +12.95% | 45.38% | −21.16% | 45.04% |
| Original 30-day daily trend | +64.00% | 37.91% | +244.83% | 59.18% |
| Weekly 60-day trend with a ±3% buffer | +153.57% | 36.92% | −44.18% | 79.76% |
| Weekly 30/90/180-day consensus | +89.74% | 32.44% | +95.46% | 47.42% |
| Monthly volatility-scaled trend | +26.65% | 24.96% | +61.42% | 28.17% |

Weekly consensus cut turnover from 153 to 33 times average equity on the reference panel and from 107 to 29 on transfer. At 100 basis points round trip, it still returned +68.62% and +75.39%, respectively, on the full sample. The transfer panel's 2024–October 2026 result fell from +1.18% at the base cost to −4.75% at 100 basis points. The monthly rule had the smallest drawdown among active rules. It finished behind buy-and-hold on the reference panel at the higher costs.

The buffered rule was the best reference-panel return and the worst transfer-panel return. The daily original made more money on SOL/LINK, mostly during 2023, with more turnover and a larger drawdown than weekly consensus. In the 2024–October 2026 subperiod, weekly consensus returned +66.06% versus +66.65% for buy-and-hold on the reference panel. On transfer it returned +1.18% versus −15.08% for buy-and-hold, both measured from their actual start-of-2024 marked equity.

The regime classification uses the prior 90-day BTC move. It assigns 663 days to up, 640 to down and 462 to range. Weekly consensus made +18.16% on reference down-regime days and lost −6.98% on transfer down-regime days. It lost −42.87% and −10.88% on range days. Monthly volatility scaling made money on down-regime days on both panels (+14.38% and +4.63%) and lost money on range days. These figures compound only the daily returns assigned to each regime. Individual regimes can contain nonconsecutive days. The strongest common active candidate by total return and cost sensitivity is weekly consensus. Its range losses and transfer-panel drawdown remain material. [All costs, years and regimes](low-turnover-results.json)

## Strategy features in the GRU

The study used 9,829 labeled training examples. The evaluation scored 74,231 reference decisions and 42,764 decisions in the unseen-asset transfer panel. At the causal thresholds chosen in validation, no arm achieved positive validation P&L with 20 trades. Cash won.

| Forecast model | Reference mean absolute forecast error, bp | Reference gated fills / net USDT | Transfer mean absolute forecast error, bp | Transfer gated fills / net USDT |
|---|---:|---:|---:|---:|
| Raw market features, GRU | 42.98 | 14 / −0.80 | 63.31 | 42 / −7.23 |
| Strategy features, GRU | 43.01 | 0 / 0.00 | 63.16 | 0 / 0.00 |
| Raw and strategy features, GRU | 43.26 | 84 / −2.10 | 63.50 | 231 / −38.25 |
| Raw and strategy features, ridge | 44.91 | 369 / −18.45 | 65.10 | 547 / −95.56 |

The expert-only GRU stayed in cash under its frozen hurdle. In the top-score comparison, it earned about 1.47 bp gross per reference trade and 1.42 bp on transfer. Fees and modeled spread were about 30 bp round trip. Adding the expert inputs to the raw GRU worsened forecast error in both panels and caused more gated losing trades. This experiment measured one common architecture and four actual expert outputs. It does not settle whether a different holding horizon or a learned mixture with explicit weights could forecast profitable opportunities. [Intraday results](strategy-features-results.json) · [Frozen strategy-feature model choices](strategy-features-frozen.json)

## How to put strategies inside the model

Each expert describes the market or a proposed allocation at the decision time. A daily trend rule can emit 0 for cash or 1 for long. A trend consensus can emit one-third, two-thirds or full exposure. A momentum or breakout rule can emit a signed score in basis points. Those inputs supply structure learned from experience and are often correlated because they use the same underlying market series.

The tested model takes 16 completed five-minute observations. Its expert channels carry the actual daily binary trend, weekly buffered binary trend, weekly consensus exposure and monthly volatility-scaled exposure, plus five intraday scores. The raw arm uses trailing market features. The expert arm sees the strategy channels. The combined arm sees both. All three use the same GRU architecture, seeds, training settings, return horizon, cost treatment and validation procedure. The linear combined arm checks whether the extra network complexity adds value. Each model forecasts the next hour's gross return after the specified entry delay. The trade decision derives from the validation-frozen cost hurdle. A feature can influence the forecast without owning an order.

An ensemble can instead learn explicit weights on each strategy and cash. Jacobs and colleagues describe a gating network that changes expert weights with the input. Wolpert's stacking principle matters when experts are themselves fitted. Generate their training inputs with past-only models in chronological folds, keeping each fold's future labels out of both the expert and combining model. Generate all final inputs with weights fit before the test period. A probability should predict a defined event, such as a net-positive one-hour round trip at a stated size and fee schedule. Calibrate it on separate past data and measure payoff size as well as frequency. [Mixtures of local experts](https://www.cs.toronto.edu/~hinton/absps/jjnh91.pdf) · [Stacking](https://doi.org/10.1016/S0893-6080(05)80023-1) · [Time-ordered model comparison](https://www.nber.org/papers/w25398)

For reinforcement learning the same features can be part of the state alongside cash, current allocation and pending orders. Actions can be target exposures such as flat, half and full. Reward is the change in portfolio wealth after fees, spread, fills and switching costs. The evaluation must include timeouts and unfilled quantities and compare with fixed trading and cash baselines. Archived candle opens provide a price scenario. They do not reveal what would have happened to arbitrary passive orders or larger quantities. A policy trained in a simulator can discover optimistic simulator assumptions. The supervised experiment here tests whether the features carry useful information before adding a sequential action model. [Offline reinforcement learning tutorial](https://arxiv.org/abs/2005.01643)

## Scope and reproducibility

The daily comparisons use the existing BTC/ETH/XRP panel and a predeclared SOL/LINK transfer panel. The historical dates overlap, so the two sets of assets share market regimes. Use the same fee schedule, delayed arrival, prior-turnover cap, carried inventory and final sale-cost allowance for every rule. The simulation assumes continuous quantities at its small ticket sizes, with a 1 USDT rebalance threshold. It models inventory held at recorded closing prices and does not reconstruct historical lot schedules or order-book queues. The 30, 60 and 100 basis-point cases test increasing combined fee and spread costs.

The GRUs fit on 2021–2022, choose the cost hurdle using 2023, and evaluate 2024–October 2026. SOL and LINK were excluded from model training and validation. BTC, ETH and XRP were used in the previous research on this calendar. The archive is therefore a new asset transfer test on shared calendar conditions.

Both result files reproduced byte-for-byte on the recorded archives. Fifty-seven focused tests passed, including causal feature checks, delayed-fill and depth accounting, and the original recurrent model tests. [Frozen experiment design](low-turnover-protocol.md) · [Transfer archive checksums](bars-transfer.json)
