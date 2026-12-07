# Training techniques and split sensitivity

The experiments separated three questions. Can a different split change the apparent forecast quality? Can training changes improve the same architecture? Can the model identify trades with enough expected payoff to cover costs? Random fits made errors look smaller on the sampled calendar. Dropping some input channels during training gave a small, consistent error improvement. The cost-aware models improved the ranking of trades by their chance of covering costs. Their trading policies still lost money or stayed in cash.

## Random rows, random weeks, and forward training

I seeded and drew one seven-day scoring window per month from March through November 2023. Within each window, a fixed draw selected 40% of eligible rows. All four variants scored those same **3,624 observations** and used **1,400 fitting rows per window**. A fixed small boosted tree saw summaries from raw completed bars. Decisions were 30 minutes apart and predicted one hour of forward return after the entry delay.

| How the training set was drawn | Mean forecast error, bp | Mean training rows sharing a score timestamp | Mean training rows sharing input or label bars | Mean training rows after the final score |
|---|---:|---:|---:|---:|
| Random individual rows from surrounding dates | 39.491 | 44.0 | 70.7 | 667.8 |
| Hold out the entire scoring week | 39.539 | 0 | 4.6 | 698.4 |
| Hold out the week and purge overlapping information | 39.454 | 0 | 0 | 694.1 |
| Fit strictly before the scoring week, with the same purge | 39.843 | 0 | 0 | 0 |

Error is the average absolute forecast miss, reported as an equal-weight average of the nine windows. A basis point is 0.01 percentage points. The constant training-median benchmark had about **36.9 bp** of error across the variants, better than all four tree fits. Random rows beat the strictly-prior tree in seven windows and the purged week in six. Those comparisons measure sensitivity to the information set. The purged random-week method still used later market regimes and fits an interpolation task. It cannot answer how those forecasts would have performed at the time.

The purge uses the exact raw dependency range from 140 minutes before a decision to 70 minutes after it, when the final label bar is available. The split diagnostic excludes slow strategy scores, whose dependence on historical prices extends much further. Nearby same-asset score errors still had about **0.48** correlation at 30 minutes under the strictly-prior fit. The overlapping one-hour targets contribute to that correlation. Standard random cross-validation can work under the conditions Bergmeir and colleagues identify for purely autoregressive models with uncorrelated errors. Those conditions do not describe this test. [Bergmeir, Hyndman and Koo](https://doi.org/10.1016/j.csda.2017.11.003) · [Blocked validation in dependent data](https://www.biom.uni-freiburg.de/mitarbeiter/dormann/roberts-et-al-2017-ecography.pdf/at_download/file) · [Split results by window](results/split-diagnostic-results.json)

## Training, scaling, and architecture

The forward simulations use four retrospective scoring periods in 2022 and 2023, with **25,094 eligible decisions** across BTC, ETH, and XRP. Every fold fits on earlier dates, chooses its forecast checkpoint on the following month, chooses the trading hurdle on a separate month, and then scores the later block. All assets use the same cutoffs. The tests shuffle complete samples or blocks inside their training partition and preserve the order of the 16 bars inside each sample. Account balances start afresh in each fold.

| Change from the reference combined GRU | Mean change in forecast error | Folds with lower error | Fixed-threshold trades | Fixed-threshold net P&L |
|---|---:|---:|---:|---:|
| Reference, random batches and robust scaling | 0.000 bp | Reference | 110 | −28.52 USDT |
| Chronological batches | +0.009 bp | 1 of 4 | 118 | −21.36 USDT |
| Shuffle whole weeks, preserve order within weeks | +0.007 bp | 1 of 4 | 94 | −10.49 USDT |
| Mean and standard-deviation scaling | +0.036 bp | 3 of 4 | 115 | −33.72 USDT |
| Divide return-like inputs by recent volatility | +0.004 bp | 2 of 4 | 7 | +1.03 USDT |
| Cosine decay of the AdamW learning rate | +0.056 bp | 0 of 4 | 77 | −20.69 USDT |
| Drop 10% of feature channels during training | −0.148 bp | 4 of 4 | 92 | −18.33 USDT |
| Fit on at most the most recent 180 days | +0.177 bp | 1 of 4 | 120 | −25.70 USDT |
| Causal dilated convolution instead of a GRU | +0.240 bp | 0 of 4 | 188 | −36.30 USDT |

The fixed threshold is the model prediction needed to cover the modeled round-trip fee and spread. It is an exploratory stress on the forecast. Every neural arm, including the convolution, failed the earlier calibration-month trading gate and stayed in cash when that gate governed orders. The seven volatility-scaled trades are therefore a small diagnostic sample. In the first fold, the 180-day fit used the same rows as the reference because less than 180 days of training history had accumulated.

The dropout test removed entire feature channels across each selected sample's time axis and retained the scale of the other channels. It improved forecast error in all four folds while leaving its simulated fixed-threshold trades unprofitable. The volatility test divided return-like inputs by trailing realized volatility with a fixed floor, then robustly scaled them from the fit partition. This tests a local scale idea inspired by instance normalization. It does not implement reversible normalization. Cosine decay used AdamW without restarts. [Dropout](https://www.jmlr.org/papers/v15/srivastava14a.html) · [Cosine annealing](https://arxiv.org/abs/1608.03983) · [Instance normalization research and reference implementation](https://github.com/ts-kim/RevIN)

The non-recurrent convolution used four residual layers with lags of 1, 2, 4 and 8 bars. Its final step can see all 16 completed bars and cannot see later samples. With 1,665 parameters, it fits in the same range as the 1,697-parameter combined GRU. It raised error in every fold. This is a comparable compact architecture experiment, with the same optimizer, scaling, checkpoints, and score windows. [Temporal convolution comparison in the literature](https://arxiv.org/abs/1803.01271) · [Training and economic-model results](results/training-techniques-results.json) · [Causal convolution results](results/causal-tcn-results.json)

## A probability of profit versus a payoff forecast

I trained logistic regression, a shallow boosted tree, and a small stack to predict whether the one-hour trade would beat modeled costs. The stack first fits raw and strategy models on the fit interval. A second logistic model combines their scores using only the later checkpoint month. The trading gate is selected in a third interval and the final score comes from a fourth. A shifted-label placebo keeps market activity and each asset's label frequency while moving outcomes away from their paired input rows. The placebo is a rough check because it can still retain some regime information.

The profitable event frequency moved from **29.94% to 17.29%** across the scoring folds. A Brier score measures the squared error of the probability itself. Brier skill here is the percentage improvement over predicting the training frequency every time. AUC measures the probability that a profitable event receives a higher predicted probability than an unprofitable one, with 0.5 as the no-ranking reference. Neither statistic accounts for the relative size of wins and losses. [Proper probability scoring](https://doi.org/10.1198/016214506000001437) · [Wolpert on stacking](https://doi.org/10.1016/S0893-6080(05)80023-1)

| Profit model | AUC across the folds | Calibration-gated trades | Base net P&L | Stressed net P&L |
|---|---|---:|---:|---:|
| Logistic | 0.590–0.632 | 89 | −41.23 USDT | −56.91 USDT |
| Boosted tree | 0.588–0.683 | 122 | −32.78 USDT | −52.63 USDT |
| Raw and strategy stack | 0.582–0.633 | 0 | 0.00 USDT | 0.00 USDT |
| Shifted-label placebo | 0.483–0.563 | 0 | 0.00 USDT | 0.00 USDT |

The tree improved Brier skill by **1.27% to 13.48%**. Its calibrated rule traded only in the first fold and lost 3.54 USDT before costs. Modeled spread and fees added 29.23 USDT of losses. Better odds forecasts failed to improve the chosen trade payoffs. The probability model's first trading rule priced outcomes using one fixed typical gain and one fixed typical loss. A follow-up compared that rule to two alternatives on the same calendar.

| Expected-payoff model | Trades at a fixed zero expected-net threshold | Gross P&L | Net P&L | Calibration-gated trades |
|---|---:|---:|---:|---:|
| Profit probability with fixed win and loss sizes | 130 | −4.28 USDT | −35.43 USDT | 122 |
| Profit probability with separate input-dependent win and loss sizes | 154 | +12.38 USDT | −24.57 USDT | 0 |
| Direct net-return forecast | 170 | −4.76 USDT | −45.50 USDT | 0 |

The follow-up limits extreme training targets to the first and 99th percentiles. Every replay scores the uncapped economic outcome. Estimating payoff sizes improved fixed-threshold gross results, but fees and spread consumed the improvement. The earlier threshold gate also failed to authorize any trades for that variant. [Probability results and reliability bins](results/training-techniques-results.json) · [Payoff models and cost attribution](results/payoff-model-results.json)

## RL order timing and dependence on individual days

I retrained the prior order-timing policy once for each omitted UTC day and retained a learned action only if at least 75% of these refits agreed with the full fit. This sensitivity check uses 4 and 6 fitting days in the two chronological folds. It reduced the active rule count from **18 to 9** and from **20 to 10**. The stability filter measures whether a rule depends heavily on one day. It does not quantify forward confidence with this few days. [Predictor stability and aggregation](https://doi.org/10.1007/BF00058655)

| Later scoring window begins | Fill assumptions | Stable rule cost vs immediate | Stable rule completion vs immediate |
|---|---|---:|---:|
| 28 November 2026 | Base | −1.06 bp | −0.29 percentage points |
| 28 November 2026 | Stress | −0.55 bp | −0.29 percentage points |
| 30 November 2026 | Base | −0.30 bp | −0.10 percentage points |
| 30 November 2026 | Stress | −0.08 bp | −0.15 percentage points |

The simpler policy retained nearly the same outcome as the earlier RL timing rule. It still filled less than immediate submission. The comparison uses 350 and 394 hypothetical parent orders. Orders, markets and sides from a common day can be dependent. [Paired timing results by day](results/timing-stability-results.json)

## What survives the review

Keep the strictly chronological, label-aware split for profitability decisions. Use random rows and purged random blocks as diagnostics. For training, preserve the order of each sample and retain feature dropout as the most promising small regularization change. The cost-aware tree is a useful diagnostic because it learned to rank chances of profit, while the payoff tests show that this was insufficient to clear costs. An independent experiment needs a model frozen before scoring, realized spread and fill evidence, and a predeclared minimum number of usable trades.

These are retrospective development tests on previously studied calendar periods. The split trial, model variants, and architecture follow-ups are descriptive. No 2024–2026 forecast holdout was used to fit or select them. The forecast fills come from delayed five-minute bar opens plus assumed costs. The timing trial uses recorded book observations and a separate simulator. Neither measures funded execution.

## Reproduce

From the parent study directory, use the project Python environment with the core package on `PYTHONPATH`. Use the development bar cache that contains `bars-development.json` and the timing directory that contains the previously prepared `train.npz` and `validation.npz`.

```text
python -m revisions.split_diagnostic --base <bar-cache> --out <split.json>
python -m revisions.training_techniques --base <bar-cache> --out <training.json>
python -m revisions.training_techniques --payoff-only --base <bar-cache> --out <payoff.json>
python -m revisions.training_techniques --tcn-only --base <bar-cache> --out <convolution.json>
python -m revisions.timing_stability --base <timing-directory> --out <timing.json>
```

Independent reruns reproduced all five result files byte for byte. The targeted suite passed 68 tests, including the split boundaries, batch ordering, net-return labels, timing action stability, and convolution causality and gradients.
