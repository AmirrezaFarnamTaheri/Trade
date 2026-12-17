# Delayed feedback and final decision

**No model qualifies.** This extension follows the [eight-workstream study](frontier-review.md). Both analyses retain the original greater-than-1% event, equally weighted historical cells and the 50% requirement against the best record for each metric. All figures below are historical. The test dates have been used in prior research.

## Updated comparison

The [updated requirements](online-benchmarks.csv) incorporate records set in the previous round. Each winner below is a separate maximum or minimum from the full-frequency replay. One policy must pass every column in the [complete results](online-results.csv).

| Metric | Best entering this round | Required | Best in this round |
|---|---:|---:|---:|
| Accuracy | 64.07% | 96.10% | 63.40% |
| Precision | 41.31% | 61.96% | 36.34% |
| Recall | 53.58% | 80.37% | 61.32% |
| F1 | 36.38% | 54.57% | 42.15% |
| Average precision | 47.00% | 70.50% | 39.11% |
| Brier ↓ | 0.227473 | 0.113737 | 0.23025 |

The [update log](online-updates.csv) records 12 expanding training windows. Only outcomes ending strictly before each 15-day boundary entered the fit. Development markets supplied training rows. All targets used their own observed trailing price history. The recent model applies a 30-day weight half-life. Rolling beta estimates use 14- and 60-day histories with overlapping observations downweighted. A zero-drift normal approximation converts historical root mean square returns into a hurdle probability. The blend averages the two tree scores, 60-day estimate and volatility approximation. A final version adjusts the log odds by the change between short and long histories.

All 12 decision policies matched the previous outcome counts and positives in all 14,019 eligible venue-market-clock-horizon-fold cells. Each had 5,567,136 full-frequency observations and 687,856 rotating daily observations. Both daily and full results failed the strict comparison. The [clock and horizon](online-horizon.csv), [market](online-market.csv) and [venue-fold](online-fold.csv) tables preserve detail.

## Interpretation

The volatility approximation at 0.35 produced the highest F1 and recall. Its 65.74% alert rate and 36.34% mean precision compare with 36.79% mean prevalence. Nobitex F1 was 42.64% and Wallex F1 was 38.23%. The approximation is bounded below 0.5 for a positive hurdle and issues no alerts at that threshold.

As an additional post-study diagnostic, always issuing an alert would give mean F1 of 50.38%, calculated as the cell mean of 2p/(1+p) where p is observed prevalence. This rule has no selection ability. It is not a forecast candidate in the frozen comparison. Treating always-alert recall as a benchmark would make a further 50% relative recall gain mathematically impossible. Do not equate higher recall or F1 alone with an improved forecast.

Separate hindsight optimization of model and cutoff within each cell gave ceilings of 74.13% accuracy and 54.94% F1 across the six new rankings. This is diagnostic information about these fitted rankings only. No hindsight threshold entered predictions.

## Economic results and evidence boundary

All six concurrent quota strategies had negative mean stressed returns across six venue-fold summaries. Each had only two positive summaries. Of 33,037 eligible size scenarios, 22,153 allowed complete comparisons of these six policies. This subset differs from the earlier round and excludes paths with unresolved selected prices. [Venue results](online-execution.csv) and [size results](online-sizes.csv) describe independent fixed-stake paths. They cannot establish account-level profit.

The earlier [frozen snapshot](frontier-freeze.json) remains intact. No online model was promoted. The prospective window of January through June 2027, with exits through July, has not occurred yet. No scheduler or trading authority was enabled.

For reproduction use online_gate.py, online_fit.py, online_replay.py and online_audit.py under gym-core/scripts/studies, keeping the prior lift inputs intact. See the [experiment protocol](online-protocol.md).
