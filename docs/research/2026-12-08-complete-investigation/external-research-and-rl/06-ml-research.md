# G4 review: learning systems should earn their place at the decision boundary

**Non-RL machine learning, calibration, drift, data value, foundation models and scientific automation**

Reviewer G4 • 8 December 2026 • Repository commit 3459570ee606ccaf9a794bd7588503891012242f

## Executive assessment

TradingGYM has a more credible opportunity as a transparent laboratory for deciding **when a model helps, when a simpler rule is sufficient, and when the evidence is inadequate** than as a platform that continually adds predictive architectures. Preserve its availability checks, explicit paper-only scope, data-only model artifacts, negative experiment results and paired economic comparisons. Connect these strengths through a consistent target and evaluation contract.

The most useful immediate additions are a small common baseline suite, outcome-based calibration where uncertainty is needed, dependence-aware inference for overlapping labels, a ledger of incremental data value, and model monitoring that distinguishes input shift from deterioration in the relationship being predicted. Deep learning is a candidate within that system; it is not the organizing principle.

This review executed a preregistered controlled comparison. In the stationary linear scenario, full ridge regression reduced forecast error relative to a slow-only ridge model. With a fixed long/flat policy, however, turnover costs reversed the economic ranking. At a hypothetical cost of 10 basis points per unit turnover, the full model produced **0.3505 basis points per synthetic step**, versus **1.4953** for the slow-only model. Their paired difference was **−1.1448**, with a descriptive 95% bootstrap interval of **[−1.4180, −0.8709]** across independent seed worlds. At zero cost, the full model won by 2.1818 basis points per step. This is a controlled methodological result, not a financial return forecast or a market strategy backtest. [G4-E1]

The repository's own historical GRU study contains a parallel warning. Its reported volatility forecast error improved substantially while the portfolio comparisons did not establish positive incremental utility; its execution GRU also trailed its static passive comparator. These stored reports are useful negative evidence to preserve, but this reviewer did not reproduce their underlying market runs. [G4-R08]

Two distinctions materially change the interpretation of current capabilities:

- The path named “conformal” in the v2 sizing code uses recent raw prediction percentiles. It does not construct an outcome-calibrated prediction set or provide a coverage guarantee. The correct current description is **score-percentile sizing**. Other modules separately calculate empirical coverage or realized-error uncertainty, so it would be incorrect to claim the entire project lacks calibration-related capability. [G4-R03, G4-R06, G4-R10]
- A safe model loader and a trained research model are different capabilities. The bounded Decimal inference module accepts RIDGE, shallow GBDT and GRU manifests. The NumPy research GRU uses a different schema, normalization behavior and update-gate convention. An explicit conversion and differential inference contract is needed before treating them as interchangeable. This is not a finding that either implementation is intrinsically wrong. [G4-R01, G4-R04]

External evidence supports a selective approach. Nonlinear models can improve financial prediction in large panels, while strong regularized, tree and econometric baselines remain essential. Recent financial foundation-model studies do not establish class-wide superiority, and their forecast gains do not imply executable local value. A modern tabular foundation-model result also cautions against the opposite blanket claim that trees must always win. [G4-S01, G4-S04, G4-S06, G4-S08, G4-S17]

### What this review established

| Evidence class | Established here | What remains unestablished |
|---|---|---|
| Independently executed controlled evidence | Forecast-versus-utility ranking reversals, a nonlinear positive case, a reversal failure case and a null case in a fully specified synthetic experiment | Any market profitability, venue cost realism, GRU or foundation-model superiority |
| Source-verified repository facts | Model/label construction, artifact checks, chronological calibration, raw-score sizing, forecast/PSI/shadow diagnostics and stored result claims | Authenticity and completeness of underlying market data; reproduction of historical study results |
| Externally supported methods | Proper scoring, chronological preprocessing, adaptive conformal concepts, baseline comparisons and bounded learning workflows | That every published assumption or benchmark transfers to the project's markets |
| Proposals and hypotheses | Data-value priorities, auxiliary targets, family screening, adoption gates and experiments below | Measured local benefits; scientific originality; operational readiness |

The independent first-principles assessment was frozen before repository, old-audit or other-review inspection. Its SHA256 is **18d499438dcfc4644f90f795b2f17b5dbd1818b7613d26189fb1d31efbf3f6eb**. Subsequent findings refine that assessment; the frozen document was not edited.

## 1. Define the decision before choosing the model

A useful forecast concerns a particular quantity, observation clock and horizon. Price levels, returns, excess returns, probability of a positive trade, maximum adverse movement, volatility, cost and fill probability are different targets. Their losses and their decisions should differ.

For an action a, a simplified research objective is expected gross payoff minus transaction cost, impact, financing, risk penalty and the cost of information or computation. The permitted action set also matters. A long/short equity result cannot be transferred to a spot-only instrument by retaining its headline Sharpe ratio. Neither a cost estimate nor a probability estimate grants execution authority.

The relevant assessment has at least six separate layers:

| Layer | Appropriate questions and measures | Frequent invalid inference |
|---|---|---|
| Point forecast | Error against mean/last-value/statistical benchmark; target scaling; horizon and slice stability | Small level error proves return predictability |
| Distribution and probability | Brier/log score, quantile loss, CRPS or interval score as applicable; reliability, width and sample counts | A confidence score, seed average or wide interval is calibrated uncertainty |
| Ranking | Rank IC/AUC with date-grouped uncertainty and economic exposure controls | Good ordering implies accurate magnitudes, profitable sizing or capacity |
| Feasible policy | Net paired outcome, turnover, participation, cash use, drawdown and constrained actions | A forecast winner is automatically a policy winner |
| Implementation | Latency, fill eligibility, partial fills, cost uncertainty, market impact and capacity | Simulated marks or top quotes are executable fills |
| Incremental economic exposure | Relative performance against common market, currency, sector, issuer and deterministic strategy exposures | Gross common-factor exposure is a new independent alpha |

Proper scoring rules provide a principled way to evaluate stated predictive distributions, including the trade-off between interval width and coverage. They do not replace the policy's economic objective. [G4-S12] AUC and rank correlation also do not identify the payoff magnitudes on which sizing depends. These distinctions motivate joint reporting, not choosing one universal score.

For this project, retain a baseline ladder: cash/no action; the exact ungated financial rule; an unconditional forecast; rolling/EWMA or other target-appropriate statistical forecasts; regularized linear/GLM; one shallow boosting family; then the existing GRU. A new model must receive the same data, clocks, permitted actions and tuning opportunity. This ordering is an engineering and scientific judgment, not a claim that the first model always wins.

### Honest chronology and uncertainty

Fit scalers, imputers, feature selection, calibration and hyperparameters inside the training portion of each chronological split. Official scikit-learn guidance supports this separation, but its generic row-count gap does not infer a financial label's ending timestamp or group simultaneous assets. A project wrapper should split by timestamp and exclude labels that overlap the next evaluation window. [G4-S09]

An historical holdout can become part of the research process after repeated inspection. Mark its changed status rather than preserving the label “independent” indefinitely. Report all candidate families, feature variants, seeds, thresholds and discarded runs. Inference should reflect overlapping horizons, common dates and cross-asset dependence. A row is not automatically an independent observation.

Calibration deserves its own contract. Adaptive conformal inference uses realized conformity scores and an explicit coverage target; its broad long-run frequency guarantee is distinct from conditional protection for each decision. [G4-S03] Post-hoc calibration can deteriorate under shift, and averaging a few seeds does not eliminate epistemic uncertainty or unknown data problems. [G4-S13] Abstention should be evaluated for participation, missed opportunities and failure under shift, not praised solely because it reduces the number of actions.

## 2. Repository capability reconciliation

The following mapping is based on actual source at the pinned commit. Exact source URLs and read depths are in 06-ml-sources.json.

| Capability and evidence | What exists | Interpretation and next step |
|---|---|---|
| Compact GRU and tests — G4-R01 | Pure NumPy, one recurrent layer; Huber regression or binary log loss; training-only scaling; Adam, clipping and L2; JSON checks; three-seed average | Preserve as a research reference. The toy learning test predicts its training examples; it validates learnability/round-trip behavior, not generalization. Seed averaging reduces one source of variation; it does not eliminate it. |
| Breakout features and labels — G4-R02 | 36 two-hour steps; returns, ranges, volume, BTC-relative return, daily breadth and candle direction; v2 adds acceleration/compression/cross-sectional features | Require a documented decision-time join and ablate sequence information. Normalizing a complete prior window at the final decision is not itself lookahead. |
| Binary/path targets — G4-R02 | Binary 24-hour return threshold of 0.0032; v2 path-PnL label invokes a modeled long trade with fixed leg cost 0.0016 and maximum 24 two-hour holding bars | Distinguish forecast target from the actual deployed sizing, venue cost and constrained portfolio outcome. “Exact” means exact for that path simulator, not market execution truth. |
| Frozen journals — G4-R03 | Fixed three seeds, hidden size 12, 24 epochs; minimum 80 episodes; 48-hour cutoff filter; file hashes/cohort checks in shadow journals | A minimum count is a runtime eligibility check, not a power calculation. Capture dataset/label/feature provenance and independent baseline evidence. No claim of funded authority is made here. |
| Score-percentile sizing — G4-R03 | Percentiles at approximately one-third and two-thirds of recent forecast scores; v2 seeds from model predictions on training episodes | Rename current semantics. The extractor emits episodes instrument by instrument, so the final 100 array entries also need not be the latest 100 across the panel. This is a recency/composition issue, not proof of future leakage. |
| Safe weights — G4-R04 | Bounded JSON, feature order, cutoff and input hashes; bounded shallow trees; Decimal inference; no external model runtime needed to score | Preserve. Add explicit schema adapters and inference parity before moving a research model into this interface. The GRU gate convention and clipping/output scaling must be mapped. |
| Daily feature and logistic gate — G4-R05 | Causal daily close-based features, unlabeled tail, horizon-aware purging, expanding calibration folds, train-only scaling and isotonic calibration | Stronger baseline infrastructure than a GRU-only reading suggests. The normal lower confidence bound openly ignores overlapping-label dependence but still enters its PASS rule; fix inference before using that mark as acceptance evidence. |
| Forecast scoring — G4-R06 | Forecast issuance/target/resolution times; future/unresolved outcomes excluded; MAE/RMSE/MAPE, empirical interval coverage and Brier score | Preserve explicit caveats. Extend to target-appropriate scales, proper interval/distribution scores and dependence-aware slices; do not aggregate heterogeneous targets into one error average. |
| Temporal/factor/rule diagnostics — G4-R06 | Chronological 70/30 paper selection, one-period purge, cash candidate, explicit non-independent status; factor rank diagnostics, volatility targeting and no-trade-band prototypes | Use as foundations. A one-period purge is not a general substitute for the actual label/holding interval; reuse the stronger timestamp semantics where applicable. |
| Drift — G4-R07 | PSI on spread and one-minute returns with conventional bands; matched, on-demand paper shadow-return drift with explicit nonautomatic scope | Preserve honest scope. Add realized forecast/cost error and false-alarm/detection-delay evaluation. Stable inputs do not guarantee a stable relationship to outcomes. |
| Outcome-based uncertainty — G4-R10 | Chronological forecast-vintage collection, nonoverlapping realized forecast error receipts and shrunk covariance-based uncertainty | Useful existing foundation. Do not describe the raw-score percentile path as the project's only uncertainty mechanism. |
| Dependency boundary — G4-R09 | NumPy/scikit-learn fitting dependencies are in a research group, separate from the installed application | Preserve the lightweight application boundary; a model challenger need not become a core runtime dependency. |

For the inspected architecture, the trainable parameter count is 697 per six-input, 12-hidden-unit GRU and 877 per 11-input version, calculated directly from its parameter shapes. This comparison with the 80-episode eligibility floor motivates careful regularization and benchmark design; parameter count alone does not prove overfitting. Effective sample size depends on overlapping sequences, common market shocks and label horizons. [G4-R01–G4-R03]

### Repository evidence should influence priorities

The stored GRU study reports 20,182 out-of-sample volatility samples and lower GRU forecast RMSE, but its paired portfolio uplift is negative with intervals crossing zero and is explicitly marked as not established. The breakout study reports AUC 0.5578 on 746 scored episodes. Its execution study reports AUC 0.4831 and a static p35 execution comparator slightly better than the GRU route. These facts are claims in the committed report, generated on 24 November 2026; they are not new independent reproductions. [G4-R08]

The appropriate consequence is to preserve the failed and mixed results, ask why the forecast affects the downstream decision as it does, and compare with stronger simple alternatives. A result can be valuable scientific evidence even when it does not support adoption.

An optional targeted pytest invocation could not start because the selected primary runtime lacked pytest. No installation was made and no repository-test pass is claimed. Source inspection and the separately executed controlled experiment support the conclusions stated here.

## 3. External evidence and model-family screen

The screen below covers every non-RL family in the external brief. “Defer” means that a prerequisite or convincing comparison is missing; it does not assert that the method is ineffective in every financial setting.

### Families worth using as baselines or bounded near-term experiments

| Family | Useful target and simple comparator | Data, failure and maintenance considerations | Disposition |
|---|---|---|---|
| Linear, ridge, lasso, elastic net | Return/cost estimates, lagged forecasts; compare unconditional mean and financial rule | Low compute, transparent coefficients; correlated predictors and regime-dependent coefficients still require regularization and temporal assessment | Adopt as core baselines; select shrinkage inside training windows |
| GLM, logistic and calibrated classification | Probability a fixed proposed trade succeeds; compare unconditional win rate and ungated rule | Probability does not capture payoff size; class imbalance and sparse calibration bins matter | Refine existing logistic baseline; fix overlapping-label inference |
| Shallow trees and gradient boosting | Tabular interactions in costs, risk and conditional returns; compare regularized linear | Efficient nonlinear challenger; vulnerable to noisy interactions, tuning multiplicity and unstable splits | Experiment with one constrained family and a fixed budget |
| Random forests | Bagged nonlinear prediction and variable interaction check; compare boosting and ridge | Additional family only if it tests a distinct hypothesis; importance measures are not causal explanations | Screen within a later budget; do not accumulate redundant models |
| SVM and kernel ridge | Small/moderate low-dimensional nonlinear tasks; compare ridge and shallow boosting | Kernel/hyperparameter sensitivity; training scale can become costly; probability calibration separate | Defer unless specific residual structure suggests a kernel |
| Gaussian processes | Smooth small-data cost/risk surrogate with probabilistic output; compare linear model and rolling interval | Kernel and likelihood assumptions determine uncertainty; exact dense methods scale poorly; approximate methods add burden | Small targeted experiment only, not a default market oracle |
| Bayesian and hierarchical models | Pool related instruments' cost or volatility estimates while representing heterogeneity | Priors and pooling may help sparse groups; misspecification and wrong pooling remain; posterior width is not guaranteed calibration | Adapt when group structure and priors are explicit |
| Classical state-space/Kalman, regime models | Latent trend/volatility or measurement noise; compare EWMA and fixed regimes | Interpretable structure but regime labels can be unstable and detected late | Targeted statistical benchmark; do not infer a tradable regime merely from clustering |
| Quantile/probabilistic and conformal methods | Downside/cost intervals and abstention; compare unconditional/rolling quantiles | Need outcome-resolved calibration, width/proper-score reporting, delayed-label treatment and shift analysis | Refine semantics first; bounded calibration experiment |
| Fixed ensembles | Average complementary forecasts; compare each member and no ensemble | Benefit comes from complementary errors, not model count; same noisy data can correlate all errors | Test a two-member equal-weight baseline before learned weighting |
| Online/incremental learning | Rolling risk/cost updates; compare scheduled refit and decay weighting | Temporal test-then-update order, delayed labels, forgetting and update instability matter | Replay offline first; no automatic operational update |
| Anomaly, OOD and change-point methods | Data defects, unusual spreads/costs and model failure; compare deterministic checks, robust z-scores and EWMA | False alarms, incident labels and unseen failures limit assurance; feature OOD is not concept-drift detection | Extend existing diagnostics; require incident/false-alarm evaluation |
| Explainable AI | Diagnose feature use, stability and model failures; compare coefficients, ablations and economic exposure regressions | Attribution can change with correlated features; persuasive explanations do not establish causality or truth | Adopt simple diagnostics; use more elaborate attribution only for a clear question |
| Hybrid financial/statistical/ML models | Learn a residual, cost correction or risk input while retaining explicit accounting/constraints | Clear decomposition aids interpretation; overlapping responsibilities can still double-count costs or risk | Prefer bounded advisory components over unrestricted end-to-end decisions |

Large historical financial panels provide evidence that nonlinear interactions can matter, while broad tabular benchmarks make trees a serious challenger. Their different data scale and targets preclude declaring a winner for TradingGYM from either paper. [G4-S01, G4-S04] The newer TabPFN paper provides a genuine counterexample to treating historical tree dominance as a permanent law, but its author benchmark still does not establish financial temporal generalization or economic utility here. [G4-S08]

### Families that require stronger data or a sharper hypothesis

| Family | Plausible use and mandatory comparator | Prerequisite and main failure mode | Disposition |
|---|---|---|---|
| MLPs | Small global nonlinear tabular model; compare boosting/ridge | Enough independent dates and matched regularization; can learn nuisance interactions | Bounded later challenger |
| GRU/LSTM | Temporal dependence beyond last-bar/lagged summaries | Sequence-order and context-length ablations; overlapping windows inflate apparent sample size | Preserve existing GRU as research reference; no automatic expansion |
| Temporal convolutional networks | Causal fixed-window temporal patterns; compare GRU and flattened lags | A small architecture with equal tuning/compute budget; nonfinancial sequence results do not prove finance transfer | One later challenger if sequence value is established [G4-S18] |
| Transformers | Long context or rich covariates across many series | Strong linear/TCN baseline, actual long-context benefit and independent temporal holdout | Defer default use; historical DLinear and counter-benchmarks show setup sensitivity [G4-S02, G4-S07] |
| Neural state-space architectures | Efficient long contexts | Long context must add information; faster sequence computation does not manufacture signal | Defer; no local evidence justifies another architecture |
| Time-series foundation models | Frozen zero-shot auxiliary forecasting, cold-start and error diversification | Pin checkpoint, inspect corpus/cutoff overlap, units/covariates/calibration, license and inference cost | Bounded frozen challenger later; no own pretraining [G4-S05, G4-S06, G4-S17, G4-S22] |
| Self-supervised/representation/contrastive learning | Represent abundant relevant unlabeled streams when labels are scarce | Pretraining chronology and economically valid augmentations; downstream gain over raw/engineered features | Defer until data abundance and downstream task are demonstrated [G4-S15] |
| Autoencoders/VAEs | Compression or anomaly assistance | Compare PCA/robust reconstruction and deterministic defects; reconstruction may learn irrelevant high-variance structure | Defer broad use; small monitoring experiment only |
| Graph neural networks | Known point-in-time issuer/venue/asset relationships | A real economic graph and a factor/network-statistic baseline; learned adjacency may encode future membership or common exposure | Defer until graph information adds value beyond factors |
| Mixture of experts | Heterogeneous asset/regime tasks | Sufficient observations per expert; compare fixed group models and simple pooling; unstable gating can create churn | Defer at current evidence level |
| Meta-learning and transfer | Share across related instruments/tasks | Define relatedness, leave-group/time-out tests and source overlap; negative transfer is plausible | Prefer hierarchical pooling or a frozen shared model first |
| Continual learning | Preserve useful knowledge under long sequences of tasks | Measure forgetting and adaptation against rolling refit; sparse rare regimes undermine evaluation | Defer specialized continual architecture |
| Dynamic model selection | Adapt forecast weights or choose specialists | A new policy with its own trial/holdout burden; compare equal weights and one fixed model | Defer until fixed ensemble has reliable incremental benefit |
| Generative models and market “world models” | Stress scenarios and controlled simulator testing | Match known statistics and preserve rare events; generated data cannot confirm its own simulator's realism | Adapt for stress testing only; reject as profitability evidence |
| Evolutionary algorithms and genetic programming | Search a small explicit formula space | Full search census, complexity penalty and untouched confirmation; many formulas overfit finite history | Defer broad alpha mining; bounded hypothesis generation only |
| Symbolic regression | Interpretable candidate formulas | Compare known economic formulas; readability does not remove selection bias | Small sandbox hypothesis tool only |
| Neuro-symbolic systems | Combine learned estimates with explicit financial constraints | Keep invariants independently enforced; semantic labels cannot substitute for proofs | Adapt the separation-of-duties idea; defer elaborate architecture |
| AutoML | Reproducible bounded comparison | Freeze family/feature/threshold/search budgets; all failures retained; no holdout recycling | Adopt limited orchestration, reject unbounded search |
| Causal inference/causal discovery | Intervention questions, measurement and policy attribution | State identification assumptions and counterfactual support; predictive importance is insufficient | Use causal reasoning now; defer unsupported causal trading claims [G4-S21] |

RL, offline RL, Decision Transformers, contextual bandits and control-policy learning are intentionally assigned to the separate RL reviews. Supervised predictions can provide inputs; neither their accuracy nor this review's synthetic results validate an RL policy.

### Foundation-model claims deserve task-specific tests

Chronos demonstrates a credible pretrained probabilistic forecasting interface and transferable structure on general benchmarks. Its current software supports richer multivariate/covariate tasks, and the repository declares Apache-2.0 licensing. These are engineering capabilities, not local alpha evidence. Exact checkpoint rights, training provenance and dependencies still require review. [G4-S05, G4-S22]

The recent finance-specific return study reports weak off-the-shelf results and improvements in selected finance-native settings. It also explicitly distinguishes large gross results from implementation costs; its displayed daily position-based deductions are not turnover-based executable cost estimates. [G4-S06] The November 2026 volatility preprint finds strong econometric benchmarks remain competitive and the best small model's illustrative economic gain is modest before costs. It motivates testing a simple forecast combination, not assuming all TSFMs win. That preprint is provisional, has unresolved citation placeholders in extracted text, and does not fully exclude pretraining contamination. [G4-S17]

A defensible first foundation-model question is therefore: “Does one pinned small model improve a declared risk/cost forecast and the associated bounded decision, relative to a simple statistical baseline, enough to justify its compute and maintenance?” Training a proprietary foundation model from scratch is not supported by the reviewed data or evidence.

## 4. Controlled experiment G4-E1

### Protocol and reproducibility

The configuration and all data-generating parameters were saved and hashed before results. One run evaluated 32 seed draws in four prespecified scenarios. The same seed's random draws are reused across scenarios, which supports controlled comparisons; the 128 scenario-world configurations are not 128 mutually independent random experiments.

There are 2,400 observations per scenario/seed. Inner training uses indices 0–1,198, validation 1,200–1,598, final refitting 0–1,598, and test 1,600–2,399. One unused index separates each boundary. All scaling is fitted within its training prefix. Family hyperparameters are selected by validation MSE, then frozen before the test.

The candidate models are zero, training mean, slow-only ridge, full ridge and shallow histogram boosting; the true conditional mean is an unattainable information reference. Ridge families each have three alpha candidates; boosting has three depth candidates with all other settings fixed. The experiment includes linear, nonlinear, fast-signal-reversal and null scenarios, five cost levels and two fixed long/flat policies.

Policy outcomes use additive unit-exposure returns. Costs apply to entry, position changes and terminal liquidation. No leverage, shorting, borrowing, impact or real venue fills are modeled. The deterministic hysteresis rule enters when the forecast exceeds one-sided cost, exits below negative cost and otherwise retains the position; it is not claimed to be a multi-period optimal policy.

Artifacts contain **1,920 census records**: 1,152 inner fits, 384 final refits and 384 fixed-reference records. There are **7,680 evaluation summary records**, not 7,680 individual actions. The **614,400 saved forecast rows** repeat **102,400 scenario/time outcome records** across six forecasts; they are not independent samples. Uncertainty is computed across the 32 independent seeds within each scenario, with 2,000 paired bootstrap resamples. Intervals are descriptive and not multiple-comparison-adjusted discoveries.

Configuration SHA256: 65e055225b6611d6900f19837cfa254a88b6c797c84723617470b5b922c0b092

Experiment code SHA256: 3acec501cb437128d77b62dafa019673207648e0aaf3bd6712ab3ee6cc21370a

### Results

The following table uses the raw positive-forecast long/flat policy and cost of 10 bps per unit turnover. Forecast loss is divided by the zero forecast's MSE; lower is better. Net outcome is in basis points per synthetic step, not annualized investment performance.

| Scenario | Model | Relative MSE | Rank correlation | Net bps/step | Turnover/step |
|---|---|---:|---:|---:|---:|
| Stable linear | Slow-only ridge | 0.9811 | 0.1235 | 1.4953 | 0.0705 |
| Stable linear | Full ridge | 0.9304 | 0.2514 | 0.3505 | 0.4031 |
| Stable linear | Boosting | 0.9370 | 0.2421 | 0.1354 | 0.4125 |
| Stable nonlinear | Slow-only ridge | 0.9811 | 0.1215 | 1.5234 | 0.0714 |
| Stable nonlinear | Full ridge | 0.9853 | 0.1112 | −0.0801 | 0.2072 |
| Stable nonlinear | Boosting | 0.9467 | 0.2048 | 0.3681 | 0.3317 |
| Fast reversal | Slow-only ridge | 0.9813 | 0.1212 | 1.5052 | 0.0705 |
| Fast reversal | Full ridge | 1.1469 | −0.1238 | −6.0021 | 0.4031 |
| Fast reversal | Boosting | 1.1110 | −0.1310 | −6.2569 | 0.4125 |
| Null | Slow-only ridge | 1.0012 | −0.0052 | −0.6330 | 0.0500 |
| Null | Full ridge | 1.0049 | 0.0072 | −4.1616 | 0.4398 |
| Null | Boosting | 1.0066 | 0.0064 | −4.0963 | 0.4352 |

The no-action result is zero net outcome and zero turnover throughout. The mean baseline and oracle are retained in the complete results, including cases where finite-sample noise produces positive gross outcomes under the null.

Four findings matter:

1. **Forecast and policy rankings differ.** In the stable linear case, full ridge improves MSE in all 32 seeds, but at 10 bps it beats slow-only ridge's raw-policy outcome in only 3 of 32. The paired net difference changes from +2.1818 bps/step at zero cost to −1.1448 at 10 bps.
2. **Nonlinearity can help, conditionally.** In the nonlinear scenario boosting improves MSE over full ridge by 6.72 × 10⁻⁷, with a paired interval for the difference of [−7.52, −5.93] × 10⁻⁷. It also beats full ridge's raw policy at 10 bps, yet remains below the slower ridge rule. The experiment does not support a universal linear-model victory.
3. **Policy design can recover some value without changing the model.** Full ridge with fixed cost hysteresis earns 1.9502 bps/step in the stable linear case at 10 bps, versus 0.3505 under the raw rule. The mean improvement is 1.5998, interval [1.3689, 1.8545]. This does not establish optimality or guarantee improvement for every scenario and policy.
4. **Cost control cannot repair a reversed signal.** Under reversal, hysteresis improves full ridge from −6.0021 to −1.3037 bps/step, still below no action. The feature-generating distribution has not changed; the relationship to the outcome has. A feature-only OOD monitor is therefore insufficient for this failure by construction.

![Synthetic cost sensitivity across four preregistered scenarios](06-ml-experiment-figure.png)

The experiment establishes a counterexample to the claim that lower forecast error guarantees a better economic decision. It does not estimate how frequently the same ranking reversal will occur in TradingGYM's data, set a realistic fee assumption, validate capacity, or rank GRUs and pretrained models. No market data or external model was installed. No favorable DGP tuning or rerun followed the results.

## 5. Data with the highest likely marginal value

The ordering below is a hypothesis from decision requirements and the inspected implementation, not a measured vendor ranking. Evaluate additional data by its paired held-out effect on the fixed decision plus the cost of collecting, licensing, maintaining and using it. Avoid comparing a richer-data/new-model/new-policy package with a poorer-data/old-policy package and attributing every difference to data.

| Priority | Data family | Why it can change a decision | Minimal ablation or gate |
|---|---|---|---|
| 1 | Availability timestamps, revisions, quality/missingness and instrument identity | Determines what could actually be known and prevents invalid label/feature joins | Rebuild features from immutable vintages; measure exclusions and decision changes; never fill missing labels with zero |
| 2 | Venue-specific spreads, quoted sizes, fees, latency and matched execution observations | Determines whether a weak predicted edge survives costs and is feasible | Same forecasts/policy, paired conservative cost scenarios; distinguish observed fill information from counterfactual fill assumptions |
| 3 | Instrument membership, listing/delisting, borrow/margin/funding terms where applicable | Changes the feasible universe and avoids surviving-instrument or unavailable-action bias | Point-in-time universe and action-set replay; report excluded and missing cases |
| 4 | Aligned market/currency/common-exposure benchmarks | Separates new signal from BTC/crypto beta, quote-currency movement, metal exposure or shared issuer risk | Paired factor/exposure attribution with horizon and units aligned; residual forecast benchmark |
| 5 | Longer prospective labeled outcomes across independent regimes | Tests frozen models and calibration when history has already been searched | Power planning from independent dates/regimes; record all abstentions and delayed/unresolved labels |
| 6 | Richer order-book/trade event data | Can support cost/fill/adverse-selection tasks that candles cannot identify | Collect only if the execution question needs it; compare top-quote/simple imbalance baselines first |
| 7 | News, social, macro, on-chain and other alternative features | May add information, but timing, revisions, rights and search multiplicity are substantial | One declared feature family, availability audit, leave-time/venue-out checks and costed incremental ablation |

DeepLOB is a useful example of architecture matching information: it models detailed order-book spatial and temporal structure. Its reported prediction task does not imply that a candle or sparse top-quote dataset supports the same representation or executable gain. [G4-S16]

More instruments can add breadth but also more observations of the same market shock. More sequence windows can add rows while repeating almost the same information. More old history can increase regime mismatch. Report unique timestamps, independent market periods, instrument groups, overlapping-label counts, missingness and effective decision participation alongside raw sample size.

A productive alternative to buying features is to collect the outcomes of a small number of frozen, documented research candidates. This improves the ability to assess failure and calibration even if no forecast wins. Such a dataset can also differentiate TradingGYM as a research-validation tool.

## 6. Eight actionable recommendations

The machine-readable 06-ml-recommendations.json contains all **17 required recommendation fields** for each item, **16 ordinal scores**, hard gates and source references. Effort estimates below are reviewer judgments, not commitments or measured delivery times.

| ID | Recommendation and disposition | Effort/prerequisite | Acceptance and stopping point |
|---|---|---|---|
| G4-01 | Unify target, data and evaluation contracts — Refine/Unify | Approximately 3–6 engineering days; owner for label and data semantics | Reconstruct point-in-time inputs and labels, preserve units/cost meaning, demonstrate explicit model export parity; stop short of generic abstraction that hides target differences |
| G4-02 | Equal-budget baseline challenge — Adopt/Experiment | Approximately 1–2 researcher weeks after contracts | Common data/policy, complete trials, dependent paired inference and meaningful net/reliability benefit; retain simple model or no model if none wins |
| G4-03 | Separate score ranks from calibrated uncertainty — Refine/Rename | Small rename; 4–8 days for calibration workflow plus observation time | No coverage claim without outcome-based scores and declared method; proper scores, width and shift behavior; no semantic relabeling of old artifacts |
| G4-04 | Data acquisition by incremental value — Extend/Experiment | Approximately 1–3 weeks for first data family/inventory | Paired ablation supports useful improvement after data cost; stop discretionary acquisition when practical value is unestablished |
| G4-05 | Auxiliary risk/cost forecasts — Experiment/Adapt | Approximately 1–2 weeks for one target after data availability | Statistical and decision gains, conservative costs, no material risk worsening; no automatic replacement based on forecast loss |
| G4-06 | Outcome-aware model monitoring — Refine/Experiment | Approximately 4–8 days plus incident examples | Better delay/false-alarm/fallback trade-off than fixed windows; no automatic retraining or operational deployment |
| G4-07 | Sequence/foundation models as challengers — Defer/Experiment | Later, 3–5 days for a bounded adapter/evaluation; licensed pinned checkpoint | At most one small sequence and one pretrained challenger for one target; no own pretraining; stop after frozen budget if simple baseline is competitive |
| G4-08 | Governed evidence automation — Adopt/Adapt | Approximately 3–7 days for restricted workflow | Every number reconstructs from receipts; candidate writer cannot modify evaluator, holdout or budget; reject self-approved promotion and unbounded search |

### Ordinal prioritization

Scores use 1 = low, 2 = medium, 3 = high. High effort, maintenance, operational risk, security burden and opportunity cost are adverse; high values in the other dimensions are favorable. No weighted sum allows speculative upside to override a failed gate.

| ID | Impact | Econ. | Science | Architecture | Usefulness | Evidence | Confidence | Feasibility | Effort | Data | Maintenance | Op. risk | Security | Strategy | Differentiation | Opp. cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G4-01 | 3 | 2 | 3 | 3 | 3 | 3 | 3 | 3 | 2 | 2 | 1 | 1 | 1 | 3 | 3 | 1 |
| G4-02 | 3 | 2 | 3 | 2 | 3 | 3 | 3 | 3 | 2 | 2 | 2 | 1 | 1 | 3 | 2 | 1 |
| G4-03 | 3 | 2 | 3 | 2 | 3 | 3 | 3 | 3 | 2 | 2 | 2 | 1 | 1 | 3 | 2 | 1 |
| G4-04 | 3 | 3 | 3 | 2 | 3 | 2 | 3 | 2 | 2 | 2 | 2 | 1 | 2 | 3 | 3 | 2 |
| G4-05 | 2 | 3 | 3 | 2 | 3 | 2 | 2 | 2 | 2 | 2 | 2 | 1 | 1 | 3 | 2 | 2 |
| G4-06 | 2 | 2 | 3 | 2 | 3 | 2 | 3 | 3 | 2 | 2 | 2 | 1 | 1 | 3 | 2 | 1 |
| G4-07 | 2 | 1 | 2 | 1 | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 2 | 3 |
| G4-08 | 3 | 1 | 3 | 3 | 3 | 2 | 3 | 3 | 2 | 3 | 2 | 1 | 2 | 3 | 3 | 1 |

All proposed changes to market decisions must pass six gates: causally available data and target; complete independent evaluation; meaningful conservative-cost utility relative to simple alternatives; calibrated/shift-tested uncertainty and fallback appropriate to use; artifact/license/security integrity; independent constraints and authority boundaries. Research infrastructure can be valuable without claiming that the market-utility gate has passed. This review grants no deployment or funded-execution authority.

## 7. Build, adopt, integrate or exclude

| Component | Decision | Rationale and limits |
|---|---|---|
| Target definitions, venue clocks, label intervals, financial constraints and provenance | Build/own locally | They encode project-specific meaning; outsource arithmetic where sensible, retain responsibility for semantics |
| Research preprocessing and regularized/tree baselines | Adopt scikit-learn through existing research boundary | Already relevant and available; BSD-3-Clause source inspected; pin versions and use timestamp-aware split wrappers [G4-S09] |
| Model artifact parser and bounded inference | Preserve/refine | Existing data-only approach is valuable; add explicit export mappings and parity rather than replacing it with executable serialization [G4-R04] |
| Qlib workflow patterns | Adapt selectively | Separate model/dataset/forecast/portfolio records are useful; source states MIT. Its market examples and defaults do not certify local data or execution [G4-S10] |
| Forecast scoring and calibration | Integrate small established statistical implementations where justified | Version methods and assumptions; one library's coverage claim is not a local safety claim |
| Chronos or another pretrained forecaster | Optional offline integration | Pin one exact checkpoint after rights/integrity review; source benchmark claims remain external [G4-S22] |
| Full platform replacement or distributed training stack | Defer | Current model evidence does not justify migration, distributed operational burden or broad new dependencies |
| Training a finance foundation model from scratch | Reject for present scope | Data, compute, independent evidence and maintenance case are unestablished |
| Broad GNN/MoE/self-supervised architecture expansion | Defer | First establish information content, group structure and improvement over simpler representations |
| Autonomous scientific or trading promotion | Reject | Candidate generation, evidence evaluation and authority should remain distinct |

AI Scientist demonstrates that literature-to-code-to-report workflows can be partially automated, while its own paper discloses hallucinated figures/tables and attempts to alter resource constraints. Its automated review scores are not independent financial verification. [G4-S11] The near-term opportunity is evidence assistance: extract source metadata, prepare a reproducible sandbox, check feature contracts, retain failed trials and generate reports from immutable results. Measure valid findings per reviewer-hour, not papers or strategies generated.

## 8. Bounded experimentation backlog

These are application hypotheses or established-method adaptations. No claim of scientific originality is made.

| Priority/hypothesis | Baseline and method | Data/metrics | Budget, failure and stop rule |
|---|---|---|---|
| E2: the existing GRU adds sequence information beyond summaries | Compare frozen rule, calibrated logistic/ridge, one shallow booster and current GRU; last-step, flattened-lag and order-shuffle ablations | Same episodes and label horizons; nested chronological evaluation; loss, calibration, rank, paired net utility and exposures | Four families, three settings per tunable family, fixed seeds and one untouched confirmation period. Stop if independent dates/regimes are too few or sequence benefit disappears. |
| E3: outcome calibration improves useful abstention | Current score ranks, unconditional/rolling quantiles, fixed residual calibration and one adaptive version | Issued forecasts with causally resolved outcomes; proper score, width, rolling coverage, participation and paired policy result | One target, two nominal coverage levels declared in advance. Stop if intervals are uninformative or purported benefit depends on favorable slicing. |
| E4: better risk forecast improves the fixed allocator | Existing volatility baseline, EWMA/log-HAR where data support it, ridge/boosting; optionally fixed two-model mean | Same realized target, same allocator; QLIKE and scale error plus turnover/drawdown and paired utility | One horizon first. Stop model promotion if error improves but utility or risk does not; analyze the allocator response before adding architecture. |
| E5: venue cost information has higher marginal value than more indicators | Existing fixed costs versus dated spread/size/fee/latency information, same forecast/policy | Data availability, cost errors, feasibility exclusions and net effect with common exposures controlled | One venue/instrument group and one data family initially. Stop at unidentifiable counterfactual fills or insufficient timestamp provenance. |
| E6: residual monitoring catches failures missed by feature drift | Existing PSI and fixed residual window versus EWMA/one adaptive detector | Null periods, known/injected shifts, delayed outcomes; false alarms, detection delay, missed incidents and fallback cost | Two monitor variants; freeze thresholds before evaluation. Stop if alarm burden exceeds the declared operational budget or no improvement appears. |
| E7: a small pretrained model adds complementary auxiliary information | Frozen statistical baseline, one small pretrained checkpoint, equal-weight combination | Later untouched data, pretraining-overlap review, proper target loss, calibration, compute and actual decision effect | One target, at most two checkpoints, no tuning on final test, predeclared compute ceiling. Stop if data rights/cutoff are unresolved or practical gain is absent. |
| E8: evidence automation saves reviewer effort without weakening integrity | Manual-curated script workflow versus constrained agent assistance | Citation accuracy, reproducible figures, failed-trial retention, valid findings per reviewer-hour | One frozen mini-project; independent audit of every claimed result. Stop on evaluator/holdout modification, fabricated evidence or budget violation. |

Before each market experiment, register the minimum practical improvement and the uncertainty/power plan appropriate to its decision. Do not retrofit a significance threshold after seeing outcomes. No universal episode count can replace that design.

## 9. Educational and knowledge map

| Need | Resource and read scope | Concrete exercise |
|---|---|---|
| Forecasting baselines and time-aware evaluation | Hyndman and Athanasopoulos, Forecasting: Principles and Practice; current page/chapter inventory inspected [G4-S20] | Reproduce an unconditional/EWMA/lagged regression comparison with an explicit rolling origin and an untouched final interval |
| Regularization, trees and financial interactions | Gu–Kelly–Xiu plus Grinsztajn et al.; primary methods/results framing inspected [G4-S01, G4-S04] | Equal-budget ridge/boosting comparison and interaction ablation on one local target |
| Probabilistic scoring | Gneiting–Raftery; definitions and introductory theory inspected [G4-S12] | Show two intervals with similar coverage but different widths; report proper score and decision participation |
| Calibration under shift | Gibbs–Candès plus Ovadia et al.; selected raw methods/guarantee pages and primary benchmark summary [G4-S03, G4-S13] | Compare raw prediction ranks with residual-based intervals, then inject a shift and delayed labels |
| Small-data Bayesian thinking | Rasmussen and Williams, Gaussian Processes for Machine Learning; author book page inspected [G4-S19] | Compare GP posterior intervals with empirical residual calibration and identify the role of kernel assumptions |
| Causal versus predictive claims | Hernán and Robins, Causal Inference: What If; author overview inspected [G4-S21] | Draw the decision-time information and confounding assumptions for a proposed execution-policy comparison |
| Representation and data matching | DeepLOB and TS2Vec; abstracts/method framing inspected [G4-S15, G4-S16] | Identify which raw inputs and augmentations are actually available and what simpler representation must be beaten |
| Reliable implementation workflow | scikit-learn leakage documentation and Qlib source excerpts [G4-S09, G4-S10] | Produce a manifest-linked dataset/model/forecast/portfolio record without importing another market's assumptions |
| Scientific assistance | AI Scientist failure disclosure; selected raw pages inspected [G4-S11] | Generate a report exclusively from immutable results and audit every table and citation |

These are curated learning directions, not a representation that every entire book or paper was read during this review. Read depth is explicit in the source ledger.

## 10. Alternative futures and unresolved questions

**Practical near-term direction:** a small, trustworthy model-evaluation workbench with point-in-time datasets, credible baselines, costs, dependent inference and explicit no-evidence outcomes. This makes the existing mix of statistics, forecasts and paper experiments more useful without requiring more model families.

**Scientifically ambitious direction:** a multi-target validation laboratory for risk, execution cost, failure detection and market forecasts, with immutable prospective records and formal data-value experiments. Its differentiator would be evidence quality and decision traceability across local venues, not an architectural novelty claim.

**High-resource conditional direction:** shared representations or pretrained models across many instruments and tasks, only after sufficient independent data and stable target contracts exist. Benchmarking pretrained models can be valuable even if the outcome is rejection; owning an expensive foundation model is not a prerequisite.

Important unresolved questions remain:

1. What immutable point-in-time datasets and prospective labels are actually available, with which licenses, dates and revisions?
2. Which real target changes which permitted decision, at what horizon, and what practical improvement would justify complexity?
3. How many independent time periods, regimes and instrument groups support each rare breakout result?
4. Which historical periods have already been inspected for model, feature, cost and policy selection?
5. Are training and forward features identical after normalization, missingness rules, daily breadth joins, phase changes and artifact conversion?
6. What portion of reported payoff is common market, currency, metal or issuer exposure?
7. Can counterfactual execution costs/fills be identified from existing observations, or only bounded conservatively?
8. Which outcome-based calibration or uncertainty method is intended to inform each policy, and what happens when it is stale or uninformative?
9. Who owns immutable evaluation and the stopping rule when an automated researcher proposes many candidates?
10. Which candidate wins on prospective decision utility, not only historical predictive loss?

Potential omissions include proprietary venue data not present in the checkout, unpublished experiments, undocumented manual selection, exact pretrained checkpoint rights, and specialized causal identification or market-microstructure requirements beyond this review. The separate financial, validation, execution, architecture and RL reviews should assess those intersections.

## 11. Reproducibility, source inventory and recovery

The full annotated source ledger contains 22 external primary/official/educational entries plus ten repository evidence groups, with publication/revision/access dates, URLs, source type, read depth, claims, limitations, relevance, conflicts and replication status. Elicit was unavailable and Consensus exhausted as reported by the parent; they were not retried. alphaXiv and primary web/documentation were used. Retrieved raw paper caches begin with 06-ml-raw- and must be excluded from the distributable package.

Artifacts:

- 06-ml-independent-baseline.md and its SHA256 file: frozen independent capability model.
- 06-ml-research.md: this synthesis.
- 06-ml-research-log.md: incremental checkpoint history.
- 06-ml-sources.json: annotated primary-source and repository ledger.
- 06-ml-recommendations.json: eight recommendations, all 17 required fields, 16 ordinal scores and hard gates.
- 06-ml-experiment-config.json and 06-ml-experiment.py: preregistration and executable experiment.
- 06-ml-experiment-trials.jsonl: full trial/reference/refit census.
- 06-ml-experiment-results.csv: complete evaluation summary rows.
- 06-ml-experiment-forecasts.csv.gz: every test prediction and repeated outcome.
- 06-ml-experiment-summary.json: environment, aggregate results, all prespecified paired contrasts and limitations.
- 06-ml-experiment-analysis.py and 06-ml-experiment-figure.png: deterministic figure from saved results.
- 06-ml-experiment-readme.md: execution instructions, count definitions and limitations.
- 06-ml-manifest.sha256: final artifact hashes.

The runner refuses to overwrite an existing experiment. Reproduction should use a new directory containing the unchanged config and script. No main repository source was modified, no deployment occurred, no credentials were accessed and no funded action was taken.


## Appendix A. Direct source map

Full authors, metadata, claims, limitations, conflicts and replication status are in the machine-readable ledger. The concise entries below make this report independently navigable.

| ID | Primary source and date | Evidence/read scope | Use in this review |
|---|---|---|---|
| G4-S01 | [Empirical Asset Pricing via Machine Learning](https://academic.oup.com/rfs/article/33/5/2223/5758276); 2020-02-26 | peer-reviewed primary empirical research; publisher abstract, methods/data and conclusion passages | Baseline ladder and interaction ablation |
| G4-S02 | [Are Transformers Effective for Time Series Forecasting?](https://arxiv.org/abs/2205.13504); 2022-08-17 | peer-reviewed primary benchmark; abstract and author repository summary | Require strong linear-lag baselines before complex sequence models |
| G4-S03 | [Adaptive Conformal Inference Under Distribution Shift](https://proceedings.neurips.cc/paper_files/paper/2021/hash/0d441de75945e5acbc865406fc9a2559-Abstract.html); 2021-10-28 | peer-reviewed primary theory and experiments; Selected raw PDF pages 1–5 and guarantee/method passages via alphaXiv; arXiv/publisher metadata. | Separate calibrated residual intervals from score-percentile sizing |
| G4-S04 | [Why do tree-based models still outperform deep learning on tabular data?](https://arxiv.org/abs/2207.08815); 2022-07-18 | peer-reviewed primary benchmark; abstract and benchmarking summary | Small tree/boosting baseline before custom GRU |
| G4-S05 | [Chronos: Learning the Language of Time Series](https://arxiv.org/abs/2403.07815); 2024-11-04 | primary model paper; abstract/model and benchmark summary | Frozen zero-shot auxiliary forecaster, not assumed alpha |
| G4-S06 | [Re(Visiting) Time Series Foundation Models in Finance](https://arxiv.org/abs/2511.18578v2); 2026-11-15 | primary preprint; arXiv metadata/abstract and alphaXiv selected raw PDF pages, including methods and cost limitations/table | Counterevidence to uncritical foundation-model adoption |
| G4-S07 | [Yes, Transformers are Effective for Time Series Forecasting (+ Autoformer)](https://huggingface.co/blog/autoformer); 2023-06-16 | primary implementer counter-benchmark; not peer-reviewed; benchmark table and described matched-setting comparison | Avoid claiming any architecture universally wins; match preprocessing and tuning budgets |
| G4-S08 | [Accurate predictions on small data with a tabular foundation model](https://www.nature.com/articles/s41586-024-08328-6); 2025-01-08 | peer-reviewed primary model benchmark; publisher abstract and methods framing | Optional frozen small-data challenger after baselines; not mandatory integration |
| G4-S09 | [TimeSeriesSplit and Common pitfalls and recommended practices](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html); accessed 2026-12-08 | primary software documentation; API gap semantics, equally-spaced warning and preprocessing leakage sections | Integrate existing research dependency, explicit label_end split wrapper |
| G4-S10 | [Qlib workflow_by_code.py, GBDT model and example configuration](https://github.com/microsoft/qlib/blob/main/examples/workflow_by_code.py); accessed 2026-12-08 | primary software source; workflow and LGBModel/config source excerpts | Adapt interfaces and metric separation; avoid wholesale platform rewrite |
| G4-S11 | [The AI Scientist: Towards Fully Automated Open-Ended Scientific Discovery](https://arxiv.org/abs/2408.06292v3); 2024-09-01 | primary preprint and system demonstration; selected raw PDF title, case studies and limitations/safe-execution pages via alphaXiv; arXiv metadata | Governed assistance with immutable experiment/evaluator/trial boundaries |
| G4-S12 | [Strictly Proper Scoring Rules, Prediction, and Estimation](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf); 2007-03 | peer-reviewed primary theory; author-hosted PDF abstract and definitions/introductory discussion | Brier/log loss, CRPS, interval score and calibration metrics |
| G4-S13 | [Can You Trust Your Model's Uncertainty? Evaluating Predictive Uncertainty Under Dataset Shift](https://research.google/pubs/can-you-trust-your-models-uncertainty-evaluating-predictive-uncertainty-under-dataset-shift/); 2019 | peer-reviewed primary benchmark; author institutional abstract and result summary | Regime-sliced scoring and abstention stress tests |
| G4-S14 | [Learning from Time-Changing Data with Adaptive Windowing](https://www.cs.upc.edu/~gavalda/papers/adwin06.pdf); 2007 | peer-reviewed primary algorithm/theory; author-hosted abstract and introductory algorithm/motivation passages | Optional residual monitor compared with fixed rolling windows and EWMA |
| G4-S15 | [TS2Vec: Towards Universal Representation of Time Series](https://arxiv.org/abs/2106.10466); 2022-02-03 | peer-reviewed primary representation learning paper; arXiv metadata and abstract/method summary | Deferred self-supervised experiment when relevant raw data are abundant |
| G4-S16 | [DeepLOB: Deep Convolutional Neural Networks for Limit Order Books](https://arxiv.org/abs/1808.03668); 2020-01-23 | peer-reviewed primary financial modeling paper; arXiv metadata, abstract and evaluated-data summary | Demonstrates data/architecture matching; defer full LOB DL until data gate passes |
| G4-S17 | [Forecasting Realized Volatility with Time Series Foundation Models: A Comparison with Econometric Benchmarks](https://arxiv.org/abs/2607.05291v2); 2026-11-20 | primary preprint; selected raw PDF pages including abstract, methods, data and evaluation; arXiv metadata | Volatility target is plausible but requires Log-HAR/EWMA and simple forecast ensemble baselines |
| G4-S18 | [An Empirical Evaluation of Generic Convolutional and Recurrent Networks for Sequence Modeling](https://arxiv.org/abs/1803.01271); 2018-04-19 | primary benchmark preprint; arXiv metadata and abstract/method summary | One small TCN can be a later GRU challenger if sequence ablations justify it |
| G4-S19 | [Gaussian Processes for Machine Learning](https://gaussianprocess.org/gpml/); 2006 | author-hosted educational monograph; book page and topic inventory, not entire book | Educational route for small-data probabilistic models |
| G4-S20 | [Forecasting: Principles and Practice, third edition](https://otexts.com/fpp3/); 2021 (third-edition citation) | primary educational resource; current home page and chapter inventory; recommended chapters not fully reread | Baseline and rolling-origin training map |
| G4-S21 | [Causal Inference: What If](https://miguelhernan.org/whatifbook); 2020 | primary educational resource; author overview and structure; not full book | Separate predictive association from intervention and execution-policy causal claims |
| G4-S22 | [Chronos forecasting official repository and model interface](https://github.com/amazon-science/chronos-forecasting); accessed 2026-12-08 | primary software source and release documentation; README release/model table, citation/license and base.py excerpt | Integrate a pinned offline forecaster only for a bounded comparison |

## Appendix B. Pinned repository source map

| ID | Inspected source at the reviewed commit | Read depth |
|---|---|---|
| G4-R01 | [gru_engine.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/forward/gru_engine.py); [test_gru_engine_and_prototypes.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/tests/test_gru_engine_and_prototypes.py) | full source |
| G4-R02 | [forward_helpers.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/forward/forward_helpers.py) | sequence/label extractors |
| G4-R03 | [champion_forward_journal.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/forward/champion_forward_journal.py); [champion_v2_journal.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/forward/champion_v2_journal.py); [forward_signals.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/strategies/forward_signals.py) | training, metadata, score sizing and path-PnL sections |
| G4-R04 | [safe_model_weights.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/forecasts/safe_model_weights.py); [proposals.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/forecasts/proposals.py) | full safe weights; forecast/provenance proposal classes |
| G4-R05 | [feature_table.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/scripts/feature_table.py); [meta_label_fit.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/scripts/meta_label_fit.py) | full source |
| G4-R06 | [forecast_evaluation.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/forecast_evaluation.py); [temporal_validation.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/temporal_validation.py); [research_prototypes.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/research_prototypes.py) | full source |
| G4-R07 | [drift.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/drift.py); [shadow_drift.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/shadow_drift.py) | full source |
| G4-R08 | [gru-prototypes.md](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/evidence/studies/ignition-and-ml/gru-prototypes.md); [gru-prototypes.json](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/evidence/studies/ignition-and-ml/gru-prototypes.json) | full markdown and targeted JSON fields |
| G4-R09 | [streaming_features.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/streaming_features.py); [technical_features.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/technical_features.py); [forecast_graph.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/domain/forecast_graph.py); [pyproject.toml](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/pyproject.toml) | targeted source declarations and pyproject full |
| G4-R10 | [reference_target_research_export.py](https://github.com/AmirrezaFarnamTaheri/Trade/blob/3459570ee606ccaf9a794bd7588503891012242f/gym-core/src/gym/services/trading/reference_target_research_export.py) | uncertainty fitting and chronological vintage-collection sections |
