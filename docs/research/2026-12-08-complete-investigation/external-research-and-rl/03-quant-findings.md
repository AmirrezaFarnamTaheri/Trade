# G1 — Finance, portfolio mathematics, statistics and scientific validation

**Complete reviewable checkpoint · 8 December 2026**  
Repository: `3459570ee606ccaf9a794bd7588503891012242f`. This report distinguishes source-read capabilities, independently measured synthetic mechanisms, external findings, and untested proposals. No main repository changes, funded trades, credentials, deployment or external messages were performed.

## 1. Executive conclusion

**TradingGYM's strongest practical direction is a rigorous financial research observatory with explicit economic, statistical and numerical contracts.** Its portfolio and inference code already contains many sophisticated ideas. The highest-value next step is to qualify and compare these methods, preserve simpler baselines and eliminate misleading method labels. Adding another optimizer or learning family before doing that would increase the number of ways to produce a persuasive but uncertain result.

Three independent findings support that conclusion:

1. **Allocation superiority is conditional.** In288 synthetic paths spanning three covariance processes, two asset counts, two windows and24 seeds, equal weights won the symmetric generator, while optimized allocations reduced risk when assets had different volatilities. Shrinkage reduced instability in some configurations, yet raw sample minimum variance had lower risk in one heterogeneous configuration. Costs and turnover materially changed the comparison. This supports a baseline frontier, not a universal model winner.
2. **Statistical validity is narrower than a label.** With20,000 IID null paths, a fixed endpoint normal test rejected4.82%,97 repeated unadjusted looks rejected32.745%, scheduled Bonferroni rejected0.615%, and a valid normal-mixture e-process rejected1.69%. Under a deliberately incompatible serially dependent model, normal-mgf-based guarantees did not apply. This is a demonstration of assumption sensitivity, not a counterexample to sequential-inference mathematics.
3. **Calibration does not instantly survive a regime change.** A90% fixed interval covered90.105% before a threefold scale jump, but41.56% of the first 50 post-jump outcomes. Rolling calibration reached62.32%; adaptive rolling reached77.32%, with 0.3% infinite intervals in that phase. Better average adaptation does not establish local protection or justify higher leverage.

The repository deserves credit for keeping many inferential outputs diagnostic-only, recording failed attempts and declaring funded authority false. Preserve those distinctions. The specific refinements below concern scientific semantics and qualification, not evidence that these diagnostics currently grant funded authority.

### Immediate recommendations

- Qualify every statistical output with its null, target quantity, data/filtering rules, benchmark, return floor, trial family and assumptions.
- Count actual **joint** successes in joint power estimation and share a dependence-aware resampling kernel.
- Rename current prediction-percentile sizing to a score-quantile heuristic; reserve conformal terminology for a defined outcome/nonconformity procedure with measured coverage.
- Make equal weight, inverse volatility, constrained sample/shrinkage minimum variance and no-trade/cash policies mandatory comparison points.
- Verify the optimizer as a mathematical component separately from the economic validity of its forecasts and costs.

Ten detailed recommendations, each with all 17 requested fields and16 transparent ordinal dimensions, are in `03-quant-recommendations.json` and the readable companion. Hard gates override all upside ratings; no weighted score is used to turn uncertainty into false numerical precision.

## 2. Independence, scope and evidence quality

The first-principles target was frozen before any repository or previous-audit inspection. SHA-256: `7f48a09683ce1e37c8448274c525ec784d52ae978da9c0ce938a00d379a058ce`. The previous audit was not used as an authority, and this track did not need to read it. The model requires executable net outcomes, economic identity, causal data, constrained portfolios, realistic costs, independent risk and reproducible inference.

After the freeze, this track directly read README and relevant source files for statistical inference, temporal validation, experiment/trial records, covariance, HRP, the convex objective/solver, portfolio diagnostics, score sizing and evidence adapters. File-level observations are pinned to the stated commit; they do not prove that every source path is deployed or every existing test has passed.

External research used alphaXiv discovery and selected primary-paper pages, primary web documents, author/university PDFs and official software documentation. Consensus search was attempted but its included usage was exhausted; it was not retried. Some foundational finance PDFs were inaccessible and remain explicitly abstract-only. A mistakenly remembered PBO arXiv identifier returned a different paper; it was immediately excluded and corrected with the author PDF. This error is retained in the recovery log so no retrieval failure is concealed.

Primary theorem/definition text was inspected for confidence sequences, conformal inference, DSR, PBO and convex trading. Current critical evidence includes a2025 IID-resampling preprint and a2026 decision-focused portfolio preprint. These are labeled preprints; neither is treated as established replication. Source metadata, read depth, limitations, conflicts and replication status appear in `03-quant-sources.json`. Downloaded paper text is reading scratch, not a redistributed literature deliverable.

Root expanded the review into additional specialist waves. Detailed market microstructure, local instrument/issuer economics and ML/RL are therefore boundaries here, not claimed exhaustive subreviews. The dedicated RL track owns learning-policy details. This track's empirical work contains no historical venue dataset and establishes no local alpha.

## 3. Literature and method-family review

### 3.1 Portfolio construction: compare objectives and prerequisites

| Family and evidence | Potential value | Necessary data/assumptions | Simpler comparator | Failure and disposition |
|---|---|---|---|---|
| Equal/capped equal weight; FIN001 | Transparent diversification without noisy mean estimates; essential comparator | Eligible universe and common units; issuer/underlying grouping | Cash/passive exposure | Equal nominal tokens can mean concentrated economic risk. **Preserve as benchmark**, not universal optimum. |
| Covariance shrinkage; FIN002, FIN020 | Stabilize a noisy risk matrix and inverse/optimizer behavior | Aligned returns, sufficient observations, stated target/intensity and horizon | Long-only sample covariance, inverse volatility | Matrix-loss optimality differs from allocation utility. **Refine and compare** targets; current fixed25% is not the estimated Ledoit-Wolf coefficient. |
| Weight constraints; FIN003 | Regularization and feasible concentration | Meaningful long-only/group/position limits | Unconstrained sample optimizer in research | Constraints can lower estimation risk even when they exclude the population optimum; arbitrary caps also carry opportunity cost. **Preserve/verify**. |
| HRP/HERC/risk budgeting; FIN006 | Diversification with hierarchy and interpretable risk grouping | Reliable dependence/cluster structure, point-in-time universe | Equal/inverse-volatility and shrinkage GMV | Hierarchies can change abruptly; avoiding inversion does not solve turnover, liquidity or issuer risk. **Preserve HRP comparator**; HERC is not separately validated here. |
| Black–Litterman/Bayesian allocation; FIN008 | Explicit combination of prior and views, rather than raw sample means | Defensible benchmark/equilibrium prior, calibrated view uncertainty | Benchmark allocation with capped tilts | Venue token market caps are not automatically investor equilibrium weights. **Defer default BL**; experiment with a transparent benchmark prior if a real use case appears. |
| Robust/DRO; FIN007, FIN005 | Protect against estimated means/costs/covariances being wrong within declared sets | Calibrated uncertainty set, risk preferences and clear loss | Shrinkage plus deterministic constraints | A sophisticated uncertainty set may be arbitrary or too conservative. **Adapt simple robust single-period variants before DRO layers**. |
| CVaR/expected shortfall; FIN004 | Optimize scenario tail loss and combine multiple exposures | Representative joint loss scenarios and a stated tail level | Exposure caps and deterministic stress | Thin tails of a short sample cannot identify rare losses.60 observations at 95% leave roughly 3 tail observations before dependence. **Scenario reporting now; optimization later**. |
| Fractional/risk-constrained Kelly; FIN019 | Make growth/drawdown trade-offs explicit | Outcome distribution, ruin/financing limits, reliable probabilities | Fixed conservative position sizes and cash reserve | Model errors can dominate growth-optimal sizing; fractions do not repair unknown odds. **Reject unrestricted Kelly now; research-only constrained comparison later**. |
| Single/multiperiod convex trading/MPC; FIN005 | Balance return, risk, trading, borrow and future inventory obligations | Horizon-aligned forecasts/costs, credible future constraints | Cost-aware one-step allocation and no-trade bands | Additional forecast horizons can add error faster than value; solver success is not forecast skill. **Preserve one-step design; defer MPC until coupling is demonstrated**. |
| Decision-focused learning; FIN018 | Train for downstream decision utility rather than prediction error | Reliable decision model and labeled outcomes, frozen test protocol | Calibrated linear predictor plus convex optimizer | Decision-inducing scores may become inflated and cause turnover. Recent preprint evidence is restricted to three equity/ETF settings. **Experiment only after strong simple baselines**. |

FIN001's historical comparisons justify including1/N, not insisting that it always wins. FIN003 is useful contrary evidence to the claim that replacing sample covariance is invariably superior. FIN002's active-manager study and FIN020's scaled-identity shrinkage are different estimators/settings: E1 uses the latter and does not replicate the former. These distinctions prevent a literature citation from becoming a substitute for testing the actual decision rule.

### 3.2 Inference and experimental science

| Method | What it answers | Prerequisite and failure | Recommendation |
|---|---|---|---|
| Paired chronological baseline comparison | Whether the same-date difference is economically meaningful | Common investable benchmark, units and costs; missing dates/censoring can change estimand | Primary analysis; report effect size and uncertainty. |
| Stationary block bootstrap, FIN025 | Sampling uncertainty under weakly dependent stationary data | Block choice, stationarity and sufficient effective sample; cannot regenerate unseen regimes | Share the kernel, preserve cross-strategy date vectors, show block sensitivity. |
| Hansen SPA, FIN009 | A selected model family's superior predictive ability relative to benchmark under its framework | Complete candidate family, suitable studentization/resampling | Keep diagnostic status and independently calibrate the actual code. |
| DSR, FIN011 | Selection-adjusted Sharpe under a model involving trial count/dispersion and return moments | Effective independent trials, trial Sharpe variance and return assumptions | Name simplified variants explicitly; do not silently substitute a convenient null scale. |
| CSCV/PBO, FIN010 | How often an in-sample winner performs poorly in complementary resamples | Definition of splits, rank statistic and trial universe | Selection-instability diagnostic; never a fresh prospective test or probability of future bankruptcy. |
| Confidence sequences/e-processes, FIN013 | Time-uniform inference for a specified null/filtration | Conditional expectation/mgf/bound assumptions; optional stopping does not solve unknown trials or changing hypotheses | Explicit assumption contract and a separately justified outcome process. |
| Conformal prediction, FIN014 | Predictive sets with coverage controlled by assumptions or quantified shift | Residual/nonconformity construction; exchangeability or bounded distribution discrepancies | Measure coverage and informativeness; do not infer safety from the word conformal. |
| Adaptive conformal, FIN015 | Long-run empirical coverage feedback under broad shifts | Correct update/extreme-set convention; local failures and vacuous sets remain possible | Compare against rolling/volatility-scaled baselines before decision use. |
| Preregistration/prospective holdout, FIN012/FIN016 | Evidence after the selection process is fixed | Holdout truly unseen, mature, enough power and stable economic question | Preserve prospective tracking; operational continuity can be monitored separately from PnL. |

A2025 preprint, FIN017, challenges a blanket assertion that every IID-resampled portfolio estimate must be unusable. Its limited stationary model can exhibit small bias relative to estimation noise. That is a useful correction to dogma. It does not justify using future data for deployment tuning, ignoring structural changes or counting thousands of resamples as thousands of independent market histories. The right rule is to define the estimand and identify which dependence matters.

### 3.3 Econometric and mathematical extensions: role before model name

For **volatility/risk forecasts**, rolling robust scale and EWMA are first comparators; GARCH/state-space models should earn value through calibrated variance/quantile forecasts and downstream decisions. For **latent regimes/change points**, separate data-quality, volatility, correlation and liquidity shifts. A hidden Markov state is not an observed economic cause. Evaluate detection delay against false alarms and compare with fixed robust thresholds before changing allocation.

For **Bayesian hierarchical models**, plausible value is partial pooling of sparse instrument/strategy parameters with honest uncertainty. The main failure is borrowing strength across nonexchangeable issuers or markets. For **copulas/EVT**, explicit common shocks and empirical joint-loss scenarios are prerequisites; a finely fitted tail model on few stressed observations is not information. For **survival analysis**, order fill/exit time and competing risks could be meaningful tasks if censoring, order state and execution data are available; microstructure reviewers own that next study. For **causal inference**, factor attribution and placebo success do not establish causal alpha without an identification design. For **entropy, wavelets, spectral/graph features**, a distinct economic hypothesis and leakage-safe incremental benchmark should precede feature expansion. These are screened opportunities, not individually verified literature programs or adoption claims.

## 4. Independent numerical experiments

### E1 — Allocation, covariance uncertainty, turnover and cost

Code: `03-quant-experiments.py`; full settings: `03-quant-experiment-config.json`; per-seed results: `03-quant-portfolio-raw.csv`; aggregate paired intervals: `03-quant-portfolio-summary.csv`. Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0 and pandas 2.2.3 are recorded in metadata.

Design: 24 seeds;12/32 assets;60/252 estimation observations;504 out-of-sample days;20-day rebalancing; homogeneous, heterogeneous and midstream covariance-shift generators. All assets have the same designed expected return; there is no predictive alpha. Methods use common returns within each configuration. Long-only GMV targets have a35% cap. Compare equal, inverse-volatility, sample GMV, fixed25% scaled-identity shrinkage, estimated Ledoit-Wolf, its10% L1 no-trade band, and a non-implementable true-covariance reference. Costs of0/10/30/100bps apply per unit traded, counting buys and sells; no spread/depth/lot/counterparty inference is made.

Selected results,32 assets,60-observation window,30bps cost per traded notional. Risk is average annualized realized volatility; turnover is annual L1 traded notional. CE is annual mean minus half risk-aversion 4 times annual variance. Its difference is paired against equal weights; intervals are t-based across24 independent synthetic paths, with no familywise winner-selection claim.

| Generator / allocation | Volatility | L1 turnover/year | CE difference vs equal | Paired95% interval |
|---|---:|---:|---:|---:|
| Homogeneous, equal |10.76%|0.44|0|Reference|
| Homogeneous, sample GMV |11.67%|12.05|−4.41 percentage points|[−5.67,−3.15]pp|
| Homogeneous, fixed25% GMV |11.30%|9.82|−3.30pp|[−4.25,−2.35]pp|
| Homogeneous, Ledoit-Wolf GMV |11.39%|10.41|−3.54pp|[−4.60,−2.49]pp|
| Heterogeneous, equal |12.00%|0.59|0|Reference|
| Heterogeneous, sample GMV |6.83%|5.79|+3.05pp|[+0.98,+5.12]pp|
| Heterogeneous, Ledoit-Wolf GMV |7.24%|4.54|+2.88pp|[+1.14,+4.63]pp|
| Covariance shift, equal |15.35%|0.53|0|Reference|
| Covariance shift, fixed25% GMV |10.24%|5.03|+2.98pp|[+0.93,+5.03]pp|
| Covariance shift, Ledoit-Wolf GMV |10.02%|5.68|+2.84pp|[+0.65,+5.04]pp|

**Interpretation:** Equal weights are the population-risk solution in the symmetric example, so estimation adds noise and trading. Different volatilities provide genuine risk-reduction structure. Shrinkage trades estimation variance against target bias; it is not automatically best even in a short sample with long-only constraints. The chosen no-trade band was often inactive because reallocation exceeded it, so the experiment does **not** show a broadly beneficial band effect. Selecting a different band after observing this result would be another recorded experiment.

The Gaussian examples are mechanism tests. They omit fat tails, venue mechanics, token overlap, funding and uncertain costs; mean/CE estimates over two years remain noisy. A true-covariance reference is a diagnostic ceiling, never an implementable strategy. The result supports testing the local cost/risk frontier, not buying any asset or claiming a profitable strategy.

### E2a — Repeated looks and incompatible dependence

20,000 paths per setting across five seeds;500 observations;97 scheduled looks; nominal 5%. The normal mixture uses `e_t = sqrt(rho/(rho+t)) exp(S_t²/(2(rho+t)))`, with `rho=50` and a threshold20. Under IID standard-normal increments this is a nonnegative mixture martingale. Under AR(1) increments with marginal variance1, the IID conditional-mgf assumption is intentionally violated.

| Test | IID rejection | AR(1)0.3 rejection | AR(1)0.7 rejection |
|---|---:|---:|---:|
| Fixed endpoint normal z |4.82%|14.97%|41.00%|
| Repeated unadjusted z |32.745%|66.365%|97.18%|
| Bonferroni across scheduled looks |0.615%|9.125%|60.53%|
| Normal-mixture e-process |1.69%|14.28%|67.235%|

The IID rates have Monte Carlo standard errors0.152,0.332,0.055 and0.091 percentage points respectively. Correlated columns are **not Type-I errors for the conditional martingale null**, which those processes do not satisfy. They show why an interface cannot advertise a broader unconditional-zero-mean claim. Bonferroni does not repair individually invalid p-values.

### E2b — Bounded predictable betting, closer to the repository form

An independent vectorized implementation of predictable nonnegative wealth factors was evaluated on20,000 paths each. It used the same mathematical betting rule, without importing repository functions: a0.5 lower bound, a capped half-Kelly-style predictable coefficient and no bet during the first five observations. All generated returns obeyed the numerical floor.

| Process | Reject by 500 | Conditional-mean null satisfied? |
|---|---:|---|
| IID symmetric bounded returns |0.355%|Yes|
| Predictably heteroskedastic martingale |0.745%|Yes|
| Persistent signs, unconditional mean zero |23.6%|No|

Dependence alone does not invalidate this bounded betting method: predictable heteroskedasticity is allowed under its conditional null. Conversely, observing a return floor in historical data does not prove that every economically possible future return obeys it. A benchmark-relative excess return may not inherit the same bound as a fully funded long-only asset. These are distinct issues and should be represented separately.

### E2c — Coverage after a scale shift

100 independent streams, zero-mean normal observations,200 initial calibration points, scale jump from1 to3 at time 400, rolling window 100 and adaptive step0.01. Prediction errors are known zero-mean residuals; this is a calibration experiment, not an ML forecast. The finite-sample quantile rank uses `ceil((m+1)(1−alpha))`; out-of-range adaptive levels use the extended-set convention and report infinite sets.

| Phase | Fixed coverage | Rolling coverage | Adaptive coverage |
|---|---:|---:|---:|
| Before shift |90.105%|90.235%|90.285%|
| First50 after shift |41.56%|62.32%|77.32%|
| Next50 |42.14%|85.94%|93.86%|
| Later |42.293%|89.977%|91.253%|

First50-phase finite mean interval widths were3.32,5.49 and8.31 respectively;0.3% of adaptive intervals were infinite. The adaptive first 50 coverage standard error across seeds was0.337 percentage points. Full phase uncertainty, interval widths and infinite fractions are saved. The long-run coverage theorem is not a local protection guarantee; an uninformatively wide interval can achieve coverage without improving a financial decision.

## 5. Capability and gap map at the pinned commit

| Source actually read | Existing strength | Qualified finding | Evidence classification / action |
|---|---|---|---|
| `domain/statistical_inference.py:stationary_block_indices, paired_baseline_uplift, hansen_spa` | Paired comparisons, shared-date resampling and diagnostic-only labels | Conditional assumptions and sensitivity matter; no overall calibration conclusion from source alone | Source-read. **Preserve**, independent null calibration next. |
| `domain/statistical_inference.py:sequential_e_process` | Predictable nonnegative betting and explicit conditional-null docstring | Return-floor check is retrospective; validity also requires the conditional null and selection/censoring rules | Source-read + E2 mechanism. **Refine output contract**. |
| `services/evidence.py:_journal_e_process`, lines53–72 | Uses consecutive READY equity changes and does not invent gap zeros | Drops nonpositive/missing entries and uses default0.5 bound; bound and observation-filter provenance need qualification | Source-read; effect on real journals **unmeasured**. Do not equate this with current funded promotion. |
| `domain/signal_gatekeeper.py:simulate_joint_gate_power`, lines41–80 | Explicit power planning and reproducible seed | IID individual-day resampling; separate marginal passes are used for named joint success | Source-read plus probability identity. **Count intersections, declare resampling**. |
| `domain/signal_gatekeeper.py:deflated_sharpe_probability`, lines18–30 | Adjusts a threshold for trial count and return moments | Trial dispersion is replaced by a specific sample-size-dependent scale; original DSR uses trial-estimate dispersion/effective count | Source-read against FIN011 selected primary definitions. **Name/calibrate approximation**. |
| `domain/statistical_inference.py:pbo_rank_logit` | Labels selection instability and denies independent final evidence | Default6 groups/2 test groups is an adapted purged CPCV statistic; original CSCV uses equally sized complementary halves | Source-read against FIN010. **Keep honest diagnostic naming**. |
| `domain/strategies/forward_signals.py:select_leverage_and_collateral`, lines134–157 | Transparent bounded score-to-sizing mapping |33rd/67th prediction percentiles contain no outcome-calibration construction | Source-read against FIN014/FIN015. **Rename**, separately test uncertainty-based sizing. |
| `domain/async_covariance.py:coarse_bar_shrunk_covariance[_aligned]` | Timestamp intersection, symbol alignment, explicit shrinkage | Fixed25% scaled-identity shrinkage; missing-data fallback has to be represented as fallback, not observed precision | Source-read. **Compare** with estimated shrinkage and simpler allocation; detailed caller audit remains. |
| `domain/hrp.py:hierarchical_risk_parity` | Deterministic Decimal, exact simplex correction and truthful descriptive-only scope | No automatic turnover, capacity or issuer protection | Source-read. **Preserve comparator**, not preferential optimizer status. |
| `domain/convex_optimizer.py` | Explicit means/covariance, L1/L2 costs, group caps, trade limits and post-solve Decimal conversion | Input horizons, solver certificates, economic calibration and downstream rounding require separate validation | Source-read, full certification suite not rerun. **Verify and preserve boundary**. |
| `services/experiment_registry.py`, `trial_ledger.py`, `temporal_validation.py` | Append-only attempts, failure retention, transaction snapshots, chronological diagnostics, explicit no-funding flags | Local retention is not external custody;31-day diagnostics and repeated historical windows are not untouched prospective evidence | Source-read. **Extend trial-family scope**, preserve labels. |

These are scientific qualification findings. A scoped search of `gym-core/src` and `gym-core/tests` finds `simulate_joint_gate_power` called from its test, not a promotion path; the sizing function is called by the champion-v2 paper journal. This report does not claim that a discovered approximate diagnostic has caused a financial loss, that all test suites are deficient, or that uninspected deployment paths use it for promotion. Another item for R01 is statistical-object typing: `evidence.py:programme` turns reported probabilities into `1−probability` inputs for BH and describes the result as how likely the best result is luck. Those heterogeneous inputs and that posterior-sounding interpretation require a separate validity review; this report does not establish that each input is an invalid p-value.

## 6. Opportunity and falsifiable research backlog

| ID / hypothesis | Baseline and required data | Predeclared outcome / falsifier | Stop and disposition |
|---|---|---|---|
| H1: a complexity frontier selects safer allocation than a single winning Sharpe | Capped equal/inverse-vol; same causal data, costs and constraints | Outer-window net utility plus risk/turnover stability; fails if advantage stays inside economic uncertainty | Bounded three-family trial budget, frozen scoring; **adapt**. |
| H2: cost uncertainty determines more decisions than adding another covariance estimator | Sweep observed fee/spread uncertainty versus covariance candidates | Share of allocation/qualification decisions changed, decision regret bounds | Reject additional estimator work if all decisions change mainly with cost; **experiment**. |
| H3: a common dependence-aware kernel fixes power planning without changing target estimand | Current IID daily resampling, analytic joint-event counterexample, stationary/shift nulls | Joint versus marginal power, calibration and interval width | Stop when assumption failures are explicit; do not tune kernel until a desired strategy passes; **refine**. |
| H4: prediction-error calibration improves decisions beyond score percentiles | Fixed sizes, honest score quantiles, rolling volatility; matured forecast/outcome pairs | Coverage, width, abstention rate and net utility at identical risk caps | Reject if intervals are vacuous or improvement requires more leverage; **experiment**. |
| H5: scenario stress finds common exposures covariance misses | Current group caps and empirical covariance; issuer/FX/liquidity scenarios | Explainable worst losses, false diversification rate and feasible allocation | Stop if scenarios cannot be specified without fabricated probabilities; retain deterministic limits; **adapt**. |
| H6: robust one-step optimization captures most value of MPC | Same forecasts/fees, one-step optimizer versus two/three-period MPC | Net utility and reserve feasibility across funding/liquidity paths | Reject MPC if forecast sensitivity/maintenance exceeds incremental gain; **defer**. |
| H7: an assumption-to-code record prevents invalid interpretation | Current result report; documented null/filtration/floor/trial family | Independent reader reproduces what claim is and is not supported | Reject decorative contracts that do not alter ambiguous outputs; **adapt**. |
| H8: value-of-information ranking improves data spending | Manual checklist; proposed dataset costs and sensitivity intervals | Data that changes feasibility/decision or reduces a defined loss | No inferred probability where priors are absent; **plausible untested adaptation**. |

These combinations are engineering/research hypotheses assembled from existing methods. No claim of scientific originality is made. The strongest cross-disciplinary transfer is from measurement science and control: distinguish the state estimate, decision objective, invariant safety constraints and independent evidence about each. An uncertainty estimate should be capable of causing abstention; it should not merely decorate a confident action.

## 7. Data value and educational map

### Marginal data-value ranking

The ranking is a transparent judgment about current decision uncertainty, not a measured purchase ROI. Detailed acquisition availability/pricing is assigned to later reviewers.

| Rank | Data | Why it can change decisions | Condition before buying/expanding |
|---|---|---|---|
|1|Point-in-time instrument/issuer/underlying/quote and trading-rule metadata|Determines what exposure exists, whether it is tradable, and which constraints aggregate|Show a decision or accounting ambiguity resolved; retain listing/delisting and rule vintages.|
|2|Actual fee/funding/borrow/FX conversion schedule and availability times|Changes net edge and reserve feasibility before model sophistication matters|Separate known price, effective time, unavailable history and assumptions.|
|3|Immutable forecast/decision/realized outcome pairs, including failures and censoring|Supports calibration, abstention and actual prospective evaluation|Retain labels only when matured; never rewrite predictions after outcome.|
|4|Synchronized causal price/return/eligibility history|Supports coherent covariance and fair benchmark comparisons|Track stale intervals, common coverage and universe selection.|
|5|Book/depth/order-state/latency observations appropriate to actual action size|Changes capacity, fills and implementation shortfall|Microstructure reviewer validates economics; snapshots alone do not identify queue position.|
|6|Joint stress, withdrawal/settlement, issuer and liquidity incident history|Improves scenario credibility beyond covariance|Sparse frequencies remain uncertain; avoid falsely precise tail estimates.|
|7|Macro/factor/reference-underlying histories|Can separate beta/FX/carry from claimed strategy effect|Availability and mapping must be point in time; residual association is not causal alpha.|
|8|Alternative text/sentiment/high-dimensional features|Possible residual prediction after foundations|Demonstrate incremental value against simple models with a full trial census; otherwise defer.|

### Curated learning sequence

| Learning resource | Practical exercise for TradingGYM | Why this order |
|---|---|---|
| Boyd–Vandenberghe, **Convex Optimization**, FIN024; Boyd et al., FIN005 | Derive current objective, check horizon units, KKT conditions and a small independent oracle | Establish what the existing optimizer actually solves before adding models. |
| Ledoit–Wolf and constrained portfolios, FIN002/FIN003/FIN020 | Reproduce E1 and distinguish estimator target, matrix loss, weight risk and costs | Learn when regularization helps and when its target is biased. |
| Politis–Romano and FIN017 resampling critique | Preserve multivariate time blocks; compare block lengths and a regime shift | Bootstrap validity depends on the data-generating assumptions. |
| Howard et al., FIN013 | Prove nonnegative-supermartingale conditions for a declared journal return and identify failures | Optional stopping cannot repair the wrong null or invented bounds. |
| Barber et al. and Gibbs–Candès, FIN014/FIN015 | Reproduce coverage-width-shift table and explain infinite sets | Separate uncertainty mathematics from a forecast-score label. |
| Bailey et al., FIN010/FIN011; Harvey et al., FIN012 | Rebuild a complete trial family and explain why a reused holdout is not final evidence | Selection is an end-to-end research process, not a final p-value function. |
| Rockafellar–Uryasev / Goldfarb–Iyengar, FIN004/FIN007 | Compare deterministic shocks with scenario CVaR and robust allocation | Advanced tail optimization needs scenarios and uncertainty first. |

## 8. Build, integrate, simplify and reject

**Build internally:** economic/temporal contracts, exact instrument/ledger rules, trial family/provenance, exposure constraints and result qualifications. These are project-specific semantics.

**Integrate in a research adapter:** scikit-learn covariance estimators, PyPortfolioOpt/skfolio allocation comparisons and CVXPY/Cvxportfolio objective checks. Documentation was inspected, not their complete current source/dependency trees. They should be pinned, tested against the formal local problem and license-reviewed before adoption. skfolio's official page states BSD3-Clause. Other exact versions/licenses and transitive solver obligations require repository-level verification by the software track. A library replaces neither financial accounting nor evidence custody.

**Keep simple until measured value appears:** fixed conservative risk budgets, explicit common-exposure caps, deterministic stress, capped equal weights, chronological paired comparisons and a small frozen hypothesis list. These have low maintenance and expose assumptions clearly.

**Rejected or deferred lessons:**

- Reject treating a source paper, benchmark leaderboard or optimizer convergence as proof of local alpha.
- Reject claiming prediction percentiles have conformal coverage; keep the heuristic if useful under its correct name.
- Reject treating two 80% marginal pass rates as80% joint power.
- Reject applying a sequential theorem to an unverified economic bound or a different null; preserve the valid conditional method.
- Reject automatic replacement of equal/sample allocation by shrinkage or HRP; E1 contains contrary outcomes.
- Defer fitted tail dependence and high-dimensional regimes when the effective stress sample is too small; deterministic scenarios may be more informative.
- Reject unrestricted Kelly and arbitrary equilibrium priors for a token venue; prerequisites, not fashion, determine relevance.
- Defer large-scale decision-focused/RL policy search until cost, labels, selection census and simple baselines are defensible.
- Do not reject every resampling design solely because time series are dependent: FIN017 shows the severity is estimand/model-specific; require a justified design instead.

## 9. Roadmap, alternatives and remaining uncertainty

**Immediate, roughly 1–3 weeks of focused work:** R01 inference contracts, R02 joint/dependence corrections, R04 truthful sizing nomenclature, R07 trial-family coverage. Time estimates are planning judgments; existing tests may reduce effort. Preserve observation-only authority throughout.

**Short term, roughly 2–6 weeks:** R03 shared portfolio frontier, R05 optimizer/horizon verification, basic R06 scenario reports and R08 manual data-value ranking. Success is reproducible comparison, explicit uncertainty and fewer unsupported claims—not a higher historical Sharpe.

**Medium term:** selected robust/CVaR allocation and actual predictive calibration after adequate data. Compare against conservative baselines on a frozen prospective question. Economic thresholds, stopping rules and maintenance budgets must be declared in advance.

**Long term/high-risk research:** short-horizon MPC, Bayesian allocation or decision-focused learning only where evidence identifies a real unmet decision. The ambitious defensible future is a system that maintains a traceable chain from economic exposure and data availability to decision, risk constraint and qualified evidence. The best constrained-resource future is the smaller observatory that rejects infeasible or unsupported trades and teaches the reason. Whether users will pay for that product remains untested and belongs to product research.

Remaining questions are concrete: Is a50% one-period loss bound justified for each journal's actual exposure? Are missing/READY observations outcome-dependent? Is every design/universe/feature change in the trial census? What are local cost and funding uncertainty at realistic capital sizes? Which histories are truly prospective and independently held? Can common issuer/FX shocks be represented coherently? Does a complex optimizer beat a simple investable comparator after all local mechanics? Does any uncertainty model improve a decision at the same risk cap? No synthetic result here answers those questions.

This track may underweight tax/legal/household currency objectives, instrument redemption rights, outage-contingent liquidity, data licensing, surviving delistings, observational selection and human workflow failures. Later specialist reviews are necessary. Financial research, statistical evidence, numerical correctness, operational readiness and funded execution authority remain separate claims.

## 10. Reproducibility and handoff

- Independent baseline and SHA file; source register; recovery report; this synthesis; full17-field/16-score recommendation register.
- Experiment code/configuration/environment metadata; portfolio raw/summary CSV; sequential raw/summary CSV; bounded-betting summary; calibration by-seed/summary CSV.
- Experiments use only synthetic data, deterministic seeds and standard installed numerical libraries. Run `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python 03-quant-experiments.py` from any directory. No repository imports or network/credentials are required.
- Raw retrieval batches are retained for audit in scratch; they contain paper text and are excluded from the delivered literature package. Concise source paraphrases and URLs are sufficient for the persistent deliverable.
- No optional broad test suite was run: these independent experiments directly address specified scientific risks. Mathematical convergence and complete repository behavior require later owner verification.

The full recommendation files are the action-ready record. This checkpoint is complete for G1; unresolved venue economics, operational paths and product demand are explicitly handed off, not assumed resolved.
