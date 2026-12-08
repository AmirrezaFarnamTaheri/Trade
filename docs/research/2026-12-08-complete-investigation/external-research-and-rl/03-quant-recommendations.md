# G1 quantitative recommendations and transparent scoring

Each recommendation includes all 17 mandate fields and16 ordinal dimensions. The JSON is authoritative for machine-readable integration. Scores are not summed; missing evidence is UNVERIFIED, and hard gates cannot be offset by upside.

## FIN-R01 — An assumption contract for every inference

**Refine / Unify · Immediate**

**Problem:** A diagnostic can be mathematically valid for a different null than the claim users infer.

**Sources and evidence:** FIN013, FIN014, FIN015, FIN011; independent E2 null and shift experiments; source-read statistical_inference/evidence/signal_gatekeeper.

**Foundations:** Filtration, conditional expectation, pathwise bounds, multiplicity and target-estimand distinctions.

**Current capability and limitations:** The repository already labels many measures exploratory and defines a conditional-mean betting null, but the journal defaults to a 0.5 floor and outputs a validity boolean; simplified DSR omits trial dispersion input.

**Proposed approach:** Attach versioned null, estimand, comparator, unit, horizon, filtration, bound provenance, censoring rule, trial family and assumptions to every inferential result. Return ASSUMPTIONS_UNVERIFIED when economic provenance is absent.

**Alternatives:** Use descriptive paired distributions without inferential probability; use a fixed endpoint with preregistered uncertainty when sequential assumptions cannot be justified.

**Expected benefits:** Anticipated: prevent false promotion of positive cash-return or optional-stopping results to alpha claims; improve auditability.

**Disadvantages and failure modes:** Added metadata burden; contracts can become decorative if no independent reviewer or executable checks use them.

**Scientific and economic justification:** E2 shows 4.82% versus32.745% rejection from endpoint versus repeated IID tests; optional-stopping tools require additional assumptions, not just a threshold.

**Data and compute:** Existing journal and return events, economic exposure definitions, benchmark provenance; negligible compute.

**Integration points:** domain/statistical_inference.py:sequential_e_process; services/evidence.py:_journal_e_process; domain/signal_gatekeeper.py:deflated_sharpe_probability; services/experiment_registry.py.

**Effort and maintenance:** Estimated1–2 developer-weeks plus statistical review; low runtime and modest metadata maintenance.

**Dependencies:** Canonical return unit and cash-flow handling; a declared trial family and pathwise loss model.

**Compatibility security licensing:** No funded permissions or new service required; original mathematical implementation or appropriately licensed oracle; preserve exact ledger boundaries.

**Verification acceptance:** Every inferential result names its null; bounded-null and dependence-violation fixtures; no validity label without bound provenance; separate selection and prospective evidence.

**Confidence and evidence quality:** High for semantic risk and narrow tests; unverified local economic bound and campaign completeness.

**Adoption timing:** Now; inferential assumptions are a foundation, not a feature dependent on trading alpha.

**Hard gates:** No unconditional-alpha or funded-readiness claim from a conditional e-process; No proven-floor label based solely on observed returns

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | Medium |
| scientific value | High |
| architectural value | High |
| practical usefulness | High |
| evidence strength | High |
| confidence | High |
| implementation feasibility | High |
| required effort | Low |
| data readiness | Medium |
| maintenance burden | Low |
| operational risk | Low |
| security implications | Low |
| strategic importance | High |
| differentiation potential | Medium |
| opportunity cost | Low |

## FIN-R02 — Shared dependence-aware joint power and resampling

**Refine / Unify · Immediate**

**Problem:** Named joint power currently checks two marginal rates, while one resampling path independently draws days despite a block-bootstrap description.

**Sources and evidence:** Source-read signal_gatekeeper.simulate_joint_gate_power lines64,77–80; FIN025, FIN017; E2 serial-dependence mechanism.

**Foundations:** P(A∩B) can be only0.6 when P(A)=P(B)=0.8; resampling must match the intended time-series estimand.

**Current capability and limitations:** stationary_block_indices already exists elsewhere; gate power uses rng.choice on centered daily values and tests each marginal separately.

**Proposed approach:** Reuse a declared resampling kernel; preserve joint dates across strategies; count intersection indicators per replication; report marginal and joint power with Monte Carlo intervals and block-length sensitivity.

**Alternatives:** Simpler single preregistered primary test; conservative union-bound power requirement; analytic calculations under an explicit independent model.

**Expected benefits:** Measured logical correction; anticipated more accurate planning of how much forward evidence is needed.

**Disadvantages and failure modes:** Block bootstrap still assumes suitable dependence/stationarity; no finite resampling count creates fresh market data; block selection can itself be tuned.

**Scientific and economic justification:** Required evidence duration must not be justified by inflated joint power or broken serial dependence.

**Data and compute:** Frozen daily return vectors and candidate IDs; a few hundred/thousand replications; CPU only.

**Integration points:** domain/signal_gatekeeper.py:simulate_joint_gate_power; domain/statistical_inference.py:stationary_block_indices and paired_baseline_uplift.

**Effort and maintenance:** Estimated3–5 developer-days plus quantitative review; one shared kernel reduces maintenance.

**Dependencies:** R01 assumption contract; aligned net returns and benchmark values.

**Compatibility security licensing:** Internal refactor feasible without runtime trading changes; no new license obligation if independently implemented.

**Verification acceptance:** Analytic100-event counterexample returns60% joint power; IID and AR null calibration; paired block sensitivity; joint lower confidence bound exceeds preregistered target.

**Confidence and evidence quality:** High for code observation and probability identity; conditional external support for bootstrap choice.

**Adoption timing:** Now, before using power estimates to qualify a strategy.

**Hard gates:** Joint success must be measured on each same replication; Power is conditional on the explicit assumed alternative and resampling model

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | Medium |
| scientific value | High |
| architectural value | High |
| practical usefulness | High |
| evidence strength | High |
| confidence | High |
| implementation feasibility | High |
| required effort | Low |
| data readiness | Medium |
| maintenance burden | Low |
| operational risk | Low |
| security implications | Low |
| strategic importance | High |
| differentiation potential | Medium |
| opportunity cost | Low |

## FIN-R03 — Portfolio baseline and cost frontier

**Preserve / Extend · Immediate to short term**

**Problem:** Sophisticated allocation can overfit covariance, produce concentration and consume its benefit through turnover.

**Sources and evidence:** FIN001, FIN002, FIN003, FIN005, FIN020; independent E1,288 common-path configurations across seeds/dimensions/windows/regimes.

**Foundations:** Bias-variance tradeoff, long-only regularization, covariance decision loss and self-financing transaction costs.

**Current capability and limitations:** Fixed25% shrinkage, HRP and a constrained cost-sensitive ADMM optimizer already exist; comparative validation on actual local net mechanics was not established by this track.

**Proposed approach:** Make cash, passive, capped equal, inverse-volatility, sample GMV, fixed/estimated shrinkage GMV and HRP mandatory comparators. Plot out-of-sample risk/turnover/net-utility frontiers at several costs, windows and universe definitions; keep winner selection separate.

**Alternatives:** Use capped equal weights with a calendar or risk-triggered rebalance rule as the default until complexity wins prospectively.

**Expected benefits:** Measured in E1: risk gains in heterogeneous assets; equal weights win symmetric generator. Anticipated fewer unjustified allocation features.

**Disadvantages and failure modes:** Simple equal weights can concentrate common economic exposure; risk-minimizing portfolios can sacrifice expected return; comparing many variants creates selection bias.

**Scientific and economic justification:** E1 rejects a universal preference for any optimizer; assumptions and cost determine the decision.

**Data and compute:** Point-in-time aligned net return histories, live fee vintages and a fixed economic universe; CPU-scale optimizers for tens of assets.

**Integration points:** domain/async_covariance.py; domain/hrp.py; domain/convex_optimizer.py; services/experiment_registry.py; all read in this track.

**Effort and maintenance:** Estimated2–4 weeks for robust comparison harness and data adapters; low ongoing compute, moderate data maintenance.

**Dependencies:** Canonical units, fees and liquidity constraints; R01/R02; causal instrument eligibility.

**Compatibility security licensing:** Optional scikit-learn/PyPortfolioOpt/skfolio/CVX portfolio research adapters; pin versions and check transitive licenses. Keep financial ledger and risk authority local.

**Verification acceptance:** Predeclare objective and costs; paired intervals over chronological outer folds; stable weights and no constraint violations; complex rule must beat simpler baseline by economic threshold without relying on one regime.

**Confidence and evidence quality:** High for synthetic mechanism; medium for likely project utility; actual-market improvement unverified.

**Adoption timing:** Now for baseline infrastructure, later for preferring any complex allocation.

**Hard gates:** Historical or simulated optimization gains do not authorize capital; Shared comparison inputs must use identical costs, units, timing and constraints

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | High |
| scientific value | High |
| architectural value | Medium |
| practical usefulness | High |
| evidence strength | High |
| confidence | High |
| implementation feasibility | High |
| required effort | Medium |
| data readiness | Medium |
| maintenance burden | Medium |
| operational risk | Low |
| security implications | Low |
| strategic importance | High |
| differentiation potential | Medium |
| opportunity cost | Medium |

## FIN-R04 — Qualify prediction calibration and score-based sizing

**Refine / Rename / Experiment · Immediate naming; short-term experiment**

**Problem:** Percentiles of model scores are described as conformal although no outcome-residual predictive coverage is constructed there.

**Sources and evidence:** Source-read forward_signals.select_leverage_and_collateral; FIN014/FIN015; E2 volatility-shift calibration.

**Foundations:** Conformal prediction scores must link candidates/outcomes to nonconformity; online time-average coverage differs from local safety.

**Current capability and limitations:** use_conformal switches to33rd/67th percentiles of recent predictions and changes leverage/collateral; it is a ranking rule.

**Proposed approach:** Rename the current option to score-quantile sizing. Separately log frozen forecast/outcome pairs and compare fixed, rolling, volatility-normalized and adaptive intervals; uncertainty may reduce or abstain from a proposed position under hard caps.

**Alternatives:** Fixed conservative position sizes, volatility scaling, score quantiles honestly named; no need for conformal modeling if it adds no decision value.

**Expected benefits:** Immediate semantic correctness; anticipated better uncertainty communication and conservative sizing.

**Disadvantages and failure modes:** Adaptive intervals can be too wide or infinite; marginal/time-average coverage can hide failures in rare stress states; feedback learning may chase noise.

**Scientific and economic justification:** E2 first 50-after-shift coverage falls to41.56% fixed,62.32% rolling and77.32% adaptive for a90% target. Adaptation helps in this design but is not instant protection.

**Data and compute:** Immutable forecasts and realized labels with maturity time and censoring; enough data by horizon/regime; small CPU cost.

**Integration points:** domain/strategies/forward_signals.py:select_leverage_and_collateral; services/forward/champion_v2_journal.py usage located; forecast outcome interface must be designed.

**Effort and maintenance:** Rename1–2 days; calibration experiment1–3 weeks; moderate monitoring maintenance.

**Dependencies:** Forecast/label versioning, no overlap leakage, correct realized economic return labels; R01/R03.

**Compatibility security licensing:** No learned override of hard leverage/collateral caps; research-only until independently qualified; no external data disclosure required.

**Verification acceptance:** Coverage plus interval width, infinite/empty fraction and abstention utility; chronological calibration; stress-conditional slices; score-only percentiles never labeled predictive coverage.

**Confidence and evidence quality:** High for naming observation and synthetic result; medium for practical advantage, which remains unmeasured.

**Adoption timing:** Rename now; experiment before adding any calibration-based leverage.

**Hard gates:** Coverage estimates never replace financial position limits; No residual-free conformal guarantee

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | Medium |
| scientific value | High |
| architectural value | Medium |
| practical usefulness | High |
| evidence strength | High |
| confidence | High |
| implementation feasibility | High |
| required effort | Medium |
| data readiness | Medium |
| maintenance burden | Medium |
| operational risk | Medium |
| security implications | Low |
| strategic importance | High |
| differentiation potential | Medium |
| opportunity cost | Low |

## FIN-R05 — A verifiable optimizer boundary and horizon contract

**Refine / Integrate · Short term**

**Problem:** An optimizer can be numerically converged yet act on incompatible horizons, units or ill-conditioned input matrices.

**Sources and evidence:** FIN005, FIN024, FIN020; source-read convex_optimizer objective, ADMM residual and Decimal post-solve conversion; async_covariance fixed shrinkage.

**Foundations:** Convexity, KKT conditions, primal feasibility, self-financing cash, and horizon-consistent means/covariances/costs.

**Current capability and limitations:** A local ADMM/Dykstra implementation and explicit issuer/underlying/trade caps are valuable; this track did not run its full numerical certification suite.

**Proposed approach:** Add typed horizon/unit metadata and a research differential oracle against CVXPY/skfolio or Cvxportfolio on the same formal problem. Certify PSD/conditioning, residuals, active constraints, objective gap and post-lot feasibility; fallback to feasible simple allocation on failure.

**Alternatives:** Retain deterministic caps and no-trade fallback; use an established solver only in research instead of replacing production semantics.

**Expected benefits:** Anticipated numerical transparency and reduced silent mismatch between inferred utility and realizable trades.

**Disadvantages and failure modes:** External solver differences, floating-point tolerances and packaging burden; oracle can share the same wrong financial model.

**Scientific and economic justification:** Correct optimization is necessary but does not validate forecast economic value; current explicit risk/cost structure is worth preserving.

**Data and compute:** Small synthetic convex problem suites and pinned solver versions; no GPUs or additional market data needed for mathematical checks.

**Integration points:** domain/convex_optimizer.py:OptimizationProblem, portfolio_utility, solve_convex_portfolio, verify_post_solve_orders; async_covariance.py.

**Effort and maintenance:** Estimated1–3 weeks depending on existing independent solver coverage; modest research dependency maintenance.

**Dependencies:** Formal objective, horizon conventions, canonical instrument/lots, risk cap semantics.

**Compatibility security licensing:** Run optional numerical libraries outside funded path; review licenses/solver backend availability; do not make floats authoritative balances.

**Verification acceptance:** Agreement on objective/feasibility with independent oracle for analytic and random cases; explicit tolerances; invariant preservation after lot rounding; invalid covariance rejected or reported.

**Confidence and evidence quality:** High theoretical necessity; medium implementation gap because existing tests were not comprehensively executed.

**Adoption timing:** Short term; verify existing test coverage before adding duplicate tests.

**Hard gates:** Numerical optimality must not be conflated with economic validity; Post-solve lot/cash/issuer constraints remain authoritative

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | Medium |
| scientific value | High |
| architectural value | High |
| practical usefulness | High |
| evidence strength | High |
| confidence | Medium |
| implementation feasibility | High |
| required effort | Medium |
| data readiness | High |
| maintenance burden | Medium |
| operational risk | Low |
| security implications | Low |
| strategic importance | High |
| differentiation potential | Medium |
| opportunity cost | Medium |

## FIN-R06 — Layer scenario risk before sophisticated tail optimization

**Adopt / Adapt; defer complex models · Short to medium term**

**Problem:** Covariance diversification omits common issuer, currency, settlement, liquidity and discontinuous loss scenarios.

**Sources and evidence:** FIN004, FIN007, FIN019; first-principles financial risk model; integration observations of issuer/underlying caps.

**Foundations:** Scenario losses, expected shortfall, robust uncertainty sets and reverse stress; hard constraints independent of objective penalties.

**Current capability and limitations:** Optimizer includes issuer/underlying caps; broader operational scenario aggregation was not fully inspected by this track.

**Proposed approach:** Create a transparent scenario catalog and reverse-stress search first. Then compare scenario-CVaR or robust single-period allocation with capped equal/inverse-vol and deterministic shock limits under the same scenarios.

**Alternatives:** Explicit exposure caps, cash buffers, scenario tables and simple worst-case limits; avoid fitted copulas/EVT when tail information is inadequate.

**Expected benefits:** Anticipated detection of false diversification and exclusion of portfolios that are cheap in variance but fragile in stress.

**Disadvantages and failure modes:** Scenario omissions and subjective probabilities can create spurious precision; robust objectives may hide opportunity cost through excessive cash.

**Scientific and economic justification:** At95% CVaR,60 equally weighted observations provide only about3 tail observations before dependence. More optimization cannot create missing tail evidence.

**Data and compute:** Point-in-time underlying/issuer/FX/venue metadata, funding/withdrawal states and coherent loss scenarios; CPU LP/SOCP, not a neural model.

**Integration points:** domain/convex_optimizer.py:OptimizationProblem issuer_groups/underlying_groups and portfolio_utility; domain/portfolio_diagnostics.py economic attribution. Other risk integration points require a separate source read.

**Effort and maintenance:** Estimated2–4 weeks for scenario schema/report;4–8 additional weeks if calibrated optimization earns its cost.

**Dependencies:** Metadata and valuation correctness; independent risk ownership; conservative bounds for unavailable probabilities.

**Compatibility security licensing:** Scenario code remains research/read-only; external instrument terms need licensing and jurisdiction review by responsible owners; no claim that institutional regulation applies automatically.

**Verification acceptance:** Named joint shocks produce explainable exposure losses; no cap breaches; robust/CVaR model must beat simpler constraints on held-out stress scenarios without fragile parameter choices.

**Confidence and evidence quality:** High conceptual need; medium adoption confidence; specific local scenario probabilities unverified.

**Adoption timing:** Scenario risk now/short term; advanced tail optimization after data adequacy.

**Hard gates:** Unknown tail/counterparty probabilities must stay explicit; Hard financial limits cannot be compensated by expected-return upside

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | High |
| scientific value | High |
| architectural value | High |
| practical usefulness | High |
| evidence strength | Medium |
| confidence | Medium |
| implementation feasibility | Medium |
| required effort | Medium |
| data readiness | Low |
| maintenance burden | Medium |
| operational risk | Medium |
| security implications | Low |
| strategic importance | High |
| differentiation potential | High |
| opportunity cost | Medium |

## FIN-R07 — A trial-family ledger and genuinely prospective comparison

**Preserve / Extend · Immediate and continuing**

**Problem:** Selection evidence depends on all alternatives tried, including analyst changes, universe edits and failed attempts, not only the final strategy roster.

**Sources and evidence:** FIN010, FIN011, FIN012, FIN016, FIN017; read ExperimentRegistry and TrialLedger source plus temporal_validation diagnostics.

**Foundations:** Multiplicity, selective reporting, complete trial census, held-out temporal evaluation and evidence decay.

**Current capability and limitations:** Append-only registered attempts, immutable local records, trial ledger and diagnostic-only flags are strong foundations; independent custody is explicitly false and external unregistered decisions may be outside counts.

**Proposed approach:** Preserve all attempts, link design decisions and data versions into a trial-family graph, preregister a primary economic comparator/metric and scoring date, and restrict interim inspection to operational continuity.

**Alternatives:** A small frozen list of simple hypotheses with a fixed prospective window; avoid automated massive search until census and validation are trustworthy.

**Expected benefits:** Anticipated credibility, recoverability and clearer attribution of exploratory versus confirmatory evidence.

**Disadvantages and failure modes:** Human unlogged experimentation cannot be reconstructed perfectly; a sealed window can be underpowered or become economically obsolete.

**Scientific and economic justification:** Repeated inspection and adaptive family boundaries can defeat corrections. Source labels and statistical p-values cannot restore an already-used holdout.

**Data and compute:** Existing append-only journals, code/data hashes, user decision records, separately held scoring data; low compute.

**Integration points:** services/experiment_registry.py, services/trial_ledger.py, services/temporal_validation.py, domain/signal_gatekeeper.py:operational_health_check_sealed_window.

**Effort and maintenance:** Estimated1–3 weeks schema/workflow refinement plus ongoing researcher discipline.

**Dependencies:** R01/R02; agreed research ownership and benchmark; custody process without changing funded authority.

**Compatibility security licensing:** Local append-only SQLite protects ordinary mutations, not privileged malicious edits; external hash attestations/custody require distinct authorization if later requested.

**Verification acceptance:** A complete campaign export includes failures/unreported runs, trial-family identifiers and every selection change; final evaluation exactly matches frozen configuration and unseen window.

**Confidence and evidence quality:** High for foundations and selection-bias logic; census completeness and independent custody unverified.

**Adoption timing:** Now; continue across all future research, without retroactive relabeling of historical findings.

**Hard gates:** No retroactive registration may claim untouched evidence; A retained trial census is necessary but not sufficient for external independence

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | High |
| scientific value | High |
| architectural value | High |
| practical usefulness | High |
| evidence strength | High |
| confidence | High |
| implementation feasibility | High |
| required effort | Medium |
| data readiness | Medium |
| maintenance burden | Medium |
| operational risk | Low |
| security implications | Medium |
| strategic importance | High |
| differentiation potential | High |
| opportunity cost | Low |

## FIN-R08 — Use value of information to prioritize data and experiments

**Adapt / Experiment · Short term**

**Problem:** Additional features and data can cost more than the decision uncertainty they remove.

**Sources and evidence:** FIN005 estimation/decision distinction; FIN017 data/reuse limits; E1/E2 sensitivity results; independent decision-theoretic proposal.

**Foundations:** Expected decision regret, partial identification, sensitivity and experimental design.

**Current capability and limitations:** Existing journals and risk/cost optimizer provide natural places to measure how conclusions change under uncertain inputs; a calibrated value-of-information service was not observed.

**Proposed approach:** For each proposed data purchase/collector, calculate an interval of net decision value over plausible costs, stale observations and covariance estimates. Prioritize data that changes feasibility or prevents high-regret decisions; use uncertainty ranges, not fabricated probabilities.

**Alternatives:** Manual ranked data checklist and simple sensitivity tables; no learned collection scheduler initially.

**Expected benefits:** Anticipated lower research waste; potential product differentiation through explaining which missing data actually changes a conclusion.

**Disadvantages and failure modes:** VOI needs priors and utility; poorly estimated decision probabilities can create fake precision; infrastructure basics still require deterministic completeness.

**Scientific and economic justification:** E1 sensitivity shows cost knowledge can dominate optimizer choice; E2 shows label/outcome history matters more than a conformal name.

**Data and compute:** Metadata gaps, fee uncertainty, depth staleness and prospective labels; small scenario grids before any Bayesian estimator.

**Integration points:** services/experiment_registry.py and optimizer inputs; data-value report is an isolated research layer, no main-path replacement.

**Effort and maintenance:** Estimated1–2 weeks for transparent sensitivity prototype; moderate work only if validated utility warrants automation.

**Dependencies:** R03/R06 plus stakeholder loss function and priced acquisition alternatives.

**Compatibility security licensing:** Record data rights, retention and acquisition cost; no credentials or market-data sharing needed for synthetic prototype.

**Verification acceptance:** Preregister whether a proposed data addition changes a decision or lowers uncertainty; reject acquisitions that leave the same action throughout plausible scenarios.

**Confidence and evidence quality:** Plausible but untested adaptation; no scientific originality claim.

**Adoption timing:** Short-term manual method; automate only after decisions and savings can be evaluated.

**Hard gates:** No precise VOI probability without justified model; Data integrity requirements are not optional because estimated ROI is low

| Dimension | Ordinal rating |
|---|---|
| expected impact | Medium |
| economic value | Medium |
| scientific value | High |
| architectural value | Medium |
| practical usefulness | High |
| evidence strength | Medium |
| confidence | Medium |
| implementation feasibility | High |
| required effort | Low |
| data readiness | Medium |
| maintenance burden | Low |
| operational risk | Low |
| security implications | Low |
| strategic importance | High |
| differentiation potential | High |
| opportunity cost | Low |

## FIN-R09 — Gate advanced allocation families by prerequisites

**Defer / Experiment · Medium to long term**

**Problem:** Black-Litterman, distributionally robust optimization, Kelly, MPC and learned allocation are attractive but impose distinct identification burdens.

**Sources and evidence:** FIN005, FIN007, FIN008, FIN019 and FIN018 recent negative evidence; E1/E2 mechanisms.

**Foundations:** Prior/view uncertainty, ambiguity sets, dynamic inventory/cost coupling and log-growth risk.

**Current capability and limitations:** Current single-period convex cost/risk allocation can support controlled extensions; no evidence here establishes local forecast calibration, stable payoff distributions or MPC benefits.

**Proposed approach:** Run separate preregistered experiments: robust cost/mean uncertainty; one-step versus short-horizon MPC; benchmark-prior Bayesian allocation; cautious fractional sizing. Use decision-focused learning only after forecast calibration and turnover baselines are satisfactory.

**Alternatives:** Cost-aware single-period allocation, capped equal weights, volatility scaling and deterministic cash reservation.

**Expected benefits:** Anticipated value only when intertemporal constraints, validated external views or measurable ambiguity change decisions.

**Disadvantages and failure modes:** Model risk, expensive tuning, inflated forecast scores, excessive turnover, unrealistic Kelly odds and poorly chosen priors.

**Scientific and economic justification:** Optimization can exploit predictions but cannot validate them; FIN018 shows that decision-quality losses can generate unsuitable numerical return forecasts.

**Data and compute:** Mature net-return labels, trustworthy costs/funding/liquidity forecasts, scenario distributions and calibrated priors; CPU convex methods before GPU models.

**Integration points:** domain/convex_optimizer.py formal problem interface; prediction calibration layer; isolated benchmark adapters. Full MPC implementation not inspected because not established in scope.

**Effort and maintenance:** Estimated4–12 weeks per family with ongoing quantitative ownership; high opportunity cost if foundations are incomplete.

**Dependencies:** R01–R07 complete; each method's own data/prior requirements and independent holdout.

**Compatibility security licensing:** All research-only; library/solver licenses verified before dependency adoption; no model can override risk/capital permissions.

**Verification acceptance:** Outperform fixed simpler baseline in preregistered net decision utility, robustness and maintenance budget; stop after a bounded experiment budget if gains are within estimation noise.

**Confidence and evidence quality:** Medium theoretical relevance; low/UNVERIFIED project economic advantage.

**Adoption timing:** Defer default adoption; narrowly experiment after prerequisites. Reject unrestricted/full Kelly and unspecified-market-prior BL now.

**Hard gates:** Complexity cannot compensate for missing payoff/cost/forecast identification; No unrestricted leverage or real-money exploration

| Dimension | Ordinal rating |
|---|---|
| expected impact | Medium |
| economic value | UNVERIFIED |
| scientific value | High |
| architectural value | Medium |
| practical usefulness | Medium |
| evidence strength | Medium |
| confidence | Low |
| implementation feasibility | Medium |
| required effort | High |
| data readiness | Low |
| maintenance burden | High |
| operational risk | High |
| security implications | Low |
| strategic importance | Medium |
| differentiation potential | High |
| opportunity cost | High |

## FIN-R10 — Make the project a falsifiable financial research observatory

**Extend / strategic focus · Continuing**

**Problem:** A product oriented solely toward discovering profitable autonomous policies can lose value if local net edge is scarce.

**Sources and evidence:** Independent frozen baseline; FIN001/FIN012/FIN016 and E1/E2; current README observation-only scope and evidence infrastructure.

**Foundations:** Decision support, measurement science, reproducibility and economic feasibility as valuable outputs independent of alpha.

**Current capability and limitations:** Multi-venue observation, exact paper accounting, trials and prospective journals are useful foundations; funded authority remains disarmed.

**Proposed approach:** Prioritize a transparent laboratory that explains gross/net attribution, feasibility, uncertainty, costs, selection and failure. Offer evidence-quality reports and educational benchmark scenarios as coherent outcomes.

**Alternatives:** Conservative paper research only; specialized execution-cost research later if data justifies; autonomous trading remains conditional.

**Expected benefits:** Anticipated practical utility even without alpha; differentiation through honest local instrument and evidence modeling.

**Disadvantages and failure modes:** Educational/reporting products still need users and validation; this track did not perform market-demand or willingness-to-pay research.

**Scientific and economic justification:** The strongest measured achievements here concern preventing incorrect conclusions, not inventing profitability.

**Data and compute:** Existing local research data plus high-value metadata and outcomes; modest compute; human review and clear communication.

**Integration points:** Experiment registry, paper portfolio outputs, economic diagnostics, forward evidence and risk reports; product ownership should coordinate with other review tracks.

**Effort and maintenance:** Incremental over several phases; estimated4–8 weeks for an initial focused workflow, subject to engineering/product review.

**Dependencies:** R01–R08, trustworthy data and a chosen target user; independent demand validation.

**Compatibility security licensing:** Do not present research as financial advice or execution readiness; clear data rights and no external sharing without authorization.

**Verification acceptance:** Users can reproduce a result, identify its null/comparator/cost assumptions and understand why a promising strategy was rejected; no misleading capability labels.

**Confidence and evidence quality:** High alignment with verified foundations; economic product demand UNVERIFIED.

**Adoption timing:** Preferred strategic direction under realistic resources; keep autonomous ambition conditional on evidence.

**Hard gates:** Product differentiation and demand are hypotheses, not established market facts; Research progress is separate from funded authority

| Dimension | Ordinal rating |
|---|---|
| expected impact | High |
| economic value | UNVERIFIED |
| scientific value | High |
| architectural value | High |
| practical usefulness | High |
| evidence strength | Medium |
| confidence | Medium |
| implementation feasibility | High |
| required effort | Medium |
| data readiness | Medium |
| maintenance burden | Medium |
| operational risk | Low |
| security implications | Low |
| strategic importance | High |
| differentiation potential | High |
| opportunity cost | Medium |
