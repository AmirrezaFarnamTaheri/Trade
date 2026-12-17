# A 50% improvement over each historical record

**Decision. No policy qualifies.** A single policy must clear all six thresholds on the original gain-above-1% event. The comparison covers 117 Nobitex and 16 Wallex venue markets, clocks of 1, 2, 4, 6, 12 and 24 hours, and eligible horizons of 6, 12, 24, 72, 168, 336 and 720 hours. Every schedule matched earlier counts of examples and positives in all 14,019 fold cells. The 5,567,136 full-frequency forecasts and 687,856 rotating daily forecasts overlap in time, horizons and underlying assets. They are historical checks on previously studied data.

| Metric | Previous record | Required | Best full-frequency result | Policy |
|---|---:|---:|---:|---|
| Accuracy | 63.21% | 94.82% | 62.97% | Selective |
| Precision | 41.31% | 61.96% | 37.50% | Compact trees, median |
| Recall | 37.61% | 56.41% | 45.59% | Full trees, median |
| F1 | 33.12% | 49.68% | 32.48% | Full trees, median |
| Average precision | 47.00% | 70.50% | 44.05% | Full trees |
| Brier, lower is better | 0.227555 | 0.113777 | 0.22747 | Full trees |

The [benchmark table](lift-benchmarks.csv) identifies each record holder. The strict comparison takes the stronger record across both sampling schedules. [Results](lift-results.csv) also use schedule-specific benchmarks. No policy qualified under either definition. The 50% rule applies to the reported classification and probability metrics. Alert rate is a coverage measure. Zero denominators yield zero. F1 is averaged directly by cell.

![Relative changes from each record](lift-results.png)

## What limits accuracy

If a cell has N examples, P positives and A alerts, at least |P − A| errors are unavoidable. Even with perfect ordering, mean accuracy cannot exceed the mean of 1 − |P − A| / N at those alert counts. The highest such ceiling among the full-frequency policies was 76.10%. This bound applies to their realized counts. It does not bound every possible forecasting rule.

Mean prevalence of 36.79% and a 5.18% error allowance imply a necessary mean alert rate between roughly 31.61% and 41.97%. Rates must also adapt within individual market, horizon, clock and fold cells. A fixed 20% quota cannot solve the accuracy task. A separate position budget can still constrain execution independently of classification.

## Experiments

- Three GRU32 losses each used three paired seeds across three chronological folds. AdamW used warmup, a peak learning rate of 0.00075, 0.05 weight decay, norm clipping and quarter-epoch validation Brier checks. All 27 fits stopped early. At matched concurrent quotas the full-frequency F1 values were 17.94% for BCE, 18.25% for focal and 17.19% for hybrid. The previous focal advantage did not persist at that scale.
- The compact tree model uses 15 price, volatility, source, venue and horizon fields. The full model uses multiscale stream means and all context fields. The median and q80 rules use pooled calibration quantiles. Quotas rank simultaneously observable markets separately for each venue, time, clock and horizon before checking future price availability. Floor rounding can yield no alerts in small groups. Missing outcomes can change the scored alert counts.
- Selective forecasts require the focal q80 signal, seed dispersion below 0.06 and predicted gain over 1%. A separate tree regresses terminal return clipped to ±30% during training. Economic rules subtract the applicable cost estimate or use the stress hurdle. Calibration and training use rotating samples. Inference uses every eligible clock tick. Test labels can mature after a fold boundary, though economic exits must remain inside that fold.

## Execution evidence

Only 16,403 of 33,037 size-specific scenarios had evaluable paths across all 18 policies. An unavailable selected entry or exit makes that path unknown. [Coverage](lift-missing.csv) shows the exclusions. Selection can bias matched results. The fixed-stake native-quote sums do not measure cash-account performance. Only partial Nobitex USDT depth checks are available. Candle endpoints cannot establish queue priority, actual fills, account fees or conversion into dollars.

The two positive mean stressed results, selective and stress_select, were positive only in the middle fold on each exchange. The first and last folds yielded losses or zero. Neither qualifies. See [venue and fold results](lift-execution.csv) and [size results](lift-sizes.csv).

## Reproduction and forward boundary

Under gym-core/scripts/studies run lift_gate.py, lift_train.py, lift_predict.py, lift_replay.py, lift_audit.py and lift_plot.py in order. Preserve the prior opportunity archive and campaign development arrays. The [manifest](lift-freeze.json) records 27 neural checkpoints, three scaling and threshold archives, the training panel, eligibility inventory, protocol and historical benchmarks. Tree controls require deterministic refitting from the development panel. The manifest does not archive a complete live data feed.

January through June 2027 remains reserved with July exits. No independent outcomes are available yet. No scheduler, account changes or order routing were enabled. A follow-up should count regime-dependent event forecasts separately from execution quotas and test timestamped quote, depth and trade-flow inputs against the same target before any further architecture search.
