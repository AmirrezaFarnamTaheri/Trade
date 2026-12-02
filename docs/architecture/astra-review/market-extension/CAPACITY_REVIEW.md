# First-hour execution capacity

## Can the final paper engine obtain its simulated opening fills?

In the July 2025–November 2026 baseline all 243 fills have a corresponding hourly candle. For 54 the opening hour records zero volume. A further 22 orders exceed the whole hour's positive reported volume. Together these represent 31.94% of approved notional. We interpret Wallex candle volume as base units for the positive-volume comparisons. The zero-volume count is independent of units.

In a closed-loop replay we limited each fill to 100% or 10% of the first hour's volume. Unfilled inventory and cash flowed into subsequent daily decisions. Recorded daily opens still price the fills. This grants an optimistic price for the whole allowed quantity and uses realized hour volume exclusively to simulate settlement. Book depth, queues and bid/ask costs remain unobserved. A day without a first-hour observation permits zero fills in the stress arm. The 547-day earlier sample has missing first-hour observations for 207 of 325 baseline fills, so its large return difference also measures archive coverage. The discovery sample has full opening-hour coverage for baseline fills.

## A pretrade warning

Among 170 archived combined orders with a prior hourly observation and 28 complete same-hour observations, the next opening hour was empty in 19 of 46 cases after a silent hour, versus 13 of 124 after an active hour. The difference was 30.8 percentage points, with a whole-week bootstrap 95% interval of 16.8 to 44.0 points. The association retained its direction across the seeded random-week training, validation and test groups and in both strata defined by a 50% trailing empty-hour frequency. Venue receipt times were not independently verified. This is a warning to seek executable size before crediting a fill. A zero-volume candle establishes absence of reported trades, while a resting quote could still have existed.

## Why timing improvements shrank

On a separate list of 180 combined-arm orders, 37 began in an empty hour. For 32 of these the hourly open and the archived daily fill differed by over one basis point. Across all 143 active opening hours the two prices agreed. For 34 of the 37 empty hours the daily fill equaled the first later active hourly open, within 0.001 bp. Using the daily fill as a midnight trigger threshold can therefore import a later price into an intraday timing test. Of six timing alternatives none improved notional-weighted execution across all three random-week groups. Even among optimistic same-open threshold fills, 11 occurred on hours with no recorded volume.

## Reproduction

Run paired_execution.py, capacity_warning.py, capacity_replay.py and capacity_delay.py with gym-core/src on PYTHONPATH. Each database reader opens a read-only transaction. Calendar periods for the final engine reproduce continuous paths. Random weeks are used for the paired order studies. Pooled fills can share symbols and regimes. Cash returns, feasible quotes and market impact are unverified. The tables alongside this report contain the paired orders, final-engine fills, stress results and buy-deferral comparison.

## Does delaying buys help?

With 10% participation, blocking new purchases and additions for the day's rebalance when the preceding hour was empty improved the 512-day result from 12.79% to 15.80% at 16 bp per fill and from 6.72% to 8.71% at 40 bp. Maximum drawdown fell from 12.74% to 10.57% and from 14.19% to 12.28%, respectively. On the earlier 547-day sample the same rule reduced returns from 15.40% to 13.60% and from 14.57% to 11.44%. The warning has stronger evidence as a liquidity diagnostic than as a buy veto. A buy skipped today is reconsidered through tomorrow's normal engine decision.

## Weekly cash overlay falsification

We tested halving the recorded account exposure after cumulative gains or losses over 1, 2, 4 or 8 completed weeks. Across three starting balances and two fee assumptions, five of 48 comparisons beat the original path on total return. All five used eight weeks. Across all 48, deleting the two strongest weeks of excess return erased any positive mean advantage over constant matched exposure. These comparisons share market history. Circular shifts preserve runs of exposure and provide a timing placebo. The overlay approximates a scaled account with cash earning zero and charges changes in target weight. Weekly return scaling omits intraweek liquidity and exact inventory rebalancing. The last week is partial. Retain the existing paper policy. Reproduce with weekly_cash_overlay.py using native_capacity_paths.csv.
