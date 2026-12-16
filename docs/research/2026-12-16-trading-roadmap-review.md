# Independent review of the autonomous trading roadmap and its red team

**16 December 2026 · Trade · `24cd7a6f` plus the uncommitted clock changes**

**Decision — approve a narrower research program. Defer deployment of either portfolio.** The most valuable experiment is to find out whether a small, slowly rebalanced portfolio can actually be held and exited at this account size. In parallel, test whether an observable local discount predicts a profitable move in the **local sale price** after costs. Either question can have a negative answer. Neither requires a neural network.

Report 1 supplies a useful division of responsibilities and a strong attribution experiment. Its timetable assumes evidence that does not exist. Report 2 improves the economics and recognizes the data mismatch. It still converts several plausible ideas into commitments too early, especially the allocation to a local core, access to a cheaper venue, and moving reinforcement learning to a harder problem.

This review covers the two supplied texts, the current checkout, local database metadata, a new scheduled order-book sample, targeted regression tests and public sources. It does not evaluate reserved strategy returns, certify account eligibility, establish a live fee tier or measure actual fills. All dollar-sized book probes below use USDT as the unit. No USD peg or redemption guarantee is assumed.

## 1. Decisions that change the plan immediately

| Proposal | Disposition | What determines the decision |
|---|---|---|
| Five desks | Keep as responsibilities | One decision clock, one shared capital ledger, one risk veto. Separate software agents, services and models add no evidence. |
| Commit the clock retirement now | Hold | There is a failing regression, a mismatch between the advertised and implemented clocks, and an overstatement in the study. |
| Kill one recorder and restart everything | Reject | The observed process pair is consistent with a launcher and child. The database and checkout disagree on storage layout. Free space is critical. |
| Assign venue roles by asset class | Compare both venues per instrument | Nobitex also lists gold, fund and equity-linked products in IRT and USDT. Matched BTC, ETH and XAUT observations favor its displayed costs on many occasions. Coverage, product rights and exits need separate checks. |
| Fund 60–80% in the passive mix | Reject as a default | Historical proxy returns, investable token returns and a suitable risk budget are three separate questions. |
| Require every sleeve to beat the whole basket | Replace | Judge the whole account against cash and implementable alternatives. Judge each sleeve by the paired effect of adding it at comparable risk. |
| Require CPCV, one IC cutoff and a placebo | Redesign | Use a chronological outer evaluation, a complete search record and a matched economic test. Keep applicable precommitted gates intact. |
| Require RL before rollout | Remove | Simple execution and abstention belong in the first simulation. Further complexity needs measurable value and identifiable outcomes. |
| Repair the four December 8 issues at the end | Reclassify | Current code and 45 passing tests address the named behaviors. Verify the actual scheduled cohort and receipts before relying on them. |
| Start with a $500 live order | Reject | This proposed child ceiling says nothing about acceptable loss. Neither report supplies authority to send any order. |

### Venue eligibility comes before a fee comparison

The U.S. Treasury [listed both Nobitex and Wallex on June 2, 2026](https://ofac.treasury.gov/recent-actions/20260602). [OFAC FAQ 1250](https://ofac.treasury.gov/faqs/1250) explains blocking obligations under U.S. jurisdiction. [FAQ 1257](https://ofac.treasury.gov/faqs/1257) addresses potential exposure of non-U.S. persons. [Tether's restrictions](https://tether.to/en/in-what-countries-and-states-does-tether-have-limited-functionality/) include Iranian residents and domiciliaries for its own platform. That last restriction alone does not establish how every secondary transfer is treated.

The reports do not establish the owner's legal circumstances or the rights available through any venue. Require a documented, qualified assessment of the relevant person, jurisdictions, venue, issuer, custodian, API terms and funding and withdrawal path before considering funds. Record permitted data access separately. A DEX label settles none of these questions. With unresolved eligibility, the action is **research only**. A lower fee does not override this condition.

Splitting balances across two exchanges can reduce a single operational exposure while retaining the same stablecoin, banking, jurisdictional and network risks. Model a common withdrawal freeze, a stablecoin impairment, loss of a token's redemption route and a simultaneous market decline. Report accessible capital and stranded inventory separately. A portfolio marked at yesterday's price may have no usable liquidity today.

## 2. What the local evidence changes

### Collection and storage

At inspection, D: had **4,478,222,336 bytes free, about 4.17 GiB or 2.45%**. The main database measured 70.97 GB and the raw folders 43.52 GB, roughly 114.49 GB together in decimal units. Raw directories for December 7, 8 and 9 contained about 3.45, 2.48 and 2.41 GB respectively. At those rates available space covers roughly 1.3–1.9 active days of raw data alone. This is a stress illustration. The sample cannot establish monthly net growth after retention, database reuse or compaction.

- The last observed quote recorder consisted of PID 4532 in the virtual environment and its child 11292 in the system Python installation, created together. Neither matches the pasted IDs. Verify independent roots, launch schedules, write handles, heartbeat and duplicate keys before declaring a duplicate. Process count alone cannot identify independent writers.
- The [schema guard](../../gym-core/src/gym/adapters/market_schema.py#L76) compares object layouts as well as version numbers. The local database has version 8, `compact_market_layout=1`, packed physical tables, and views for `book_top`, `trades`, `venue_candles` and `candle_vintages`. The current validator expects ordinary tables. Its layout comparison fails on those objects and associated indexes and triggers, exactly where the collector traceback ends. Older commit `969b58a2` on `fix/due-diligence-2026-11-26` contains compact-layout handling absent here. It is not an ancestor of this checkout. Investigate reader compatibility before drawing any conclusion about corruption. Leave the version number intact.
- A publication marker reached December 15, but later BTC rows included empty quotes. The Bybit reference groups ended December 9 around 22:56 UTC. The separate Nobitex database had at least one December 16 BTC observation after a multi-hour gap. A recent file timestamp, a scheduled process and a usable market are distinct states.
- The historical partition catalog includes offloaded data. Verify complete hot plus archived coverage, unique event identities, availability times, pinned segments, quarantine, restore checks and equivalent query results before moving, pruning or migrating anything. A direct view query may omit history. The depth sample below starts after the observed offloaded November partitions.

**Recovery order.** Obtain headroom on verified storage, identify the compatible reader and writer, rehearse on a copy or independent small fixture, reconcile counts and hashes, then verify one controlled writer and end-to-end fresh observations per feed. Do not start a full database rewrite with 4 GiB free. Reserve maintenance workspace and stop safely before filling the volume. Track bytes per venue, symbol and day. Keep a broad low-cost catalog and sample rejected names periodically so a narrow recording list does not create permanent selection bias. The proposed one-day deadline and three 250-line scripts are poor substitutes for these checks.

### A new test of the $500 assumption

I sampled every 15 minutes from **December 1 through 9 UTC**, 864 scheduled observations per instrument, using the latest available row at or before each time in `market.db`. The primary screen admits an unflagged, ordered, positive, uncrossed book up to 60 seconds old by local availability. A stale or invalid latest record cannot be replaced with a favorable older one. I walked up to five levels on each side for the same base quantity, sized at mid. Counts require **both** sides to fit independently. The final column is the conditional median and 90th percentile of the simultaneous buy-minus-sell cost, in basis points of mid notional, **before fees**.

| Venue and USDT market | Usable / 864 | $100 fits | $250 fits | $500 fits | $1,000 fits | $500 walk, median / p90 |
|---|---:|---:|---:|---:|---:|---:|
| Wallex BTC | 451 | 450 | 440 | 369 | 223 | 35.8 / 94.8 |
| Nobitex BTC | 388 | 386 | 366 | 339 | 273 | 14.6 / 25.3 |
| Wallex ETH | 434 | 413 | 368 | 255 | 126 | 46.7 / 101.8 |
| Nobitex ETH | 388 | 384 | 369 | 327 | 243 | 19.3 / 30.9 |
| Wallex XAUT | 446 | 440 | 430 | 382 | 282 | 28.9 / 51.2 |
| Wallex SLVON | 391 | 300 | 161 | 72 | 22 | 152.6 / 207.7 |
| Wallex USOON | 415 | 382 | 338 | 277 | 145 | 138.1 / 199.7 |
| Wallex COPXON | 274 | 165 | 84 | 43 | 35 | 175.7 / 285.5 |
| Wallex AAPLX | 0 | 0 | 0 | 0 | 0 | unavailable |

**What matters economically**

1. Nobitex BTC fits 339/388 usable books versus Wallex's 369/451. Across all scheduled times Wallex supplies more usable $500 opportunities. On the 265 times both fit, Nobitex has the lower pre-fee walk 232 times, with a median paired advantage of 19.5 bp. ETH gives 160/177 and 27.2 bp. Quoting only one venue's median hides the availability trade-off.
2. With a hypothetical 13 bp taker charge per side, the median $500 BTC walk plus two fees is approximately **61.8 bp on Wallex and 40.6 bp on Nobitex**. The proposed discount would reduce the latter to 32.8 bp. Wallex SLVON, USOON and COPXON reach **178.6, 164.1 and 201.7 bp** at that base fee. A 150 bp discount that closes entirely through the local price can still lose money. These are first-order comparisons. Fee currency, rounding, latency and the actual future exit matter. The walk already includes spread.
3. Excluding Apple, all five other proposed core assets fit simultaneously on Wallex at **97, 16 and 2 of 864** times for $100, $250 and $500 respectively. Tightening age to 10 seconds changes those counts to **1, 0 and 0**. At that cutoff SLVON fits $500 at 19 times and COPXON at 13. A monthly drift-band portfolio does not need to trade every leg in both directions together. This stress test establishes the need to simulate the actual sequence of trades and partial rebalances. It cannot reject every smaller or asynchronous core.
4. Every one of the 3,187 admitted instrument-times at 60 seconds carries `EVENT_CLOCK_UNPROVEN`, including 642 with a non-null event timestamp. These observations describe what was recorded locally. They cannot establish exchange-time lead/lag, actual fill rates or actionable latency. Nine days also supply very few independent market regimes. Missing times combine coverage failures and unavailable books. They must not be interpreted as proven exchange illiquidity.

The [reproduction appendix](#appendix--read-only-depth-diagnostic) includes the complete calculation. It uses no strategy outcomes. A $500 mid-sized probe can cost more than $500 on the ask. To enforce a total spend ceiling, check the rounded child at its worst permitted price including the required fee reserve.

### Nobitex also offers gold, fund and equity exposure

**Follow-up verification.** The [market and API review](2026-12-16-nobitex-verification.md) reconciles both 252-symbol lists, distinguishes the displayed 2× ceiling from public and personal margin limits, and checks historical turnover, currency units and streams. [Download the paired market snapshot](2026-12-16-nobitex-markets.csv). At the later snapshot, one $500 side exceeded reported daily USDT turnover for TSM, SKHY, BABA and COPXON despite some large displayed books. Keep leveraged scenarios separate from the spot benchmark.

The supplied screenshots show six IRT markets. On December 16, 2026 I also found **all six with USDT quotes** in the [Nobitex public books](https://apiv2.nobitex.ir/v3/orderbook/all). [Market status](https://apiv2.nobitex.ir/market/stats) marked all twelve pairs open. The [instrument catalog](https://apiv2.nobitex.ir/v2/options) identifies the exposures below. Product names alone do not establish ownership, transfer rights or equivalence to a Wallex claim.

The table gives one public snapshot at server time 10:51:17 UTC. The local receipt clock read about 14 seconds later. Each cell shows **inside spread in bp / smaller side of displayed five-level depth in USDT equivalents**. Depth is the smaller sum of base units across the first five bids or asks times the asset midpoint. For IRT books I divided by the simultaneous USDT/IRT midpoint in the same raw units. This is a size and spread diagnostic. It excludes conversion costs, book walk, latency and fees. The public endpoints change over time.

| Symbol | Exposure | IRT spread / depth | USDT spread / depth |
|---|---|---:|---:|
| XAUT | Tether Gold | 25.1 / 257 | 2.5 / 538 |
| PAXG | Pax Gold | 38.9 / 263 | 16.5 / 263 |
| SLVON | Silver trust | 170.0 / 35 | 164.5 / 973 |
| USOON | United States Oil Fund | 108.1 / 12 | 177.4 / 628 |
| COPXON | Copper miners ETF | 217.8 / 35 | 249.7 / 146 |
| BABA | Alibaba-linked product | 97.3 / 85 | 85.0 / 73 |
| TSM | Taiwan Semiconductor-linked product | 48.8 / 1,712 | 35.7 / 2,425 |
| SKHY | SK Hynix-linked product | 69.6 / 1,263 | 51.3 / 957 |

TSM and SKHY were additional two-sided markets in both quote currencies. AAPL, AMZN, GOOGL, MSFT, NVDA, SPCX and TSLA appeared in the catalog but both books were empty and marked closed at that instant. Never infer permanent availability or retirement from one snapshot. In particular, Nobitex AAPL cannot yet solve the Wallex AAPLX coverage gap.

**Transfer and unit checks.** At inspection the catalog reported deposits and withdrawals disabled for all six pictured assets. BABA had a no-network entry and an explicit trading-without-deposits-or-withdrawals disclaimer. Treat cross-venue prices as references until legal rights, product identity, fees, settlement and actual transferability are independently established. A displayed discount can persist indefinitely when inventory cannot move.

The screenshot's XAUT price of 25,921,540 toman is consistent with **one gram of 18-karat gold equivalent**. Multiplying by 31.1034768 grams per troy ounce and dividing by 0.75 gives about 1,075,000,024 toman per fine ounce, close to the observed full-token price. This is an inferred display convention. Verify the unit before ingesting a UI price. [Tether Gold](https://gold.tether.to/faq) defines the token in fine troy ounces. The [existing adapter](../../gym-core/src/gym/adapters/nobitex.py#L78) also divides IRT raw prices in rials by ten to normalize to toman. Preserve both conversion steps independently.

**Historical correction.** The previous table used only `market.db`. The separate `multi_venue_quotes.sqlite3` archive contains Nobitex gold. I applied the same 864 scheduled times, latest available row, 60-second availability limit and ordered five-level walk to `venue_quotes` by symbol, breaking ties by descending ID. This table has no Wallex-style flags. Costs are pre-fee and conditional on both sides fitting.

| Market | Usable / 864 | $500 fits | Median / p90 walk in bp | $500 fits with both event and availability ages ≤60s |
|---|---:|---:|---:|---:|
| Nobitex XAUTUSDT | 223 | 170 | 17.2 / 29.0 | 163 |
| Nobitex PAXGUSDT | 223 | 196 | 33.0 / 44.3 | 188 |
| Wallex XAUTUSDT | 446 | 382 | 28.9 / 51.2 | Unverified exchange clock |
| Wallex PAXGUSDT | 0 | 0 | Unavailable | Unavailable |

The dual-age check also requires the event no later than local availability. At the **133 matched XAUT times** when both venues fit $500 by local availability, Nobitex had lower walk cost 99 times. The median paired advantage was 10.0 bp. Wallex had more recorded opportunities overall. Differences in recording frequency and missingness matter. These observations cannot establish executable cross-venue arbitrage.

**Revised first experiment.** Compare XAUT across both venues and PAXG as a separate gold product, with per-issuer limits and a shared gold exposure cap. Keep BABA, COPXON, SLVON, USOON, TSM and SKHY in a dated coverage inventory. The 21-symbol Nobitex recorder archive lacks their books and the six pictured IRT pairs. Before extending the collector, resolve storage compatibility and estimate the incremental footprint. Compare direct USDT and fully costed IRT paths independently, with instrument-specific hours, transfer restrictions and actual cash locked at each venue. Do not rank the two venues for the entire asset class from the snapshot.

### Data that are genuinely available

The table counts local Wallex candle rows. Continuity, availability at each historical decision and alignment to international prices still require verification.

| USDT pair | Daily rows | Hourly rows | Last daily / hourly calendar dates |
|---|---:|---:|---|
| BTC | 2,590 | 34,513 | Dec 9 / Dec 9 |
| ETH | 2,557 | 16,985 | Dec 9 / Dec 9 |
| XAUT | 856 | 16,979 | Dec 9 / Dec 9 |
| SLVON | 310 | 7,420 | Dec 9 / Dec 9 |
| USOON | 273 | 5,985 | Dec 9 / Nov 17 |
| COPXON | 213 | 4,531 | Dec 9 / Nov 17 |
| AAPLX | 309 | 7,187 | Sep 25 / Sep 22 |

The dates above are in 2026. The local Binance archive directories contain daily and funding files. BTC files ran through October. The inspected Yahoo files are daily dates ending November 17–18. Therefore “multi-year hourly local versus global today” is unproven. A long local series cannot extend the shorter reference, join or execution history. Multi-year open interest needs a separate provenance and coverage check, including contract changes, units, publication lag, missing and delisted instruments. [Binance public data documentation](https://github.com/binance/binance-public-data/blob/master/README.md) describes archive structure and checksums. Verify actual files and access before promising a panel.

The separate Nobitex recorder spans November 24 to December 16 across 21 symbols. Bybit's recorded window spans about 8.6 days. The report's 15-day estimate is plausible as a calendar overlap to December 9. Count synchronized usable pairs after age, skew, flag and outage rules for each instrument. Neither 60 nor 90 days automatically answers the power question.

## 3. Report 1 reviewed phase by phase

### Constraints and architecture

Keep the $10,000 account size and $500 child ceiling as research scenarios. Derive position size separately from risk, aggregate exit capacity, venue balance and loss limits. Three consecutive $500 children cannot each claim the same $500 of displayed liquidity. Correlation between assets governs portfolio risk. It does not replenish a book. A 10% share of reported volume is a sensitivity assumption. Test lower participation, uncertain trade direction, gaps, one-sided markets and hours to sell under stress.

Use one self-financing ledger with venue-specific cash, inventory, reserved cash, unsettled proceeds, fee assets, open orders and frozen positions. A signal suggests a target. The allocator proposes changes. Execution supplies fill scenarios. Risk can shrink or veto. The ledger records what happened. Every desk must work from the same observation cutoff and portfolio state. Forecasting must have no authority over custody.

**Numeraire.** USDT is appropriate for the primary research question. Preserve local currency cashflows and add an independent purchasing-power or USD stress view. For TMN per USDT, spend USDT at the bid to obtain TMN and divide TMN by the ask to get back into USDT. Include both FX costs when both legs occur. Compare direct and synthetic routes at equal starting and ending inventory. The local fee file dated December 9 shows a zero BTC-quoted fee group, 10/13 bp USDT and 25/30 bp TMN at level one. A zero fee on one leg leaves BTC risk, spreads, conversion costs and capital tied up. No personal discount was verified.

**Separate three mandates.** Compare an uninvested USDT accounting baseline, a feasible passive portfolio and a tactical overlay. Keep yield-bearing or locked balances in a separate credit strategy. The sampled Nobitex USDT pool record showed 2.64 in the APR field, 93.19% utilization and a 30-day profit period. None of those fields proves realized yield, immediate redemption, principal protection or account availability. Model lockup, losses, eligibility and missed rebalances before including income.

### Phase 0 and the clock claim

The [December 16 study](../../evidence/2026-12-16-clock-feasibility-bound.md) is a useful stress test of a particular stylized signal. Its categorical conclusion exceeds the experiment.

- [The simulation](../../gym-core/scripts/clock_feasibility_study.py#L136) uses full-path mean and volatility, mixes realized next returns with noise, then trades one threshold rule at half of median round-trip cost. Its nominal linear IC cannot be compared directly to empirical Spearman rank correlation. Twenty-five noise draws on one price path do not generate 25 independent market histories. Perfect foresight is an oracle under simplified execution. The noisy policy does not bound the best strategy at a given correlation.
- [The sampling code](../../gym-core/scripts/clock_feasibility_study.py#L89) keeps the last row in each observed bucket. A gap can become a single return of the wrong duration. [Historical spreads](../../gym-core/scripts/clock_feasibility_study.py#L262) are imposed around old closes using a recent median. The live query selects non-null quotes without a $500 size test. The headline conclusion is [embedded in the report generator](../../gym-core/scripts/clock_feasibility_study.py#L310).
- The table itself shows **+0.70%** on Wallex SOL at 2h, detrended IC 0.05, and **+0.93%** on Wallex BTC at 2h, IC 0.10. Wallex BTC at 4h and IC 0.05 is **−3.53%**. These simulated signs contradict the literal universal statement. They provide no trading recommendation.
- The [current allowed tuple](../../gym-core/src/gym/domain/bars.py#L17) covers 4h, 6h, 12h and 1day. The [horizon script](../../gym-core/scripts/horizon_study.py#L46) has only 240 minutes active and only the mid band. The [end-to-end test](../../gym-core/tests/test_horizon_study.py#L73) still requires high. The proposed 3d, 7d and 30d need explicit definitions as forecast horizons or schedules.

**Recommendation.** Keep 4h and slower as a default research budget, with 12h and daily first. Preserve short data for execution, stale-price detection and event studies. Distinguish observation frequency, decision frequency, forecast horizon, average holding time and execution deadline. Allow a faster exception only against a preregistered mechanism with genuine freshness. Restore an explicit diagnostic mode or version the reporting contract and tests before committing the change. Do not silently rewrite old trials.

### Phase 1 — measure opportunity at the account level

Replace a universal break-even correlation with a **break-even cost surface**. For a fixed policy and fixed fills, gross excess P&L in quote units divided by total one-way traded notional, times 10,000, is the maximum average cost in bp per traded dollar before that excess disappears. Use incremental notional for an incremental cost change. When costs alter membership, orders or fills, rerun the policy at each cost. A scalar shortcut then ceases to be exact.

For each venue, instrument, side, decision time and size, publish coverage, fit probability, median and tail walk, realized or modeled latency, cancellation risk, fill fraction, time to completion, time to exit and unresolved inventory. Measure these **conditional on the signal firing** as well as unconditionally. Opportunities may be largest exactly when the book is unavailable. Use $100, $250 and $500 child probes and the actual $1,000–$2,000 parent schedule with a ledger that consumes depth once.

Keep the historical proxy mix for context. The [registered benchmark](../../gym-core/docs/trial-log.md#L32) used inverse 60-day volatility, a 15% volatility target, monthly checks and a five-percentage-point drift band. Its weights change. It returned 14.6% annualized on stand-ins with **28.3% maximum drawdown**. That is a $2,830 drawdown on a $10,000 peak in an illustrative like-sized portfolio. It is neither a promised hurdle nor evidence of acceptable risk. Reproduce the original as frozen, then separately register an implementable variant. Use point-in-time listings, a defined fallback when an asset is unavailable, cash for failed purchases and explicit treatment of trapped positions. Do not retroactively remove Apple and promote the old result.

### Phase 2 — screen information, then test a minimal policy

Use IC for diagnosis, with uncertainty by date. A rank statistic ignores payoff size. A negative signed signal can be useful after a prespecified inversion. Correlation among inputs must be measured, since breadth, downside volatility and price momentum can all load on market risk. A pure risk forecast can improve the portfolio even with zero expected-return IC.

Report 2's conditional holding return is a useful diagnostic. A mean holding time does not reproduce variable, outcome-dependent exits. A profitable completed-trade average can coexist with losses on positions still held. Predicting a fall can add value by avoiding an entry or reducing existing exposure. Score every scheduled decision, including unchanged holdings, abstentions, partial fills, timeouts and terminal inventory.

For a simple example, a +100 bp move on a $500 trade with 60 bp total friction earns $2. Repeating it 12 times yields $24 on $10,000 before overhead, or 0.24%. If the matched passive allocation would have earned $30 over the same period, the apparently successful activity destroyed $6 of relative value. A small negative standalone hedge may instead reduce a binding portfolio loss limit. Neither case is resolved by the winning-trade average.

**Primary economic record.** For equal starting capital, flows and clocks, compute daily differences in net portfolio returns between candidate and comparator. Also report terminal wealth difference after a comparable unwind, net dollars per calendar year, time invested, gross traded notional, drawdown and expected shortfall. Explicitly retain inaccessible assets and show their recovery scenarios. Use the same feasible rules for both portfolios. Show the paired increment over the current portfolio with and without each sleeve. Separate investment return, avoided execution costs, FX, market beta, timing, sizing and unfilled opportunity cost. Do not subtract the spread twice.

### Phase 3 — forecasting and allocation

Use a no-change portfolio, an eligible equal-weight or risk-budgeted portfolio, and an exposure-matched simple rule before fitting ridge. Train one tree challenger only if residual structure warrants it. Test a sequence model when it has a specific temporal hypothesis and enough independent episodes. Reuse the [existing forecasting and impact work](../../gym-core/docs/market-models.md#L110) and preserve its actual data and model-availability cutoffs.

The [optimizer](../../gym-core/src/gym/domain/convex_optimizer.py#L59) already includes linear absolute turnover and quadratic impact terms. A linear penalty yields a useful no-trade region for that approximation. Real fee tiers, minimums, rounding, side-specific depth and waiting break exact equivalence. Put forecasts, risk and costs on a common horizon and scale. Shrink expected returns toward zero, constrain risk by underlying, issuer, venue and liquidity, then rerun the actual rounded orders through the ledger. Net only economically interchangeable, deliverable positions. A correlated token in a different account cannot settle an order. See [Boyd et al. on multi-period trading](https://stanford.edu/~boyd/papers/cvx_portfolio.html).

Keep the proposed **2 × 2**. Let A be simple signal/simple allocation, B new signal/simple allocation, C simple signal/new allocation, D new signal/new allocation. Report B−A, C−A, D−C and the interaction D−B−C+A on identical dates, capital and execution. Compare D against a lower-exposure simple portfolio as well. If the result comes from holding more cash, price that choice explicitly.

This matters here. In the [existing capacity study](../../evidence/studies/portfolio-execution/REPORT.md#L74) at the 40 bp scenario, the bounded challenger improved the $1,000 case from +3.43% to +6.44%, yet worsened the **$10,000** case from +2.03% to **−5.58%**, with drawdown moving only from 13.81% to 13.63%. The historical design differs from the proposed optimizer. It shows why the proposed account size needs its own evaluation.

### Phases 4 and 5 — execution, evidence and autonomy

Include a deterministic execution model from the first tradability screen. Record the decision mid, earliest feasible arrival, fee-adjusted executable price, delay, opportunity loss on nonfills and terminal exposure. Compare immediate execution when feasible, bounded waiting, a participation schedule and no order. A median spread alone ignores depth, staleness and alpha decay. A mandatory deadline cannot create missing liquidity. Keep residual inventory visible, cancel risk-increasing requests on bad data and escalate unresolved exits. Risk reduction needs a separate policy when new exposure is disabled.

The [passive simulator](../../gym-core/src/gym/domain/passive_execution.py#L343) uses subsequent markout to treat ambiguous duplicates adversely. That is an ex-post stress convention. It must not enter the decision state. A locally adverse fill can avert a worse later trade, and ignoring an uncertain fill can hide a later loss. Carry plausible fill and nonfill paths through cash, queue, later orders and liquidation. Declare the comparison inconclusive when the ranking reverses. Public books do not reveal the market's response to a hypothetical order. [Offline RL research](https://arxiv.org/abs/1812.02900) describes the related problem of extrapolating beyond observed actions.

The [December 8 findings](2026-12-08-complete-investigation/audit/TradingGYM-Audit.md#L41) were real. The current [fee and mark scorer](../../gym-core/src/gym/services/forward/champion_forward_scorer.py#L375), [frozen evidence contract](../../gym-core/src/gym/services/forward/evidence_contract.py#L67), [bucket checks](../../gym-core/src/gym/domain/timeframe_panel.py#L35) and [regressions](../../gym-core/tests/test_followthrough_forward_data.py#L90) supersede the assumption that Q06–Q09 remain wholly open. Verify which binaries, schedules, model versions and fee assumptions generated each real journal. Never bless legacy outputs retroactively.

Paper can establish that the system produced the intended orders, observed appropriate books, obeyed risk limits and reconciled deterministic accounting. It cannot observe the queue position, fees or realized shortfall of orders never sent. Two to four weeks can contain no monthly rebalance. Measure scheduled opportunities, independent fills or observable outcomes, restarts, outages and stress coverage separately. A short clean run cannot establish multi-year alpha or an actual market impact model.

Freeze unrelated UI and custody expansion. Exempt correctness, storage, reliability, valuation, emergency stops and the minimum instrumentation needed for valid research. Verify stale feeds, clock rollback, duplicate delivery, unknown submission status, partial fills, restart reconciliation, orphan positions, loss-limit behavior, disarmed startup and human stop control. A new venue adapter would require its own qualification.

## 4. Report 2 reviewed against its six corrections

| Red-team point | Assessment | Remaining correction |
|---|---|---|
| 1. Execution RL has negative value | Good prioritization, unproved sign | 50 one-way fills × $500 × 10 bp = $25 annually. At 150 complete round trips of that size the saving is $150. Neither frequency establishes a break-even point. Portfolio RL has fewer independent regimes and harder credit assignment. Defer both. |
| 2. Split long history and short paired data | Agree | Add a third category for proxy-only evidence. Verify joint timestamps and reference availability before calling Track 2A ready. Do not use an arbitrary day count to certify Track 2B. |
| 3. Replace one-bar correlation | Agree on the defect | Report conditional lift alongside a minimum viable policy and a full calendar ledger. Include exposure while already invested, opportunity cost and incomplete trades. |
| 4. Funding burned twice | Factually incorrect | Two failed decisions, one held-out scoring. A different interaction does not restore independence, and November onward is not generally free. |
| 5. Decide the venue early | Agree on sequencing | Screen eligibility, then market-specific evidence. A global fee scenario is a sensitivity test. Local scarcity, segmented prices and lag can disappear on a different venue. No fixed core weight follows from this branch. |
| 6. Check storage before restart | Correct priority | Measured free space and the schema mismatch are more actionable than the extrapolated monthly growth. Preserve pinned and replay-critical records. |

**Economics of engineering.** Annual benefit in USDT equals eligible one-way turnover × incremental saving in bp / 10,000, less missed-opportunity costs, fixed expenses and maintenance. If annual incremental costs were $500 and the credible saving 5 bp, break-even turnover would be $1 million, or 2,000 one-way $500 fills. I chose those inputs to illustrate the calculation. Even the proposed 13 bp venue advantage is only $32.50 on $25,000 turnover. Conversely, preventing a rare large loss can be valuable without frequent trading. Assess those controls separately.

**Funding chronology.** The [trial ledger](../../gym-core/docs/trial-log.md#L27) records that the crowding filter failed ranking with deflated probability 0.726 and did not score the reserved coins. The confirmation variant used the 2024-01-01 to 2026-11-01 window, earned +18.3% versus −44.0% for the comparison rule, and failed at 0.759 versus the required 0.90. Its [forward registration](../../gym-core/docs/trial-log.md#L31) covers November 18, 2026 through February 8, 2027, subject to complete monthly files. Preserve that experiment and the separate breadth reservation. Log prior exposure to assets, periods, feature families and related labels even if a new study changes frequency.

## 5. The research design I would use

### Five falsifiable experiments, in order of information value

| Priority | Question and mechanism | Comparator and first falsification |
|---|---|---|
| 1. Implementable passive portfolio | Can available instruments carry the intended risk through rebalances, withdrawal interruptions and sale? | Match a cash reserve, a simple feasible basket and the preregistered risk-target rule at $1k, $5k and $10k. Reject an asserted advantage that depends on unavailable instruments, instantaneous fills or a stale mark. |
| 2. Local discount capture | Does an unusually low **executable local ask** predict a higher future **local liquidation bid** after fees? Start with XAUT as a data candidate. | Pair with same-asset, same-session, comparable-volatility and liquidity controls. Test whether apparent convergence comes from the reference falling or catching up. Retire if the accessible local leg cannot capture it. |
| 3. Risk overlay | Can a slow breadth or downside-risk rule cut losses more efficiently than holding less risk throughout? | Compare to a prespecified constant reduction in exposure and a simple volatility target. Require benefit after missed rebounds, re-entry costs and equalized risk. Respect the existing breadth reservation. |
| 4. Positioning | Is a funding and change-in-open-interest interaction informative beyond trend, market beta, size, volatility and liquidity? | Use a point-in-time intersecting spot/perpetual universe and long-only feasible ranks. Compare to the same selection without positioning. Stop if improvement is a single delisting, an illiquid tail or a rediscovered trend. |
| 5. Lead/lag and execution | Does a local executable price remain stale after a genuinely observed external move and a realistic action delay? | First estimate feed lag, then impose a delay distribution, widen costs and remove outage/reconnect windows. Test reversed direction and impossible timing as controls. Discard effects explained by feed ordering. |

**The highest-value distinction is who closes the gap.** Suppose an external reference is 100 and the local ask is 97. Later the reference drops to 97 and the local bid remains 97. The measured discount has closed, yet the buyer lost both fees. Decompose each event into the local return, reference return, USDT/USD or local FX change and residual basis. Predict the local executable return and the time to a usable exit. Without an available hedge, the external price can inform a forecast but cannot lock in a profit.

For the token panel, map the exact listed contract to its economic claim, unit multiplier, distribution and corporate-action treatment, market calendar and redemption rights. [SLVon](https://app.ondo.finance/assets/slvon) references a silver trust, [USOon](https://app.ondo.finance/assets/usoon) an oil fund and [COPXon](https://app.ondo.finance/assets/copxon) copper miners. [Ondo](https://ondo.finance/ondo-stocks) describes limited primary-market hours. [XAUT](https://gold.tether.to/faq) represents fine gold, and direct redemption has scale constraints. A local ticker alone does not prove a contract match. Distinguish a live reference from a closed-market estimate. Use unadjusted contemporaneous prices plus point-in-time entitlements for valuation and a consistent total-return series for performance. A back-adjusted series can create an artificial historical premium.

The [existing token study](../../evidence/archive/early-trials/2026-11-18-tokenised-premiums.md) already identified asynchronous closes, wrong-commodity proxies and extreme Apple anomalies. Its ETF sensitivity returned +306.6% over the proxy evaluation, yet it supplied no executable token replay. Do not mine its observed gaps for thresholds and then treat the same observations as confirmation. Instead estimate a fair-value **interval** from quote uncertainty, reference age, conversion costs and tracking error. Flag only excursions beyond that interval, then separately test their tradable payoff. Analyze regular trading hours, overnight and weekends separately. Scheduled reference openings provide a natural falsification test.

**Additional hypotheses worth more than a new model family.** Measure the return to doing less. Compare rebalancing only when estimated marginal risk reduction covers trading cost, distributing an otherwise identical rebalance over several valid windows, and leaving an untradeable allocation in cash. Measure whether rejecting the worst liquidity states improves outcomes after missed rallies. Compare a simple calendar schedule with an opportunity window of equal duration and with all choices fixed in advance. Count each explored variant in the research record.

### Statistical design and stopping rules

1. **Inventory evidence before scoring.** Mark each period and family as explored, reserved, contaminated or genuinely unopened. Seal the candidate definition, comparison, data hashes, training calendar, economic minimum, fee vintage, behavior on missing inputs, stopping rule and intended number of looks. Refuse an independent-confirmation claim when provenance is uncertain.
2. **Estimate power from the decision unit.** Use independent episodes or synchronized time blocks, with all assets in a date kept together. Include the frequency of actual actionable opportunities. As a scale example, under independent Gaussian paired daily differences with 50 bp standard deviation, a one-sided 5% test at 80% power needs roughly `((1.645+0.842)×50/3)² ≈ 1,718` days to detect 3 bp/day. Dependence, selection and nonstationarity change this. Estimate power with blocks and plausible effect injections before training. Distinguish insufficient evidence from evidence that the effect is too small.
3. **Make the outer test chronological.** Refit only from information available at each decision, including preprocessors, universe membership, model artifacts and calibration. Purge training outcomes not yet known or overlapping evaluation. Use gaps appropriate to actual dependency intervals. Keep one evolving portfolio across outer windows. [Time-ordered evaluation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) answers the deployment question. Combinatorial splits may train on dates later than a test block. Use them as robustness diagnostics, with proper purging and embargoes. Do not count overlapping paths as independent samples.
4. **Control selection.** [PBO](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) describes the relative out-of-sample ranking of a selected configuration within a set. A set of losers can pass. The original symmetric procedure and any adapted CPCV implementation need explicit definitions. [Deflated Sharpe](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) needs trial and return-distribution information. Track correlated trials, search decisions and discarded variants. The old trial count cannot automatically cover new feature, venue, clock and execution searches.
5. **Use a null that breaks the claimed mechanism.** Preserve common shocks and cross-asset dependence by moving the panel jointly where appropriate. Preserve session and calendar structure, avoid overlapping trivial shifts and test sensitivity to nonstationarity. For a ranking claim, use matched within-date controls. Repeat model and threshold selection inside each null replicate, or test a genuinely locked winner on untouched data. A circular shift of already selected trades cannot price the whole search. For 500 random draws use `(1 + exceedances) / 501`. The smallest possible value is about 0.002 and the Monte Carlo standard error near 0.05 is about 0.010. Use prespecified higher precision near a boundary, and a family-level correction such as a joint maximum-statistic test or Holm where appropriate.
6. **Require economic materiality.** Predeclare the minimum useful annual USDT benefit, including operating cost, time, risk tolerance and liquidity needs. For a return-seeking strategy, require paired gains over cash and the executable baseline with a selection-aware lower confidence bound above the applicable minimum. A pure risk overlay should meet a prespecified downside objective with a bound on return sacrifice. Examine the worst regime, largest contributor removed, doubled execution delay, reduced available depth, adverse fee tier and a frozen venue. A failing stress veto or unresolved qualification blocks promotion. Avoid inventing a universal Sharpe cutoff beyond existing commitments.
7. **Make repeated monitoring honest.** Operational failures can stop a run immediately. Do not stop statistical evaluation on the first lucky week. Use the registered final look or a prespecified sequential procedure with justified assumptions and multiple-testing control. If even the upper plausible benefit cannot cover costs, stop that version. If uncertainty spans the target, keep it unqualified and collect only evidence likely to change the decision.

### Existing governance and a revised sequence

The [February 8 protocol](../2027-02-08-checkpoint-protocol.md#L7) specifies G1–G4, including a historical window, 21 registered trials, DSR, PBO, placebo, causality, authority checks and written owner approval. Its instant mode retired the original calendar wait. The [current checker](../../gym-core/scripts/instant_gate_check.py#L670) explicitly labels results exploratory, disclaims fresh holdout evidence and requires the actual trial Sharpe dispersion for DSR. The stated historical window overlaps earlier research. Establish its actual information history for each claim. Calling it sealed does not recreate a fresh sample. A new protocol would need explicit prospective versioning, never relaxed retroactively to rescue a candidate.

| Stage | Required output | Decision if evidence is missing |
|---|---|---|
| A. Preserve and reconcile | Storage budget, compatible reader/writer, verified restore, fresh feed matrix, clock contract and passing regression | Keep affected collection or analysis unqualified. Continue safe historical diagnostics. |
| B. Establish an investable comparison | Instrument and eligibility map, coverage matrix, fee scenarios, ledger with partial fills and exits, feasible cash and basket baselines | No claim that a core is deployable. Allow the decision to stay unallocated. |
| C. Test one mechanism at a time | Frozen experiment card, chronology, minimum detectable effect, matched controls and a complete trial census | Retire, collect more data, or narrow the claim. No automatic switch to another venue. |
| D. Attribute value | 2 × 2 comparison, net dollars, tails, turnover, capacity and stress at the intended capital | Retain the simplest supported arm, including cash or no participation. |
| E. Validate operations | Immutable prospective cohort, expected versus received events, replay parity, failure drills and unresolved uncertainties | No promotion based solely on elapsed weeks or a clean process log. |
| F. Independent decision | Existing checkpoint receipts, reviewer and owner sign-off, separate host and venue qualification where permitted | Remain disarmed. Even checkpoint passage permits only the next qualification stage. |

The [explicit non-arming boundary](../2027-02-08-checkpoint-protocol.md#L18) retains zero funded-loss authority after the checkpoint. The separate breadth trial stays reserved until after May 19, 2027. Neither a favorable backtest nor a shadow run authorizes a live slice. At this stage the defensible objective is to learn whether any strategy, including simple diversification, clears a measurable hurdle within the actual constraints. A well-supported decision to stop is a valid result.

## Verification record

At the reviewed checkout I ran two targeted pytest groups from `gym-core` with cache writing disabled. The checks cover the specified paths. The full suite and installed service were outside this review.

- **45 passed** across `test_followthrough_forward_data.py`, `test_champion_forward_journal.py`, `test_champion_v2.py` and `test_causality_and_journal_invariants.py::test_resample_propagates_child_incompleteness`.
- **17 passed, 1 failed** across `test_horizon_study.py`, `test_paper_campaign.py` and `test_paper_sweep.py`. The failure was `test_report_runs_end_to_end_on_synthetic_minutes`, missing the expected `high` key.

## Appendix — read-only depth diagnostic

Run from the Trade root with Python 3.11 or newer against the same local archive. The code queries only the indicated December rows through the database view. It prints fit counts in ascending size order, spread and walk summaries as median and nearest-rank p90, clock-status counts, paired venue differences and the five-name stress test. The age cutoffs and dates are diagnostic choices. Floating point is used only for the descriptive walk. No actual order rounding, venue qualification or future trade simulation is implied.

```python
import datetime as dt
import json
import math
import sqlite3
import statistics
from collections import Counter

m = sqlite3.connect("file:data/live/market.db?mode=ro", uri=True)
m.execute("PRAGMA query_only=ON")
start = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
universe = ["wallex:BTC", "nobitex:BTC", "wallex:ETH", "nobitex:ETH",
            "wallex:XAUT", "wallex:SLVON", "wallex:USOON", "wallex:COPXON", "wallex:AAPLX"]
sql = """SELECT ts_avail, flags, depth, ts_event, clock_status FROM book_top
         WHERE instrument_id=? AND ts_avail<=?
         ORDER BY ts_avail DESC, rowid DESC LIMIT 1"""

def walk(side, quantity):
    total = 0
    for p, q in side:
        take = min(quantity, q)
        total += take * p
        quantity -= take
        if quantity < 1e-10:
            return total
    return None

def summary(xs):
    a = sorted(xs)
    if a:
        return round(statistics.median(a), 1), round(a[math.ceil(.9 * len(a)) - 1], 1)

for age in (60, 10):
    print("Maximum age", age)
    results = {}
    clocks = Counter()
    for symbol in universe:
        costs = {s: {} for s in (100, 250, 500, 1000)}
        spreads = []
        for i in range(864):
            t = start + dt.timedelta(minutes=15*i)
            r = m.execute(sql, (symbol+"USDT", t.strftime("%Y-%m-%dT%H:%M:%S.%fZ"))).fetchone()
            if not r or r[1] or not r[2] or (t-dt.datetime.fromisoformat(r[0])).total_seconds() > age:
                continue
            b, a = [[(float(p), float(q)) for p, q in side[:5]] for side in json.loads(r[2])]
            if not b or not a or b[0][0] >= a[0][0] or any(p <= 0 or q <= 0 for p, q in b+a):
                continue
            if any(x[0] <= y[0] for x, y in zip(b,b[1:])) or any(x[0] >= y[0] for x, y in zip(a,a[1:])):
                continue
            clocks[(r[3] is not None, r[4])] += 1
            mid = (b[0][0]+a[0][0])/2
            spreads.append((a[0][0]-b[0][0])*1e4/mid)
            for size, by_time in costs.items():
                sale, buy = walk(b, size/mid), walk(a, size/mid)
                if sale and buy:
                    by_time[i] = (buy-sale)*1e4/size
        results[symbol] = costs
        print(symbol, len(spreads), [len(x) for x in costs.values()],
              summary(spreads), summary(costs[500].values()))
    print(clocks)
    for asset in ("BTC", "ETH"):
        w, n = (results[v+":"+asset][500] for v in ("wallex","nobitex"))
        common = w.keys() & n.keys()
        print(asset, len(common), summary(w[i]-n[i] for i in common),
              sum(w[i] > n[i] for i in common))
    for size in (100, 250, 500):
        sets = [set(results["wallex:"+k][size]) for k in ("BTC","XAUT","SLVON","USOON","COPXON")]
        print("Five names", size, len(set.intersection(*sets)))
m.close()
```
