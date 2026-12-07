# Why the Wallex models lost and what changed over two held-out years

## What caused the Wallex losses

The original trading rule deliberately sent the top-scoring opportunities even when their forecasts were negative. The best forecast in each of the five models still predicted a loss after modeled costs. That made the experiment useful for comparing ranks, but gave it a poor rule for deciding whether to trade.

The following values reconcile each model's estimated result exactly. Signal uses the movement from the decision midpoint to the intended 15-minute exit midpoint for the units actually sold or marked. Execution timing captures movement between those reference prices and the actual fill or mark times. If the planned quote is missing, the price movement is shown in its own column. Fees include the received-asset buy fee valued at the entry midpoint, the quote sell fee and the closing fee deducted from the inventory mark.

| Model | Signal | Timing | Movement with missing horizon quote | Bid–ask spread | Walking book levels | Fees | Lot dust | Net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Ridge | −1.93 | +0.01 | +0.44 | 1.96 | 1.87 | 1.96 | 0.03 | −7.30 |
| Existing GRU | +0.05 | ≈0.00 | 0.00 | 0.76 | 1.30 | 0.87 | 0.04 | −2.91 |
| Stacked GRU | −0.40 | ≈0.00 | 0.00 | 0.58 | 0.37 | 0.66 | 0.04 | −2.05 |
| CNN–GRU | −0.14 | 0.00 | 0.00 | 0.43 | 0.28 | 0.54 | 0.01 | −1.40 |
| Boosted tree | +0.47 | ≈0.00 | +0.13 | 0.59 | 1.01 | 0.59 | 0.02 | −1.60 |

Amounts are USDT. Spread, book walking, fees and dust are deductions. Rows can differ by one cent from the net after rounding. For the existing GRU, approximately five cents of movement before costs had to cover nearly 2.96 USDT in costs. The stacked and CNN–GRU models also had negative signal movement on the horizons that were observable. The CNN's apparent lead includes stale inventory. Delayed or missing exits affect confidence in the estimate, even where measured timing drift is small.

Ridge had nine partial entries out of eleven. Each GRU and the boosted tree saw partial fills on every selected entry. A positive expected-net hurdle would have allowed zero entries for all five models. This is a retrospective diagnostic on the short sample. It cannot count as a second independent test. [Exact reconciliation and fill statistics](wallex-attribution.json)

## What changed in the longer experiment

- The trade rule now includes a cost-aware arm with a threshold based on gross expected return clearing modeled fees and execution costs. Its economic threshold is chosen on 2023 data, and cash can win that choice. The older-style top-score arm remains in the table for diagnosing signals.
- The new models use completed five-minute candles and aim to predict one-hour returns. An order waits one full five-minute interval after the decision. Liquidity is checked using past turnover. Capital is accounted for both with fixed tickets and with a finite cash sleeve per asset. There is also a separate daily trend control that trades only at changes of trend.
- Binance spot's public archives supply six years of price and volume history. Monthly archives are matched to exchange checksums. The training period is 2020–2022, validation is 2023, and the final test is 2024–2025. The Wallex store has years of daily candles, but its captured book data for BTC and ETH starts October 30, 2026, and for XRP starts November 1, 2026. A years-long Binance test measures modeled economics on another venue. Candles cannot identify historical Wallex spreads, queue positions, or executable size.

[Hourly protocol](long-window-protocol.md) · [Daily control protocol](daily-control-protocol.md) · [Official Binance archive](https://github.com/binance/binance-public-data)

## What earned money in 2024–2025

The six-year archive held 1,892,502 five-minute records verified across 216 monthly ZIPs. The unseen two-year slice held 631,584 records, with no gaps or zero-trade bars for the three symbols. After boundary exclusions and the prior-turnover rule, the held-out hourly comparison scored 52,467 decisions. These Binance bar fills are simulated at opening trade prices with a cost allowance. They do not measure where orders would actually have filled.

### One-hour trading

| Forecast | Top-score fills | Gross | Fees only | Fees + spread/slippage | Stress | Cost-aware fills / net |
|---|---:|---:|---:|---:|---:|---:|
| Ridge | 8,580 | +54.97 | −1,317.25 | −2,001.99 | −4,052.11 | 242 / −39.57 |
| Existing GRU | 14,497 | +54.00 | −2,264.47 | −3,421.38 | −6,885.21 | 8 / −5.80 |
| Stacked GRU | 11,181 | +142.91 | −1,645.44 | −2,537.83 | −5,209.65 | 9 / −2.37 |
| CNN–GRU | 13,007 | +147.81 | −1,932.57 | −2,970.68 | −6,078.79 | 3 / +2.68 |
| Boosted tree | 12,967 | −8.93 | −2,082.59 | −3,117.35 | −6,215.44 | 170 / −66.84 |
| Prior-day trend signal | 8,081 | +119.85 | −1,172.71 | −1,817.69 | −3,748.78 | 210 / −42.69 |

Amounts are USDT summed over fixed 80 USDT tickets. Maintaining fixed tickets after losses requires enough cash. In the 100 USDT per-asset cash-constrained check, the top-score arms lost about 60–61 USDT each and stopped trading the affected sleeves after cash fell below the ticket size. Cash returned zero.

The hourly stacked GRU earned roughly **1.6 basis points gross per attempted round trip** in the top-score arm. The modeled regular spot fee alone was **20 basis points round trip**. In the CNN–GRU that trade list earned +147.81 USDT gross, lost 2,080.38 USDT to fees and another 1,038.11 USDT to the spread and slippage assumption. This comparison uses the same trades across those cost cases. Improvements to execution alone would need to recover far more than the modeled spread and slippage for that policy to break even.

The cost hurdle suppressed almost all GRU trades. CNN–GRU's 2.68 USDT profit came from three trades. Validation provided zero qualifying fills at that selected threshold, so this was never a validated deployment candidate. The one validation-selected hourly policy, the gated boosted tree, made 0.66 USDT on 21 validation trades and lost 66.84 USDT on 170 held-out trades. The model selection did not generalize. [Hourly results](long-window-results.json) · [Frozen choices](long-frozen.json) · [Binance spot fee schedule](https://www.binance.com/en/fee/trading)

### Lower-turnover daily strategy

The daily control bought an asset when its trailing 30-day return became positive and went to cash when that trend reversed. All comparisons started with 300 USDT total and paid modeled fees and spread on purchase and sale.

| Daily strategy | P&L in 2024 | P&L in 2025 | Two-year net return | Largest marked drawdown | Net return under stress |
|---|---:|---:|---:|---:|---:|
| Cash | 0.00 | 0.00 | 0.00% | 0.00% | 0.00% |
| 30-day trend | +265.80 | −14.91 | +83.63% | 38.97% | +66.94% |
| Static allocation set in 2023 | +240.90 | −41.49 | +66.47% | 34.65% | +66.09% |
| Buy and hold all three | +403.41 | −69.96 | +111.15% | 42.47% | +110.52% |

Yearly P&L is in USDT. The trend used 194 fills and kept around 49% of portfolio value invested on average. It made money after modeled costs over two years, mainly in 2024, and finished behind buy and hold. The static allocation realized about 73% exposure in the test. Its lower drawdown and different exposure prevent treating excess return against it as isolated signal value. [Daily results](daily-control-results.json) · [Frozen daily control](daily-frozen.json)

## January–October 2026 without refitting

The additional block added 262,656 checksum-verified candles and 21,620 eligible hourly decisions. The rules, weights, validation settings, costs and execution assumptions stayed fixed. All six hourly top-score policies lost again. The validation-selected boosted tree lost 9.99 USDT on 30 cost-gated trades. The three gated GRUs earned between 0.20 and 0.81 USDT on one to three fills each. The two recurrent-only policies selected the same three trades in this block and should not count as separate evidence.

The daily trend lost **13.59%** with the primary cost assumption and **17.93%** under stress. Cash returned zero. Buy and hold fell **22.82%** under primary costs. The static allocation fell **13.59%** under primary costs and **13.74%** under stress. Each reported daily window starts with its own 300 USDT, so these rows are separate periods. [2026 hourly and daily results](extension-results.json) · [Archive checksums](bars-extension.json)

**Decision.** Discontinue the always-trade percentile rule in this research line. Keep the cost-aware gate and cash comparison for future experiments. Keep the daily trend rule as a comparator. Its historical profit came from a period it could not repeat across the next two calendar blocks. These results establish no repeatable tradable edge for an hourly model and no evidence that leverage would repair it.

## Verification and reproduction

Use the project Python environment with the gym-core source on `PYTHONPATH`. Under a fresh scratch directory, run `binance_bars.py development --work <work>`, `long_window.py fit --work <work>` and `daily_control.py freeze --work <work>`. Run `binance_bars.py test --work <work>` only after freezing. Run both evaluators with `evaluate --work <work> --out <file>`. The later check runs `forward_extension.py --work <work> --out <file>`. The readers verify normalized archives and the evaluators verify frozen development sources and artifacts. The bar traces remain in scratch storage.

The 2024–2025 hourly and daily results and the 2026 extension repeated byte-for-byte. The Wallex spread, fill drift, fee and dust attribution reconciled to simulated net P&L to within 0.00000001 USDT per position. Fifty-four focused tests passed. [Development archive checksums](bars-development.json) · [Holdout archive checksums](bars-test.json)
