# When does a TMN-funded buyer benefit from routing through USDT?

**Test route selection in shadow for existing buy intents.** The historical candle discount often narrowed, yet opening a directional position on that signal lost money on average. Recent timestamped books give a more useful result. Among sufficiently small orders for which both routes remained observable, buying the same asset through USDT sometimes delivered more units after fees. Missing liquidity and two-leg execution risk determine whether that saving survives.

## Hourly candle experiment

We aligned 13 Wallex asset/TMN markets, their asset/USDT counterparts and USDTTMN by exact UTC hour for 1 July 2025 through 30 September 2026. Of 142,584 pair-hours, 107,927 had three positive-volume candles with valid OHLC bounds. Only 89,019 also had price movement within each candle. BTC had 10,591 nonflat triples out of 10,968 scheduled hours. AAVE had 1,136 and BCH had 1,812. Counting stored rows as usable signals particularly exaggerates coverage for those markets.

At the end of each six-hour grid interval we computed the local premium as 10,000 times the log of local price divided by the product of asset/USDT and USDTTMN. Thresholds were symmetric. A rich signal above 50 log bp selects the synthetic route for an intended buy. Below −50 it selects direct. We rejected absolute basis over 1,000 log bp and required activity on the decision bar. We used subsequent hourly opens, with no interpolation, no future-volume screen and no trades crossing a quarter. The immediate next open follows the signal close at the same nominal timestamp. A one-hour latency stress moves execution to the following open.

| Quarter | Rich signals with full follow-up | Mean entry saving via USDT (log bp) | Six-hour mean TMN return buying cheap direct (log bp) | Six-hour mean TMN return buying rich via USDT (log bp) |
|---|---:|---:|---:|---:|
| 2025 Q3 | 233 | −6.58 | +0.37 | −31.99 |
| 2025 Q4 | 223 | −6.61 | −28.18 | −61.63 |
| 2026 Q1 | 325 | +22.79 | −42.89 | −73.54 |
| 2026 Q2 | 203 | +15.91 | −32.50 | −53.67 |
| 2026 Q3 | 133 | +9.60 | −0.14 | −5.64 |

The 1,117 rich signals saved 7.97 log bp on entry per switch, or 5.94 when averaging each active day equally. Only 51.1% saved anything and the median saving was 1.42 log bp. At 32 bp per conversion the mean switched to −8.07. With an extra hour of latency it fell to −13.03. The rarer 100 bp signal produced 271 rich events and a larger mean saving of 37.14 log bp. AAVE had the highest 50 bp mean at 49.65 across only 30 events; seven of the 13 markets had a negative median. Threshold-specific ranks are research leads.

The signed relative movement between the two asset routes over six hours favored the cheaper route by 24.68 log bp on cheap signals and 26.30 on rich ones, before fees. The cheap-direct outright round trip averaged −21.96 across 1,231 events after two fees. Buying through USDT then returning to TMN averaged −50.80 after four. Neutral events matched by asset, month and UTC decision hour provide a diagnostic for direction. The paired mean difference was −1.63 for cheap-direct and +10.49 for rich-synthetic, with 1,193 and 1,100 matched events respectively. The 24-hour rich-synthetic return still averaged −41.83. Underlying asset and currency moves dominate the relative basis. These are event averages, and overlapping outcomes and common FX shocks reduce the independent sample count.

**Historical availability is a binding limitation.** No triple's stored latest versions had all three fetch timestamps within the first hour after the signal candle closed. The earliest stored hourly USDTTMN vintage for the full five-quarter interval arrived on 15 November 2026. The historical replay respects bar ordering but cannot establish that this system possessed final historical candle values when decisions would have occurred. A next hourly open is a transaction proxy and has no executable size or bid/ask.

## Later quote experiment

Using actual recorded Wallex best asks and quantities, we independently tested a different rule which simply chooses the lower contemporaneous all-in cost. This experiment covers 5–25 November 2026 UTC and samples each of the 13 paired markets every 30 minutes. Each decision starts with the same TMN amount for both alternatives. One route pays a 16 bp fee buying directly. The other buys USDT then the asset and pays two 16 bp fees. Size is set from the decision-time USDTTMN ask. Each lookup uses the last available record at or before its timestamp, enforces quote age on both event and availability clocks, rejects flagged/crossed quotes and requires displayed quantity for the entire order on both routes.

At a two-second delay the direct asset ask and the first conversion ask are observed at decision time plus two seconds. The second conversion uses the asset/USDT ask at plus four seconds. A decision switches only when the synthetic route was already cheaper at decision time. Each arm compares the number of asset units acquired from identical cash. A 30-second quote-age limit permits substantial asynchrony relative to the two-second delay.

| Size (USDT equivalent) | Max age / leg delay | Eligible at decision / 13,104 | Switches proposed / comparable | Profitable switches | Mean / median saving per comparable switch (log bp) | Mean saving across comparable intents (log bp) |
|---:|---|---:|---:|---:|---:|---:|
| 10 | 30 s / 2 s | 1,852 | 284 / 248 | 218 | 12.83 / 7.66 | 1.99 |
| 10 | 5 s / 2 s | 737 | 96 / 63 | 55 | 14.02 / 7.51 | 1.83 |
| 10 | 30 s / 10 s | 1,852 | 284 / 198 | 152 | 12.31 / 7.47 | 1.74 |
| 100 | 30 s / 2 s | 564 | 85 / 54 | 49 | 9.63 / 7.35 | 1.36 |
| 100 | 5 s / 10 s | 230 | 26 / 7 | 7 | 7.77 / 6.22 | 0.84 |

Baseline comparable switches spanned 19 dates. SOL accounted for 51 of 248 switches with mean saving 25.09 log bp, while BCH averaged −0.54 over 13. Individual baseline outcomes ranged from −88.48 to +183.23. Size and missing observations matter. For 100 USDT and 30 s / 2 s, charging an average adverse outcome of 16.77 log bp to the 31 unresolved switches would erase all measured savings across 54 comparable switches. This is a break-even sensitivity. The actual unresolved outcome is unknown. Depth beyond level one, queue changes, partial fills, account-specific fees, exchange minimums, rounding and settlement can all change realized units. Reusing quoted size across intents also limits capacity inference.

## Engine adoption

1. **Data contract.** Persist venue, base, quote, availability and event times on each leg, original vintage, fee schedule, amount, units, actual recipient fee and book reference. Require three compatible quote records. Record whether the failure was staleness, a missing leg, invalid data, or insufficient top-of-book capacity. Test a late FX update and a stale local quote independently.
2. **Separate the signal from the need to buy.** Attach a shadow route adviser to an existing strategy intent. Record all eligible and rejected opportunities, including those where the direct route won. Compute expected units from each leg with currency-specific balances and fees. Keep the directional strategy's decision and risk budget fixed.
3. **Model the exposed second leg.** After spending TMN on USDT, the adviser must track actual USDT received, partial fills and remaining time. Stress delay, quote withdrawal, fees, tick/minimum sizes and redemption into TMN. Recompute loss on a failed switch using an explicit unwind or inventory policy. A fills-only scorecard would drop the largest uncertainty.
4. **Promote on paired savings under realistic capacity.** Register one routing rule, sample untouched operating days, and score units received relative to the simultaneous direct alternative. Publish market-day uncertainty, completion and rejection rates, minimum viable size, unresolved-intent bounds and cost against a simple direct policy. Treat the observed 50/100 bp candle patterns as monitoring candidates. The later quote rule measures execution economics and needs its own prospective test.

Run `study.py` and `quotes.py` with the repository's gym-core Python environment. Both open a single read-only SQLite snapshot per run. The detailed results include market-specific coverage, quarter and market summaries, event rows, quote observations and input digests. Positive event averages are denominated in log basis points and do not represent portfolio returns or real fills.
