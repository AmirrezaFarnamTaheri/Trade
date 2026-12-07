# Training and policy audit

The revised experiments found modest improvements in forecast error and simulated execution cost. They did not identify a model that earned promotion. The strongest sequence-model error improvement over a constant fitted forecast was 0.67% in one fold. Every neural model failed the independent trade gate in every fold. The timing policy reduced mean cost slightly but also filled less than immediate submission.

## What changed and why

| Aspect | Finding | Revised experiment |
|---|---|---|
| Data and splitting | The long-window study already separated checkpoint selection and order calibration. The later strategy-feature GRU used a fixed epoch count and one year to choose a trading threshold. Its training observations were four hours apart, whereas its evaluation observations were one hour apart. | Use the same two-hour decision schedule in all partitions. Fit on an expanding history, choose the checkpoint on the next month, calibrate on the month after that, and score on the following period. Keep each timestamp in the same partition across assets. Purge any observation whose planned label bar is available at or after the boundary. [Forecast evaluation](https://doi.org/10.1007/s10618-022-00894-5) |
| Input vector | The old design repeated slow strategy targets in 16 steps. Absolute log activity also mixes the current market condition with the typical volume and trade count of a specific market. | Compare nine raw channels, nine strategy channels, and their combination on the same eligible observations. Test a targeted replacement of absolute volume and trade count with changes from the first observed bar of the current sequence. Fit medians and interquartile scales on the training partition only. Use training standard deviation for channels whose interquartile spread is zero and clip standardized inputs to eight. [Financial predictor comparison](https://academic.oup.com/rfs/article/33/5/2223/5758276) |
| Architecture and model stack | Comparing deeper models with wider layers gives depth and capacity different effects. Stronger strategy targets can also be obscured when all inputs are concatenated. | Use the same GRU cell and comparable parameter counts for combined single GRU (1,697), stacked GRU (1,761), and causal CNN–GRU (1,782). The stacked model feeds a recurrent sequence through two layers. The CNN sees three completed bars at a time and passes local patterns into one GRU. The strategy feature experiment feeds rule targets and scores into a single forecasting layer. The order gate and execution remain shared. [Sequence architecture comparison](https://arxiv.org/abs/1803.01271) |
| Training and optimization | The original standalone GRU and the composed models used different training logic. An optimizer chosen on one period can reflect that period's conditions. | Use the same Huber objective, batch size of 256, gradient norm clip at one, two initialization seeds, and checkpoint rule. Test Adam with L2 regularization and AdamW at the same 0.001 learning rate on the same combined model. Fit for up to nine epochs and stop after three epochs without improvement on checkpoint mean absolute error. Report training curves, checkpoint choices and errors by seed. [Gradient clipping](https://proceedings.mlr.press/v28/pascanu13.html) · [AdamW](https://arxiv.org/abs/1711.05101) |
| Overfit and economic value | A model can improve mean error by predicting small returns and still fail to identify trades that pay for themselves. Trying more architectures, thresholds, or seeds increases the chance of selecting a lucky result. | Use a fitted median as the forecast reference and include cash, trend, and ridge controls. Compare each forecast at a common cost threshold and under a gate selected on its own earlier calibration month. A gate needs at least 20 trades and positive calibration net P&L. Report rank correlation, forecast dispersion, gross P&L, modeled spread, fees and net P&L. [Selection bias](https://www.jmlr.org/papers/v11/cawley10a.html) · [Actionability of market forecasts](https://arxiv.org/abs/2403.09267) |
| RL allocation | The older allocation learner estimated inventory at the delayed arrival price. Replay chose its action from the last completed mark, so the learner and replay could place the same position in different exposure buckets. The older support count also pooled contemporaneous assets. | Start observations at the decision mark, execute at the delayed price, and transition to the next decision mark. Skip missing cadence steps. Count distinct timestamps for state coverage and compare immediate reward with a 0.9 discount on future rewards. The matched baseline retains the same downside penalty. [Offline RL distribution shift](https://arxiv.org/abs/2006.04779) |
| RL timing and distillation | The original order-timing learner counted repeated simulator passes as visits and could bootstrap from an action whose value was still zero at initialization. Its distilled tree also lost completion relative to immediate orders. | Replace optimistic bootstrapping with paired replay of alternative actions and the immediate-submit fallback on the same parent order. Evaluate actions backward from the forced final attempt. Average repeated simulations at each timestamp for support and require at least 12 distinct times, more than one basis point of estimated improvement, and no completion loss in the fit group. The resulting lookup table is directly inspectable. [Baseline bootstrapping](https://proceedings.mlr.press/v97/laroche19a.html) |

## Deep-learning results

The four scoring periods begin in February 2022 and July 2022, then January 2023 and July 2023. They contain 25,094 eligible decisions across BTC, ETH, and XRP. Each forecast uses 16 completed five-minute bars. It predicts one hour of gross return following a five-minute entry delay. Training rows need an observed label. Scoring retains missing-entry observations and reports what the order simulator does with them. A simulated exit that crosses the fold cutoff is flagged as unsupported for that window.

The scores below are percentage reductions in mean absolute error versus predicting the training median every time. Positive values indicate more accurate forecasts. Fixed-gate P&L sums separate simulations with 100 USDT per asset per fold. It includes a modeled fee and spread of about 30 basis points round trip and uses five-minute bar opens as execution proxies.

| Forecast | Feb 2022 | Jul 2022 | Jan 2023 | Jul 2023 | Fixed-gate trades | Fixed-gate net P&L |
|---|---:|---:|---:|---:|---:|---:|
| Raw GRU | +0.18% | +0.04% | +0.66% | +0.58% | 23 | +4.47 USDT |
| Strategy-only GRU | +0.41% | +0.32% | +0.37% | +0.22% | 9 | −0.52 USDT |
| Combined GRU, AdamW | +0.37% | −0.08% | −0.52% | −0.34% | 110 | −28.52 USDT |
| Combined GRU, Adam + L2 | +0.45% | −0.06% | −0.27% | −0.31% | 112 | −25.04 USDT |
| Combined stacked GRU | +0.27% | +0.18% | +0.32% | +0.67% | 0 | 0.00 USDT |
| Combined CNN–GRU | +0.40% | +0.14% | −0.34% | +0.04% | 22 | +7.33 USDT |
| Relative-activity GRU | +0.39% | −0.06% | −0.44% | +0.14% | 105 | −3.46 USDT |

The stacked GRU had the strongest median rank correlation among the tested models, about 0.079 on a scale from −1 to +1, but its forecasts triggered zero orders at the fixed cost gate. The raw GRU and CNN–GRU made small profits with the fixed threshold on just 23 and 22 trades. Both failed the calibration-month gate. Their profitable totals are exploratory and measured over separate fold accounts.

At the fixed gate, the combined AdamW GRU lost 2.16 USDT before costs and 28.52 USDT after costs. The relative-activity variant made 21.77 USDT before costs and lost 3.46 USDT after costs. Adam with L2 lowered error in all four folds relative to AdamW on the same combined architecture. The two Adam variants still lagged the median forecast in three folds and lost at the fixed trading gate. The combined AdamW model's largest gap between its two seeds on a scoring fold was 1.11 basis points of error, larger than its improvement over the median forecast in any fold. That scale makes a larger optimizer search difficult to justify on this data. [Forecast results, thresholds and learning curves](results/training-revision-results.json)

## Reinforcement-learning results

**Allocation.** The aligned learner never took a position on either the hourly or weekly schedule across four development folds. The hourly learner met the 20-timestamp coverage rule in all 45 states, so its zero-trade result was a reward choice in the tested policy. The first two weekly fits met the threshold in zero states. The later fits covered 10 and 20 states. Both the one-step and discounted variants earned zero. The weekly equal blend, by comparison, returned −11.32%, −10.30%, +21.94%, and +10.68% over the same fold starts. [Allocation results and state counts](results/allocation-revision-results.json)

**Order timing.** The revised policy intervened in both earlier-to-later tests. A reduction in modeled cost came with a decline in the average fraction of each order filled.

| Development scoring start | Fill assumptions | Cost vs immediate | Completion vs immediate |
|---|---|---:|---:|
| 28 November 2026 | Base | −1.09 bp | −0.29 percentage points |
| 28 November 2026 | Stress | −0.55 bp | −0.29 percentage points |
| 30 November 2026 | Base | −0.28 bp | −0.10 percentage points |
| 30 November 2026 | Stress | −0.09 bp | −0.15 percentage points |

The second timing fit used 212 distinct timestamps. Buy and sell sides and markets can still share market conditions. This is a replay of hypothetical orders against recorded book snapshots with fill and deadline assumptions. The cost and completion changes are too small to establish a forward improvement on this sample. The policy table already expresses each change as an auditable rule. A separate distilled network or tree would add an extra approximation at this stage. [Timing results and order completion](results/timing-revision-results.json)

## Scope and next decision

These are retrospective development comparisons on previously studied calendar periods. The relative-activity input was an additional diagnostic during the review. The previous historical test tapes and frozen models were not used as fitting or selection inputs. The candle study assumes small spot orders with fee and spread proxies. It cannot measure queue position, impact or achievable size. Timing has a different dataset and objective from allocation. It measures the cost of executing a pre-existing order and does not establish a profitable trading strategy.

Keep the fixed strategies as controls. If a sequence forecast gets another trial, freeze the raw and strategy-only GRUs as compact comparators and preregister a prediction of returns in excess of estimated costs. Score it on a later period with separately captured execution evidence. A subsequent timing trial should require comparable completion and lower net cost across recorded regimes before changing the deterministic policy. Additional layers or a larger RL agent need a demonstrated failure of the smaller models on a better-supported feature set.

## Reproduce

From the parent study directory, use the project Python environment with the core package on `PYTHONPATH`. All commands use development inputs and write new reports.

```text
python -m revisions.training_revision --base <normalized-bar-cache> --out <forecast-report.json>
python -m revisions.rl_revision allocation --base <normalized-bar-cache> --out <allocation-report.json>
python -m revisions.rl_revision timing --base <development-order-book-tapes> --out <timing-report.json>
```

The normalized-bar cache holds `bars-development.json` and its checked monthly archives. The timing directory holds `train.npz` and `validation.npz` described in the original [Wallex study](../findings.md). The result files contain the source manifest or tape digests. A second run reproduced all three reports byte for byte. The targeted test run passed 60 tests, including the new maturity, feature causality, recurrent update, RL clock and repeated-support checks.
