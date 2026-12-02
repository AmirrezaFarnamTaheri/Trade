# Refinement and pilot compatibility

The native Astra paper command supports `--compare-retries --paper-cash 1000`. It reports opening-only and six-hourly residual accounts with matched prior-close decisions, adverse hourly prices and limits of 10% of each hour's recorded volume. Instructions expire each day. The funded executor has no connection to this replay option.

## Sizing refinements

Five arms used the same 512 days, 13 markets and six-hour execution opportunities. We compared normal purchases, unconditional half additions, half additions during deteriorating breadth, half additions on a shuffled calendar of equal prevalence, and half additions after a coin rose over 10% in seven days. Reductions and gold allocations were exempt. The breadth condition requires at least ten observed crypto histories, fewer than 40% advancing over seven days, and lower breadth than three days earlier.

At 1,000 USDT and 40 bp per fill, the breadth rule lifted return from 9.70% to 11.13% and reduced peak-to-trough loss from 12.31% to 11.46%. The equal-prevalence placebo returned 9.32%. At 16 bp the breadth rule reduced return from 16.10% to 15.97%. Across 25 overlapping account resets at 40 bp its median incremental return was zero. It improved 4 of 9 losing windows and 8 of 15 winning windows, with one flat baseline window. The mean weekly excess return interval crossed zero after calendar-week resampling. Removing the two strongest weeks left +0.79 bp/week. These results support retaining the sizing rule for research. The main paper command offers the execution comparison, and the default reference uses opening-hour capacity.

## Pilot economics and authority

The repository pilot policy specifies BTCUSDT and ETHUSDT, 5 USDT per order and ten orders per day. Of 243 archived unrestricted baseline fills, 189 used other symbols and all 54 in-scope fills exceeded 5 USDT. Splitting even just those 54 would exceed ten orders on 23 of their 48 active dates. At 40 bp, restricting the 512-day 1,000 USDT capacity replay to those two markets yielded +0.06%. Applying the 5 USDT child ceiling as well yielded −2.46%. This counterfactual makes one opening-hour attempt per symbol and uses decimal quantities. Venue tick/lot rounding, authenticated settlement, loss stops and full pilot lifecycle are outside this estimate. The equality of the paper ledger's 5 USDT minimum and the policy's 5 USDT maximum makes actual lot rounding especially material.

The Windows service inspection returned Stopped. The November 6 installed operator qualification receipt reported zero capital quanta, funded authority false and custody requalified false. The prospective fills and venue reconciliation of this exact pilot configuration are unverified. The data support a paper comparison and an arming decision of hold.

Reproduce with refine_buys.py, refine_buys.py --resets, refinement_stats.py, pilot_ticket_audit.py and pilot_scope.py from this directory with gym-core/src on PYTHONPATH. The randomized placebo uses realized stress prevalence for a retrospective negative control. Rolling windows share dates and are descriptive.
