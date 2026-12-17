# Cross-market and representation experiments

**No qualification.** None of 16 policies cleared the six simultaneous thresholds on either schedule. All eight ranking strategies lost on average under stressed costs when weighting the six venue-fold summaries equally. The new research artifacts remain separate from trading.

![Relative performance](frontier-results.png)

## Historical test

The [frozen protocol](frontier-protocol.md) preserves the greater-than-1% native-quote gain after one source bar of delay. [Records](frontier-benchmarks.csv) include the previous lift run. A single policy must raise accuracy, precision, recall, F1 and average precision by 50% and reduce Brier by 50%. The 14,019 equally weighted cells cover 117 Nobitex and 16 Wallex venue markets, supported 1, 2, 4, 6, 12 and 24 hour clocks and eligible 6, 12, 24, 72, 168, 336 and 720 hour horizons. Each policy matched 5,567,136 full-frequency outcomes and 687,856 rotating daily outcomes against previous counts and positives in every cell. Undefined precision or recall is zero. F1 is averaged directly by cell.

| Metric | Record | Requirement | Best full | Best daily |
|---|---:|---:|---:|---:|
| Accuracy | 63.21% | 94.82% | 64.07% | 63.95% |
| Precision | 41.31% | 61.96% | 37.92% | 36.69% |
| Recall | 45.59% | 68.38% | 53.58% | 52.69% |
| F1 | 33.12% | 49.68% | 36.38% | 36.23% |
| Average precision | 47.00% | 70.50% | 41.60% | 44.17% |
| Brier ↓ | 0.227473 | 0.113737 | 0.23093 | 0.23118 |

## Findings from the eight workstreams

1. **Additional sources.** Daily Binance open-to-close change, range, buyer volume imbalance, quote turnover and trade count enter one hour after the close and expire after 24 hours. Matching-symbol coverage was 74.95%. BTC provides a separate reference. Exact symbol matches can miss renamed or scaled assets. First publication and revision times cannot be verified from downloaded bars. Local hourly book imbalance and signed flow use availability time with a delay to the next hour boundary. Positive, uncrossed packed books exclude stale flags. Nobitex quotes fill absent book hours. The last fold alone had these inputs. The fixed overlay affected 87,090 scored rows with observed inputs, 1.56% of the full sample, and changed 4,652 decisions at 0.5. Brier worsened by 0.00052 on observed rows. This is too little coverage for a general inference about order flow.
2. **Predictability.** Even selecting any of the eight models and any single high-score cutoff in each cell after observing all labels, maximum average accuracy was 74.78%. The separately optimized F1 maximum was 55.60%. These [hindsight bounds](frontier-bounds.csv) characterize the tested rankings only. Neither value is an out-of-sample forecast.
3. **Separate decisions.** Classification uses either 0.5 or a calibration median within each training-defined volatility group. Rankings allocate up to one fifth of concurrently observable markets per venue, clock and horizon before checking future outcomes. Costs use eligible sizes of $25, $50, $100 or $250. One position at a time applies per independent path. Stress subtracts the greater of twice the estimate and the archived high-cost figure. Only 18,575 of 33,037 size scenarios had evaluable paths for all methods. [Missing paths](frontier-missing.csv) may bias results. Native-quote sums lack shared capital accounting, verified queue fills and FX conversion. Depth matches cover only a subset of Nobitex USDT observations.
4. **Experts.** Market experts use at least 150 training rows with both classes. There were 36, 38 and 38 local experts and three volatility experts per fold. Eligible experts contribute 35% with pooled fallback. The regime model at 0.5 reached 64.07% accuracy but recalled only 6.19%. See [transfer results](frontier-transfer.csv).
5. **Lead and lag.** The lag model adds local BTC, FX, opposite-exchange reference and relative price features at the current, one-hour, six-hour and one-day offsets where supported. Daily inputs use the previous day in place of unsupported intraday lags. Brier improved from 0.23966 for compact trees to 0.23339. Average precision fell from 0.41602 to 0.40465. The international model with adaptive cutoffs achieved the highest recall and F1 while alerting on 56.37% of decisions. Its precision was 34.74%.
6. **Self-supervision.** A denoising encoder reconstructed three randomly hidden time bins out of twelve using training rows alone. Six epochs produced a 16-dimensional representation per fold. Adaptive F1 reached 35.69% versus 31.17% for compact features. Average precision and Brier fell short of the historical records.
7. **Quality and drift.** The study rechecked assembly against the earlier inputs and returns, fold purges, training-only scaling, timestamp lags and prediction support. Delaying both endpoints one additional source bar changed 7.88% of paired labels. 4.59% of scored gains were within 25 basis points of the hurdle. There were 522,031 unscored origins including end-of-archive truncation. Mean prevalence fell from 49.4% to 21.1% between the second and third Nobitex folds and from 44.5% to 20.6% on Wallex. Historical eligibility selection, overlapping labels, cross-fold test maturity and repeated reuse of dates preclude independent confirmation.
8. **Prospective evaluation.** The final numeric tree and expert archive plus masked encoder, scaling and cutoffs are frozen under data/research/opportunity/campaign/frontier. Reconstructed outputs for the last origin in 948 final-fold source groups matched the original eight scores with maximum absolute error below 0.000001. The [manifest](frontier-freeze.json) identifies local artifacts. January–June 2027 remains reserved with July exits. No future observations have been scored. The archive accepts prepared features. It does not activate a collector, scheduler or account.

## Reproduction

The scripts are under gym-core/scripts/studies. Preserve the prior opportunity, campaign and lift inputs. Use frontier_gate.py, frontier_sources.py, frontier_fit.py, frontier_replay.py, frontier_bounds.py, frontier_freeze.py, frontier_audit.py and frontier_plot.py in order. The study environments require NumPy, pandas, DuckDB, PyTorch, SciPy, scikit-learn and Matplotlib. The historical market database can change. Preserve the aggregated microstructure CSV for an exact replay. See [policy results](frontier-results.csv), [market results](frontier-market.csv), [clock and horizon results](frontier-horizon.csv), [coverage](frontier-coverage.csv) and [economic results](frontier-execution.csv).
