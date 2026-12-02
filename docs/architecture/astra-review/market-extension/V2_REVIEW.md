# Astra v2 findings

## Decision

Keep the combined rule in historical research. In the 512-day daily-open ledger it earned 13.29% with a 10.61% drawdown against 9.68% and 11.31% for the incumbent. Combining breadth defense with the repaired risk and forecast arm reduced drawdown by 0.99 points relative to the risk arm alone, while giving up 0.62 points of return. It beat the incumbent in 16 of 25 overlapping calendar resets, median +0.60 percentage points. Excluding the two best relative calendar weeks left +1.15% compounded relative performance; calendar weeks are descriptive clusters. Re-solving without XAUT cut continuous return to 2.05%. Excluding AAVE raised it to 15.15%. The exclusions retain the original breadth universe to isolate allocation dependence.

## Cost mechanism

| Continuous rule | 16 bp | 40 bp policy and fill | 65 bp policy and fill | 40 bp fill only | 65 bp fill only |
|---|---:|---:|---:|---:|---:|
| Incumbent | 9.68% | 7.53% | 3.96% | 7.70% | 5.91% |
| Defense | 11.59% | 10.94% | 0.64% | 8.71% | 5.61% |
| Risk and revised signal | 13.91% | −4.34% | −12.15% | 12.14% | 10.28% |
| Combined | 13.29% | −1.31% | −13.74% | 10.95% | 8.56% |
| Combined plus 10-day drawdown brake | 9.23% | −1.31% | −13.74% | 6.73% | 4.29% |

The combined rule made 180 fills at 16 bp but only 16 at 65 bp with the fee-sensitive optimizer and band. At 65 bp charged only on fills it made 180. This comparison implicates changed decisions as well as fees. It does not isolate the optimizer penalty from the execution band. Stressed incumbent targets remain canonical frozen proposals. Every branch recalculates cash, fees and drifting holdings. Fees are symmetric per side. Daily-open prices omit executable spread and latency. The earlier October −7.92% result came from a separate 25% trim and drawdown experiment. In this reset the combined rule earned −8.37% and the additional brake earned −8.23%.

[140 policy replays](v2_combined.csv) · [15 fill-only stress replays](v2_fill_stress.csv) · [Weekly deletion](v2_week_deletion.csv) · [Ex-gold](v2_omit_XAUTUSDT.csv) · [Ex-AAVE](v2_omit_AAVEUSDT.csv)

## Allocation and execution layer ablation

A second solve capped crypto at 80% of its unconstrained target gross on defensive dates and capped the single included gold issuer at 20%. This gave 8.86% with 10.36% drawdown. A gate admitting small initial targets after two observations, releasing additions above two percentage points, and vetoing increases for three days after a washout/failed break raised return to 10.38% with 10.22% drawdown. The gated variant lost 15.29% at the 65 bp policy stress. The sample does not justify changing the default. Group constraints apply to proposals. Drift, retained weights from the band, and minimum notional can affect realized exposures. This arm used XAUT; the separate two-issuer experiment remains in [the metals receipts](carbon_metals.csv). Dust classification and routing remain observational concerns outside these backtests. [Group and gate receipts](v2_groups.csv)

## Rare signals and forensic evidence

Ten high-magnitude native minute candles on distinct hours had traceable prints with matching archived payload hashes. Their candle moves ranged from −174 to +147 bp. Sampled print arrival delay had a median of 14.10 seconds and reached 22.64 seconds. The matching sample excludes missing raw files and missing prints; it cannot estimate market-wide fill probability. The underlying native candles are historical vintages. BTC’s observed 1st and 99th percentiles were −65/+66 bp over five minutes, −143/+144 bp over one hour, −566/+678 bp over one day, and −1,424/+1,367 bp over seven days. [Ten raw episodes](v2_extremes.csv) · [Tail ranges by instrument and horizon](v2_tail_ranges.csv)

The daily compression screen yielded 28 instrument-days in the setup state and no qualifying price/volume breakout. The daily exhaustion screen yielded eight major-asset setup days and no qualifying climax. Four weekend gold impulses all occurred on February 28, 2026. None had the two timely local FX asks needed for confirmation. The narrow 10-USDT FX route screen had zero absolute 200 bp observations in 1,601 rows. These results distinguish weak frequency from missing data. This last screen compares routes on paired observations; it does not reconstruct a four-leg arbitrage book. No executable sleeve, cash return, randomized entry profit, or leave-two-event estimate follows from zero qualified events. Four-hour compression and exhaustion and PAXG-led weekend triggers remain untested. [Funnels](v2_rare_funnel.csv) · [Censored candidates](v2_rare_events.csv)

## Regime attribution and evidence limits

Across 130 narrow-rotation observations, the combined account gained 4.62 bp per day on average against 1.26 bp for the incumbent. On 61 FX-shock observations it gained 4.09 bp against 5.86 bp. Six thin-book observations averaged −9.82 bp against −8.17 bp. Regimes overlap; the thin-book proxy uses the prior observed daily median spread in the November flow panel. Volatility regimes use historical native candles; backfill availability prevents claiming prospective signal quality. [Six regime slices](v2_regimes.csv)

The combined result warrants testing fee calibration independently from band width before wider adoption. Repeat on fresh quotes, with bid/ask, latency, depth and unresolved orders, before any promotion. This cycle does not establish risk-matched passive superiority, complete cross-venue execution, non-UTC settlement effects, or random-name placebo superiority. Existing [FX](fx/REPORT.md) and [flow](flow/REPORT.md) studies supply separate execution evidence. Research outputs and runner hashes are indexed in [the experiment manifest](experiments.json).
