# Prospective spot signal search

17 December 2026, 16:00 UTC · 250 USDT equivalent · research only

Use [signal-grid.csv](signal-grid.csv) for new research after the cutoff. Split each venue and symbol's signal_clocks field on spaces. Apply availability, liquidity, portfolio and venue rules separately before scoring. The grid preserves unassessed candidates. It confers no trading permission.

**Result.** Four Nobitex USDT markets are excluded by the strengthened screen. No clock exclusion survives replication. The starting 863 venue pairs and 3,452 combinations become **859 venue pairs and 3,436 combinations**. The pre-existing sub-4h retirement for signal search remains unchanged. Preserve all raw data, features, monitoring, exits, margin and historical evaluations.

## Why the first screen changed

The earlier screen evaluated 20 Nobitex USDT markets using global reference returns. This audit assesses each of the 373 Wallex daily names and 490 Nobitex snapshot pairs separately. Same ticker on two venues counts twice. Each comparison uses same-venue, same-quote local returns. It cannot prove that a different coin replicates another coin in every state.

| Removed | Direct retained substitute | Full correlation | Latest 90 days | Median round trip bp, removed → retained | $500 fit, removed → retained |
|---|---|---:|---:|---:|---:|
| BNBUSDT | BTCUSDT | 0.820 | 0.897 | 53.52 → 30.36 | 66.4% → 96.4% |
| DOGEUSDT | ETHUSDT | 0.820 | 0.885 | 49.29 → 34.46 | 63.6% → 99.1% |
| SOLUSDT | ETHUSDT | 0.866 | 0.845 | 40.56 → 34.46 | 70.9% → 99.1% |
| XRPUSDT | ETHUSDT | 0.812 | 0.823 | 54.88 → 34.46 | 44.5% → 99.1% |

XRP is the new exclusion. ETH, AVAX, ATOM, DOT and LINK return to the search. Restoration means insufficient evidence for substitution. ATOM's current $250 fit of 25.5% would fail the separate 70% capacity screen. DOT/ADA fails the new full-period correlation minimum at 0.776. Wallex FLOKITMN versus DOGETMN passes the current screen but lacks historical five-level verification. Keep it under observation.

## Market rules

1. Require at least 180 matched consecutive-day return observations in the 365-day window and 60 in its last 90 calendar days. Require direct Pearson log-return correlation of at least **0.80** overall and **0.70** recently. For TMN require both raw and FX-adjusted comparisons to pass. Exclude the FX pair itself from substitution. No chains through an eliminated proxy. The thresholds are research choices. Keeping the recent threshold fixed, changing the full-period floor to 0.70 yields five archive-backed removals and 0.85 yields only SOL.
2. Retain the prior criteria of no greater median $250 round-trip cost, no lower two-sided $250 fit and no lower annualized daily log-return Sharpe. Require fit of 70% on both sides of the comparison and an advantage exceeding 1 bp or one percentage point of fit. Sharpe is a point estimate on matched dates, with no deduction for cash returns. Even the winning proxies had negative historical Sharpe in the matched sample. No profit claim follows.
3. Add four tests. The alternative must have no higher 95th-percentile round-trip cost, no lower $500 two-sided fit, no lower median daily traded value in the final 30 days, and no greater mean loss on its own worst 5% of matched daily returns. Traded value uses close times base volume converted to USDT. Missing days contribute zero to the median. Cost is conditional on both sides fitting. Failed depth stays in the fit denominator.
4. Require the book tests to pass on both the new sample and a separate archive with at least 100 observations per instrument. This is measured dominance over selected dimensions. It does not establish statistical significance, preserve issuer exposure or capture every trading strategy.

## Coverage and limitations

| Venue / quote | Candidates | Current $250 fit ≥70% | 100+ archived depth samples | 181+ positive-volume days |
|---|---:|---:|---:|---:|
| Wallex USDT | 186 | 146 | 33 | 113 |
| Wallex TMN | 187 | 119 | 7 | 173 |
| Nobitex USDT | 244 | 233 | 20 | 204 |
| Nobitex TMN | 246 | 131 | 3 | 204 |

Collected 110 public bulk book snapshots on each venue via [Wallex](https://api-docs.wallex.ir/) and [Nobitex](https://apiv2.nobitex.ir/v3/orderbook/all). Wallex spans 15:53:51–15:59:18 UTC and Nobitex 15:50:15–15:59:23 UTC. Polls are serially dependent. A snapshot is no assurance of a fill. Compare two-sided top-five walks, converting size via the same snapshot's USDT/local midpoint in raw units. Round-trip fee assumptions in bp are Wallex USDT 26 and TMN 60, Nobitex USDT 26 and TMN 35. Common fees cancel within each comparison. The four winning pairs also preserved the cost and depth ordering in both halves of the recent sample.

Historical depth uses the last 1,500 Nobitex USDT snapshots before 14:00 UTC or available December 1–9 archive observations sampled every five minutes without carrying stale books forward. Only 63 pairs had at least 100 archived observations. The missing 800 cannot receive final book-based exclusions. [Market rows](market-audit.csv) include coverage, costs, volume, limitations and the recent-only and confirmed decisions. [Pair comparisons](market-witnesses.csv) record candidate substitutes passing the preliminary 0.70 thresholds before the stricter floor and direct retention rule.

Wallex daily windows end November 14, the common cutoff used before much of the local hourly and TMN history stops. Nobitex windows end December 15. Daily public history succeeded for 487 pairs. DAI/IRT, USDC/IRT and USDT/IRT returned HTTP 403. Nobitex FX adjustment uses the daily median local/USDT close ratio among at least 20 dual-quoted positive-volume assets. It is an estimate, unsuitable as a trade price. For Wallex use the local USDTTMN close. No confirmed exclusion depends on the synthetic FX series.

## Clock evidence

Compare 4h, 6h, 12h and 1day separately for each pair. The [clock audit](clock-audit.csv) records all 3,452 decisions and coverage. A blank score means the comparison could not be established.

| Venue | 4h | 6h | 12h | 1day | Both panels |
|---|---:|---:|---:|---:|---:|
| Wallex | 1 | 170 | 239 | 36 | 446 |
| Nobitex | 22 | 22 | 20 | 0 | 64 |

Quote history and hourly history must each provide 30 or more sampled bars and at least 80% bucket coverage. Hourly history must span at least 365 days. Do not equate observed buckets with gap-free returns. Use archived valid updates, additional Nobitex snapshots where available, and closed hourly candles. Nobitex 1h opens are at :30. Assign prices by completion time and use the latest completed observation in each bucket. Of 23 Nobitex names with usable quote panels, 22 returned hourly histories. USDT/IRT was inaccessible. Other markets lack sufficient quote coverage to support removal even with additional candles.

The quote scenarios follow the [clock study](clock-feasibility-bound.md) in order, detrended taker IC 0.05 and 0.10, raw taker IC 0.05 and 0.10 and idealized maker IC 0.10. Hourly scenarios use detrended taker IC 0.03, 0.05 and 0.10 plus raw taker IC 0.05 and 0.10. The clock scenario fee schedule follows that study, including Nobitex USDT 9.1 bp per side. The draws are synthetic sensitivity scenarios with noisy future information. They do not measure achieved model skill.

Require no worse cost/volatility or simulated return across either panel and a strict gain per panel. This produced 52 preliminary Wallex comparisons. Exclude flat and maker-only wins, require a taker improvement in each panel and veto contradictory prior evidence. Nine remained. All nine lost at least one comparison in the 250-draw repeat with a different seed. The earlier USDTTMN 6h removal also fails in the expanded data. Restore it. No clock passes the final removal test. Of 3,452 combinations, 510 had scores on both panels and 2,942 remain inconclusive.

## Reproduction

From the repository root, use the gym-core environment to run the scripts in gym-core/scripts/studies in order. The archived and public input cache under data/research/dominance-dec17 is local and ignored by Git. Keep this snapshot immutable. The files are specific to this run.

1. `sample_dominance_books.py` extracts archive samples.
2. `audit_signal_clocks.py` computes quote and hourly panels, reusing cached Wallex results.
3. `audit_market_space.py` creates the evidence tables and reruns the shortlisted clock comparisons.
4. `build_signal_grid.py` needs only the two published audit CSVs to reproduce [the exclusions](signal-exclusions.json) and candidate grid. Do not apply a December screen to earlier backtests.
