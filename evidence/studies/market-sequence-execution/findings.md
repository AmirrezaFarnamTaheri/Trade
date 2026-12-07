# Wallex GRU and order-timing comparison

**Cash beat every forecasting strategy.** CNN–GRU lost the least on the headline spot estimate, with only three entries, two closed and one stale mark. The reinforcement-learning timing policy and its distilled tree did not beat both fixed rules on cost and completion. Neither experiment supports promotion.

## Forecast results

Wallex BTCUSDT, ETHUSDT and XRPUSDT. The fits used 2,915 training sequences from November 19–29 and 155 validation sequences from November 30–December 2. Models, thresholds and the two timing policies were hashed before opening December 3–7 at 07:30 UTC. Of 609 scheduled market slots after boundary gaps, 219 had a fresh decision book and 163 also had sufficient sequence history. The held-out sample has five UTC day blocks, one partial. Nine of 163 hypothetical round trips had positive simulated P&L before model selection and position blocking.

| Model | Net USDT, 80 order cap | Entered / closed | Unresolved | Net USDT, stress | Net USDT, 40 / 160 cap |
|---|---:|---:|---:|---:|---:|
| Cash | 0.00 | 0 / 0 | 0 | 0.00 | 0.00 / 0.00 |
| Ridge linear | −7.30 | 11 / 10 | 1 | −7.28 | −3.62 / −12.71 |
| Existing single-layer GRU | −2.91 | 6 / 6 | 0 | −2.33 | −1.61 / −2.95 |
| Stacked GRU | −2.05 | 5 / 5 | 0 | −1.82 | −1.34 / −2.05 |
| CNN–GRU | −1.40 | 3 / 2 | 1 | −1.14 | −0.80 / −1.82 |
| Boosted tree | −1.60 | 5 / 4 | 1 | −1.27 | −0.81 / −2.06 |

CNN–GRU's −1.40 USDT includes a **66.21 USDT stale bid mark** on its unsold position. Net cash flow was −67.61 USDT while that inventory remained held. The stacked GRU had the smallest loss among strategies that closed every entry. Its five entries all started with partial fills. Smaller headline losses under the stress policy sometimes reflect less capital deployed. For example, stacked GRU deployed roughly 151 USDT under stress versus 255 USDT in the headline replay.

The stacked GRU ranked profitable candidate episodes best (AUC 0.716, with chance at 0.50). It still lost on the orders it chose under the frozen rule. The boosted tree had the smallest validation forecast error, and ridge had the smallest test forecast error. AdamW at 0.001 won validation for both composed GRUs within the three tested optimizer settings. All five model policies lost money in validation. The fixed percentile rule tests which models rank opportunities better even when the expected values are poor. No model was selected for deployment from the test leaderboard.

The existing GRU uses 12 hidden units per model. The two composed variants use 16 units per recurrent layer, and CNN–GRU uses a width-three convolution with padding only on the past side. Each new network uses Huber loss, which reduces the influence of unusually large errors during training, plus gradient clipping and three fixed initialization seeds. Compare optimizers by validation mean absolute error on observations that arrive later than the training period. Input scaling and target normalization use training data alone. Apply the selection threshold learned from validation once to the test. The tests include deliberately replacing future prices and checking that earlier input features stay identical.

The short sample, few entries, stale inventory and differing amounts actually filled limit comparisons. The full result contains daily P&L, paired day-block resampling intervals, fees, spread and depth cost, drawdown measured at trade close or mark, and rejected signals. Five day blocks offer weak uncertainty estimates. [Forecast results](forecast-results.json) · [Frozen choices](forecast-frozen.json)

## Reinforcement learning and distillation

All policies saw the same 438 held-out order instructions, each targeting about 80 USDT of asset quantity, with the same side, deadline and execution rules. Cost includes execution against the decision midpoint, fees, and a penalty for the quantity still outstanding at the deadline. Completion is the average fraction of the requested quantity filled. One basis point is 0.01 percentage points of parent order value.

| Policy | Mean cost, basis points | Completion | Stress cost, basis points | Stress completion |
|---|---:|---:|---:|---:|
| Submit immediately, retry remainder | 102.05 | 94.36% | 111.04 | 89.43% |
| Equal time slices | 86.60 | 82.74% | 100.14 | 79.97% |
| Tabular Q-learning | 94.68 | 88.76% | 102.95 | 82.78% |
| Distilled decision tree, depth four | 93.15 | 88.26% | 104.78 | 83.68% |

The tree was 1.53 basis points cheaper than its teacher under headline assumptions and 1.83 basis points more expensive under stress. It copied 63.4% of teacher actions in the headline replay and 58.0% under stress. Both learners filled less than immediate submission and cost more than equal slices. Equal slices left 133 orders incomplete, versus 46 for immediate submission. Immediate submission was also cheapest during validation. No policy simultaneously won on cost and completion.

Keep the current deterministic execution rules. A distilled policy earns adoption if it matches the required completion and tail cost, improves cost on a fresh matched comparison, and passes the existing order constraints. In that case the tree can supply a quantity or wait proposal while the existing order pipeline owns price bounds, remaining quantity, deadlines and settlement. Keep the RL teacher available for offline retraining and comparison. [Timing results and distilled rules](timing-results.json) · [Frozen timing choices](timing-frozen.json)

## Frictions and additional products

| Product or friction | Treatment |
|---|---|
| Spot spread, fees, depth, timing | Buys walk recorded asks and sells walk bids. Participation is capped at 10% of the displayed size at each recorded level. Apply the retained Wallex USDT L1 taker fee of 13 basis points per side, in the asset received. Use market quantity and minimum-notional vintages, reject stale or absent books, and sample the arrival quote one second later. Stress uses 20 basis points, two seconds, and 5% depth. Actual exchange latency and final fill sizes require venue receipts. |
| Partial fills, inventory and operational gaps | Keep actual modeled executed quantities. Retry exits only at qualifying observable bids, model costs from each fill, and prevent overlapping same-asset entries. Retain the last bid mark on timed-out inventory and flag stale marks. These marked balances may differ from later realized proceeds. |
| Passive spread capture and two-leg spreads | Require observed order and trade sequence, queue and cancellation assumptions, fees on each side, and adverse movement after fills. A two-leg trial also needs common-clock quotes, both legs' liquidity and an unwind for a failed hedge. Use separate passive-fill and paired-leg scenarios. A touched quote alone cannot demonstrate a fill. |
| Margin and leverage | Use the existing margin contract for eligible side, collateral, borrowed asset, capacity, opening and extension fees, liquidation trigger and depth-adjusted close. Perpetual products need their own funding, mark and liquidation rules. Compare spot and leverage on the same initial collateral and timestamps. Multiplying spot P&L would miss financing and failure to liquidate. |

No retained margin preview on these markets matched the held-out window. The existing engine did reproduce older paper cases at a venue credit coefficient of 2.0 against 100 USDT collateral. BTC short returned **−0.33 USDT**, ETH short **−1.62 USDT**, and XRP long **−3.36 USDT**. All three closed. None crossed a funding extension period. Those examples check the accounting path on a different window. [Margin evidence](margin-results.json)

## Reproduce the study

Use the project Python environment with NumPy and scikit-learn available and the gym-core source on `PYTHONPATH`. Use a scratch directory with no prior test tape when fitting. From the repository root, run `market_tape.py --db data/live/market.db --split train --out <work>/train.npz` and repeat for validation. Run `forecasts.py fit --work <work>` and `order_timing.py fit --work <work>`. Extract `test` into `<work>/test.npz` after both manifests exist. Run `forecasts.py evaluate --work <work> --out <file>` followed by the same evaluation for `order_timing.py`. The evaluators verify development inputs, code and model digests against the frozen manifests.

Forecast and timing JSON repeated byte-for-byte on the recorded tape. A separate refit verified that two later reproducibility fixes left every prediction and reported metric identical. The fixes block entries submitted in the same grid tick as a still-pending exit and pin the boosted tree's estimator seed. Seven study tests covered numerical gradients, quote-time causality, future-data poisoning, cash and displayed-depth limits, received-asset fees, and unresolved inventory. Forty existing GRU and margin tests passed. The dedicated study runs outside the collector and order submission paths. [Protocol and research references](protocol.md) · [Verification](verification.json)
