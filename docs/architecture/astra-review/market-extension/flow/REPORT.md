# Do rare order-book and trade patterns pay for crossing the spread?

**Keep these patterns in the research ledger. Use the observed spread and displayed size immediately as paper execution inputs.** Combining two rare patterns increased matched coverage to six markets. The combination’s five-minute midprice moved +1.34 basis points on average, while buying the displayed ask and selling the displayed bid lost 23.18 bp before fees and 55.08 bp after fees. Its matched controls lost 52.22 bp. The average excess changed from +9.28 bp in the first half to −11.95 bp in the second.

## Market tape and protocol

Read-only SQLite snapshot of Wallex BTC, ETH, SOL, XRP, BNB, DOGE, LINK and XAUT against USDT. November 2–25, 2026 inclusive. Each day samples the first 30 minutes starting at 00, 06, 12 and 18 UTC, with additional lookback and outcome time. The fixed schedule puts outages in the denominator. It contains 220,992 book rows and 6,571 trade rows, including lookback and outcome tails. BTCUSDT has local best-book history starting October 30, after the previous five-quarter candle study ended. This is a separate empirical period.

Of 23,040 scheduled market-minute decisions, 8,162 had an eligible decision book (35.4%). We rejected 4,985 flagged, invalid or temporally inconsistent quote updates. The latest invalid update supersedes the previous good book. Stored observations must have positive sizes and uncrossed prices, no flags, an event age of at most ten seconds on receipt and a receipt age of at most ten seconds at decision. Availability uses the local receipt clock. Individual bid and ask raw-frame timestamps and exchange matching-engine freshness remain unverified. The BTC sample included merged snapshots whose two sides referenced different raw messages.

Evaluate spot buys only, with a 10-USDT ticket, receipt-clock entry delay of two seconds, a ten-second quote visibility tolerance and 60- or 300-second exits from the observed entry. Buy at the first eligible side in the sense that the **first observed update** after the scheduled fill time must itself qualify. Sell at bid, price the received asset net of 16 bp per leg, and require displayed size on both sides. The fee is the prior study’s assumption. These are quote-based estimates. Order arrival, queue priority, achievable fill size and impact remain unmeasured.

Tests use these fixed definitions:

- **Depth** requires top-level quantity imbalance of at least 0.75, equivalent to at least seven times as much quantity at best bid as at best ask.
- **Flow** requires at least three usable trades in the previous minute and signed notional at least 60% of total in the buy direction. Trades use the recorded aggressor classification and must arrive within 60 seconds of their recorded event time.
- **Joint** requires both depth and flow.
- **Replenishment** requires equal strength in sell flow, a bid at least as high as 30 seconds earlier, and displayed bid quantity at least 1.5 times its earlier size. This measures visible replenishment without inferring hidden orders.
- **Union** fires on joint or replenishment. Signal evaluation uses only data observable at the decision.

For each arm, space candidate triggers by at least the holding horizon plus 12 seconds within the market-session. Pair feasible triggers without replacement with a non-trigger decision in the same market, date and half-hour, outside the same horizon and within the larger of 2 bp or 25% of the decision spread. Choose the closest spread, then time. Controls may occur later, so pairing is an ex-post diagnostic. Control intervals may overlap other pairs. Holding windows, signals and days are dependent. Reported pair counts do not represent independent business opportunities. The early and late partitions use November 14 as the boundary.

## Signal results

All returns are average basis points per matched quote-based round trip. Excess compares against the matched controls. A positive midprice change can coexist with a negative executable-side return.

| Signal | Horizon | Pairs | Markets | Mid | Before fees, crossed | After fees | Excess | Early / late excess |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Depth | 1 min | 698 | 8 | −0.59 | −44.07 | −75.90 | −1.08 | +0.16 / −2.17 |
| Flow | 1 min | 41 | 8 | +2.03 | −26.37 | −58.26 | −1.44 | +0.92 / −2.66 |
| Joint | 1 min | 7 | 4 | −3.00 | −35.36 | −67.22 | −6.96 | +18.32 / −17.08 |
| Replenishment | 1 min | 6 | 4 | −3.25 | −17.84 | −49.76 | −0.71 | +6.13 / −7.54 |
| Union | 1 min | 13 | 6 | −3.12 | −27.27 | −59.16 | −4.07 | +11.00 / −13.50 |
| Depth | 5 min | 363 | 8 | −0.56 | −43.56 | −75.40 | −0.55 | −0.32 / −0.76 |
| Flow | 5 min | 30 | 8 | +2.94 | −31.17 | −63.04 | −0.76 | +7.22 / −4.17 |
| Joint | 5 min | 6 | 4 | +5.25 | −27.81 | −59.70 | −0.17 | +47.85 / −9.78 |
| Replenishment | 5 min | 8 | 5 | −1.59 | −19.70 | −51.61 | −4.87 | +1.56 / −15.58 |
| Union | 5 min | 14 | 6 | +1.34 | −23.18 | −55.08 | −2.86 | +9.28 / −11.95 |

There were 32 raw union triggers across 8,162 eligible decisions (0.39%). At five minutes, 30 survived spacing, 16 had observable depth on both sides and 14 obtained controls. The union increased frequency, but all 14 matched round trips lost after costs. The negatives also held without fees in the mean for every arm. Removing the fee assumption alone would leave the economic conclusion unchanged for these samples.

## Spread, ticket size and timing

Across all five-minute decisions, 5,461 of the 8,162 eligible observations yielded a quote-based 10-USDT round trip. Missing entry updates accounted for 701, missing exit updates 755, thin asks 801 and thin bids 444. Among markets, LINK had observable round trips on 352 of 766 eligible decisions versus BNB on 899 of 1,113. Successful-only returns can systematically exclude the least liquid cases. A missing exit stands for an unresolved exposure, with potentially adverse later liquidation.

| Pre-entry spread | Feasible at 10 USDT | Mean 5-min net | Tickets supporting 100 USDT | Tickets supporting 1,000 USDT | Paired observations for delayed entry | Gain from waiting 30s |
|---|---:|---:|---:|---:|---:|---:|
| Below 10 bp | 300 / 626 | −45.61 bp | 161 | 16 | 254 | −1.28 bp |
| 10 to below 35 bp | 2,603 / 3,684 | −57.64 bp | 1,245 | 43 | 2,372 | −0.37 bp |
| 35 bp and wider | 2,558 / 3,852 | −89.91 bp | 893 | 0 | 2,285 | +0.79 bp |

Within each of the eight symbols, the wide group had a worse mean crossed return than the narrow group. Four markets had six or fewer feasible narrow-spread observations, so their within-market comparisons are weak. Ticket limits reflect displayed top-of-book capacity on both legs. Full-depth sweeps could improve capacity at a different price. Waiting 30 seconds on wide books saved less than one basis point on average at a fixed exit, among cases where both schedules had observable prices and quantity. The time-only rule leaves almost all of the cost intact.

## Engine adoption

| Finding | Engine change and acceptance evidence |
|---|---|
| Midpoint markouts overstate realizable entry edge | Add midpoint, crossed gross, estimated fee and crossed net outcomes to the same signal record. Reuse the book parser and VWAP routine in services/experiments/smart_execution_sim.py. Require receipt-clock ordering and common-exit tests for immediate and delayed buys. |
| Depth and flow are too weak as sampled standalone buys | Keep top-book imbalance, signed trade notional and visible replenishment as separate observed features in domain/microstructure.py. Record feed coverage, independent event clusters and same-route side ages. Test their value as vetoes on independently generated slow entries against matched approved entries. The standalone result supplies no evidence that vetoing is profitable. |
| Thin books and wide spreads dominate ticket economics | Feed contemporaneous spread, per-side displayed capacity and book age into the paper admission check. Replay 10, 100 and 1,000-USDT tickets through recorded depth and report accepted, downsized, expired and unresolved tickets. Treat the 35 bp bucket as a diagnostic stratum. Fit the decision against measured gross edge and uncertainty, then evaluate unseen dates. |
| Pattern union increases support without establishing edge | Assign one decision ID to all concurrent pattern hits. Track marginal new eligible events, paired markouts, day and asset clusters, and family-wide search count. Preserve a separately registered holdout with adequate rare-event support before promotion. |
| Book availability and exit visibility are incomplete | Add scheduled-opportunity and observable-outcome counts to every receipt. Keep open lots for unobservable exits, stress later liquidation, preserve entry cash locks, and evaluate outage concentration by market and clock hour. A collector-side improvement is retaining bid/ask origin event and receipt times separately alongside their raw references. |

**Reproduction.** Run `python docs/architecture/astra-review/market-extension/flow/run.py` from the checkout. Standard-library dependencies only. [Script](run.py), [machine-readable results, support and snapshot digest](results.json), [eligible decisions and outcomes](observations.csv.gz). The digest identifies the normalized tape used by the study. Raw data revision, market/venue selection, sampled sessions and the lack of actual venue fills limit transportability.
