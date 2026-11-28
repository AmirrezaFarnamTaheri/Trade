# Phase 4 routing and canary design receipts

## Routed capacity

Across the 16 scheduled checks from November 24 at 12 UTC through November 28 at 06 UTC, 131 of 208 symbol-slots had fresh Wallex data. Only 13 had fresh Nobitex data on both exchange and receipt clocks, all at midnight November 28. Twelve had both books. Archived receipt-only Nobitex observations raise the matched count to 25 in sensitivity. Those observations cannot independently establish exchange-time freshness. The first six-hour mark follows the start of the Nobitex archive. Medians over valid observations were 39.3 bp spread on Wallex and 23.0 bp on Nobitex, with respective displayed bid/ask depths of 1,761/1,343 USDT and 1,730/2,042 USDT.

The matched test walks up to five nonduplicated levels per side, best fee-adjusted price first. Both published USDT L1 taker schedules are 13 bp before account-specific discounts. Wallex's structured schedule was fetched November 28, so this applies a fixed schedule retrospectively. Buys pay fees in received base and sales in quote. Each parent has a common arrival mid, using Wallex when available. Unfilled amounts remain visible, with 65 bp applied per unresolved dollar in the stressed shortfall column. Missing marks prevent quoting a resolved cost. Scenarios assume sufficient inventory at each venue and independently reusable books across competing hypothetical parents. Quotes can disappear before execution. Valid archive coverage and tradable liquidity are distinct.

For literal 10,000 USDT parents, scheduled completion rose from 17.0% to 18.6% on buys and from 19.6% to 21.2% on sales. Only 3 of 12 jointly observed buy parents and 2 of 12 sale parents could fill completely. For a separate capital-size comparison we scaled each of 243 archived 1,000 USDT reference-account orders and matched by side and symbol to each new slot. At 100,000 USDT account scale, mean dollar completion rose from 24.75% to 26.37% on purchases and from 33.96% to 36.35% on sales. These are alternative order-level scenarios, with neither inter-venue cash transfer nor portfolio rebalancing. The single strict contemporaneous time cluster precludes an inference about scalable capital. See venue_routing_books.csv, venue_routing_orders.csv, venue_routing_summary.csv and venue_routing_capital.csv.

## Canary ticket and drawdown simulation

The November Wallex audit samples each hour at +10 seconds through November 28 at 06 UTC, with both clocks fresh within 30 seconds. Every testable ticket respects its contemporaneous quantity precision, minimum quantity and minimum quote amount, plus an internal 5 USDT floor. The 5 USDT control produced 0/686 testable BTC/ETH and 0/984 testable BTC/ETH/XAUT tickets. Each proposed ceiling produced 673/686 and 956/984 respectively. Larger tickets more often encounter partial displayed depth. Among BTC/ETH/XAUT opportunities, 929 reached 99% of a 10 USDT cap, 901 reached 99% of a 15 USDT cap and 851 reached 99% of a 25 USDT cap. This covers size legality only, without historical market-order entitlement or authenticated fill verification.

We separately applied decimal lot floors to each actual proposed ledger delta, including partial fills, with one attempt per allowed symbol per daily decision, a cold-start 1,000 USDT account, 40 bp fees and 10% opening-hour volume limits. The 512 days run July 1, 2025 to November 24, 2026. None of the positive ticket intents in the strict run had an active complete specification vintage. Thus all strict accounts stayed in cash. Applying a fixed observed November 28 specification retrospectively gives the design sensitivity in the table. Figures are return / peak-to-trough drawdown in percent.

| Historical specification sensitivity | 10 USDT | 15 USDT | 25 USDT |
|---|---:|---:|---:|
| BTC / ETH | -0.74 / 6.76 | -1.06 / 7.44 | -0.06 / 6.87 |
| BTC / ETH / XAUT | +3.53 / 6.82 | +3.69 / 7.46 | +4.90 / 6.79 |

Existing canary kill limits, seven-day authorization, market-order permission and exchange settlement are outside the design sensitivity. Actual canary loss stops would materially affect these paths. See pilot_ticket_specs.csv, pilot_ticket_tickets.csv, pilot_ticket_paths.csv and pilot_ticket_design.csv. Both scripts work offline from explicit read-only SQLite transactions and write only research receipts.
