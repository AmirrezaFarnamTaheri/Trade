# TradingGYM — External Research and Strategic Advancement Blueprint

**Final integrated research report — six general reviewers and two dedicated RL reviewers.**  
Research date: 8 December 2026, Asia/Tehran. Repository: `AmirrezaFarnamTaheri/Trade`, commit `3459570ee606ccaf9a794bd7588503891012242f`.

This document integrates the comprehensive external-research brief with the dedicated reinforcement-learning brief. The complete package includes specialist reports, annotated sources, framework and algorithm matrices, full recommendation assessments, frozen independent baselines, executable synthetic experiments and their results. It is an advancement investigation: existing implementation is a starting point for comparison, and established alternatives are allowed to win.

## A. Executive synthesis

The leading research direction is a **financial decision laboratory that makes comparisons economically meaningful, scientifically interpretable and reproducible**. The best practical first move is smaller: improve one existing portable decision report and test it on a recurring task. The strategy review rejects the assumption that an observatory automatically becomes a valuable product if trading edge remains unproved. A manual workflow, an external tool with a thin local layer, or no additional platform build must be allowed to win.

A useful laboratory would join actual instrument and venue semantics, information available at each decision, complete accounting, simple and advanced candidate policies, and independent evaluation. The project already implements many useful parts of that design, including a script-free portable report. Its opportunity is to make one complete comparison dependable and demonstrate how it changes a useful decision before generalizing the architecture. [G6; STR90]

Three distinctions drive this recommendation. First, better forecasts and better financial decisions are different outcomes. Second, realistic software mechanics and credible scientific evidence require different checks. Third, an implemented or tested capability does not establish installed readiness or permission to operate. Whether making these distinctions clearer creates a product advantage is an empirical user question. The report proposes specific tests and stopping rules.

The investigation produces concrete reasons to prefer this direction. Allocation methods exchange places under different covariance structures and costs. Prediction gains can disappear after turnover costs. Frozen sequential policies can lose their advantage after a regime shift. A low execution-cost number can reward incomplete parent orders. Repeating an observation may fail to supply independent knowledge. These are measurable or provable mechanisms under explicit assumptions; none establishes a profitable market strategy.

The near-term program should therefore preserve the existing financial core, clarify data and statistical meanings, compare a small number of strong baselines, and improve the evidence attached to decisions. Advanced ML, RL, external engines and distributed infrastructure remain options whose prerequisites and advantages must be demonstrated. High potential upside cannot compensate for invalid evidence, monetary inconsistency or an unauthorized action.

### Findings that change the research agenda

| Finding | Evidence and scope | Consequence |
|---|---|---|
| Complex portfolio methods are conditionally useful | G1: 288 synthetic paths; equal weights win the symmetric risk generator, while constrained optimization lowers risk in heterogeneous generators | Maintain a frontier of simple and sophisticated comparators rather than select one default winner |
| Forecast accuracy can oppose net utility | G4: a fuller ridge forecast improves MSE but loses to a slower signal after specified synthetic turnover costs; simple cost hysteresis recovers value in the stable case | Evaluate prediction, policy, turnover, feasibility and net utility separately |
| Sequential structure can justify control without requiring deep RL | RL1: estimated-model DP beats the fixed Q configuration in one stable setting; both lose after a persistence shift | Test control, bandits and deterministic adaptation before expanding policy search |
| Statistical labels require their exact assumptions | G1 source reading and synthetic null/shift tests; prediction percentiles are labeled conformal, and a named joint-power helper checks marginal rates | Attach estimand/null/filtration/bound/selection semantics to reported evidence |
| Existing foundations are stronger than an outside-in rewrite hypothesis assumed | G2 directly read temporal vintages, exact money, authority separation, numerical oracles and CI definitions | Refine reached paths and ownership; preserve independent oracles and separate custody |
| Execution completion is part of the task | G3 finite-depth synthetic experiment; parent-normalized fill cost ranks incomplete schedules attractively | Compare matched parent obligations and report unresolved quantity separately from price |
| Current external rules can differ from static defaults | Official Nobitex generic-base fee table differs from the pinned fiat maker default | Bind fee/rule observations to source, effective interval, tier and evidence time |
| Research value differs from information volume | G6: exact finite examples favor less but relevant information, and show individually useless studies can be useful together | Include decision, cost, horizon, complementarity and model sensitivity before ranking research |
| A more precise RL critique can preserve useful conclusions | RL2: horizon-matched control and alternative behavior preserve a stable toy control advantage while exposing high-cost model overreaction and detector false alarms | Match objectives, retain negative cases, and avoid declaring a universal algorithm winner |

Sources and original measurements: all eight specialist reports, the integrated `TradingGYM-RL-Assessment.md`, and the exact result registers. Detailed limitations remain part of every claim. The earlier audit's FX/carry/updater concerns are explicitly labeled corroborations when rediscovered; this report does not count them as new distinct audit findings.

### Review organization and independence

Six separate general reviewers covered quantitative finance/statistics (G1), architecture/data/frameworks (G2), execution/microstructure/market transfer (G3), non-RL ML/DL (G4), safety/reliability/human factors (G5), and strategy/economics/innovation (G6). Two additional reviewers covered the complete RL landscape (RL1) and independent adversarial control/OPE analysis (RL2). Each wrote and froze an independent target model before inspecting the repository or other reviews, then reconciled with source. Each saved evolving reports, sources and experiments throughout the work.

These are eight independent agent contexts with shared model capabilities, not eight external human specialists or independent financial replications. Task assignments supplied domain questions and, for the later challenge reviews, specific concerns to test. Frozen baselines reduce repository/peer anchoring but do not make those assignments fully blind. Root was already familiar with the earlier audit and makes no blinded-review claim. The evidence package preserves the initial models, hashes, source read depths, original experiments, review corrections and contrary results.

## B. External knowledge and literature synthesis

### Finance, portfolio mathematics and statistical science

Portfolio construction is an estimation-and-decision problem. Equal weights, inverse volatility, constrained sample covariance, shrinkage, hierarchical allocation, robust optimization, scenario CVaR and multiperiod control solve different approximations. The relevant comparison fixes eligibility, capital, costs, horizon and constraints. A covariance estimator that improves matrix error need not minimize turnover or realized portfolio loss. A solver's optimality certificate establishes what was solved; it does not establish the accuracy of its inputs. [FIN001–FIN008, FIN019–FIN020; G1 E1]

The immediate practical extension is a shared comparison protocol with cash/passive and simple allocation baselines, paired paths, explicit costs and uncertainty over economic assumptions. Robust and CVaR models become more useful when credible joint stress scenarios exist. Black–Litterman needs a defensible prior and view uncertainty. Kelly needs reliable odds and ruin/financing limits. A fractional multiplier does not create that knowledge. Detailed model dispositions, assumptions and educational exercises are in the G1 report.

Scientific tools answer specific questions. DSR adjusts a Sharpe assessment under a model of searched trials and return moments. PBO describes selection instability in a defined resampling design. Confidence sequences and e-processes support time-uniform conclusions under their null and information assumptions. Conformal procedures address predictive coverage under a specified construction; empirical adaptation can still fail locally or produce uninformative sets. None replaces causal data, a complete search census or a genuinely prospective evaluation. [FIN009–FIN017, FIN025]

The source review deliberately retained contrary results. Constrained sample portfolios can be competitive with shrinkage. A recent IID-resampling critique does not support a blanket rule that every dependent-data resample is useless. Decision-focused learning has mixed results across tasks, and optimizing a downstream score can itself create excessive trading. These findings favor explicit assumptions and matched comparisons over universal prescriptions. [FIN003, FIN017–FIN018, ROOT01]

### Machine learning and decision relevance

Begin with the decision that a forecast can change. Return, volatility, cost, fill probability, time to completion, data-quality risk and regime estimates have different labels, horizons and losses. A model should be allowed to improve one of these tasks without being presented as an alpha generator. Linear/regularized models, calibrated probabilistic baselines and boosted trees are important comparators because their cost, failure modes and input dependence can be inspected.

Sequence, transformer, foundation, graph, transfer and self-supervised models need task-specific evidence. Their broad benchmark results do not establish benefit on local thin markets, unusual denominations or changing venue rules. Evaluate the information available at prediction time, outer chronological tests, selection budgets, uncertainty, downstream constraints and costs. The G4 taxonomy screens each requested family rather than assuming that a list of modern methods constitutes an implementation roadmap.

### Reinforcement learning and adaptive control

RL is most relevant when an action changes later feasible decisions, costs or information. Switching exposure incurs future switching costs; orders change remaining quantity and reservations; scheduling changes the future queue. A forecasting task alone does not require RL. Small estimated transition models, dynamic programming, MPC, contextual rules and bandits are often strong alternatives. [RL001, RL008, RL014; RL1 E1]

CQL and IQL address parts of offline learning's distribution-shift problem. Their theoretical or benchmark advantages are not certificates for unsupported financial actions. Doubly robust evaluation and fitted value models also require identification assumptions; a model can return a number where the logs identify no value. World models add intervention assumptions to prediction assumptions. Expected-cost constrained RL differs from independent pathwise financial invariants. [RL002–RL007, RL010, RL018]

The RL package specifies six separate environments: research/data allocation, spot allocation, fixed-parent execution, hedging/inventory, treasury/cross-venue resources, and operational diagnostics. They can share accounting and evidence contracts while retaining different time, reward, action and terminal-obligation semantics. All requested algorithm and framework families are explicitly assessed in `02-rl-algorithms.md` and `02-rl-frameworks.md`.

### Cross-disciplinary knowledge transfer

Decision theory contributes value of information: research is useful when it can improve a consequential choice, after accounting for its cost. Metareasoning treats computation selection and stopping as decisions, but exact dynamic valuation can itself be expensive. A transparent priority rule is a necessary comparator for a learned allocator. These are established ideas; their project application is a hypothesis, not a novelty claim. [ROOT02, ROOT07]

The independent strategy review makes that recommendation more demanding. A high-entropy stream can be irrelevant to the decision. Two observations can be complementary, so a greedy one-study rule may stop before a useful pair. Evidence can arrive after the decision expires. Its exact finite examples demonstrate these possibilities, with all utilities and priors explicitly invented. The practical starting point is a small transparent decision worksheet with costs, deadlines, sensitivity ranges and a few justified bundles. No real queue or data ROI is inferred. [STR08/09/91; G6 experiment]

Adaptive experimental design also needs opportunities to discover that its assumed model is wrong. Parameter information, target-distribution predictive quality and model falsification are different goals. Simulations of misspecified adaptive design motivate protected representative evaluation and falsification experiments, while offering no universal budget allocation rule. Recent preprints with mixed results remain corroborative leads with explicit publication/read-depth limitations. [ROOT08–ROOT10]

Software assurance contributes explicit claims, assumptions, evidence and responsibility. Formal models and stateful tests can find short counterexamples, but their scope and relation to implementation matter. Human factors contributes a different test: whether an operator correctly understands unknown, stale, simulated, installed and authorized states. Automated accessibility scans and successful code paths do not measure that understanding. [ENG-002, ENG-047–ENG-056; G5]

The cross-disciplinary screen also considers robust decision making, information retrieval, telecommunications, cybernetics, systems biology, neuroscience, game theory, complex adaptive systems, statistical physics and distributed consensus. Concrete transfers include perturbation tests, cost of deliberation, source-navigation effort and action-response assumptions. Biological metaphors, unvalidated scaling laws and a distributed consensus layer for a local owner are deferred or rejected without a task-specific advantage. G6 identifies where screening was conceptual and where primary literature was inspected; it does not claim a full review of every discipline.

## C. External project benchmarking and adoption choices

The general framework matrix compares 24 pinned repositories across architecture, financial semantics, modeling, extension, execution assumptions, scientific practices, risk, usability, licensing and maintenance. Its performance and economic-benefit fields are explicitly unmeasured. The RL framework matrix adds the requested trainer, environment, offline-learning and multi-agent ecosystems. Documentation and selected source reading support screening; they do not establish local compatibility or throughput.

| Capability | Candidate direction | Bounded decision |
|---|---|---|
| Event-based engine comparison | NautilusTrader; LEAN as another reference | Test one matched spot trace through adapters; require local precision, partial-fill and lifecycle conformance |
| Connector/lifecycle patterns | Hummingbot | Learn from controller/executor/connector boundaries and order identities; inspect the exact maintained component |
| Bias falsification | Freqtrade diagnostics | Adapt truncated-history comparisons as one test, with known coverage limits |
| Quant research workflow | Qlib | Consider isolated workflow ideas and trusted artifact loading; retain local evidence custody |
| Optimization and risk oracles | CVXPY, skfolio, PyPortfolioOpt, Riskfolio | Use optional research adapters against the same formal problem; existing CVXPY/skfolio gates deserve preservation |
| Valuation and Bayesian inference | QuantLib, PyMC | Introduce only for a named instrument or uncertainty problem with appropriate data |
| Trial visibility | MLflow, Optuna | Export records and preserve every attempt; mutable registry tags do not establish scientific authority |
| Analytics and data identity | DuckDB, DVC, OpenLineage concepts | Measure a specific workload or metadata need before adding services |
| Storage and compute scale | Iceberg, lakeFS, Ray | Defer without measured scale constraints, retention ownership and operating capacity |
| RL research interface | Gymnasium, one SB3 reference, small independent control code | Keep optional research dependencies and exact transition parity |
| Offline RL | d3rlpy/IQL/CQL reference path | Defer until action support and evaluation assumptions are defensible |
| Interactive market worlds | ABIDES/PettingZoo and related tools | Separate calibrated simulation research from evidence about real venue interventions |
| Broad financial-data workflow | OpenBB as an external substitute or complement | Compare one actual workflow and total ownership effort; local rules, data rights and user value remain separate |

Current licenses matter at the intended component/version/use. G2 inspected vectorbt's Apache 2.0 plus Commons Clause and lakeFS 1.87.0's BSL terms, among other license clarifications. It also avoided calling older projects abandoned merely because their default commits were old. The source and framework registers contain exact pins, read depth and current status. No blanket legal compatibility conclusion is made.

G6 found conflicting OpenBB documentation and resolved the scoped code-license question using the exact pinned LICENSE and README: commit `97d575ea360144bafb71e986040f27f9df5d6cef` declares Apache 2.0, while the retrieved FAQ still says AGPL. The source observation applies to that repository version; it does not establish third-party dataset rights, every dependency's terms, local connector compatibility or a measured productivity advantage. [STR15–STR16]

## D. Independent capability model versus the repository

The reviewers first wrote and froze their own target capability models, then inspected the pinned project. This changed several initial hypotheses. The project already has temporal vintages and receipt clocks, exact financial quantities, separate authority, independent numerical oracles, conservative execution paths and explicit diagnostic limitations. The advancement plan should use those foundations.

| Capability | Observed foundation | Advancement need |
|---|---|---|
| Historical information | Candle vintages and separate event/knowledge cutoffs | Explicit as-known versus latest-reconstruction intent at callers and in results |
| Financial correctness | Exact paper accounting and Rust monetary/custody boundaries | Shared semantic/error contracts; preserve independent checking rather than merge authority |
| Portfolio research | HRP, covariance/optimization, scenario and inference code | Matched benchmark frontier, economic assumptions and executable feasibility |
| Scientific inference | Sequential/null methods, bootstrap, trial records and diagnostic labels | Precise statistical-object typing, economic bounds, joint success and selection-family definitions |
| Forecasting | Existing GRU/features/training, logistic/calibration baselines and forecast evaluation | Task/label/provenance clarity; honest uncertainty terminology; explicit research-to-safe-inference conversion; decision-use tests |
| Execution research | Finite-depth/queue/latency/partial-fill models and conservative paths | Parent completion, side/size/urgency capacity and intervention uncertainty at every comparison |
| Adaptive systems | Adaptive-combiner implementations, a durable queue and two asynchronous workers, TWAP and constrained planners | Trace actual consumers and measure contention; a capacity-16 queue and two-active-trial science budget are distinct constraints |
| Recovery/security | Extensive source controls and CI definitions | Claims tied to reached paths, independent observations and actual approved operating scope |
| User understanding | Bilingual product and accessibility checks | Task-based comprehension of evidence, unknowns, obligations and authority |

Specific source findings remain scoped. The prediction-percentile sizing function lacks an outcome nonconformity construction; its name can be corrected while retaining the heuristic. The named joint-power helper uses marginal rates and was only test-called in the inspected search. Omitted knowledge cutoffs create a query-policy question; legitimate prospective reads do not thereby become leakage. Existing fee/FX/carry inconsistencies must be traced to their relevant helpers without treating every execution path as equivalent. [G1, G2, G3, G4]

The logistic research gate prints an overlapping-label caveat but still uses an independence-style normal lower bound in its PASS condition. The NumPy research GRU and safe Decimal GRU use different update conventions and preprocessing/schema contracts; either can be valid, while interchange requires explicit conversion and differential checking. No faulty active export or funded-promotion path was demonstrated. Existing stored GRU studies include useful negative/mixed results, which this investigation reads as repository-reported evidence rather than independently reproduced market findings. [G4-R01–R08; root direct source reconciliation]

The safety review preserves the owner’s documented 16 November 2026 decision to decline automated off-machine backups and second-host restoration. Existing cross-runner synthetic CI tests a different property. The recommendation is honest recovery scope and ownership, with no silent expansion of that choice. [SAF-R05]

## E. Innovation and opportunity register

Full assessments are preserved in specialist recommendation registers and the consolidated `11-opportunities.json`/CSV. The registers retain original ordinal scales, all source mappings and hard prerequisites. They distinguish anticipated benefits from measurements. No weighted aggregate turns upside into permission to accept financial, scientific or security failure.

The leading opportunity classes are: explicit temporal/economic evidence contracts; a shared baseline frontier; completion-aware execution comparisons; model-uncertainty-informed abstention; cross-engine conformance; useful research/data allocation; and operator-facing explanations that connect a conclusion to its actual evidence. Most components have substantial prior art. Potential differentiation lies in their coherent application to the project's local instruments, data constraints and workflows. Scientific novelty and customer demand remain separate questions.

The strategy review identifies a stronger ordering: first test a minimum decision artifact, then choose among a local workflow, advanced workbench, conformance instrument, thin external integration or no-build. A standard trace/evidence schema has substantial prior art in FIX Orchestra and FINOS CDM. Potential differentiation lies in demonstrated coverage of an unmet local workflow, not a claim that machine-readable financial semantics were invented here. [STR04/05; G6]

The most ambitious defensible hypotheses combine observation-aware uncertainty, complete economic obligations, model challenge and adaptive data/research selection. Their novelty status is generally **established method, application adaptation, or unverified combination**. Useful synthetic existence examples are not new empirical market discoveries. Each candidate has a simpler baseline and a condition that would reject it.

A concrete candidate is G6's **H-STR9**, carried into integrated experiment X19: turn a failed conformance trace into a costed request for the smallest useful permitted observation bundle. Test it against static diagnostics on untouched failure families. Active learning from counterexamples and abstraction refinement supply substantial prior art; real venues do not supply perfect equivalence oracles, cheap resets or simple equality-only state. A useful project contribution would be lower diagnostic cost at maintained correctness and honest abstention under those constraints. This remains a proposed experiment. [STR17–STR19; STR-P05]

## F. Concrete technical and financial proposals

1. **Make evidence meaning executable.** Bind each inferential output to its estimand, comparator, unit, horizon, filtration, bound provenance, censoring and trial family. An unknown assumption should change the allowed claim, not merely appear in a footnote. Keep descriptive results available when inferential assumptions are not justified. [FIN-R01–R02]
2. **Make temporal query intent explicit.** Preserve existing storage while exposing `AsKnown(cutoff)` and `LatestReconstruction(reason)` semantics, including actual decision time and retained version IDs. Missing vintages remain missing. [ENG-P01]
3. **Maintain a decision comparison frontier.** Compare simple rules, constrained optimizers and learned alternatives with the same information, costs and feasible actions. Separate predictive quality, economic utility, tail exposure, turnover and operational cost. [FIN-R03, G4, RL-P04]
4. **Preserve one meaning for money and obligations.** Specify denomination, conversion direction, rounding, ranges, fee assets, reservations, partial fills and terminal liabilities. Paper and funded owners remain separate. [ENG-P02, G3, RL-P01]
5. **Add environment adapters at the research edge.** A learner proposes bounded targets to existing mechanics. Record raw and admitted actions, filter versions and rejections. Evaluate either the correctly logged raw policy-plus-filter composite or the admitted-action distribution; their probability representations must not be mixed. Keep hard risk/authority checks independent. [RL-P01–P02; RL2 exact estimator study]
6. **Require completed-task comparisons for execution.** A cheap incomplete order is not automatically a good schedule. Parent quantity, deadline, costs, residual obligation and capacity assumptions must match. [G3, RL-P05]
7. **Choose one bounded adaptation pilot only if the task needs it.** First measure whether heterogeneous queue contention or collection priorities exist. Compare FIFO/deadline/priority or value-of-information rules, including relevant complementarity and expiry. Add a bandit or sequential model only when measured residual value and data support warrant it. [RL-P03; ROOT02/07; G6/RL2]
8. **Improve explanations and review surfaces.** Show what is implemented, measured, installed and authorized; expose stale/unknown data, incomplete obligations and uncertainty. Evaluate comprehension with actual tasks before claiming usability gains. [ENG-P09, G5]

Each is a research or future implementation proposal within its stated prerequisites. The underlying registers provide effort, alternatives, data/compute, integration, licensing/security, acceptance and stop conditions.

## G. Architecture evolution and migration

The preferred near-term architecture is a small modular system with explicit contracts and optional research adapters. Consolidate semantic definitions and artifact formats; preserve separate authority and deliberately independent oracles. A full rewrite, cluster or new tracking server needs a measured reason.

### Current selected source responsibilities

```mermaid
flowchart TD
  V["Public venue observations"] --> C["Python collectors and adapters"]
  C --> M["SQLite vintages and raw segments"]
  M --> F["Forward and paper research"]
  M --> R["Simulation and portfolio replay"]
  R --> P["Exact paper accounting"]
  F --> E["Research evidence and portable reports"]
  P --> E
  K["Rust exact kernel"] -. "optional arithmetic" .-> R
  O["Protected operator intent"] --> X["Rust executor policy and store"]
  X --> L["Protected funded ledger"]
```

This is a selected source map, not an installed operational observation. Optional arithmetic reuse transfers no custody. Existing documentation distinguishes disarmed, source, installed and qualified states. [ENG-090; STR90]

### Proposed research responsibilities

```mermaid
flowchart TD
  D["Versioned observations and instrument rules"] --> Q["Explicit knowledge-time query"]
  Q --> N["Native research policies"]
  Q --> A["External engine and learning adapters"]
  N --> C["Exact transition and obligation checks"]
  A --> C
  C --> E["Immutable decisions and outcomes"]
  E --> V["Independent scientific evaluation"]
  V --> U["Evidence and uncertainty interface"]
  O["Separately authorized operator intent"] --> X["Protected custody and recovery"]
  X --> L["Authoritative funded state"]
```

The research branch has no implied route to financial authority. A common arithmetic kernel can improve parity while also sharing defects, which is why independent rational/analytical oracles remain valuable. More Rust reuse is justified by a demonstrated correctness or performance problem, not language preference.

Migration is incremental. Inventory active owners and correct stale documentation. Define one representative contract and immutable trace. Implement a thin adapter around an existing seam. Compare state, cash, inventory, fees, rejection reasons and terminal obligations. Run research shadow comparisons. Cut over a subsystem only when the replacement passes the relevant contract, offers a measurable maintenance or capability benefit, and has a reversible fallback. Archive superseded code with its original evidence rather than deleting the ability to reproduce historical work. [ENG-P02–P08]

An external component is allowed to replace a nonessential local research component when that reduces total ownership cost and preserves the required semantics. Conversely, an adapter that needs an invasive fork can be rejected. A future tenfold scale increase would first require measured workloads, clear retention/rights, stable semantic boundaries and named operators; it does not by itself choose a lakehouse or cluster. The product surface should shrink when a portable artifact solves the task more economically. [G2 alternatives; G6 F6/F7]

## H. Experiments and reproducibility

### Executed test families

| Test family | Design | Finding and boundary |
|---|---|---|
| Portfolio estimation/cost | 288 synthetic paths; seven rules; four costs; paired seeds | No universal winner; synthetic covariance and turnover mechanisms only |
| Sequential monitoring | 20,000 null paths per setting; 97 scheduled looks | IID endpoint 4.82% versus unadjusted repeated looks 32.745%; e-process and corrected tests have different power/conservatism; violated-null cases are labeled |
| Calibration shift | 100 streams; residual scale increases threefold | First-50 coverage 41.56% fixed, 62.32% rolling, 77.32% adaptive; adaptive includes 0.3% infinite sets |
| Temporal/lifecycle contract | Five cutoffs, 30 delivery permutations, 240 restart/redelivery cases | Immutable bytes alone do not ensure as-known reads; exact event identity and reconciliation assumptions matter |
| Sequential control | 128 training runs, 256 seed/cost/regime cells, 32 seeds | Fixed Q and estimated-model control can gain under persistence and lose after shift; no market signal or alpha was established |
| Unsupported OPE | Two worlds with identical 10,000-row logs | Opposite unsupported target values are observationally indistinguishable; a zero-weight estimate is not identification |
| Reward/terminal obligations | Exact toy negative fixtures | A finite penalty can lose to sufficient reward; omitting unfinished liability favors doing nothing |
| Forecast/decision utility | 128 synthetic worlds; 1,920 census records; 7,680 evaluation records | Better MSE can produce worse net decisions after the stated synthetic costs; all model/outcome duplication is retained and labeled |
| Execution capacity/completion | 24,576 per-seed rows; 768 scenario/policy rows; 128 capacity rows | Parent-normalized fill cost and completion-adjusted proxy can rank policies differently; thresholds and impact models are illustrative |
| Observation ambiguity | 120 exact finite cases, all traces retained | Identical locally fresh receipts can coexist with different current cash; venue caching/external activity are assumptions, not observed facts |
| Decision value of information | Exact finite cases and 90 cost/horizon sensitivity cells | Entropy can favor irrelevant information; complementary studies can defeat one-step stopping; no actual data ROI or scheduler gain measured |
| Objective-matched control | 32 new behavior datasets; 64 Q fits; 384 exact evaluation cells with 12 policies each | Stable control advantage remains; high-cost estimated finite DP can overreact to fitted drift; exact-value uncertainty covers fitting seeds only |
| Simple change detection | Two preregistered synthetic regimes, 32 paired seeds each | Detector protects in the chosen shift but has 9/32 stationary false alarms and lower stationary reward; known alternative is favorable information |
| Filtered-action evaluation | Exact rational supported/unsupported constructions | Correct raw and admitted estimators both yield target 1.8; mixing action labels yields 2.5; structural price-taking replay is separately conditional |

Root read the first-wave scripts and repeated them in isolated directories. The G1/G2/RL1 substantive results matched, with runtime-only JSON differences where applicable. G3 and G6 result CSVs and JSON also matched byte-for-byte. Root independently recomputed 3,840 G4 positive-threshold policy evaluation records from saved forecasts; the largest arithmetic difference was below `1e-10` bps per step. G5's complete finite model, config, count correction and results were read; it was not independently rerun. Root also read and reran RL2 in an isolated directory: substantive results matched after excluding runtime metadata, and all 162 raw files were byte-identical. These checks corroborate repeatability and accounting, not real-world validity or original financial-paper replication.

![All tested RL cost and persistence cells, with conditional seed uncertainty.](12-rl-regime-figure.png)

![Coverage across a synthetic scale change; interval width and infinite sets remain relevant.](12-calibration-figure.png)

### Next experiments

The first priorities are temporal caller conformance, economic/statistical-bound qualification, a cost/risk baseline frontier, completion-aware venue replay, calibrated forecast-to-decision comparison, and task-based operator understanding. Each must define a baseline, data requirements, target effect, failure conditions, acceptance criteria and stopping rules before evaluation. External-engine or RL trials follow only when those contracts can make the comparison meaningful. `16-experiment-backlog.md`/JSON/CSV consolidates 19 proposed experiments, including ownership, estimated effort, hard failure and stopping conditions. These proposals are separate from the executed synthetic studies above.

## I. Build, adopt, integrate and exclude

Build or preserve project-specific instrument/denomination rules, exact financial state, venue policy, temporal semantics, trial identity and evidence custody. Adopt mathematical vocabulary and established testing patterns. Integrate numerical libraries, trainers and engines as replaceable research components. Preserve the lean runtime when a dependency only serves experiments.

Retire duplicate active semantics after parity and migration evidence, while retaining historical code and independent oracles for reproduction. Defer distributed infrastructure without a measured bottleneck. Exclude learned replacements for accounting, authentication, reconciliation truth and hard authority. A policy may help identify anomalies or rank admissible proposals; it cannot define its own correctness or permissions. [G2, RL1]

## J. Prioritized advancement roadmap

| Phase | Deliverable | Acceptance and stopping decision |
|---|---|---|
| Immediate foundation | Current owner map; one temporal/monetary/statistical decision trace; dated fee rules; claim/backup scope | Approximately 3–10 familiar-maintainer days for a bounded first slice; stop claims that lack necessary evidence |
| Immediate usefulness test | Improve the existing portable report for one repeated owner task; compare plain table/current tool | Approximately 1–2 weeks plus actual task access; stop or shrink if no useful decision improvement |
| Short-term controlled comparisons | Portfolio/forecast/control baseline frontier; task-completion and uncertainty metrics | Approximately 2–4 researcher weeks per chosen branch after data readiness; retain simpler method when gains do not exceed uncertainty and burden |
| Medium-term integration option | One external engine, narrow conformance corpus or optional learning adapter | Approximately 1–2 engineering weeks for an initial adapter; exact semantics and measurable usefulness; stop on invasive maintenance needs |
| Advanced research option | Supported offline learning, uncertainty-aware control or research allocation | Adequate data, identified interventions, independent evaluator and a bounded resource budget; prospective observation time is additional |
| High-risk research / longer future | Interactive worlds, hierarchy, multi-agent control or broader intelligence | Require a distinct scientific/user problem and a funded research case; no assumed delivery calendar or economic payoff |

Effort estimates assume a maintainer familiar with the system and usable inputs. They are planning judgments, not quotations or a committed calendar. Current capacity, data budget and demand were not established. G6 compares explicit scenarios of 8–16 owner hours/month, 40–80 hours/month, a two-person quarter and a dedicated research program. If existing upkeep already exhausts the envelope, reduce scope or adopt an external workflow. Do not execute every backlog branch simply because it appears in the report.

The repository's existing product goal is an autonomous trading agent, with a precommitted review on **8 February 2027**. That source-defined checkpoint and operational scope remain unchanged. This investigation recommends validating the statistical meaning of its evidence gates and treating the observatory fallback as a separately testable usefulness proposition. It proposes alternatives without changing the product files or granting financial authority. [Pinned PRODUCT.md; FIN-R01/R07; G6]

## K. Alternative futures

These are alternatives, not successive maturity levels. The complete G6 matrix assesses feasibility, user, minimum artifact, differentiation, evidence, burden and stop criteria.

| Future | Concrete user/task | Value hypothesis and decisive gate | Resource / opportunity cost |
|---|---|---|---|
| Conservative local decision support | Owner decides whether a paper conclusion warrants another trial or a route comparison is supported | Repeated task accuracy or time saving exceeds upkeep | Lowest incremental burden; preserve existing report before adding UI |
| Advanced scientific workbench | Small team compares rules, optimization, ML/RL and assumptions | Another researcher reproduces and interprets a packet without its author | Medium/high research burden; credible scientific output can be its explicit purpose |
| Venue/data/conformance instrument | Integrator diagnoses financial/timing/lifecycle discrepancies | External maintainer resolves a real case and returns for another | Medium engineering and continuing rule/data refresh; strongest product experiment, still unproved |
| Execution-focused platform | Known operator completes a specified parent obligation | Authenticated outcomes, capacity, calibrated costs and a real operating case | Very high operational burden; research evidence and funded authority remain distinct |
| Broad financial intelligence | User reconciles currency, issuer and instrument exposures | Demonstrated workflow gap versus an existing platform plus spreadsheet | High semantic/data/support burden; narrow exposure explanation first |
| Existing tools plus thin local layer | Owner completes the same workflow with a mature component | Equivalent required semantics with lower lifecycle ownership effort | Migration/validation cost can dominate; allow actual retirement of local components |
| No further platform build | Owner needs an occasional answer or preserved research | No repeated task gain or maintenance exceeds the declared budget | Archive reproducible work, use a report/checklist/existing tools, retain a reopening condition |

F3 is a credible hypothesis when a maintainer repeatedly spends time on integration discrepancies. F2 is defensible as a scientific program even without commercialization. F1 may be the best lifetime outcome for one researcher. F4 is not their inevitable destination. A no-edge trading result supplies no evidence by itself that an observatory has users or sustainable value. [G6 F1–F7]

Lifecycle comparisons should include setup, migration, validation, maintenance, review, support and exit effort. Keep benefits as task accuracy/time/coverage when monetary loss cannot be credibly estimated. The report invents no TAM, willingness to pay, customer interviews, trading return or vendor savings. The actual resource and utility assumptions are inputs to the next decision.

## L. Rejected ideas and lessons from failure

Several attractive shortcuts fail the stated purpose: selecting a favorable seed or backtest; treating all historical price rows as supported action data; inferring realistic fills from a professional engine's name; treating calibration as immediate local protection; treating a signature as complete recovery assurance; relying on a penalty to enforce a hard limit; adopting every modern model family; or allowing an agent to judge the evidence it generated without an independent contract.

Also reject a universal entropy or greedy-VOI objective, an automatic observatory pivot, and the assumption that more user friction makes a decision safer. The HCI source reviewed by G6 reports mixed task-level results and no overall superiority of cognitive forcing over simple explanations in its experiment. Local comprehension must be measured. Preserve rejected and inconclusive options with explicit reopening conditions. [STR01/02/08/09; G6]

Rejection is scoped. A world model may be useful for stress generation while remaining insufficient as market truth. A forecast may be useful for cost or risk even when it supplies no alpha. A framework may offer a good component despite failing the local whole-platform comparison. A negative or inconclusive result can reduce wasted research, but neither proves no effect nor automatically identifies the optimal time to stop. [G1/G2/RL1; ROOT01–ROOT10]

## M. Evidence package and limits

The package preserves original briefs, frozen baselines, reports, source read-depth records, code observations, configurations, trial census, raw synthetic outputs, uncertainty summaries, diagrams, figure sources, verification records and open questions. Long retrieved publication text, runtime environments and credentials are excluded. The code checkout remains unchanged.

The consolidated indexes contain **232 annotated source/code-evidence records with 224 distinct nonempty URLs**, plus 20 separately grouped repository-evidence records, and **78 recommendation assessments**: 53 from the six general reviews and 25 from the two RL reviews. Every recommendation has the requested 17 assessment fields and 16 distinct scoring axes. Original ordinal scales and reviewer wording remain available; the scores are not added into a universal ranking. These counts describe the evidence package, not papers read in full, independent discoveries, profitable strategies or features to implement.

The investigation does not establish profitable trading, actual venue capacity, every legal/data right, an installed operational system, user willingness to pay, or exhaustive coverage of private institutional practice. It does not claim that every cited source was read in full or every framework was installed. Source availability and current-version limitations are documented. A 286-record literature-discovery search is explicitly distinguished from papers actually read. Elicit access and Consensus quota were unavailable; primary literature, official sources, alphaXiv, Undermind, GitHub and technical-documentation tools supplied useful alternatives without changing account plans.

`14-final-questions.md` directly answers all 27 required strategic questions. `17-requirement-coverage.md`/JSON/CSV maps all 13 general and 16 RL deliverables plus those questions. The package README explains navigation and reproduction, while `PACKAGE-MANIFEST.json` identifies every released artifact. Original source/result files remain preserved when the integrated interpretation is refined.
