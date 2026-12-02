# From feed records to conditional portfolio decisions

The evidence favors a modest first-entry change and a shadow execution-cost adviser. The new allocation studies found profitable historical combinations, but their returns depended on the decision schedule, fee assumption and gold exposure. No threshold in these experiments has prospective qualification.

## 1. Trace the data behind the signal

We selected the first five stored trades by availability on each of three low-correlation span dates in four markets, BTC, ETH, XRP and SOL against USDT. All 60 raw references resolved and their payload hashes matched. Symbol, price, quantity and event time agreed on all 55 WebSocket observations and on all five records from REST trade batches. Of the 60 event-time minutes sampled with repetition, 46 observations had a corresponding stored minute candle. Each available candle covered the sampled price and had sufficient total volume to contain that trade. Fourteen observations lacked a matching candle. Multiple observations can reference the same minute, and two prints can share a REST batch. This audit measures lineage on a deliberately small sample.

The median event-to-availability lag was 3.78 seconds, the 95th percentile was 494 seconds and the maximum was 1,100 seconds. The WebSocket subset had a median of 3.69 seconds, versus 494 seconds for REST. The maximum exceeds a 15-minute holding period. Feature windows for high-frequency decisions must use the time the engine could observe each message. Preserve the exchange time separately for candle reconciliation. Treat matching REST batch records as evidence of field membership, with multiplicity and duplicate-identity questions tracked independently. [Raw-to-processed evidence](raw_lineage.csv)

## 2. Ask which market state justifies committing cash

The preceding short-horizon tests found substantial trading costs and concentration in market-wide moves. The daily lifecycle audit found that XAUT contributed 94.99 USDT to a 96.77 USDT account gain. We tested eleven allocation rules at daily, weekly and 14-day intervals, each at 16 and 40 bp per side. The 66 runs share the same 512 daily opens, 13 assets and one continuously funded ledger per arm. The experiment records intended crypto/gold weights, selected names, breadth, fees, fill count and the returns of every 3-day, 7-day, 14-day, monthly and quarterly block.

One rule considers crypto when at least 65% of the 12 crypto assets have positive trailing 21-day returns. Once invested it stays in that state while breadth is at least 40%. It allocates half the account equally to the three least volatile crypto assets using 41 prior daily log returns. In the defensive state it allocates half to XAUT only if XAUT's own 21-day return is positive. The rest stays in USDT. Decisions use closes available before the modeled open.

| Experiment at 16 bp per side | Daily decisions | Weekly | Every 14 days |
|---|---:|---:|---:|
| Low-volatility crypto in strong breadth, otherwise rising gold or cash | +12.20% | +3.65% | +6.82% |
| Same crypto decisions, defensive allocation stays in cash | +4.81% | −0.93% | +8.52% |
| Only the conditional gold allocation | +7.04% | +4.63% | −1.57% |
| Always allocate half to the three least volatile crypto assets | −11.74% | −12.11% | −5.77% |
| Always allocate half to gold | +6.09% | +6.16% | +6.31% |

The component tests changed the interpretation. At weekly frequency the conditional gold sleeve alone outperformed the combined policy. At 14 days the crypto sleeve alone outperformed it. At daily frequency both sleeves contributed, but the combined result fell from +12.20% to +1.96% when fees rose to 40 bp. Daily max drawdown was 14.12%, compared with 11.31% for the existing promoted reference over the same dates. The half-gold control remained positive under both fees at all three frequencies.

The weekly combined policy returned +8.19%, −0.9%, −8.05%, +5.5%, +1.5% and −1.8% in the six calendar quarters, the last ending 24 November. Across complete short blocks it gained in 63/170 three-day blocks, 31/73 weekly blocks and 15/36 two-week blocks. Median return was zero at all three horizons. The worst three-day block lost 6.77%. A separate weak-market rebound probe targeting 15% crypto after five-day breadth exceeded 75% lost 16.01% on weekly decisions. Broad rebounds alone did not reliably justify re-entry at the scheduled open. [All 66 trials](regime_results.csv) · [Every allocation decision](regime_decisions.csv) · [All window returns](regime_windows.csv)

## 3. Test whether recent evidence could choose the policy

Four weekly paper accounts supply prior observations for half-gold, half-crypto, breadth/cash and the conditional low-volatility policy. The selector looks only at marks through the preceding day, ranks each on trailing return minus maximum drawdown, and elects cash if every score is nonpositive. Underlying assets are traded in one ledger and switches incur fees. Every selector, fixed control and equal blend starts with 1,000 USDT on 4 November 2025 after a common 126-day warm-up and ends 24 November 2026.

| Past marks | Select every | Net return | Max drawdown |
|---|---|---:|---:|
| 63 | 7 days | +3.68% | 13.09% |
| 63 | 28 days | −0.32% | 9.60% |
| 126 | 7 days | −0.42% | 15.55% |
| 126 | 28 days | −8.37% | 23.34% |

Over these same dates fixed conditional low volatility returned +0.58%, fixed half-gold −3.65%, and the equal blend −9.10%. The 63-day weekly selector gained 5.87% in 2026 Q3 and lost 5.86% in the following partial quarter. Only one of four selector configurations earned a positive return. The chronology protects the score calculation against future marks. The design was motivated by earlier results on this history, so the sample remains exploratory. [Every selection and competing score](rolling_choices.csv) · [Matched account results](rolling_policy.csv)

## Adoption decisions

* **Implement provenance and timing diagnostics.** Persist event and arrival timestamps, raw identity, feature availability, indicator readiness and trade-size feasibility. When a minute candle is absent, report which inputs still support a decision. This directly addresses data actually missing from the tests.
* **Shadow the smaller first-entry band and cost-aware routing.** Track the additional fills, their observed price and exit liquidity beside the incumbent. For a two-leg route, keep the unresolved conversion and currency exposure in the comparison.
* **Keep the conditional risk rule as a challenger.** Record crypto and gold contributions separately. Compare each new observation to the fixed half-gold control and the incumbent. Require the improvement to survive realistic costs and schedule variation before attributing it to regime detection.
* **Avoid selecting strategy parameters from a single winning schedule.** Retain all four selector outcomes, the rejected rebound probe and the losing short/fast variants in the experiment ledger. New dates, independent markets and actual bid/ask observations have higher information value than trying nearby thresholds on these same windows.

## 4. Reconsider blocked entries and completed exits against same-day alternatives

Across all 258 blocked first-entry observations, the mean seven-day return relative to the median of other eligible instruments was +0.98 percentage points. Removing each market in turn left this edge between +0.41 and +1.19 points. Entering one day later and keeping the same exit date reduced it to +0.83 points. Conversely, full exits preceded absolute declines yet those sold assets beat same-day peers by 2.25 points over seven days. The evidence supports examining cash protection and relative asset ranking separately. [All 54 timing comparisons](decision_counterfactuals.csv)

A second experiment allocated one quarter of a separate 1,000-USDT account to one candidate at a time. It reserved the slot until the scheduled exit, chose the highest original target among simultaneous candidates, and compared each schedule with 50 seeded random eligible alternatives. It tested blocked first entries, executed first entries, additions and buying back full exits across three horizons, two entry delays and two fee levels. All selected trades had both required marks. The final incomplete horizon was excluded. The 25% stake intentionally magnifies signal economics and is materially larger than the suppressed first targets.

For blocked entries, the immediate seven-day strategy earned 6.06% across 29 trades versus a median +0.35% for controls. It beat 39/50 controls and had two profitable entry quarters. Removing the best quarter's booked P&L left a loss of 31.89 USDT. Waiting one day earned 7.53% over the remaining six days, with a 7.39% drawdown measured at exits. The 14-day immediate strategy lost 1.74%. These replays use candle opens, omit observed spread and liquidity, and reuse the sample that motivated the hypothesis. The placebo counts are descriptive. Removing a quarter's P&L is an attribution diagnostic and does not simulate reinvestment. The standalone account does not establish incremental profit alongside the incumbent's other holdings. [All 48 account configurations](single_slot_counterfactuals.csv) · [Reproducible runner](single_slot.py)

## 5. Replay suppressed entries at their actual portfolio weights

The incumbent replay returned 9.68% with 182 fills on 1,000 USDT. We held archived daily optimizer targets, eligibility, initial capital and gross exposure cap fixed and recomputed the cost-aware band against each account's evolving holdings. A flat eligible asset could open below the incumbent 3.2% threshold when its target stayed above the experimental floor for the required consecutive observations. This isolates the entry decision given the saved targets. Feedback from changed holdings into future optimizer proposals remains untested.

At 16 bp per side, allowing targets of 2% to under 3.2% on their second consecutive qualifying observation returned 11.08%, with 189 fills and 11.14% maximum daily-mark drawdown. The incumbent drawdown was 11.31%. Immediate entry returned 10.78%, and waiting for a third observation returned 10.72%. The second-observation policy led the seven configurations at each tested fee. At 65 bp it returned 7.16% versus 5.91% for the incumbent. Fees are applied uniformly to fills. This stress omits time-varying spread, slippage and depth.

Five of six calendar periods improved at 16 bp. Differences in chronological order were +0.14, +0.47, +0.06, −0.03, +0.40 and +0.26 percentage points. The final period ends November 24. Its loss narrowed from 9.32% to 9.06%, so the exception did little to address the largest quarterly loss.

Only six observations triggered the selected exception. Disabling it for AAVE alone reduced return to 10.10%, removing about 70% of the 1.41-point full-period advantage. Disabling it for BCH reduced return to 10.68%. Disabling it for DOGE, TRX or XAUT individually improved the result. These are account reruns with holdings and subsequent fills recalculated. Their effects need not sum. The instrument results should not be used to choose an allowlist from the same sample.

For engine integration, shadow the second-observation rule at the existing daily rebalance point. Record first qualifying date, target streak, held weight, rejection reason, realized fill cost and paired incumbent/challenger NAV. Recompute future optimizer targets separately in both branches and evaluate new dates before changing the default. The six releases give little precision on instrument-specific effects.

[28 integrated replays](entry_confirmation.csv) · [168 quarterly observations](entry_confirmation_quarters.csv) · [13 instrument exclusions](entry_confirmation_exclusions.csv) · [Runner](confirmation.py)

## 6. Calendar-window replays and execution attribution

The [25-window study](calendar25/REPORT.md) compares 350 paper runs and traces every incumbent fill, including residual positions that repeatedly request an exit. [Individual reviews](calendar25/WINDOWS.md) give attribution, trading frequency, the worst day and interval extremes for each window.

## 7. External review by Gemini Carbon

[Implementation, paired optimizer experiments and disposition of both reviews](CARBON_REVIEW.md)
