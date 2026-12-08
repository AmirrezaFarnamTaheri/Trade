# G4 research: non-RL learning, data value and decision relevance

Status: independent baseline frozen; primary-source research and repository reconciliation pending. Date: 2026-12-08. Reviewer: G4. Repository target: `3459570ee606ccaf9a794bd7588503891012242f`.

## Recovery checkpoint

- Read both complete research briefs.
- Wrote `06-ml-independent-baseline.md` before reading repository, old audit or other reviews.
- Frozen SHA256: `18d499438dcfc4644f90f795b2f17b5dbd1818b7613d26189fb1d31efbf3f6eb`.
- Next: hash freeze, inspect relevant ML source, retrieve primary evidence and preregister controlled experiment before outcomes.
- Own only `06-ml-*` files. Parent will persist the checkpoint package.
- Elicit access denied and Consensus exhausted as reported by parent; use alphaXiv plus primary web/documentation. No independent attempt to bypass access limits.

## Research log

### Batch 0 — independent capability model

Defined target contracts, chronological validation, baseline ladder, separate predictive/calibration/ranking/decision/economic evidence, uncertainty and fallback, data marginal value, and bounded scientific automation. Screened all non-RL families listed in external brief §4.4. No empirical conclusion yet.

## Main synthesis

Pending.

### Batch 1 — initial primary evidence and code reconnaissance

Primary sources retrieved: Gu, Kelly and Xiu (2020) on asset-pricing ML; Zeng et al. (2023) on strong linear time-series baselines; Gibbs and Candès (2021) on adaptive conformal inference; Grinsztajn et al. (2022) on tabular benchmarks; Ansari et al. (2024) on Chronos; Rahimikia, Ni and Wang (2025, revised 2026-11-15) on financial TSFMs. The last source's selected raw PDF pages explicitly distinguish gross returns from hypothetical position-based cost deductions; these are not turnover-based executable results. Contradictory Autoformer/DLinear benchmarking from the implementers was also surfaced and will temper blanket claims.

Source inspection found a pure NumPy GRU with training-only z-score scaling, analytic BPTT, clipping, JSON shape/finite checks and a three-seed mean. Its learning sanity test scores the same toy examples used for training: useful for implementation, not generalization evidence. Frozen v1/v2 journals train on at least 80 breakout episodes and fixed hyperparameters. V2 initializes `seed_conformal_scores` from training predictions and subsequently stores recent prediction scores; the actual leverage function must be read before classifying its statistical meaning. Existing forecast scoring correctly labels empirical interval coverage as insufficient to prove calibration or profitability. Existing temporal validation labels repeated 70/30 research as non-independent and includes cash as a candidate. These are strengths to preserve; do not describe the repository as lacking all temporal or calibration safeguards.

Preregistered `06-ml-experiment-config.json` before any generated outcomes: 32 seeds, four synthetic scenarios, chronological model selection, no-action/mean/regularized/nonlinear baselines, five transaction-cost levels, two fixed policies, full trial census and paired-world uncertainty. Installed NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0 are available; no installations are needed.

### Batch 2 — controlled experiment completed and calibration semantics checked

One prescribed run completed in 13.66 seconds: 128 synthetic worlds, 1,920 trial/reference/refit records, 7,680 evaluation summary records (scenario × seed × model × cost × policy), 614,400 saved forecast/outcome rows, no failed trials. Config SHA256 `65e055225b6611d6900f19837cfa254a88b6c797c84723617470b5b922c0b092`; code SHA256 `3acec501cb437128d77b62dafa019673207648e0aaf3bd6712ab3ee6cc21370a`. No post-result DGP tuning or rerun occurred.

In the stationary linear world, full ridge has relative MSE 0.9304 versus 0.9811 for slow-only ridge, yet at a synthetic cost of 10 bps per unit turnover its long/flat policy earns 0.3505 versus 1.4953 bps per step. The paired difference is -1.1448 bps per step, descriptive 95% bootstrap interval [-1.4180, -0.8709]. At zero cost full ridge wins by 2.1818 bps per step. Costs reverse model preference. The nonlinear scenario favors boosting over full ridge on forecast MSE, but slow-only ridge still has higher 10 bps raw-policy utility. After the fast signal reverses, full ridge's relative MSE deteriorates to 1.1469 and its 10 bps net outcome is -6.0021 bps per step. Fixed cost hysteresis improves that result but leaves it negative: frictions-aware decisions do not repair an incorrect signal. The null world shows noisy gross positive results and cost-induced losses; do not infer alpha from one metric or unadjusted interval.

These are synthetic methodological results, not market outcomes, model-family rankings in real data, or replication of any trading paper. Full negative cases, no-action baselines, seed census and pointwise predictions are saved. The experiment intentionally does not train a GRU or foundation model.

Read `forward_signals.py`: recent-score quantiles drive a sizing heuristic without realized outcomes, conformity residuals, target coverage or a calibration split. Read `meta_label_fit.py`: it *does* use purged expanding chronological calibration folds and train-only scaling, but its normal lower confidence bound openly understates variance for overlapping five-day labels; the `PASS` condition still consumes that optimistic bound. Read `gru-prototypes.md`: the repository itself reports forecast improvement without decision improvement for GRU volatility, and its execution GRU underperforms the static passive comparator. These are stored historical claims, not independently reproduced results here.

Additional sources: direct ACI raw pages explain realized conformity scores and long-run versus pointwise guarantees; AI Scientist raw pages disclose hallucinated result tables and sandbox/resource failures; primary TabPFN paper provides counterevidence to a universal trees-win claim; official scikit-learn and Qlib sources provide integration patterns. Raw pages remain excluded from the final package.

## Source and experiment integrity

The source ledger is `06-ml-sources.json`. Source read depth and replication status will be explicit. External benchmark results are not evidence of local profitability. Raw retrieval caches, if created, are named `06-ml-raw-*` and excluded from distributable reports.

Count clarification: the 614,400 forecast rows repeat 102,400 generated test outcomes across six forecasts; they are not independent observations. Uncertainty uses 32 independent worlds per scenario. Decision utility is additive at unit exposure and includes terminal liquidation. The 7,680 evaluation records summarize many per-step actions.

### Batch 3 — final synthesis and integrity check

Completed 22-source annotated ledger and ten repository evidence groups, full non-RL model-family screen, data-value priorities, educational map, eight 17-field recommendations with 16 ordinal scores and hard gates, bounded experiment backlog and build/adopt decisions. Added experiment readme and rendered/visually inspected the cost-sensitivity figure. Verified the independent freeze, config and code hashes; checked all 1,920 census records succeeded and 7,680 summary rows exist. Corrected count labels to distinguish summary records, repeated forecast rows and 32 independent seeds per scenario. An optional pytest command could not start because pytest is unavailable in the selected runtime; no installation or test-pass claim. Main repository source remains untouched. Final reviewer report is ready; root owns durable checkpointing.
