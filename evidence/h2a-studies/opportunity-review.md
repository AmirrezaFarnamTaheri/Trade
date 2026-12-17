# Opportunity forecasts on Wallex and Nobitex

**Decision — retain controls and promote no model.** Better probability scores did not reliably translate into useful alerts or independently verified net returns. The test target is a native-quote gain over 1% after delayed entry. Scores from the earlier volatility classifier and the coursework answer different questions.

## What was measured

The [protocol](opportunity-protocol.md) specifies target construction, sampling, training, exclusions, assumptions and forward reservation. The [coverage ledger](opportunity-coverage.csv) includes every combination of 133 venue pairs, six hourly clocks, seven horizons and three folds. Of 5,586 distinct combinations, 4,305 passed in all three periods, 461 in two, 182 in one and 638 in none. Each of the 117 Nobitex and 16 Wallex pairs passed at least once. This wider screen reconsiders earlier conditional markets without changing trading eligibility.

| Forecast horizon | Nobitex combinations tested at least once | Wallex |
|---|---:|---:|
| 6 hours | 619 | 78 |
| 12 hours | 618 | 77 |
| 1 day | 637 | 81 |
| 3 days | 637 | 81 |
| 7 days | 630 | 81 |
| 14 days | 627 | 81 |
| 30 days | 620 | 81 |

The public backfill added 832,090 hourly records before filtering for 95 Nobitex markets. The [summary](opportunity-summary.csv) separates them as a transfer cohort. Counts describe usable history only. Future availability and retrospective selection can bias estimates. Extra rows across clocks and overlapping horizons do not create independent observations.

## Results

All 15 neural fits reached ten epochs without meaningful improvement. Best checkpoints ranged from epoch 1 to 11, with median 5. [Learning curves](opportunity-learning.csv) record training and validation loss. The three logistic specifications each met the solver iteration check. This tests one recurrent design and one training recipe under five seeds. The feature comparisons use logistic regression so a gain from changing architecture cannot be attributed solely to features.

| Venue | Price Brier | Expanded | With group adjustments | GRU | GRU F1 at 0.5 | GRU alert frequency |
|---|---:|---:|---:|---:|---:|---:|
| Nobitex | 0.2356 | 0.2360 | 0.2341 | 0.2321 | 1.12% | 1.71% |
| Wallex | 0.2279 | 0.2292 | 0.2219 | 0.2209 | 3.07% | 2.87% |

Lower Brier is better. These are equal-weight averages over tested fold cells, so heavily covered combinations receive more weight. GRU improved on price-only Brier in three Wallex periods and two Nobitex periods. Balanced accuracy at the fixed cutoff remained near 50%. The most selective rule produced only 332 positive decisions on Nobitex and 20 on Wallex across overlapping rows. The trend overlay also lost recall. [Detailed scores](opportunity-metrics.csv) include classification, net-return and downside errors.

## Threshold sensitivity

After observing sparse alerts, replayed the same frozen weights at two other cutoffs derived from each cell's validation scores. The [fold summary](opportunity-threshold-summary.csv) and [full replay](opportunity-thresholds.csv) contain all three rules in order of fixed 0.5, validation 80th percentile and validation median. The fixed rule reproduced the original alert and true-positive counts. The 80th percentile yielded 21.56% and 21.78% F1 on Nobitex and Wallex. The median yielded 33.09% and 33.30%, respectively, while alerting on 39.01% and 37.94% of rows. Median-rule F1 fell to 11.0% and 11.9% in the final fold. Average precision was 39.40% and 39.79% versus prevalence 36.81% and 36.59%. These small differences do not establish a stable ranking advantage. These post-hoc thresholds have no separate execution replay and were not selected for deployment.

## Execution limits

The [simulation ledger](opportunity-returns.csv) has 231,259 scenario rows. Missing entry or exit data invalidated 11,659. The [paired stress comparison](opportunity-stress-deltas.csv) excludes incomplete sets and reports differences from trend in cumulative fixed-stake units. Avoiding trades can beat a losing trend while still losing to cash. GRU stress differences changed sign across Nobitex folds. All 1,471 depth matches came from the Nobitex trend benchmark, with duplicates across sizes and clocks. None verified a learned policy. There were no Wallex matches. A positive quote-currency proxy cannot establish profitability.

## Reproduction

Run the four scripts in order from the repository root with the archived local inputs, NumPy, CPU PyTorch, scikit-learn and pandas. Set BLAS and OpenMP threads to two. The public history step skips cached markets. Checkpoints remain under the local data directory. The [manifest](opportunity-sha256.txt) records script, result and checkpoint hashes.

1. [Backfill](../../gym-core/scripts/studies/opportunity_history.py)
2. [Train and evaluate](../../gym-core/scripts/studies/opportunity_study.py)
3. [Replay thresholds](../../gym-core/scripts/studies/opportunity_thresholds.py)
4. [Summarize and verify](../../gym-core/scripts/studies/opportunity_summary.py)
