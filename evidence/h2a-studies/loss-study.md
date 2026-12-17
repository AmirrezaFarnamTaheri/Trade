# Loss functions and task sharing

**No trading promotion.** Tversky improved F1 and ranking relative to a newly fitted binary cross-entropy (BCE) control. Its probability error increased. Focal loss minimized mean Brier error. Neither result supports changing the deployed decision policy. Every candidate had negative mean simulated net outcomes on each exchange in folds 1 and 3, even before stress.

[Chart](loss-study.pdf) · [Overall results](loss-study-summary.csv) · [Venue and transfer splits](loss-study-cohorts.csv) · [Clocks and horizons](loss-study-horizons.csv) · [Individual cells](loss-study-cells.csv)

## What changed

This study isolates prediction heads. Three saved GRU encoders per fold remain fixed. Trainable heads use 32 SiLU units, standardized context and the recurrent state. Each seed uses the same head initialization across objectives. The original objective is a fresh head with the prior BCE, return and downside weights. Its architecture, sampling and validation criterion differ from earlier experiments. Compare scores within this study only.

The [historical protocol](opportunity-protocol.md) supplies 133 venue pairs, six decision clocks and seven horizons. All 14,019 previously supported fold cells were evaluated, producing 238,323 records. The same 638 combinations lacking sufficient data in every period remain excluded. Head fitting samples midnight UTC origins to align cross-market pairs. The 95 backfilled Nobitex markets supply no direct training rows. Asset overlap and available counterpart features can convey information between venues. This is a retrospective transfer check on a reused period.

All 162 fits stopped after ten epochs without validation improvement. Classification heads use validation BCE for checkpoint selection. Separate ranking and risk heads use their own objectives. The maximum is 100 full-batch passes. Tversky and soft F1 selected epoch one in every run. Their apparent advantage could reflect limited fitting or initialization. This experiment does not establish convergence of their own training losses. [Epoch records](loss-study-training.csv) include training objective, validation score and selected epoch.

## Objective definitions

- Controls include BCE, inverse-frequency positive weighting, focal loss with exponent 2 and the prior combined objective. Asymmetric focal uses exponents 1 and 3 for positive and negative examples. Tversky weights false positives 0.3 and false negatives 0.7. Soft F1 uses equal weights.
- Cost-sensitive BCE weights errors by clipped absolute distance from the 1% hurdle plus a floor. Log utility uses a differentiable fractional single-position exposure, clipped excess returns and a duration adjustment. This is a utility proxy. It omits simultaneous holdings, inventory and dynamic transaction costs. Neither method optimizes a shared live portfolio.
- Other objectives use Brier loss, log-cosh regression, quantile pinball at 10/50/90%, or a smooth worst-group loss across venue, quote and family. The dynamic variant normalizes detached inverse losses at each update. The fixed shared objective combines BCE, pairwise ranking, quantile, downside and Brier terms.
- Independent heads reuse the BCE classifier and separately fit ranking and joint downside/quantile networks. Their classification result equals BCE by construction. The independent model reduced average pinball loss from 0.0386 to 0.0348 versus the shared model. Its estimated 10th and 90th percentiles covered approximately 23% and 81% respectively. Quantiles crossed in 5.5% of observations on a cell-average basis. Do not use these bands for sizing.
- Pairwise comparisons use adjacent aligned markets sharing venue, quote, source, horizon and decision timestamp. The [ranking diagnostic](loss-study-ranking.csv) compares the selected market with the mean of at least three observed markets at daily origins. It requires available outcomes, omits costs and is subject to selection bias. Rank-only mean spreads changed sign across folds.

## Reading the results

All headline classification scores average cells equally. The alert cutoff is each model's 80th percentile of earlier validation scores within each market, clock and horizon. Validation also selects checkpoints. Undefined positive metrics are zero. Top-fifth precision uses realized test score ranks only as a diagnostic. At that common budget, Tversky scored 41.22% versus BCE 35.79%. Focal Brier was 0.2348 versus 0.2414 BCE. Average precision for Tversky fell from 54.62% in the middle fold to 27.55% in the last. No adjustment for the breadth of the search has established a significant forward advantage.

[Economic results](loss-study-execution.csv) use the classification head only. Ranking and risk outputs are diagnostics. [Scenario totals](loss-study-economic.csv) separate sizes and clocks. Each method uses 18,085 matched paths. Another 14,952 paths were excluded across all methods because at least one encountered an unavailable entry or exit. This high attrition can bias returns. Each fixed-stake replay delays entry one source interval and avoids overlapping holdings. Stress uses the larger of twice typical or p95 costs. No common portfolio or executable FX conversion is assumed. Across repeated scenarios 6,462 Nobitex depth pairs matched and zero Wallex pairs matched. The matches are not independent trades. Neither venue has enough coverage for execution qualification.

## Reproduce

From the repository root run the following in order with the [prior inputs and checkpoints](opportunity-protocol.md), CPU PyTorch, NumPy, scikit-learn, pandas and Matplotlib. Use two BLAS and OpenMP threads. Local weights are under data/research/opportunity/loss-study.

1. [Train](../../gym-core/scripts/studies/loss_suite.py)
2. [Replay](../../gym-core/scripts/studies/loss_replay.py)
3. [Check and aggregate](../../gym-core/scripts/studies/loss_report.py)
4. [Plot](../../gym-core/scripts/studies/loss_plot.py)

[Regression tests](../../gym-core/tests/test_loss_suite.py) check finite gradients with missing downside observations, ranking boundaries, missing execution and exact reuse of the independent classifier. The forward reservation remains untouched.
