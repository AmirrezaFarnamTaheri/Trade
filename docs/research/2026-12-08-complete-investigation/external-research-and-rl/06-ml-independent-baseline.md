# G4 independent capability model: non-RL machine learning

Frozen first-principles assessment, 2026-12-08. Scope: supervised, unsupervised, probabilistic and representation learning; decision-aware evaluation; non-RL research automation. The complete external and RL research briefs were read before this document. No repository implementation, previous audit, or other reviewer findings were consulted before freezing it. These are hypotheses and design judgments, not empirical claims about TradingGYM.

## The problem worth solving

A credible financial learning system estimates quantities that can change a feasible decision, measures the uncertainty and incremental value of those estimates, and knows when evidence is inadequate. A price forecast alone is not the product. Potentially useful targets include conditional volatility, tail losses, liquidity, executable spread and cost, fill probability, forecast reliability, data defects, and the relative attractiveness of permitted strategies. A system that reliably rejects economically unsupported strategies may create more value than one that generates many weak signals.

The ideal minimal unit is a versioned decision experiment: available information at an explicit decision timestamp; label horizon and publication/availability timing; a declared action set; a simple baseline; a realistic cost and feasibility model; an immutable train/validation/test protocol; all attempted variants; and outcomes in both predictive and economic units. Complex modeling earns its place only if it improves a relevant decision after conservative costs, risk exposure attribution, and uncertainty. The system should allow a no-model or no-action result to win.

## Capability model

1. **Point-in-time data contracts.** Every feature has source event time, receive time where relevant, usable time, revision policy, units, venue/instrument identity, missingness and quality flags. Dataset membership includes delisted or unavailable instruments when appropriate. Model training never silently repairs unavailable future information.
2. **Target contracts.** Specify whether the target is price level, return, excess return, direction, rank, quantile, event probability, volatility, cost, or operational anomaly. Specify mark-to-market versus executable realization. A high accuracy result on a persistent level must not imply economic edge in returns. Unit conversion and exposure controls are part of target meaning.
3. **A baseline ladder.** Begin with no action; passive or fixed permitted allocation; last value/seasonal value; unconditional mean or quantile; deterministic financial rules; then regularized linear/GLM and small tree/boosting models. Use volatility scaling or deterministic cost thresholds before richer forecasting. Sequence architecture is a hypothesis, not a default.
4. **Chronological model selection.** Fit all imputation, scaling, feature selection, calibration and hyperparameters inside each training window. Reserve temporal validation, then untouched test or prospective observations. Handle overlapping labels by timestamps and horizons rather than a universal guessed gap. Separate architecture choice, tuning, and final confirmation. Log all seeds, failed runs, discarded variants and compute budgets.
5. **Multiple evaluation layers.** Report forecast loss, probabilistic scoring and calibration, rank stability, decision utility, transaction costs, capacity, turnover, drawdown and risk attribution separately. A model may rank assets well but have unusable magnitudes; a calibrated forecast may be too weak to overcome costs; a profitable historical policy may merely load on broad market or currency exposure. Neither predictive nor trading metrics subsume the others.
6. **Uncertainty and abstention.** Distinguish aleatoric uncertainty, parameter uncertainty, dataset limitations and shift. Assess conditional calibration by regimes and slices where sample sizes allow. Coverage averaged over time is not a hard per-decision safety guarantee. Abstention reduces participation but must itself be measured for selection bias, opportunity cost and failure under shift.
7. **Drift and model health.** Monitor feature, target, residual, calibration, cost and decision distributions; distinguish schema corruption from genuine market change. A drift alarm triggers diagnosis and a bounded fallback, not automatic deployment of a new model. The same monitor cannot prove its own economic usefulness without held-out incidents and false-alarm accounting.
8. **Reproducible model interfaces.** Train/serve parity, feature ordering, units, model version, training cutoff, hyperparameters, dependency versions, data hashes, calibration state and fail behavior must be explicit. A candidate model returns a forecast plus metadata; independent deterministic policy/risk components decide what is admissible.
9. **Marginal data value.** Purchase or collect data only with a hypothesis and incremental ablation. More years are not automatically more independent examples; more correlated instruments are not independent replications. Quote/fill/cost and data availability records may be more valuable than another social or macro feature. Availability, rights and engineering costs belong in the comparison.
10. **Governed scientific assistance.** Automated agents may retrieve literature, propose testable hypotheses, generate sandbox code and check reproducibility. They must not overwrite data splits, suppress failed trials, relax acceptance gates or declare causal/financial validation from narrative plausibility. A complete trial ledger and independent evaluation limit this failure mode.

## Alternatives before learning

Under scarce resources, build a dataset and validation workbench first. Deterministic schema, staleness and unit checks solve many data-quality problems better than an anomaly model. Fixed no-trade bands and turnover budgets can dominate weak forecasts. EWMA or rolling quantiles may be adequate for initial risk/cost estimates. A constrained optimizer using robust inputs may be superior to an end-to-end predictor. Economic exposure decomposition may reveal that simple hedging or passive exposure explains an apparently complex strategy. Human review of a small number of documented experiments can outperform an automated search that floods a finite history with hypotheses.

Three viable futures are (a) a small transparent research validator that detects unsupported claims, (b) a decision-support platform for cost/risk/data quality rather than price direction, or (c) a broader multi-task forecasting laboratory. Only the first two are presumed plausible with limited data. None requires new live trading authority.

## Initial model-family screen

| Family | First relevant use and simpler comparator | Initial disposition and evidence requirement |
|---|---|---|
| Linear, ridge/lasso/elastic net, GLM | Return, direction, volatility/cost proxy; compare unconditional mean and financial rule | Mandatory small-data benchmark; inspect stability and calibration |
| Trees, random forest, boosting | Nonlinear tabular interactions in returns, cost or operational data; compare regularized linear | Bounded experiment with equal tuning budget; limit depth and leakage |
| SVM/kernel ridge/GP | Smooth low-dimensional relationships and uncertainty; compare linear model | Screen computational scaling, kernel misspecification and calibration; small-data experiment only |
| Bayesian/hierarchical/state-space | Partial pooling across instruments, latent volatility and uncertainty; compare shrinkage/EWMA | Potentially useful when heterogeneity and priors are explicit; posterior does not remove misspecification |
| MLP, GRU/LSTM, TCN | Sequence information beyond hand-coded lag features; compare linear lags and boosting | Defer default use until sequence ablation and temporal generalization justify capacity |
| Transformers, neural state-space, mixture of experts | Long context, many series or distinct regimes; compare TCN and small global models | Defer at limited scale; require data and context-length evidence, frozen compute budget |
| Time-series foundation/transfer models | Cold-start probabilistic forecasting, auxiliary volatility/liquidity tasks | Frozen zero-shot challenger first; audit pretraining overlap, units, domain mismatch, license and inference cost |
| Self-supervised, contrastive, autoencoder/VAE | Representation or data-quality assistance with scarce labels and abundant relevant raw data | Defer unless measurable downstream decision gain; reconstruction quality alone insufficient |
| Graph neural networks | Known point-in-time instrument/issuer/venue relations | Explicit economic network and regularized factor baseline first; learned adjacency can be leakage |
| Ensembles and dynamic selection | Error diversification; compare equal-weight forecasts | Small fixed ensemble plausible; adaptive weighting needs own holdout and full trial accounting |
| Online/continual/meta-learning | Adaptation to changes; compare scheduled rolling refit and decay weighting | Offline replay first; quantify forgetting, false alarms, update latency and safety fallback |
| Anomaly, OOD and change-point models | Defects, outages, exceptional costs and residual failures | Deterministic contracts and robust statistics first; evaluate incident recall and false-alarm burden |
| Quantile/probabilistic/conformal models | Forecast distributions and abstention | Evaluate scoring and conditional/temporal coverage; do not assume exchangeability |
| Causal and hybrid financial models | Intervention, policy attribution, structural invariance | Explicit identification assumptions; observational prediction alone cannot identify interventions |
| Symbolic regression, evolutionary search, neuro-symbolic | Interpretable hypotheses and constraints | Limit search multiplicity; compare fixed financial formulas; defer broad alpha mining |
| AutoML, automated science and generative market models | Reproducible candidate search and stress scenarios | Bound budgets and keep independent evaluator; generated scenarios cannot validate real profitability |

RL, offline RL, decision transformers, contextual bandits and control-policy learning belong to the separate RL reviewers. Supervised forecasts can inform those systems, but predictive performance does not validate an RL policy.

## Independent falsifiable hypotheses

- H1: Improving target/feature timing and evaluation integrity changes conclusions more than substituting a richer architecture.
- H2: A low-turnover cost-aware use of a weaker forecast can outperform a high-turnover use of a more accurate forecast; this is contingent on cost and regime, not universal.
- H3: Auxiliary forecasts of volatility/cost and data-quality risk provide a more credible first application than unconditional directional alpha.
- H4: Any apparent cross-instrument return edge shrinks after broad market/currency/common-instrument exposure controls.
- H5: Small ensembles and regularized baselines are difficult to beat consistently once tuning trials, uncertainty and temporal shift are included.
- H6: A foundation model may reduce engineering effort for a forecasting baseline without delivering incremental economic value.

## Planned bounded experiment and adoption gates

Use a fully declared synthetic sequence with a known conditional mean, dependent features, configurable transaction cost and one announced regime shift. Compare no-trade and mean baselines with regularized linear and one small nonlinear family under chronological inner validation. Precommit all seeds, model candidates, feature sets, costs, metrics and failure cases before computing results. Report out-of-sample MSE/rank and cost-adjusted policy outcomes separately, including uncertainty across independent generated worlds and negative scenarios. This is a controlled methodological demonstration, not market evidence or a replication of an external trading paper.

No adoption without (i) causally available inputs/labels, (ii) auditable complete trials and untouched evaluation, (iii) useful improvement against simple baselines after realistic costs and exposure attribution, (iv) calibration/shift/fallback evidence proportionate to use, (v) acceptable licensing and dependency/security burden, and (vi) independent financial constraints. A speculative upside cannot compensate for a failed hard gate.

## Scope and uncertainty

Actual data volume, venue constraints, model interfaces and validation quality are not yet known. This freeze deliberately makes no repository-specific assertions. Subsequent research may revise these priorities; revisions will be recorded in the research report rather than changing this frozen file.
