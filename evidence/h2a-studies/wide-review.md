# Expanded market coverage and five research tests

**No qualification.** The [per-market matrix](wide-markets.csv) lists every venue symbol and supported horizons in hours for each clock. A blank is insufficient evidence. [Detailed coverage](wide-coverage.csv) distinguishes folds, source resolution and sample counts.

| Venue | Final non-dominated pairs | At least one test | 1h | 2h | 4h | 6h | 12h | 24h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Nobitex | 486 | 418 | 100 | 100 | 101 | 100 | 100 | 418 |
| Wallex | 373 | 255 | 58 | 58 | 58 | 57 | 56 | 255 |

The original grid retains four clocks (4, 6, 12 and 24 hours). This replay also probes 1 and 2 hours. All seven horizons (6, 12, 24, 72, 168, 336 and 720 hours) were screened on every clock across three folds. Counts indicate at least one supported horizon and fold. Eligibility requires 30, 5 and 10 clock-equivalent days in training, validation and test respectively. Eligible hourly data take precedence over daily data. Only the daily clock can use daily bars.

The union of the $250 grid and small-order inventory contains 921 venue symbols. Four additional Nobitex markets (BNBUSDT, DOGEUSDT, SOLUSDT and XRPUSDT) passed data checks outside the 859. They remain excluded from the $250 grid. The earlier 133-pair group remains separate for cost eligibility and same-sample comparisons. Reference markets gain no trading authority.

## Tests

1. Downloaded historical monthly BTC and ETH hourly taker-flow bars from Binance public archives, 8,378 aligned hours each. December 2026 monthly archives were unavailable. Use one extra hour of publication delay. Another 24 public book responses per domestic venue extend the short sample. Long synchronized domestic depth and tape history remains unavailable. No current book was backfilled into past decisions.
2. Measured opposite-exchange log gaps and domestic USDT/TMN parity where exact symbols exist, scaled by trailing variation. These are candle discrepancies. They do not prove executable arbitrage.
3. Flagged absolute standardized changes above two or volume above three times the day-earlier value. Daily-only sources have no volume trigger.
4. Used trailing 60-day frequency estimates for absolute moves above 1% and conditional upward direction, with overlap downweighting and prior smoothing. Compared fixed basis, shock, joint and international-flow adjustments at a 0.35 cutoff. These are research rules with no fitted validation thresholds.
5. Kept event-triggered execution separate. Of 33,037 size scenarios in the existing trade-screened cohort, 22,557 had complete comparable paths. The two-stage and basis strategies had positive mean stressed results but were positive in only two and three of six venue-fold summaries respectively. Require positive stressed results in both venues across all folds and independent confirmation. Unresolved fills, incomplete depth and independent native-quote stakes preclude portfolio claims.

## Outcome

The historical comparison retains 5,567,136 full-frequency observations per policy in the original group and 687,856 rotating daily observations. The 859-pair grid contributes 6,715,818 observations over 23,491 supported cells per policy. The joint rule reached 0.3657 F1 on this wider sample and 0.3498 on the original group. Adding international flow reduced both. None reached the [50% thresholds](wide-gate.csv). See [metrics](wide-results.csv), [execution](wide-execution.csv) and [international availability](wide-global.csv).

Reproduce with wide_gate.py, wide_data.py, wide_flow.py, wide_replay.py and wide_audit.py under gym-core/scripts/studies. The local snapshot under data/research/opportunity/wide is reused. Keep the underlying archive and the same original support files for exact comparisons. Forecasts are historical and overlapping. The separate January–June 2027 evaluation is still prospective.
