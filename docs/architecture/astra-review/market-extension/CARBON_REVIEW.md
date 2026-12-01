# Gemini Carbon review and implementation

Both reviews raised testable claims about the same research history. We reproduced the 512-day control at 9.68% with 182 fills, then ran seven arms on that path and each of 25 calendar windows. Each account starts with 1,000 USDT. The 25 windows overlap. Historical returns include modeled fees and use daily open execution. They do not include observed bid/ask spread on each daily fill.

## Portfolio economics

| Arm | Continuous return | Drawdown | Fills | Windows beating incumbent | Median window difference |
|---|---:|---:|---:|---:|---:|
| Incumbent | 9.68% | 11.31% | 182 | — | — |
| Actual holdings and 16 bp optimizer fee | 8.00% | 11.60% | 156 | 10 | −0.07 pp |
| Same, immediate rebalance | 9.67% | 11.28% | 472 | 17 | +0.11 pp |
| Actual holdings and pairwise risk | 13.78% | 11.39% | 156 | 15 | +0.18 pp |
| Same, with inactive S5 omitted from forecast | 13.91% | 11.60% | 153 | 14 | +0.16 pp |
| Pairwise risk, re-solve without XAUT | 4.29% | 15.25% | 144 | 10 | −0.38 pp |
| Incumbent plus revised breadth defense | 11.59% | 10.66% | 192 | 18 | +0.31 pp |

The strongest change to the optimizer was its estimate of risk. The challenger takes each symbol’s latest 60 available returns, estimates correlations on pairwise overlaps of at least ten observations, shrinks correlations toward zero, repairs the matrix to positive semidefinite, then restores the individual marginal variances. An asset with fewer than two returns inherits the largest observed variance, with a 1% daily volatility minimum for that fallback. Unknown correlations still become zero, so sparse names can overstate diversification. The estimate also inherits the existing return builder’s handling of gaps. Test a calendar-gap filter and explicit new-listing eligibility before expanding the universe.

The original covariance implementation really can replace the entire book with a low diagonal floor on one sparse series. Its pooled diagonal shrinkage also changes the risk assigned to gold and crypto. The claimed sixfold distortion depends on the input dates. Closed-loop feedback alone did worse. Dropping inactive S5 added only 0.13 points to the 512-day risk challenger and reduced window wins. Removing gold in the solve erased 9.49 points versus the comparable pairwise arm. This supports the concentration finding. Removing both friction layers is not justified by the results. The immediate arm retains optimizer friction and charged actual ledger fees.

Use the paper service option `include_closed_loop_risk=True` to run the revised covariance with pre-trade drifted holdings and the configured ledger fee. This preserves the incumbent for paired measurement. [182 replay receipts](carbon_benchmark.csv) · [Runner](carbon_benchmark.py)

## Defensive allocation

The opt-in conditional gold arm now accepts ten valid crypto histories, divides breadth by the number observed, trims crypto independently of gold strength, and limits proposed XAUT weight to 30% on defensive dates. The cap applies to proposals; price drift, minimum size, eligibility and the existing execution band can leave realized exposure above a proposed target. This is not a custody-level issuer limit.

A separate four-arm experiment on seven disjoint periods tested a 25% crypto trim on weak breadth or a loss greater than 4% from the latest ten prior account marks, then optional single- or split-issuer metals from remaining headroom. XAUT and PAXG each require their own positive momentum to receive their share. Total proposed metals are capped at 30%. October improved from −9.18% to −7.92% with cash trimming, or −8.20% with split metals. July–September 2025 fell from +12.75% to +10.21% with cash trimming. Protection gives up upside. PAXG adds another issuer exposed to gold. [28 paired results](carbon_metals.csv) · [Runner](carbon_metals.py)

## Trading and data claims

* Waiting for a spread below 20 bp was testable on only one of six November slow-book intents at recorded ticket size. It improved the observed sell price by 50.28 bp after about 106 minutes. The other five had no qualifying sized top in the four-hour window. The passive branch required enough identified aggressor volume strictly through the resting price within an hour and otherwise used the next sized quote. Its only evaluable intent fell back to taker. This cannot establish maker profitability, queue position or an average routing benefit. [Intent-level receipts](carbon_spread_wait.csv) · [Runner](carbon_timing.py)
* On low-breadth dates, the strongest trend leader beat the median crypto peer by 1.80 points on average over seven days when dispersion exceeded its trailing upper quartile. Its **absolute** mean was only +0.11% over 91 overlapping observations, below 32 bp of modeled round-trip fees. Retain dispersion as a ranking feature. A lower risk penalty or extra capital has not been justified. This experiment did not impose a BTC-correlation filter. [Daily observations](carbon_leaders.csv)
* The proposed historical 25–30-name spread-filtered universe and symbol-specific spread penalties need point-in-time quotes. The BTC Wallex top archive starts October 30, 2026. Applying November medians to the earlier replay would leak future information. Archive monthly membership and quote coverage prospectively. The asymmetric rules should then be compared against the measured increase-only challenger with identical membership.
* Adapter support for pools and tokenized ETFs does not establish dated executable prices, earned carry, redemption latency or capacity. No SPYON/AGGON instrument rows were found in this market database inventory. The suggested 55.8 bp round trip amortizes to roughly **1.09 bp/day** over 51 days, before financing or custody costs. Treat carry and the four-asset portfolio as unverified.
* Tehran-local weekend basis needs timestamp-matched executable quotes, closures, holidays and independent weekends. Weekend reopening and mean reversion remain hypotheses. A multi-venue adviser also needs timestamped L2, inventory denomination, prefunded balances and observed failed-leg costs. The earlier FX results apply to the measured small intents. Neither claim supports taking an external action.

## Engineering disposition

* Forward-journal candle fallback can value inventory. Only fresh venue observations can now generate a modeled fill. The scorer rejects future quote timestamps and computes cohort metadata after digest filtering. Its fill model still uses observed mids and may select the alternative venue; venue bid/ask execution and custody attribution remain open.
* Hourly raw-stream finalization can retry a failed manifest write after closing the compressed file. Daemon shutdown calls FIFO pending-write flush before closing the segment and releases journals through cleanup. Persistent storage failure can still prevent draining.
* A Dykstra halfspace projection may legally have negative intermediate values. The final box projection did not ensure all group caps. A final nonnegative reduction enforces any remaining cap; reductions preserve the budget and earlier upper caps. This restores feasibility without certifying optimality under early termination.
* The Rust reservation check really does block new reservations on the same account/asset when the balance differs from an outstanding anchor. This does not freeze unrelated account/assets. Removing that check requires evidence linking actual venue debits to a particular outstanding hold so available balance cannot be counted twice. Custody behavior was left intact.
* Dust observations remain different from executable exits. Venue dust conversion would require supported rules, fees and balance reconciliation. The earlier residual-exit experiment had zero median improvement. Continue counting residual units in NAV and distinguish target exits from fills in the research records.

The main remaining evidence gaps are prospective evaluation, actual venue costs, portfolio-level issuer enforcement after execution, non-crypto history and executable cross-venue depth. A full frozen rerun on independent future data is still required for promotion.

## Follow-up

[Combined-arm tests, rare-signal funnels and corrected cost attribution](V2_REVIEW.md)
