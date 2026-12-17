# Which sequence models earn a place in Trade?

17 December 2026 · Exploratory daily risk forecasting · No order or sizing changes

**Keep the single GRU as the default recurrent experiment. Keep logistic regression and persistence in front of it for alert decisions.** No active LSTM implementation was found in the Trade source, scripts or tests before this experiment. No archived weights were converted. The coursework remains intact. The [older GRU report](../studies/ignition-and-ml/gru-prototypes.md) studied other targets and cannot establish superiority on this one.

The best reason to keep LSTM available is **CPU speed**. The best reason to pursue a CNN-GRU is **probability ranking**. Neither result warrants stacking recurrent layers by default. A risk alert predicts unusually high volatility in either direction. A profitable opportunity would require a separate target and execution study.

## What the experiment found

The primary comparison covers 19,399 Binance asset-dates on 1,021 dates. The table gives equal weight to each asset within a year, then equal weight to 2024, 2025 and the available part of 2026. Scores are percentages. AP means average precision across the precision–recall curve. The cutoff for each model is the 80th percentile of its own scores during the preceding validation period. Realized alert rates can differ.

| Model | Accuracy | Precision | Recall | F1 | AP | Alerts |
|---|---:|---:|---:|---:|---:|---:|
| Always quiet | 79.75 | 0 | 0 | 0 | — | 0 |
| Trailing volatility relative to cutoff | 70.31 | 22.95 | 27.84 | 24.81 | 28.34 | 23.99 |
| Range and return EWMA | 70.74 | 23.68 | 32.86 | 26.54 | 29.94 | 25.12 |
| **Penalized logistic** | 74.32 | 30.46 | 32.44 | **31.07** | 32.01 | 21.06 |
| Boosted trees | 72.57 | 27.81 | 32.89 | 29.66 | 31.43 | 23.70 |
| GRU 16 | 75.61 | 30.21 | 29.99 | 29.09 | 33.21 | 19.13 |
| LSTM 16 | 74.96 | 30.37 | 29.63 | 28.69 | 32.82 | 19.89 |
| GRU 19 | 75.41 | 29.21 | 29.08 | 28.21 | 32.35 | 19.35 |
| GRU 16 × 2 | 75.45 | 29.05 | 28.75 | 28.05 | 32.33 | 19.19 |
| LSTM 16 × 2 | 74.91 | 30.11 | 31.54 | 29.72 | 32.39 | 20.75 |
| Dilated causal convolution | 76.57 | 28.89 | 28.38 | 27.37 | 33.15 | 17.80 |
| CNN-GRU | 74.86 | 28.95 | 30.28 | 28.11 | 33.27 | 20.46 |
| CNN-LSTM | 74.42 | 29.01 | 30.55 | 28.12 | 31.54 | 21.17 |
| **Logistic + CNN-GRU correction** | 76.92 | **31.37** | 28.47 | 28.79 | **33.90** | 17.48 |
| Logistic + CNN-LSTM correction | 76.91 | 29.68 | 27.60 | 27.83 | 33.48 | 17.18 |

**Accuracy rewards silence here.** Logistic generated the strongest F1 in the main comparison. Its annual F1 was 48.67%, 21.81% and 22.72%. The CNN-GRU correction yielded 51.85%, 12.34% and 22.18%. It had the lowest mean uncalibrated Brier score among the tested model families (0.1482 versus 0.1536 logistic, lower is better). Neither ranking nor Brier establishes a net trading benefit.

**Thresholds matter as much as architecture.** Using the original signal that fires when the volatility forecast exceeds the event cutoff, the range EWMA achieved 29.95% F1 with 38.57% recall and 29.01% alerts. The 4.53-point logistic gain versus validation-threshold EWMA shrinks to 1.12 points against that original rule. With an adaptive 80th percentile of the preceding 120 scores per asset, logistic reached 29.74% F1 and the CNN-GRU correction reached 29.81%. Their paired difference was +0.06 points with a 95% interval of −2.66 to +2.57. No architecture deserves promotion on that difference. These policies target similar frequencies but do not force equal test alert counts.

### How much does LSTM buy?

The paired intervals below use 2,000 circular time-block draws of 28 days, stratified by year. Each draw uses the same dates for every asset and model and recomputes positive-class F1. The [full results](sequence-paired.csv) include a 56-day sensitivity check. These are exploratory intervals conditional on the fitted models and selected assets. They omit model-selection and training uncertainty and have no familywise correction.

| Difference in reference F1, first minus second | Points | 95% interval |
|---|---:|---:|
| LSTM 16 vs GRU 16 | −0.40 | −1.54 to +1.25 |
| LSTM 16 vs GRU 19, nearly equal weights | +0.48 | −1.08 to +1.98 |
| Stacked LSTM vs stacked GRU | +1.68 | −0.18 to +3.18 |
| Stacked LSTM vs logistic | −1.34 | −4.17 to +1.58 |
| CNN-LSTM vs CNN-GRU | +0.01 | −1.49 to +1.21 |
| CNN-LSTM vs CNN-GRU with frozen logistic offset | −0.96 | −2.11 to +0.24 |

The stacked LSTM advantage versus stacked GRU reversed to −0.40 points with the trailing threshold. Single GRU seed F1 ranged from 28.31% to 29.41%, single LSTM from 28.15% to 30.29%. Keep the three-seed comparison. Picking a favorable seed would change the story.

| CPU, one network | Parameters | One window, ms | 32 windows, ms |
|---|---:|---:|---:|
| GRU 16 | 1,265 | 2.058 | 3.455 |
| GRU 19 | 1,673 | 2.105 | 4.059 |
| LSTM 16 | 1,681 | 0.848 | 1.745 |
| Stacked GRU | 2,897 | 3.925 | 7.215 |
| Stacked LSTM | 3,857 | 1.235 | 3.126 |
| CNN-GRU | 2,833 | 3.313 | 5.901 |
| CNN-LSTM | 3,377 | 1.942 | 3.392 |

GRU 16 cuts parameters by about 25% at equal hidden width. LSTM ran faster on this Windows CPU with this PyTorch build. The separate [interleaved timing run](sequence-latency.csv) used two CPU threads, random model order, two warmup rounds and the median of 11 rounds of 12 forward passes. Excludes preprocessing, ensembles and execution. The [training logs](sequence-runtime.csv) include variable load and validation time. Do not extrapolate to GPU speed or peak memory.

## Wallex and Nobitex

The fitted models and validation cutoffs came from Binance only. This tests direct transfer without local fine-tuning. These cohorts include research controls outside the approved modeling shortlist. Differences in history and thresholds prevent a head-to-head venue ranking.

| Venue, 2026 | Days × markets | Persistence F1 | Logistic | GRU 16 | LSTM 16 | GRU 19 | GRU × 2 | LSTM × 2 | CNN-GRU correction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Wallex | 329 × 3 | 25.78 | 28.03 | 22.05 | 24.57 | **29.29** | 24.58 | 23.13 | 16.78 |
| Nobitex | 138 × 6 | **44.05** | 32.77 | 33.73 | 26.68 | 36.70 | 38.25 | 36.97 | 21.83 |

- **Wallex** covers USDT pairs BTC, ETH and XAUT from January 1 through November 25. PAXG produced no eligible 2026 window under the continuous-history rule. Keep GRU 19 as a local challenger. It caught 57 of 202 positive asset-days and generated 116 false alarms. On XAUT alone stacked LSTM reached 33.1% versus GRU 16 at 30.3%. Recheck XAUT on new episodes before specializing.
- **Nobitex** covers USDT pairs BTC, ETH, ADA, NEAR, PAXG and XAUT from July 17 through December 1. Its one-year archive requires a 180-observation event cutoff in this sensitivity study. Persistence with the transferred threshold alerted on 28.38% of observations and caught 96 of 197 positives. Native persistence alerted on 19.20% and scored 33.54% F1. CNN-LSTM had 44.57% AP, while its thresholded F1 was 37.66%. Keep persistence and a threshold study before investing in local depth. The strong NEAR result coexisted with zero stacked-LSTM F1 on PAXG.
- These intervals contain only about 23 and 9 disjoint 14-day periods per asset. Cross-market shocks further limit independent evidence. These tests cover daily inputs only. They do not establish an advantage at the earlier 1h, 2h, 4h, 6h or 12h decision clocks, on TMN or on the oil and silver tokens.

## What to take from the literature

This is a targeted review of primary papers and publisher abstracts, not a systematic meta-analysis. The studies differ in task, market, dates, cost assumptions and forecast horizon. A paper motivates a comparison. The local results determine priority.

### 1. Spend the next experiment on measurement and available information

- [Corsi, HAR](https://academic.oup.com/jfec/article-abstract/7/2/174/856522) motivates short and longer volatility histories. [Bollerslev, Patton and Quaedvlieg, HARQ](https://public.econ.duke.edu/~ap172/BPQ_Exploiting_Errors_mar15.pdf) use varying measurement precision. With reliable intraday histories, construct realized variance and quarticity from completed, high-coverage intraday returns. Compare log-HAR and HARQ with a fixed range EWMA. Model missing coverage separately and withhold unreliable inputs. The logistic classifier tested here uses multiscale features. A true HAR or HARQ forecast offset remains untested.
- [Patton and Sheppard](https://public.econ.duke.edu/~ap172/Patton_Sheppard_REStat_2015.pdf) motivate splitting positive and negative variation. We tested a cheaper proxy using log-one-plus mean squared positive and negative standardized returns over 7 and 21 days. Reference F1 fell from 31.07% to 28.69%, while AP rose from 32.01% to 33.15%. On the common 94 Nobitex dates F1 rose from 17.54% to 23.51% (+5.97 points, 28-day interval +2.62 to +8.77), but Wallex fell from 27.54% to 18.71%. There are very few blocks. Retest on longer Nobitex history and compare against persistence. This daily proxy does not reproduce intraday realized semivariance.
- [Zhang and coauthors](https://academic.oup.com/jfec/article/22/2/492/7081291) study pooled equity volatility and a common factor. [Cross-crypto Bitcoin volatility forecasts](https://www.sciencedirect.com/science/article/pii/S106294082200081X) offer closer motivation. Adding yesterday's median normalized return, median log EWMA ratio and fraction of above-cutoff assets brought reference F1 to 30.72%. Combining the common factor and signed features fell to 27.68%. Drop that combination. A future test should separate metals, crypto and exchange FX and exclude the focal asset from the factor.
- [Matched feature runs](sequence-features.csv) and [paired differences](sequence-feature-pairs.csv) stop at October 18 locally because the lagged factor uses the last available labeled reference origin. All four models use identical dates within this test. Never compare the 94-day Nobitex subgroup directly with the full 138 days above.

### 2. Choose architecture by the actual prediction task

- [Chung et al.](https://arxiv.org/abs/1412.3555) found GRU competitive with LSTM on music and speech. [A Bitcoin volatility paper](https://www.sciencedirect.com/science/article/pii/S1042443124001306) reports LSTM gains over HAR and promising seven-day CNN-LSTM results with Markov transition fields. [A four-cryptocurrency comparison](https://www.sciencedirect.com/science/article/pii/S156849462301150X) finds rankings depend on asset, metric and horizon. That justifies retaining a matched LSTM comparison for seven-day continuous risk. Our 14-day binary study cannot resolve that question.
- [Bai, Kolter and Koltun](https://arxiv.org/abs/1803.01271) motivate causal convolution. Our small convolutional control scored 27.37% F1. The hybrid preserves every time step through left padding, then reads the final recurrent state. No flatten-and-repeat step. The offset variant holds the training-fold logistic logit fixed and learns an additive correction initialized to zero. A cross-fitted offset is worth testing if the base becomes more flexible.
- [Simple linear forecasting](https://arxiv.org/abs/2205.13504), [TSMixer](https://arxiv.org/abs/2303.06053) and [PatchTST](https://arxiv.org/abs/2211.14730) suggest a cost-ordered comparison for longer hourly contexts. Start with a flattened lag ridge model, then a small time-mixing MLP, then patches only if weekly context adds value. Keep the same information set. A 21-day input offers little room for patching. None of those three was replicated here.
- [GRU-D](https://www.nature.com/articles/s41598-018-24271-9) uses masks and elapsed time. Apply that idea to delayed **optional** predictors after testing simple age and missing flags. A missing tradable quote still blocks execution. [TS2Vec](https://arxiv.org/abs/2106.10466) is a later option for unlabeled history. Fit its encoder separately inside each chronological fold. Exclude pretrained weights with unknown data cutoffs from confirmation.

### 3. Training and optimization

- [Pascanu, Mikolov and Bengio](https://proceedings.mlr.press/v28/pascanu13.html) motivate gradient clipping. We clipped the total norm at 1 and rejected nonfinite gradients. [AdamW](https://arxiv.org/abs/1711.05101) decouples weight decay. GRU with AdamW and decay 0.01 scored 29.09% F1 versus 29.13% with plain Adam and zero decay. That tests two recipes together. There is no measurable reason here to search a large optimizer grid.
- [Sharpness-aware minimization](https://arxiv.org/abs/2010.01412) requires extra gradient work. Defer it until a neural candidate beats the baseline across regimes and exhibits an identifiable generalization gap. Prioritize a learning-curve check first. Several fits selected the final checkpoint, so this short training budget cannot establish convergence.
- Use unweighted binary cross-entropy for the probability benchmark. [Guo et al.](https://proceedings.mlr.press/v70/guo17a) motivate temperature scaling. A validation-fitted temperature worsened the mean reference Brier score for GRU from 0.1497 to 0.1508 and for the offset CNN-GRU from 0.1482 to 0.1486. Keep raw scores for comparison. Test a separate local calibration period with an intercept when prevalence shifts. Temperature alone cannot change score ordering.

### 4. Augmentation, drift and robustness

- [Iwana and Uchida](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0254841) compare augmentations for time-series classification. [Mixup](https://arxiv.org/abs/1710.09412) interpolates inputs and targets. Our training-only Beta(0.2,0.2) mixup yielded 28.97% GRU F1 versus 29.09%, a −0.13-point difference with interval −0.74 to +0.51. No default use. [FrAug](https://arxiv.org/abs/2302.09292) targets forecasting. Synthetic spectra or warped prices can change jump timing, volatility labels and admissible fills. Avoid those for current tradable paths.
- The next useful perturbations are historical outage patterns and one-bar delays on nonessential inputs. Preserve the observed target, timestamp and executable quotes. Separately stress spreads, fees, depth, FX and failed exits in the paper simulator. Never count perturbations as independent observations.
- [Group robustness](https://arxiv.org/abs/1911.08731) motivates monitoring the worst supported groups by venue, asset class, coverage and prior volatility. Report support and uncertainty before attempting worst-group weighting. [Adaptive conformal inference](https://papers.neurips.cc/paper/2021/hash/0d441de75945e5acbc865406fc9a2559-Abstract.html) is relevant to continuous downside bands. Update only on matured errors and measure actual coverage under delayed feedback. Do not promise conditional coverage for every regime.
- [Precision–recall evaluation](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0118432) and [F1 threshold selection](https://arxiv.org/abs/1402.1892) motivate reporting AP, false alarms, recall and alert rate together. Choose action thresholds from earlier predictions with realized outcomes. Separate a high-recall warning from a more selective sizing decision. Evaluate event starts and lead time so repeated alerts in a single crisis do not masquerade as independent successes.
- [Backtest overfitting](https://escholarship.org/uc/item/4w1110bb) is especially relevant after this many tests. Register the entire search including rejected variants. Freeze one candidate per task before forward evaluation. Require improvement against the strongest inexpensive control on the same dates at a comparable alert budget, with stable calibration across venues. Any action model must additionally improve portfolio outcomes after realistic entries, exits, capacity, fees and FX. Keep research and live authority separate.

## Protocol and reproducibility

1. Read the local Binance monthly daily archives from January 2018 through October 2026, Wallex daily candles through December 9 and the cached Nobitex daily histories. Respect venue day labels. Reject nonpositive or invalid high, low, close and volume, break sequences at gaps and reject duplicate dates. Require an observable future window for retrospective scoring. This complete-case design can miss interruption risk. The selected reference markets survived a prior screen. This is retrospective evidence.
2. At each close, compute the population standard deviation of 14 log returns times √365.25, floored at 0.05. Set the event cutoff to the exponential of the trailing 80th percentile of 365 log volatilities through that close, or 180 on Nobitex. The event occurs when the next 14 returns have volatility above that cutoff. All input windows end at the origin. No future range or return enters predictors.
3. Each of 21 steps contains signed return, absolute return and log range scaled by 60-day volatility, plus log ratios of 7-, 14-, 30-, 60-day and blended volatility to the cutoff. The blend smooths an equal mix of squared log return and squared log range divided by 4 ln 2 with a 14-day half-life. Fit standardization on training windows only and clip to ±6. Linear and tree controls see the last step. Neural models see the sequence, so architecture and available lag detail both differ from the controls.
4. For each January 1 boundary reserve the preceding 183 calendar days for validation, dropping origins whose labels reach the test year. Training labels must mature before validation starts. Training counts were 19,904, 26,858 and 33,793, with 3,211 validation rows each year. Epoch selection, temperature and the main alert cutoff reuse validation. No test labels tune those quantities. The 120-score diagnostic uses earlier scores from the same fitted model, initialized with validation scores. The reference period has already been examined in earlier research.
5. The 12 neural variants use three seeds (13, 37, 71) and three annual folds, giving 108 fits. Eight passes each draw a random quarter of the training panel without replacement, about two full data passes in total. Batch size 256, learning rate 0.003. Choose minimum validation log loss, then average the three logits. Model details and seeds appear in the [training script](../../gym-core/scripts/studies/sequence_challenge.py). The extra arms and feature checks followed initial results. No blind holdout or exhaustive hyperparameter tuning is claimed.
6. Reproduction requires the same local archives. Python 3.11.9, NumPy 2.4.6, scikit-learn 1.9.1 and CPU PyTorch 2.15.0 were used. PyTorch is optional and confined to experiments. Set OPENBLAS_NUM_THREADS, MKL_NUM_THREADS and OMP_NUM_THREADS to 2. From the repository root run the following in a research environment. The two training runs write local prediction arrays under `data/research/sequence-challenge`. Scoring checks that input rows, labels and baseline scores agree across runs.

```powershell
rtk proxy python gym-core/scripts/studies/sequence_challenge.py
rtk proxy python gym-core/scripts/studies/sequence_challenge.py --extra
rtk proxy python gym-core/scripts/studies/sequence_challenge.py --latency
rtk proxy python gym-core/scripts/studies/score_sequences.py
rtk proxy python gym-core/scripts/studies/sequence_features.py
```

[Annual, venue and seed scores](sequence-scores.csv) · [Per-market scores and counts](sequence-markets.csv) · [Scoring code](../../gym-core/scripts/studies/score_sequences.py) · [Feature comparisons](../../gym-core/scripts/studies/sequence_features.py) · [Tests](../../gym-core/tests/test_sequence_challenge.py)
