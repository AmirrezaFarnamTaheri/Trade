# How the engine trades, when it stays out, and what survived further testing

At ea90c98 the strongest case for changing the engine is in execution quality and explaining portfolio decisions. More frequent signals produced ample opportunities but poor net returns. For the promoted slow portfolio, the most promising small policy changes were allowing modest first entries and selectively blocking additions after failed moves. Each has a measurable trade-off and can be tested independently.

The [raw-data and market-state experiments](ITERATIONS.md) extend the decision review through three additional questions. Can stored trades be traced to their source? Which parts of a crypto/gold allocation generated the return? Could a selector have chosen a profitable policy using only preceding observations?

## What ran

The continuous S1+S5 replay starts with 1,000 USDT on 1 July 2025 and ends on 24 November 2026. All 512 daily decisions for each of the 13 engine instruments are in the trace, including days with zero trades. Historical warm-up precedes the account start. The independent veto experiment restarts the account each quarter. The daily cross-market study screens 234 listed USDT instruments and evaluates 45–108 eligible instruments per day. The expanded minute studies select 32 markets per denomination using activity from 2–8 November, then score 9–25 November. The book studies use timestamped updates, displayed size and distinct entry/exit quotes. No venue orders were sent.

[All instrument decisions, optimizer inputs and subsequent returns](decision_trace.csv) · [Daily account](decision_days.csv) · [All positions](positions.csv) · [Policy comparisons](lifecycle_trials.csv) · [Prior five-quarter and subperiod evidence](../windows/RESULTS.md)

## Decision path

1. **Form a forecast.** S1 combines volatility-normalized 8/32, 16/64 and 32/128 exponential moving-average crossovers after 128 bars of warm-up. S5 can supply an additional defensive forecast for gold when crypto breadth is below 35% and gold’s own trend is acceptable. The slow portfolio averages the available forecasts. The BTC-relative S2 forecast computed elsewhere is outside this allocation.
2. **Select exposure.** The optimizer converts the signal and volatility into a 20-day expected return using an assumed information coefficient of 0.08. It applies aligned covariance from up to 60 daily returns, 25% shrinkage, risk aversion, trading costs, a 30% target limit per name and 5% cash buffer. The prior weight supplied to this optimization is yesterday’s *target*. The next stage compares today’s target to the account’s actual price-drifted weight. A missed fill or persistent band difference can therefore affect these two stages differently. The optimizer uses 13 bp linear cost while the paper ledger charges 16 bp per leg. Unify both cost sources and feed the optimizer actual holdings in a paired test.
3. **Decide whether to act.** The band normally suppresses target changes below 3.2 percentage points. An allocation to zero bypasses the band. The ledger separately requires a tradable symbol and at least 5 USDT notional. A position opens on the first buy, grows on subsequent buys, shrinks on partial sells, and closes when the held units reach zero. The ledger sells first, applies received-asset fees and scales buys to cash. Entry uses the next available scheduled open when eligible. Early exits between daily decisions, intrabar stops and fixed take-profits are absent from this specific policy.
4. **Understand authority.** The promoted simulation calls the spot-only gate at 1× with shorting disabled. No negative inventory, borrowed capital or short entries occurred. Champion V2 separately evaluates two-hour ignition on two phases. Its research trigger requires at least 80 bars, breadth of at least 45%, a return z-score of at least 3, volume of at least 2.5 times its prior median and a close above the prior 72-bar high. It ranks qualified triggers by predicted path P&L and can record leverage sizing or margin eligibility. Its blended target is capped at 95% gross. Historical 2× long/short simulations are separate research paths. A margin-eligible record alone cannot establish borrowing or a native venue order.

The 19 V1 and 35 V2 local champion journal records inspected all showed zero daily breadth, zero positive slow weights, zero ignition triggers and zero positive blended weights. V2 had zero margin-eligible triggers. The latest records reported DISARMED. These journals support the observed decision to stay in cash during those slots. They cannot establish every historical native order or current service identity. Three V1 records and six V2 records flagged engine drift. Preserve model and policy identities when comparing them with the replay.

Sources include [slow forecasts](../../../../gym-core/src/gym/domain/strategy_sleeves.py), [optimization](../../../../gym-core/src/gym/services/experiments/admm_helpers.py), [promoted replay](../../../../gym-core/src/gym/services/promoted_portfolio.py), [decimal spot ledger](../../../../gym-core/src/gym/domain/paper_ledger.py) and [champion V2](../../../../gym-core/src/gym/services/experiments/champion_v2_journal.py).

## Trade frequency and position outcomes

| Period | Days | Days with fills | Fills | Mean invested | Continuous account return |
|---|---:|---:|---:|---:|---:|
| 2025 Q3 | 92 | 48 | 77 | 73.7% | +12.75% |
| 2025 Q4 | 92 | 18 | 19 | 41.5% | +2.40% |
| 2026 Q1 | 90 | 16 | 16 | 32.9% | −0.30% |
| 2026 Q2 | 91 | 21 | 22 | 24.0% | −0.94% |
| 2026 Q3 | 92 | 20 | 21 | 21.4% | +6.07% |
| 2026 Q4 through Nov 24 | 55 | 20 | 27 | 25.1% | −9.32% |

The engine filled on 143 of 512 days, with a longest quiet stretch of 61 days. Its 182 fills comprised **20 entries, 60 additions, 83 trims and 19 complete exits**. Eight of 19 closed episodes made money. Closed positions lasted a median 51 calendar days, or 46 days at a weight of at least 0.5%. The one remaining position was LINK dust. NAV finished at 1,096.77 USDT with 13.59 paid in fees, 8,493.84 in traded notional and 11.31% maximum daily-mark drawdown. The sum of closed and marked-open episode P&L reconciles to the account gain.

XAUT supplied 94.99 USDT of the total 96.77 USDT gain. BNB and ETH each contributed a winning episode near 48 USDT. The worst episode was AAVE, down 39.66 USDT from 4 October to 4 November 2026. Removing XAUT at execution and leaving its intended allocation in cash cut return to +1.25% and widened drawdown to 15.95%. Validate with a second independently priced gold instrument, issuer concentration checks, and an optimizer rerun with gold excluded. This ablation leaves the original covariance and targets in place.

## Every action and abstention

Subsequent returns below are unweighted gross instrument moves at the next seven daily opens. Repeated observations overlap. The return on an ignored asset is a timing diagnostic, and cannot be added to account P&L.

| Decision | Symbol-days | Mean next 7 days | Median | Interpretation |
|---|---:|---:|---:|---|
| Flat, zero target | 3,985 | −0.58% | −1.06% | 3,002 had nonpositive forecasts. For the other 983, risk and cost left nonpositive marginal utility for buying. The solver reported convergence on all 512 dates. |
| Hold inside band | 1,161 | +0.02% | +0.05% | Little average subsequent direction. Weight stability saved transactions. |
| Minimum size or rounding | 1,062 | −0.79% | −0.44% | 1,027 were residual positions with a zero raw target. On 76 days the account held inventory worth less than 0.5% of NAV in total. Separate economically closed from legally held units. |
| Positive first target blocked by band | 258 | +0.81% | −0.46% | A minority of large winners drove the positive mean. Smaller initial sizing merits a bounded trial. |
| Trim | 83 | −1.71% | −1.95% | Reductions frequently preceded falling prices. |
| Add | 60 | −0.97% | −1.54% | Adds often looked early at seven days. Banning all adds cost 6.10 percentage points of full-account return. |
| Enter | 20 | +0.74% | −0.30% | Few independent entries. Long-horizon gains depend on a small set of winners. |
| Exit | 19 | −4.67% | −4.17% | Full exits preceded declines in 15 of the 19 cases. A single delayed exit policy improved total return by only 0.50 points. |
| Ineligible, no fill | 8 | +2.67% | +1.39% | Small denominator. A positive later price cannot make a missing executable input tradable. |

On 17 August 2026 AAVE had a negative forecast of −45.44 bp and a zero target. It rose 58.58% in the following week. The same rule excluded ETH on 30 January 2026 at a forecast of −72.32 bp before a 35.23% weekly fall. On 29 September AAVE had a positive 2.27% target that the entry band suppressed before a 24.89% rally. This third case isolates an execution-policy choice that can be changed without reversing a bearish forecast.

Peak observed gross exposure reached 96.44%, and the largest single weight reached 32.63%. Daily post-rebalance weights exceeded the nominal 30% single-name level on 82 days and 95% gross on eight. Targets, price drift and the minimum fill can diverge. Show both requested and achieved limits, distinguish soft targets from hard constraints, and record the unresolved notional. A strict 30% target pass cut drawdown by only 0.08 points in this replay.

## Causal policy changes on the same account

All arms below reuse the slow forecasts and decimal ledger. Only the specified execution rule changes. These are replay experiments chosen after seeing the baseline.

| Policy | Net return | Max drawdown | Fills | Fees in USDT |
|---|---:|---:|---:|---:|
| Current | +9.68% | 11.31% | 182 | 13.59 |
| Allow first entry from 1% target | +10.29% | 11.37% | 185 | 13.34 |
| Allow increases from 1 percentage point | +11.24% | 11.37% | 293 | 15.25 |
| Block all adds | +3.58% | 5.41% | 59 | 4.00 |
| Delay first zero-target exit by one decision | +10.18% | 11.25% | 179 | 13.59 |
| Hard 30% target cap after band | +9.51% | 11.23% | 194 | 13.57 |
| Leave gold allocation in cash | +1.25% | 15.95% | 152 | 10.61 |
| Remove band, retain 95% target cap | +12.16% | 11.09% | 605 | 17.10 |

The least disruptive challenger is the smaller first entry. Removing the band delivered the highest return but required 423 extra fills and assumed opening-price liquidity. The blocked-add arm is a credible lower-risk control. Use shadow orders to compare realized shortfall, cash usage and returns on identical opportunities. Test an exit delay only against actual bid-side exits and include gap losses.

## Wider-market patterns

The daily scan covered 89,225 stored candle rows. Of 234 listed instruments, 186 had usable daily bars. There were 27,291 zero-volume rows and two invalid rows. The stored fetch date for 89,103 rows was later than the following calendar date. This records backfill or refresh timing. It leaves the exact historical input vintage unverified. Preserve first-seen versions and listing histories before promoting a retrospective winner. Positive volume and 31 complete bars were prerequisites, including 24 active days.

The breakout, washout rebound and quiet momentum leader signals together fired on 477 of 512 decision days. With up to five picks, a three-day holding period, three cash sleeves and 16 bp per side, the union portfolio lost 82.8%. Its same-date volatility-matched peers lost 74.6%. Raising the cost assumption from 16 to 40 bp per side took the signal portfolio to −92.0%. A one-day entry delay still lost 76.3%. These portfolios deploy a much larger share of available capital when active than the slow strategy. The peer control addresses some of that exposure difference. Exact exit gaps, missing paired outcomes, tick size, spread and market impact can worsen realized economics.

Failed breakouts and washouts underperformed peers over three days by 155 and 118 bp respectively. Exploratory calendar-week resampling intervals excluded zero for those two comparisons, before correction for testing multiple signals and horizons. As a *long-entry veto*, blocking increases for three sessions after either signal improved five of six quarterly reset outcomes and tied in one. It clipped only 18 increases across the entire experiment. A same-count random-name placebo did worse in two quarters and tied the baseline in four. Use the veto as an annotation until a prospective study accumulates independent episodes. [Event outcomes](events.csv) · [Continuous three-sleeve portfolios](portfolio_quarters.csv) · [Veto and placebo](engine_veto.csv)

Weekly rotation provided a lower-turnover control. With a 50% target invested, Monday rotation into the three least volatile names returned −1.2% versus −19.8% for the equal basket. Thursday returned −4.8% versus −19.5%. Monday momentum and BTC-residual momentum returned −20.5% and −24.1%. A breadth-controlled basket returned −7.6% and −5.0% on the two schedules. Test low volatility as a risk-budget input with a gold-excluded comparison, stable exposure and actual costs. [All 28 rotation arms](rotation.csv)

## Lower timeframes, low-correlation spans and high-frequency decisions

Morning selection used the median of available 15-minute returns in four active TMN reference markets. It required at least 30 observed morning intervals, at least 15 overlapping intervals per pair and absolute correlation below 0.35 to every previously accepted morning. Selection used chronological order before scoring the afternoon. November 14, 18 and 23 qualified. Pairwise morning correlations were −0.07, +0.22 and +0.01. The corresponding afternoon correlations were +0.16, +0.02 and +0.15. These describe the shapes of the reference-market paths. They do not establish independent regimes or independent trades. An initial USDT-only selector lacked sufficient morning coverage, prompting the change to TMN references. Results also include all eligible dates to expose selection effects. [Span decisions](intraday_spans.csv) · [Pairwise correlations](intraday_correlations.csv)

| Experiment | Observed result | Engine application |
|---|---|---|
| Quote-side high-frequency test | Evaluating every five seconds on two 30-minute blocks in each selected afternoon/evening produced 17,280 scheduled decisions and 7,862 fresh states. For a 15-second hold, top-depth imbalance lost 79.04 bp net on 374 matched pairs. Aggressive buying lost 43.25 bp on 24 pairs despite a +1.62 bp midpoint move. | Measure spread, quote age and fillable size before using flow to justify a trade. Dense samples overlap and can reuse quotes. No queue position, maker fill or sustained order throughput was measured. |
| Joint depth and aggressive buying | At 15 seconds eight dense matched pairs averaged +2.87 bp midpoint and −56.94 bp net. They beat controls by 4.74 bp. The rare union lost 59.94 bp on 15 pairs and beat controls by 4.76 bp. | Test as a short-lived execution-timing feature on preexisting orders. Count distinct impulses and track unresolved exits. |
| 60-second and five-minute quote replays | Eight markets, 220,992 quote updates and 6,571 trades. All ten signal/horizon comparisons lost net and trailed controls on average. Wide-spread five-minute observations lost 89.91 bp versus 45.61 bp for narrow spreads. None of the 2,558 observable wide-spread round trips supported 1,000 USDT at both displayed best levels. | Fit a size-specific cost and feasibility model with a minimum expected benefit. Publish coverage by market, hour and size. |
| Minute candles in an expanded universe | Choose the top 32 active markets per quote currency from the preceding week. At five minutes the 32-USDT set had 144 matched observations among 1,497 ready decisions and averaged −28.6 bp after fees. The 32-TMN set had 2,116 of 6,710 and averaged −36.0 bp. The controls compare at the same minute and denomination. | Treat missing next opens as unknown. Preserve observed volume and separate flat prices from unavailable quotes. Give TMN signals an FX-adjusted benchmark. |
| Apparent short-term winners | TMN washouts at 30 minutes gained 18.93 bp after fees in 18 observations but trailed same-time peers by 15.15 bp. A 30-minute TMN drop/rebound gained 17.97 bp in 417 observations and trailed peers by 6.93 bp. Expanded USDT 15-minute momentum gained 3.24 bp in 20 observations and lagged peers by 2.36 bp. Candle fees omit spread. | Require lift over the market move, bid/ask replication, distinct independent episodes and untouched dates. A larger token list improved sample support more than predictive power. |

The minute-candle experiments use prior price/volume, next-minute open and exact future opens at 1, 5, 15 and 30 minutes. Signal and control events overlap. The subminute replay waits at least two seconds before its observed entry quote, crosses the ask and bid and charges 16 bp per side. The one-minute decision grid covers all sampled days, and the five-second grid tests the three selected spans. These are historical taker simulations. Actual order acknowledgments, latency distribution, deeper queues, cancellation priority, funding and settlement were unavailable.

[Five-, 15- and 30-second results](seconds.json) · [Minute horizon results](intraday_metrics.csv) · [32 USDT markets](expanded_USDT_universe.csv) · [USDT results](expanded_USDT_metrics.csv) · [32 TMN markets](expanded_TMN_universe.csv) · [TMN results](expanded_TMN_metrics.csv) · [Detailed book and trade-flow study](flow/REPORT.md)

## Routing and research priorities

### Existing short and long research signals

The additional detector replay used the repository's N1 pullback-rejection short, N4 compressed-breakdown short and upward ignition functions. It supplied the daily breadth and S1 known at decision time, reconstructed 30-minute bars from stored minute candles and tested native hourly candles separately. Entry required the next open on schedule. Each trigger has 1-, 3- and 6-bar outcomes, expected stop distance, favorable/adverse excursion, volume and clock completeness, same-time eligible peer count and a missing-path indicator. The short returns use fully collateralized signed notional as an analytical scenario. Wallex price history and a research margin-eligibility list do not establish that the asset could be borrowed there.

| Three-bar hold | Observed / triggered | Mean net bp | Lift over eligible peers bp | Mean adverse / favorable excursion bp |
|---|---:|---:|---:|---:|
| 30-minute pullback short | 266 / 363 | −20.29 | −24.25 | −49.62 / +54.72 |
| 30-minute compressed-breakdown short | 16 / 19 | −6.97 | −21.95 | −41.64 / +68.25 |
| 30-minute ignition long | 3 / 3 | −188.09 | −32.03 | −227.67 / +104.42 |
| Hourly pullback short | 3,394 / 3,396 | −31.71 | −10.03 | −90.92 / +94.70 |
| Hourly compressed-breakdown short | 298 / 298 | −22.55 | −10.34 | −112.12 / +127.09 |
| Hourly ignition long | 702 / 702 | −29.83 | +0.57 | −109.65 / +114.38 |

The hourly pullback funnel rejected 67,446 symbol-hours on breadth, 18,775 on daily trend, 35,485 on bar eligibility and 66 on a gap before the next open. Another 34,388 passed the earlier checks but failed the price/volume pattern. These are mutually exclusive first reasons among rows with daily context and a subsequent stored bar. The 30-minute resampler can mark a bucket entry-eligible with just 18 records. The source separately exposes clock completeness and nonzero volume. Persist those fields through admission. A 90-minute pullback study lost 97 of 363 triggered outcomes to an incomplete scheduled path.

For three-hour holds, omitting any one market left the mean net returns negative for all three detectors. Nonoverlapping same-symbol entries averaged −36.1 bp for N1, −23.5 bp for N4 and −26.3 bp for ignition. The gross one-way fee allowance averaged about 0.7, 5.7 and 0.4 bp respectively. The modeled 16 bp fee already exceeds each allowance before charging spread or borrow. Dates with many triggers sometimes behaved differently from quiet dates. Equal-day bootstrap intervals describe this sample and do not correct for serial dependence or multiple trials. [Rejection funnel](detector_funnel.csv) · [Event details](detector_events.csv) · [All horizons](detector_metrics.csv) · [Tail, day and market sensitivity](detector_robustness.csv)

### Can a realizable schedule capture the signal?

An additional simulation allowed one position at a time, limited each to 25% of account value and ranked simultaneous candidates by detector score. It evaluated three-hour exits, six-hour exits and an adverse stop followed by the next observable hourly open. A missing exit leaves the position outstanding. The baseline assumes 16 bp per side and zero borrowing charge. The stress uses 40 bp per side plus 10 bp per day on open short notional. Cash earns zero. This schedule creates 18 account paths from the same candidate stream. Position limits prevent counting simultaneous market-wide alerts as independently fundable trades.

| Hourly family | Three-hour exit | Six-hour exit | Six-hour with stop | Stressed three-hour exit |
|---|---:|---:|---:|---:|
| Pullback short | −57.69% | −30.64% | −34.70% | −84.37% |
| Compressed-breakdown short | −7.61% | −11.20% | −11.38% | −23.10% |
| Ignition long | −22.39% | −24.41% | −18.94% | −49.65% |

The three-hour pullback arm entered 807 positions. It skipped 1,888 candidates while occupied and 693 that lost the simultaneous ranking. Another eight fell within the terminal cutoff. Longer holds reduced churn materially but the account still lost money. Stops reduced losses for ignition and worsened them for both short families relative to the six-hour time exit. Store the reason a candidate lost its slot and its subsequent markout. Use this to evaluate scheduling separately from detection. Keep borrowing, collateral, liquidation and venue settlement as explicit requirements for any future margin simulation. [Account outcomes and skipped decisions](short_book.csv) · [Position-level cash flows](short_book_lots.csv)

### Experiment metadata and reproduction

The machine-readable manifest covers thirteen experiment families. It includes the source revision, runtime, dates, instruments, decision frequency or holding horizon, modeled fees, controls, script hashes, output hashes, CSV column names and row counts. Daily event records identify the signal and matched asset, decision context, activity, prices and missing outcomes. Robustness output includes tail percentiles, win frequency, day-balanced means, leave-one-market-out ranges and nonoverlapping observations. Each input vintage is bounded by its original collection method. Separate read-only runs used separate SQLite snapshots. The manifest fingerprints the output and scripts, and the source digests available for particular families. [Experiment manifest](experiments.json) · [Daily paired event records](daily_event_details.csv)

Run detectors.py after optimizer_trace.py, short_book.py after detectors.py, and evidence_index.py last to rebuild the manifest. Hourly short-book P&L excludes queue effects, impact and actual margin calls. Its marked drawdowns are hourly, and the stop policy cannot promise intrabar liquidation at the threshold. The signed event returns and independent portfolio trials answer different questions.

### Engine adoption

The hourly FX study tested 13 assets with both TMN and USDT listings. The average 7.97 bp modeled saving from routing a preselected buy through USDT at a 50 bp local premium turned into a 13.03 bp disadvantage after another hour's delay. In a separate book-based test of 10-USDT equivalent buys, 248 of 284 suggested switches could be compared on later asks. They saved 12.83 log bp on average, or 1.99 bp across all 1,601 comparable intents. At 100 USDT, 31 of 85 proposed switches remained unresolved. Build a shadow route adviser using both executable legs, time, displayed quantity and currency balances. Include incomplete second legs in the decision economics. [FX evidence and route controls](fx/REPORT.md)

| Order | Change | Acceptance evidence |
|---|---|---|
| 1 | Emit a decision trace in the engine. Include readiness, source age, forecast, marginal risk and costs, actual and intended prior weights, band result, legal minimum, current dust, requested order and observed result. | Every scheduled symbol resolves to a state, including absent markets and data gaps. Aggregate by cause, then reconcile fills, fees and NAV to the same account. Preserve unknown reasons in legacy journals. |
| 2 | Split entry and add bands, and make hard limits explicit. | Compare the current policy, 1% first-entry arm and no-add risk control on identical prospective inputs. Price changes at the observed side and available size. Track timing regret, drawdown and turnover together. |
| 3 | Separate a meaningful economic exit from residual legal inventory. | A zero-target holding below venue minimum shows remaining units, valuation, last executable exit and why a sale failed. Track time economically invested separately from the lifetime of dust. |
| 4 | Make capacity and routing common services for all paper arms. | Reject unfillable size before counting a completed trade. Log thin quotes and unresolved exits. Test preselected TMN buys using release-time FX inventory and both legs. |
| 5 | Register a limited set of research challengers. | Freeze a failed-break/washout veto, low-volatility sizing control and smaller first-entry band. Evaluate on new episodes with per-venue cost stress, gold exclusion, delistings, cash and peer controls. Keep all attempted variants in the trial family. |

The report covers every scheduled instrument decision of the named promoted portfolio and the available champion journal records. Other research strategies and native venue orders have different lifecycles. The present data cannot reconstruct unlogged production decisions, independent submillisecond events or the fill probability of passive orders. Reproduction uses the scripts beside this report and the local database. Expanded intraday runs call intraday.main("USDT", True) and intraday.main("TMN", True) after the base run. Run lifecycle.py before optimizer_trace.py, and intraday.py before seconds.py. The analysis changes research artifacts only.
