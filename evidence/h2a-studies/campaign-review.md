# Wallex and Nobitex model review

**Decision — retain research baselines only.** Across 117 Nobitex and 16 Wallex markets, the replay scored 4,948 distinct market-clock-horizon combinations in 14,019 fold cells. The 687,856 primary observations per model include repeated and overlapping decisions.

![GRU loss curves and test results](campaign-results.png)

Focal GRU reached F1 0.2477 versus 0.1484 for BCE, while alerting on 32.06% versus 22.11% of decisions. Focal used one seed and BCE averaged three. A matched-seed and matched-alert-budget comparison is needed to isolate the loss effect. Tree Brier was 0.2276 versus 0.2315 for the training prior. Several models beat logistic regression after correction. None beat the prior or trees at adjusted p below 0.05. This finding concerns paired Brier tests only.

The [quarter-epoch check](campaign-steps.csv) evaluated the first two epochs at two learning rates using validation only. At 0.003 the earliest checkpoint won in all three folds. At 0.00075 best validation BCE was lower in folds one and three and higher in fold two. No weights were replaced.

The raw cost replay contains 20,447 scenarios. Of these, 2,203 lack barrier scores. The matched summaries use the other 18,244 scenarios across 12 policies and supported sizes of $25, $50, $100 and $250. Every policy had a negative stressed mean when weighting the six venue-fold summaries equally. No policy passed more than three of six under stress.

For the next independent evaluation, freeze the prior, trees and focal GRU research comparisons, predefine the alert budget and log every eligible decision including missing fills. Keep future dates separate from this historical selection process.

## Design

The historical study uses the existing eligibility inventory and three expanding walk-forward folds starting on days 180, 240 and 300. Each has 45 days for validation, 45 days for calibration and 60 days for test origins. Earlier partitions exclude labels ending on or beyond the next boundary, including the entry delay. Test labels can mature beyond the origin window where data allow. This creates dependence across folds for long horizons. The economic replay requires maturity inside the fold.

The development panel contains 129,241 examples. Direct training excludes 95 Nobitex transfer markets. Common references and counterpart data are shared, so the transfer group measures generalization to unseen target markets with correlated inputs. Features include 60 context values and six streams compressed into 12 time bins each. Return, absolute return, downside variation, validity and volume enter each stream. Daily sources leave unavailable intraday streams empty. The 1, 2, 4, 6, 12 and 24 hour clocks use a deterministic rotating decision per day. Short clocks therefore measure sampled phases. They do not establish full-frequency execution capacity.

The primary event is a gain above 1% in native quote from the next source observation. The seven horizons are 6, 12, 24, 72, 168, 336 and 720 hours where supported. The joint model also estimates a volatility-dependent hurdle, first upper touch of a symmetric volatility barrier and terminal and extreme returns. Expiry without a hit is negative. A missing path excludes the barrier label. Touches use observed closes. The barrier and dynamic targets have different event rates and cannot win a direct F1 comparison with the primary target.

## Interpretation

- [Architecture screen](campaign-architecture.csv) covers twelve configurations on first-fold validation. The mixer led with AP 0.494. GRU32 reached 0.460, GRU128 reached 0.444 and LSTM reached 0.440. The screen supports retaining the compact GRU as a research reference. It does not establish a general LSTM disadvantage.
- [Training trajectories](campaign-training.csv) cover 48 fits. BCE, hybrid and Tversky GRUs use three seeds each. Other recipes use one. The selected checkpoint was epoch one in 42 fits, epoch two in four and epoch three in two. Validation-based early stopping cannot prove optimization convergence.
- [Regime and feature diagnostics](campaign-regimes.csv) use the development cohort only. Venue 0 denotes Nobitex and 1 denotes Wallex. Across the six venue-fold summaries, the short price baseline had Brier 0.2275 versus 0.2449 for full logistic features. Dropping references raised mean F1 from 0.3005 to 0.3182. Filtered mixture states, state cutoffs and pausing during volatility changes did not produce consistent improvements. These are exploratory ablations with a different sampling panel.
- [Test summary](campaign-summary.csv) weights each supported market-clock-horizon-fold equally. Precision, recall, F1 and AP use zero for an undefined denominator. AP groups tied scores. The alert threshold is the pooled calibration 80th percentile with a strict greater-than rule. Test alert rates can drift. The prior predicts the training positive fraction and never alerts.
- [Intervals](campaign-intervals.csv) use candidate minus control Brier, averaged by date within each venue and then equally across folds. Negative favors the candidate. Each paired comparison uses 5,000 circular block draws within folds, 14 and 28 days, one-sided centered tests and Holm correction across the reported comparisons. Intervals are pointwise. Few long blocks, cross-fold dependence and prior research on this history limit interpretation.
- [Size diagnostics](campaign-sizes.csv) average sums of fixed-stake native returns per scenario including zero-trade cases. The stress deduction is the larger of twice modeled costs and the supplied high-cost estimate. One position at a time applies within each scenario. Missing selected returns exclude that scenario across the compared policies. Repeated clocks, sizes and markets share observations. These sums cannot be interpreted as portfolio returns. Depth matches cover only available Nobitex USDT observations. There is no shared cash ledger, venue-specific account fee verification, FX conversion, queue simulation or leveraged execution in this experiment.
- The separate book sample contains 24 distinct public responses per venue over about 276 seconds. It supplies no historical fills or long-run liquidity evidence.

## Reproduction

Run the scripts under `gym-core/scripts/studies` in order with the same source archive, prior eligibility files and held-market list. Use a CPU PyTorch environment with NumPy and scikit-learn for `campaign.py`, `campaign_train.py`, `campaign_steps.py`, `campaign_regimes.py` and `campaign_replay.py`. Use pandas and NumPy for `campaign_audit.py`, then Matplotlib for `campaign_plot.py`. The optional public sampler `campaign_books.py` is separate. Weights and arrays remain under `data/research/opportunity/campaign`. No scheduler or trading authority is enabled.
