# Modeling universe for $250 spot research

17 December 2026 · [Active combinations](model-universe.csv) · [All decisions and reasons](model-screen.csv) · [Input grid](signal-grid.csv)

Use the ten primary rows for initial model comparisons. Reserve the eight challenger rows for a separate, predeclared clock comparison. A passing row indicates enough data and trading capacity for research. It does not establish predictive skill or authorize trading.

| Venue | USDT base | Primary | Challenger | Median daily value, USDT | Worse median round trip, bp | Median absolute 7-day move / cost |
|---|---|---|---|---:|---:|---:|
| Nobitex | BTC | Daily, 12h | 4h, 6h | 1,831,624 | 37.1 | 8.60 |
| Nobitex | ETH | Daily, 12h | 4h, 6h | 706,533 | 40.3 | 9.78 |
| Nobitex | ADA | Daily, 12h | 4h, 6h | 60,928 | 57.8 | 10.82 |
| Nobitex | XAUT | Daily, 12h | 4h, 6h | 261,135 | 46.8 | 4.87 |
| Nobitex | NEAR | Daily | — | 128,597 | 47.7 | 16.04 |
| Wallex | XAUT | Daily | — | 155,579 | 53.7 | 4.10 |

## Decision rules

These are proposed research thresholds for this snapshot. Apply them after the [dominance screen](signal-screen.md). The 859 venue pairs generate 3,436 candidate combinations. Wallex passes 1 of 1,492 and Nobitex passes 17 of 1,944. Keep all other rows deferred. Missing observations cannot demonstrate economic inferiority.

- Require median traded value of at least 50,000 USDT over the final 30 calendar days. A $250 order represents at most 0.5% of that daily median. Use estimated quote value from close times volume. Require at least 100 observations in each book sample, two-sided $250 fit of at least 80%, median round-trip cost at most 80 bp and conditional 95th-percentile cost at most 160 bp in each sample. Report $500 capacity separately. The short samples are serially dependent.
- Require 350 positive-volume days in the 365-day window and 300 complete seven-day return windows. Compare the median absolute seven-day simple return with twice the higher of the two median round-trip costs. This common holding horizon separates decision frequency from holding period. It measures gross movement only. The seven-day windows overlap. No return direction, capture fraction, forecast profitability or exit during stress has been established.
- Intraday candidates need at least 95% of clock intervals to contain every constituent positive-volume hourly close. No forward filling. Wallex uses UTC boundaries over the 365 days ending November 14. Nobitex hourly bars begin at :30. Its intervals end at 23:30 UTC and corresponding offsets, usable at the next UTC decision after confirming receipt. Daily bars use each exchange's native close. Nobitex daily history ends December 15. Align by availability and common evaluation dates before fitting. Treat the two gold markets as one underlying risk.
- Require direct historical FX for local-currency modeling. Nobitex USDT/IRT data were unavailable. BTCTMN otherwise passed. Wallex XAUTTMN's archived median cost was 86.6 bp. Do not silently substitute synthetic FX or another venue's cost.
- This is retrospective screening for a future experiment. Preserve untouched future dates. The source cutoffs differ, and the fresh book sample covers minutes. Refresh both histories and execution evidence before deployment. Model inputs may include excluded reference assets without making them trading candidates.

## Sensitivity

Varying one threshold at a time gives 20 combinations with a 180 bp tail cap, 14 with 100,000 USDT minimum daily turnover, 18 with 90% fit and 14 with 98% complete intraday intervals. Wallex BTC misses the baseline tail cap at 169.8 bp. Wallex ETH posts 215.6 bp. NEAR on Nobitex and XAUT on Wallex have only 58% and 66% complete 12h intervals respectively.

Run `gym-core/.venv/Scripts/python.exe gym-core/scripts/studies/build_model_universe.py` from the repository root with the archived local inputs. Missing hourly files are classified as missing history. Use the reasons column to prioritize collection. The second filter leaves the observation and exit universe intact.
