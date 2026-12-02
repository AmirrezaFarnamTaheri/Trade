# Final Astra paper engine

Run `gymctl --data data astra-paper` from the repository root. The result identifies ASTRA_SLOW_PAPER_V1 under paper_engine alongside the historical reference arms. The engine operates on a single read-only market snapshot. It makes daily spot allocations in the fixed 13-symbol basket. The executor remains disarmed.

## Decisions from the experiment ledger

| Evidence families | Engine disposition |
|---|---|
| Promoted lifecycle, calendar windows, closed-loop optimizer and friction factorial | Use pre-trade holdings, contiguous daily returns, pairwise risk with a sparse-crypto prior, 0.4 times the modeled fee in the 20-day objective, full ledger fees, and a fixed default 3.2% band. |
| Gold transfer, cash controls, regime rules, forecast dilution | Treat inactive defensive gold as absent. With at least ten valid crypto histories and fewer than half positive over 21 days, trim crypto targets 20%. Add gold only on positive gold momentum, up to 30% proposed gold and within gross budget. Weight drift and minimum order size can leave realized exposure above target. |
| Two-issuer metals, impact, poor-activity and expanded universe | Keep the liquid fixed-universe reference. The two-issuer and impact combination excelled on the continuous path but failed to enforce holdings caps. Impact had zero median improvement over the matched dual arm, and archived fetch timestamps could not qualify the expanded monthly universe. |
| Confirmed entries, additions, vetoes, dust, exits and sparse single-slot studies | Keep the standard execution band and ledger accounting. Threshold relaxation sometimes recovered small entries, but the six-event confirmed-entry effect was concentrated. Count actual fills; do not treat a suppressed exit as a completed sale. |
| Daily event baskets, weekly rotation, rolling policy switching, short book and leverage | No additional sleeve. Results depended on dates, asset selection and scheduling. The paper engine stays long-only and can hold cash. |
| 1/2/4/12/24-hour rare candles, minute and subminute order flow | Keep as diagnostics. Good-looking episodes did not yield consistently high chronological hit rates after costs. |
| Execution timing, passive orders, cross-market routes, Tehran FX and weekend gold | Preserve these as execution studies. A 12-hour delayed-entry variant earned only 0.38 additional points on the full path before observed spread. Sparse usable depth, pending second legs and failed confirmations prevent general routing claims. |
| Raw lineage, vintage and accounting audits | Use snapshot-consistent local reads, retained paper comparison arms and net-of-fee NAV. Retrospectively ingested candle histories support reconstructed simulations only. |

## Horizon returns

[The complete horizon table](final_horizons.csv) covers every available entry/exit mark exactly seven days, one calendar month, three calendar months or one calendar year apart. Each interval measures ownership of an already-running portfolio. The calendar endpoints start after the first mark. Overlapping intervals share returns. The 512-day sample yields 147 annual windows and only one complete non-overlapping year. Illustrative central values at 16 bp per fill are +0.00%, +0.90%, +0.87% and +8.18% respectively. At 40 bp they are +0.01%, +0.66%, +0.10% and +6.05%. Midpoint/next-open assumptions omit live spread, depth and execution delay.

[Separate 2022–June 2025 replays](final_replays.csv) give 16 bp medians of 0.00%, −0.19%, −1.18% and +50.40%. One daily portfolio move in that history was +20.31%. These results show how much timing and return concentration can change a median. Historical window quantiles are descriptive; prospective expected returns remain unknown. The finalized arm reproduced the v3 512-day return to two decimals at each fee.

## Short-clock investigation

Eleven families covered single panic and volume thresholds, prior-range retests, high or low rejection, washout reversal, sustained compression, volatility transitions and acceleration of volume-weighted candle position. They ran on 1h, 2h, 4h, 12h and daily bars, three holding periods, two latency settings and three fee levels. Candidate ranking used earlier data and required ten observed weeks. Calendar weeks group concurrent signals; individual event hit rates and missing outcomes are separately available. Bearish rejection measures a downside warning after a cost hurdle. It does not simulate a funded short.

For the preselected 2h candidate, volume-weighted buying pressure accelerating against a recent decline, only 25% of later observed events cleared the 40 bp-per-side hurdle with one-bar delay. For the preselected 12h candidate, a high-volume failed breakout closing near its low, the corresponding rate was 43%. In a post-hoc daily lower-wick follow-up, three-day direction was correct on 12/16 observed later entries. Only 11 cleared the fee hurdle; deleting the two best calendar weeks reversed average net performance. Testing a 12-day version with a single occupied slot and 65 bp per side left nine resolved later trades, a mean gain of 0.034%, and a negative average after at least one single-market exclusion. The one unresolved slot remains censored. [Per-clock results](rare_precision_clocks.csv) · [All trials](rare_precision_trials.csv) · [Single-slot checks](rare_wick_slots.csv)

Minute-book research compared six mechanisms, including a simple imbalance level, sign reversal, persistent flow, and a sharply narrowing spread combined with improving imbalance. The last combination had positive midpoint moves in 59% of 44 observable later one-minute episodes and zero profitable taker outcomes, averaging −61.72 bp. Taker losses do not establish mirror-image short or maker gains. [Quote-level results](final_micro_trials.csv)

The next decision-relevant evidence is a frozen prospective run recording bid/ask prices and size for daily orders, particularly on extreme return dates. A fill-aware metals-cap policy would address an implementation limitation of the more profitable quality candidate. Both have higher immediate value than fitting another threshold on this sample.

## Opening-fill capacity

The final arm's 512-day replay fell from +17.65% to +12.79% at 16 bp per fill when orders could consume up to 10% of reported first-hour volume. At 40 bp it fell from +10.95% to +6.72%. Historical horizon estimates above use unrestricted opening fills. See the [execution-capacity audit](CAPACITY_REVIEW.md) and [closed-loop receipts](capacity_replay.csv).

The default astra-paper command now enforces the 10% first-hour volume cap and returns an unrestricted control for comparison. For a 1,000 USDT account at 16 bp per fill, median rolling week, month, quarter and year results in this historical sample were approximately 0.00%, +0.47%, +0.09% and +5.08%. [Capital and execution experiments](CAPITAL_EXECUTION_REVIEW.md) and [horizon distributions](native_capacity_horizons.csv).

The native paper command now accepts `--compare-retries` and `--paper-cash` for matched execution comparisons. The [refinement and pilot review](REFINEMENT_AND_PILOT.md) records how conditional buying affected winning and losing windows, and measures the strategy under the actual pilot symbol and order-size limits.

The main paper command now includes a same-account replay using the markets and ticket ceiling from the local arm policy. See [historical adoption decisions and pilot readiness](HISTORICAL_ADOPTION.md).
