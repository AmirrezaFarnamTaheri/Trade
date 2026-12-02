# Astra research cycle v3

## Decision

Keep the incumbent and existing paper options. The strongest new research arm blocks first entries in the top quartile of trailing price impact (Amihud), uses the 14-asset universe and solves against actual holdings with a 0.4× fee penalty and fixed 3.2% band. It returned 20.54% with 7.97% maximum drawdown over 512 days. At 40 bp it returned 14.69% with 8.95% drawdown. Relative to the original combined strategy at matching fees, it improved returns in 16/25 and 18/25 reset windows respectively. Deleting its two strongest relative calendar weeks left +1.03% and +9.11% compounded relative advantage. However, relative to the **same dual-issuer arm without the filter**, its median reset-window improvement was zero at both fees. The filter was motivated by losses on this sample. Actual metals exposure also exceeded the proposed cap. Retain it for prospective evaluation and cap enforcement before promotion.

The research used read-only SQLite transactions, one snapshot per database-reading runner, shared by all arms in that invocation. Membership construction, historical-vintage audit and portfolio simulation are separate invocations against a mutable store. All balances and fills are paper simulations. [Primary replays](v3_replays.csv) · [Extension replays](v3_extension.csv) · [Paired window contrasts](v3_window_contrasts.csv) · [Weekly deletion](v3_week_deletion.csv)

## Friction factorial

312 combinations cover the full path and 25 independently funded calendar windows. Each of the four cells pays the fee in the column heading. The band is either 3.2% or the larger of 3.2% and 20 times the fee. The 0.4 multiplier is the supplied 20/50 horizon assumption; the experiment does not estimate a new holding horizon from each evaluation window.

| Optimizer penalty | Band | 16 bp return | 40 bp return | 65 bp return |
|---|---|---:|---:|---:|
| Full | Scaled | 13.29% | −1.31% | −13.74% |
| Full | Fixed | 13.29% | 3.08% | −9.57% |
| 0.4× | Scaled | 17.65% | 9.72% | 0.41% |
| 0.4× | Fixed | 17.65% | 10.95% | 5.34% |

At 65 bp, changing only the optimizer recovered 14.15 percentage points, while changing only the band recovered 4.17. Changing both increased fills from 16 to 144 and recovered 19.08 points. There is no independent band contrast at 16 bp because both band settings equal 3.2%. At 40 bp the joint change won 15/25 windows, median +0.57 points. At 65 bp it won 12/25, median zero, and the median drawdown rose 1.15 points. The continuous benefit survives deleting two weeks at all three costs. [Daily paths](v3_paths.csv)

## Metals, entry quality and universe

With original v2 friction, adding PAXG and native optimizer caps returned 11.19% against combined 13.29% and incumbent 9.68%. With amortized friction and a fixed band, dual metals returned 16.20% against single-metal combined 17.65%. The two-metal solver capped each issuer at 20% and the group at 30%, and increased the forecast on weak-breadth dates for eligible metals outside a severe downtrend. The realized combined weight peaked at 36.89% at 16 bp and 42.46% at 40 bp in the unfiltered dual arm. Subsequent price drift and per-name band retention mean a target-group constraint does not enforce a holdings constraint.

AAVE's October loss (−39.66 USDT) and BCH's December-start loss (−20.98) both began with top-quartile trailing median absolute daily return per USDT of traded value. Their preceding 60 days had zero missing/inactive fraction. The same illiquidity flag also identified two profitable July entries. Across 19 archived non-metal position episodes, the five flagged positions summed to −74.93 USDT; the other 14 summed to +76.71. The diagnostic is retrospective. Admission used only the preceding 60 days. High impact, poor activity (>10% invalid/inactive days), and their union were tested on BASE_14, with metals exempt. The activity rule alone produced the unfiltered outcome; the union matched impact alone. A seeded name-count placebo and unfiltered path are retained in the primary run. This placebo matches excluded universe size rather than executed trade count. [Pre-entry measurements](v3_episodes.csv)

Monthly reconstruction inspected 234 current Wallex USDT catalog entries, required 128 preceding daily records, positive volume on at least 54 of the last 60 days and at least 1,000 USDT median daily traded value, then ranked the top 25. There were 59 distinct selected names across 35 months. No order-book data entered selection. The expanded arm restricted optimizer allocation to contemporaneous monthly members plus metals; sleeve features were precomputed on the historical union, so aggregate sleeve breadth is not a membership-isolated estimator. The 16 bp arm earned 19.49% but drew down 17.96% and its relative advantage became −7.88% after removing two weeks. At 40 bp it earned 13.16% with 17.30% drawdown.

**Point-in-time limitation:** Across 8,190 current-catalog symbol/month checks, zero supplied 128 retained candles with a fetch timestamp at or before the monthly selection. A literal as-recorded selector admits no names. The positive-return experiment reconstructs history by candle clock and lacks historical catalog snapshots. It cannot verify membership or returns as actually observable then. [Membership](v3_members.csv) · [Receipt-time audit](v3_vintages.csv)

## Rare events, FX and market clocks

Panic is measured before the reversal bar. Compression may occur in any of seven preceding bars. The screen uses close-return volatility as a compression proxy, a 45-bar breakout and a volume threshold. Both rules are measured on 1h, 4h and daily bars with monthly historical liquidity membership. A trade enters at the subsequent open or one bar later and exits after 72 hours. No book observation was required for historical triggers. The weekly bootstrap samples whole calendar-week mean outcomes. Weeks may remain dependent. Positive observations alone cannot establish implementable portfolio returns.

At 40 bp per side with next-open execution, 1h reversals averaged +121 bp across 19 weekly clusters and 4h reversals +177 bp across 11. Removing two best weeks left +34 and +22 bp. Both 95% bootstrap intervals included losses. The triggered names trailed seeded same-date peers by 78 and 40 bp respectively. At 65 bp with one-bar delay, deleting two weeks yielded −35 and −45 bp. Daily panic never qualified. Hourly compression lost 165 bp at 40 bp. Daily compression returned +15 bp but fell to −332 bp after deleting two weeks. Missing exits remain in the event ledger. An assumed 10% adverse exit reduces the 1h reversal's 40 bp deletion result to +11 bp. Separately, only 2 of 93 November triggers had both timely, correctly sided quotes with displayed size for 100 USDT, averaging +11 bp after 16 bp per side. No rare rule qualifies for adoption. [Events](v3_sniper_events.csv) · [Latency, fee, placebo and bootstrap](v3_sniper_summary.csv) · [Adverse exit stress](v3_sniper_unresolved.csv) · [November quotes](v3_recent_book.csv)

The weekend clock found 44 XAUT/PAXG impulses on 19 dates with positive six-hour USDTTMN movement. February 28 had five overlapping observations; subsequent BTC moves ranged from +3.64% to +5.98%. Across event dates mean next-day BTC return was +0.75%. The FX candle is a close-price proxy for an executable ask and the weekend flag approximates global closures. The Thursday–Saturday check aligns hourly closes at approximately 16:30 Thursday and 12:30 Saturday Tehran time (bars labelled 12:00 and 08:00 UTC). Across 98 observed FX pairs the median USDTTMN change was about +0.002%, mean +0.096%. Banking-holiday and venue-specific settlement effects remain unverified. [Gold impulses](v3_weekend_impulses.csv) · [Tehran intervals](v3_tehran.csv)

## Execution timing

The immediate replay reconciled all 180 approved quantities to 13.2898%. Four timing alternatives monitored later hourly opens for a 25/50 bp favorable pullback or bounce, then took the observed deadline open. Each executed 179 full or partial orders with three incomplete quantities when inventory, cash or the terminal boundary constrained execution. The 12h/50 bp rule earned 13.67%, about +0.38 points. The 12h/25 bp rule earned 13.18%; the two 24h rules earned 12.69% and 12.99%. This compares fixed approved quantities and permits reordering of their fills. Real receipt latency, executable depth and same-open signal-to-fill slippage could erase the small improvement. [Every order](v3_timing_orders.csv) · [Account outcomes](v3_timing_results.csv)

## Reproduction

Run v3_markets.py for candle-clock membership and intraday events, v3_vintage.py for archive availability and quote checks, v3_censor.py for unresolved-event stress, then v3_cycle.py both without arguments and with --extension. The extension imports v3_timing.py. Run v3_contrasts.py and evidence_index.index() last. The gym-core source must be importable. Scripts, digests and receipts are indexed in [experiments.json](experiments.json). The tests and linters were run against the existing gym-core checkout. No trading authority or external order was used.
