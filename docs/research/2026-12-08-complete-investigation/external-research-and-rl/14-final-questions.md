# TradingGYM — direct answers to the 27 strategic questions

**Final integrated answers, 8 December 2026.** This companion answers the exact questions in section 15 of the comprehensive brief and incorporates the completed strategy and independent RL reviews. Source IDs resolve through `11-sources.json`; recommendation IDs through `11-opportunities.json`. Measurements are synthetic or scoped code observations unless explicitly identified otherwise.

## 1. What are the most valuable ideas discovered outside the project?

The most useful combination is **decision-focused evaluation, explicit information timing, economically complete accounting, strong simple comparators, and qualified uncertainty**. These ideas reinforce one another. A model comparison becomes useful when both policies see the same information, pursue the same obligation, pay the same costs, and are evaluated against the same feasible alternatives. Exact arithmetic then makes the result reconstructible, while statistical and simulator assumptions determine which conclusions it supports.

Additional valuable ideas are value-of-information budgeting for research; limited formal models that produce concrete counterexamples; runtime assurance that separates a proposed action from independent admission; and task-based assessment of whether a human understands the evidence. All have established prior art. Their careful integration with local venue and denomination semantics is an application opportunity rather than a demonstrated scientific invention. [FIN-R01–R08; ENG-P01–P08; G3-R1–R4; G4-01–G4-06; SAF-R01–R09; ROOT01–ROOT08]

## 2. What important knowledge has the project failed to incorporate?

The largest gap is consistency of meaning across workflows. Some modules already implement temporal vintages, exact liabilities, calibration-related diagnostics, conservative fills and evidence boundaries; other paths use simplified or differently named approximations. Raw prediction percentiles are called conformal, a joint-power helper checks marginal rates, a research confidence bound ignores known label overlap, and separate carry/FX helpers diverge from stronger accounting semantics. These are specific scoped findings; a blanket claim that the project lacks financial or statistical rigor would be inaccurate.

The project also needs stronger empirical knowledge of its own decisions: which data actually improves a fixed task, which more complex model beats a simple baseline after costs, what parent completion means, and whether operators understand uncertainty and authority. Existing code cannot answer these empirical questions merely by containing a relevant class or test. [G1 capability map; G3 sections 2–6; G4 section 2; G5 sections 2–7]

## 3. What established techniques should be adopted?

Adopt explicit as-known temporal query intent; outcome-based calibration and proper scoring where uncertainty is required; dependence-aware paired evaluation; a complete trial-family census; simple allocation/forecast/control baselines; turnover-aware decisions; scenario-based risk analysis; finite-depth and complete-obligation execution comparisons; standard artifact integrity and data-only model formats; and narrow stateful, differential and mutation tests.

Adoption should reuse existing foundations. For example, extend the current vintage store instead of introducing a second temporal database, and retain the independent optimization oracles instead of replacing their disagreement with one shared implementation. External engines, libraries and trainers should enter through optional adapters that have a concrete comparison task. [FIN-R01–R07; ENG-P01–P08; G3-R2–R4; G4-01–G4-06]

## 4. What existing techniques should be replaced, redesigned, or refined?

Refine the statistical labels and assumptions before expanding the models. Rename score-percentile sizing to describe its actual heuristic; build a separate residual-calibration path if the decision needs coverage. Redesign the named joint-power calculation around the simultaneous success event and the appropriate dependent sampling model. Refine the logistic research gate's confidence calculation. Resolve the scoped reciprocal FX convention and retain debt/unfinished quantity in carry closeout.

Unify active financial and lifecycle semantics only after tracing callers and proving parity. A shared definition can remove accidental inconsistency; independent numerical oracles should remain independent. Make model-export conventions explicit, including GRU gates, normalization and clipping. Bind release-manifest parsing, signature verification and retention to the same bytes. Retire a demonstration helper only after its intended role and consumers are understood. [FIN-R01–R05; ENG-P02/P06; G3-R1/R3/R7; G4-01/G4-03; SAF-R03/R04]

## 5. What financial and mathematical models could substantially improve the project?

The best candidates are a matched portfolio frontier using equal weights, inverse volatility, constrained covariance optimization and shrinkage; cost-aware multiperiod control or no-trade regions; scenario/CVaR allocation with explicit joint shocks; hierarchical pooling for sparse cost/risk estimates; state-space or robust change detection for latent conditions; and survival/competing-risk formulations for fill or completion time when the required event data exists.

Each solves a different problem. Black–Litterman needs a defensible prior and view uncertainty. Kelly needs reliable probabilities, financing and ruin constraints. Copulas, extreme-value and distributionally robust models need credible tail/scenario information and sensitivity analysis. An elaborate model on sparse stress observations can produce precise-looking ignorance. The synthetic allocation results support conditional usefulness, including cases where constrained sample covariance reduces risk and cases where equal weights dominate its turnover burden. [FIN001–FIN008; FIN-R03/R05/R06/R09; G3-R4/R6/R8]

## 6. Where could ML and DL provide genuine advantages?

Promising tasks include nonlinear cost/fill estimates, conditional volatility, anomaly ranking, delayed outcome prediction, and a residual correction to an explicit financial model. The first question is whether richer information changes a useful decision; the next is whether a nonlinear or sequential model extracts that information better than the baseline.

The controlled ML study supplies a positive nonlinear case as well as a failure case. Boosting improves prediction when the generator contains nonlinear structure. A fuller linear forecast improves error and ranking but can overtrade; a simple holding rule recovers part of its usefulness. Sequence models deserve testing when sequence order adds information beyond lag summaries. A small frozen foundation model may be a useful auxiliary challenger after its provenance, rights and temporal overlap are checked. No reviewed evidence establishes that a local GRU, transformer or foundation model produces sustainable alpha. [G4 sections 3–4; G4-02/G4-05/G4-07]

## 7. Where would simpler methods outperform or be preferable to AI?

Exact financial conservation, authentication, unit conversion, admission limits and evidence identity should use explicit deterministic logic. For allocation, forecasting and scheduling, equal weights, shrinkage, regularized regression, EWMA, fixed ensembles, cost hysteresis, FIFO/deadline/priority rules and small dynamic programs are necessary comparators. They often require less data, expose failure assumptions and cost less to maintain.

The experiments demonstrate conditional reasons to prefer simplicity, rather than a universal rule. Equal weights succeed in a symmetric portfolio generator. A slower signal wins after specified turnover costs. A fixed holding rule materially improves a richer model. Estimated-model control beats one Q configuration in a stable toy setting, while both deteriorate after a shift. A more complex method earns adoption only through a useful advantage under the project's actual constraints. [G1 E1; G4-E1; RL1 E1]

## 8. What novel research hypotheses emerged from the investigation?

The strongest application hypotheses are: completion-aware evaluation changes execution-policy selection; model disagreement about venue mechanics can identify where collecting more data is most useful; explicit simulator limitations can trigger useful abstention; decision value can improve research scheduling over a transparent priority rule; and independent semantic conformance can make policy comparisons portable across engines. G6's exact examples add complementary studies and expiry to the scheduling hypothesis. RL2 adds a precise test of objective alignment and policy/filter probability representations.

Several mechanisms were demonstrated synthetically, including forecast-versus-utility reversal and incomplete-task cost rankings. Their real-world prevalence and practical benefit remain unmeasured. Proposed hybrid methods combine substantial existing work in control, uncertainty, active learning and verification. The investigation has not established scientific originality. A credible novelty claim would require a sharply stated technical contribution, targeted prior-art review and comparative evidence. [G3-R2/R4/R8; G4-E1; RL1 hybrid hypotheses; ROOT01/02/07/08]

G6's most concrete new-to-project combination is H-STR9/X19: a failed conformance trace requests a small, costed, permitted observation bundle, then diagnostic accuracy and effort are evaluated on untouched fault families. Active query/counterexample learning and abstraction refinement are established predecessors. The useful new result would be demonstrated decision/diagnostic value under real observation limits, without assuming that venues supply perfect answers or cheap resets. [STR17–STR19]

## 9. What opportunities exist at the intersection of different disciplines?

Decision theory and software observability can make a research job's expected decision benefit explicit. Control theory and exact accounting can support bounded adaptation while retaining financial invariants. Measurement science and HCI can distinguish sampling uncertainty, scenario sensitivity and categorical unknowns in the interface. Formal methods and microstructure can turn cancel/fill/restart races into small counterexample traces. Operations research and treasury can model capital tied up by settlement and blocked conversion routes.

These transfers are valuable when they create an observable improvement: fewer incorrect conclusions, a smaller unresolved obligation, a better allocation of research effort, or clearer operator decisions. Biological, neurological or physical analogies need an actual mathematical model and comparator before they become implementation recommendations. [ROOT02/07/08; SAF-R01/R03/R07/R09; G3-R3/R6; RL-P03/P04/P16]

## 10. What existing foundations have unrealized potential?

The temporal vintage store can support an explicit historical-knowledge contract. Exact money, reservations, debt states and scoped authority can underpin reusable research environments. Queue/depth/latency models can support completed-parent execution experiments. Existing forward journals, immutable trial receipts and negative studies can become a stronger prospective evaluation system. The optional research dependency group can host challenger models without expanding the installed application.

The EN/FA interface can help explain unusual local denominations and evidence boundaries. That potential needs comprehension tests. Existing cross-language and numerical oracles are particularly valuable because a single implementation can consistently repeat its own error. The practical opportunity is to connect these foundations through a few well-defined workflows. [ENG capability map; G3 section 2; G4 section 2; SAF section 2; RL1 reconciliation]

## 11. What additional data would provide the highest marginal value?

First acquire or clarify **information timing, revisions, instrument identity and rule history**. Next prioritize actual spreads, displayed sizes, fee assets/tiers, latencies, partial fills, cancel races, complete outcomes and terminal obligations for the chosen task. Point-in-time universe membership and allowed actions matter before expanding the model universe. Matched market/FX/issuer exposure benchmarks help distinguish a new signal from a common exposure.

Longer prospective frozen-policy records and independent stressed periods may be more valuable than more overlapping windows. For product and scheduling decisions, actual task, upkeep, arrival, duration and deadline records can be more useful than another market feed. Rich order-event data is justified by an execution question that candle data cannot identify. News, social, macro and on-chain features should follow a dated-rights/availability audit and paired incremental ablation. This ordering is a decision-based hypothesis, not a measured vendor ranking or purchase recommendation. [G4 section 5; G3 knowledge map; FIN data-value ranking; RL1 data requirements; G6]

## 12. What approaches could improve research credibility and economic realism?

Prespecify the estimand, comparator, units, horizon, feasible actions, costs, selection budget, minimum useful effect and stopping rule. Keep every attempted configuration and failed result. Preserve as-known inputs and label intervals, chronological preprocessing and genuinely untouched confirmation. Evaluate dependent data at the appropriate time/group level; a forecast row, overlapping trade or reused outcome is not automatically an independent observation.

Report complete economic state: cash, inventory, financing, fees, reservations, partial fills and remaining obligations. Show cost/completion and risk/return frontiers instead of one favorable scalar. Separate statistical uncertainty from execution-model sensitivity and unidentifiable premises. Record which framework tests were actually executed and which were documentation screens. The investigation follows these distinctions in its own package, including negative results and a corrected preregistration count. [FIN-R01/R02/R07; G3 experiment; G4 protocol; SAF model revision; 01-method-and-evidence-contract.md]

## 13. What could make the project substantially more reliable and maintainable?

A current ownership map, stable semantic contracts and portable evidence records offer more immediate value than another platform layer. Inventory active paths, retire only proven redundancy, and retain independent oracles. Version data/rules/models, make missingness explicit, and tie claims to their actual build/configuration/environment. Test the specific interleavings and conversions that threaten those contracts.

Use the existing verification and recovery machinery while preserving its limits. Source presence, configured CI, an executed fixture and an installed-host observation support different claims. The owner's documented decision about off-machine backups and second-host restoration remains unchanged; product status should accurately reflect that scope. Maintain an economical incident owner/action table and avoid automatic retries of uncertain external effects. [ENG-P02/P05/P06/P08/P10; SAF-R01–R06]

## 14. What capabilities are unnecessary or counterproductive?

Unbounded model-family accumulation, unrestricted AutoML, a large distributed training/data stack without a measured bottleneck, and duplicated active accounting semantics add burden without demonstrated benefit. An elaborate evidence service is unnecessary if a versioned table and artifact suffice. Repeatedly producing polished research summaries without changing a real decision can itself become waste.

Retain historical artifacts and independent checks even when simplifying. Removing a duplicate active implementation is different from deleting an oracle or the ability to reproduce an old result. A component should be contracted or retired when its marginal use is lower than its maintenance cost and no essential responsibility is lost. [ENG-P06/P07; G4 build/adopt table; SAF section 9]

## 15. What should the project deliberately avoid?

Avoid learned accounting or permission inference, reward penalties as substitutes for hard restrictions, unsupported causal execution claims, generated-market profitability claims, unlimited mid-price fills, erased terminal debt, and automatic promotion based on attractive backtests. Avoid using present public fee/redemption pages as proof of historical or account-specific conditions. Avoid self-approved agent conclusions and holdout recycling.

Also avoid treating every failed trial as proof that an entire method is ineffective. The right outcome is a bounded claim: a method did or did not meet a registered task under specified assumptions. Reconsideration should use new evidence and a new trial identity, preserving the original negative result. [G1/G3/G4/G5/RL1 rejection registers]

## 16. What could differentiate it from established alternatives?

Potential differentiation is the combination of local venue/denomination knowledge, exact obligation accounting, explicit knowledge-time data, reproducible policy comparisons and understandable EN/FA evidence. Existing global frameworks offer substantial execution, modeling and research capabilities. A new platform must solve a repeated problem that those tools or a simple report handle poorly.

A narrow conformance trace or decision comparison may be a better first product than a full dashboard. FIX Orchestra and FINOS CDM already establish prior art for financial semantic/conformance machinery. Differentiation is currently a hypothesis. Neither feature count, reviewer agreement nor local-market complexity establishes demand, willingness to pay or a durable competitive advantage. G6's strongest product experiment is a maintainer resolving a real integration discrepancy and returning for another case. [ENG benchmark matrix; G3 local semantics; G4 data/evaluation proposals; SAF human-study protocol; STR04/05]

## 17. What fundamental assumptions should be reconsidered?

Reconsider that lower forecast error implies higher net value; that more data rows mean more independent evidence; that a token's reference value is accessible wealth; that a canceled order has no fills; that local freshness identifies source freshness; that a simulator's realism in one statistic validates its interventions; and that an advanced algorithm is the best solution to an adaptive problem.

Also reconsider whether one broad platform is the right product, whether every investigation needs a new feature, whether research throughput is useful without decision value, and whether funded execution is a necessary destination. The experiments and source reconciliation give concrete reasons to test these assumptions. [G1/G3/G4/G5/RL1 executed evidence; ROOT01/07/08]

## 18. What would experts from other disciplines do differently?

A measurement scientist would define the quantity and uncertainty model first. An operations researcher would specify constraints, terminal obligations and a strong heuristic before choosing a solver. A control engineer would identify dynamics, delays and fallback limits before learning a controller. A causal researcher would state which interventions the observations identify. A safety engineer would examine interactions, missing feedback and stale claims. A human-factors researcher would observe actual interpretation errors.

A product researcher would ask which recurring decision improves and compare with existing tools or no-build. A software maintainer would reduce active semantic duplication and make ownership explicit. These are disciplinary perspectives applied by the reviewers, not interviews with external experts or claims of professional certification. [ROOT01/02/07/08; ENG report; SAF cross-disciplinary map]

## 19. What could be achieved by redesigning the project from first principles?

A first-principles design would organize around a **decision case**: a named user question, information available at the time, admissible actions, economic obligations, candidate policies, evaluation assumptions and a reviewable result. Storage, models and engines would serve that case through replaceable adapters. Exact transitions and independent evaluation would have clear owners. Financial authority would remain separately governed. The existing script-free portable report is a concrete starting point; its presence removes any presumption that another reporting service is needed.

Much of the existing project can support that design. A full rewrite is not justified by conceptual neatness. Start with one representative case, map it through current modules, and replace only a component whose mismatch or maintenance cost is demonstrated. This preserves knowledge and allows a reversible migration. [ENG-P01–P06; G3-R2; G4-01; RL-P01]

## 20. What is the greatest realistically achievable potential of this project?

Under limited resources, a credible potential is a small, well-maintained environment that helps its owner or a defined user group compare financial decisions, identify invalid assumptions, preserve negative evidence and understand when the answer remains unknown. Success could be useful even if no trading policy clears an economic hurdle.

The realistic ceiling cannot be quantified from the repository alone. Team capacity, rights, actual data quality, user needs and maintenance economics are unresolved. A wider execution or intelligence platform requires additional evidence and resources; neither the codebase's breadth nor synthetic results establishes that destination. [General specialist conclusions; unresolved-question registers]

## 21. What is the most ambitious scientifically defensible direction?

A strong ambitious direction is a research laboratory for **decisions under uncertain market mechanics and information availability**. It would compare policies across explicit plausible dynamics, retain observations that can falsify those dynamics, quantify which conclusions are identified, and use data collection or bounded adaptation to reduce consequential uncertainty. External engines and human review could provide independent challenges.

The scientific contribution would need precise hypotheses: for example, whether an observation-aware abstention rule improves prospective decision quality compared with a fixed conservative rule, or whether a learned collection policy beats an interpretable value-of-information scheduler. Such a program could produce useful negative findings and reusable benchmarks. A general autonomous profit agent is not established by this investigation. [ROOT02/07/08; G3-R4/R8; RL1 hybrid hypotheses]

## 22. What is the best practical direction under realistic resource constraints?

Choose one recurring decision and refine the existing portable comparison using current data and modules. Clarify its clocks, units, costs and obligations; compare one simple rule and one plausible challenger; report uncertainty and unresolved assumptions. Use the artifact to test whether a real user makes a better or faster decision. Keep the existing runtime small. If the owner has only 8–16 hours a month, first measure upkeep; if it consumes that envelope, scope reduction or a maintained external tool may be preferable. Those hours are an illustrative planning scenario, not the user's supplied budget. [G6]

The most economical initial work is semantic and evaluative: resolve a consequential inconsistency, retain complete trial evidence, and expose a decision that current tools handle poorly. A larger product or RL program should follow demonstrated need and a bounded resource case. Current capacity and budget were not supplied, so effort estimates are planning scenarios rather than delivery commitments. [ENG-P01/P02/P05; G4-01/G4-02; SAF-R01/R07]

## 23. What are the most important experiments to conduct next?

Choose one recurring task and test its existing evidence report against a plain table or current tool early. Establish only the correctness prerequisites relevant to that task: for example, one end-to-end as-known dataset/model/policy trace with exact financial transitions. Then select the appropriate scientific branch. A portfolio or forecast task needs a common baseline frontier with actual available data, conservative costs and frozen confirmation. An execution task needs matched parent quantity/deadline, residual obligations and side/size support. A monitoring task needs outcome-aware versus input-only drift comparisons. These are a task-dependent menu, not prerequisites that must all precede the first usefulness test.

Add a narrow external-engine conformance trial or adaptive-control experiment when that selected task demonstrates the corresponding need, has sufficient data support and satisfies its relevant correctness contract. Each proposed experiment in the integrated backlog has a hypothesis, baseline, data requirements, metrics, failure conditions, acceptance criteria and stopping rule. Minimum economically useful effects must be set from the actual task, rather than copied from the synthetic examples. [FIN backlog; ENG section 9; G3 backlog; G4 section 8; SAF backlog; RL experiment register]

## 24. Which opportunities could fundamentally transform the project?

A portable, trustworthy decision record could turn scattered research modules into a reusable evaluation capability. An independently testable local venue/financial semantics layer could support multiple engines or research users. A prospective dataset of decisions, outcomes, errors and uncertainty could support better calibration and model selection. A demonstrated research/data allocator could make investigation effort more valuable.

These transformations depend on different evidence. Semantic portability needs conformance, data products need rights and repeatable collection, prospective learning needs supported outcomes, and product value needs actual users. Combining all four before proving one would increase opportunity cost. [ENG-P03/P05; G3-R1–R4; G4-04/G4-08; RL-P03]

## 25. What should be the long-term scientific, technical, financial and product vision?

Scientifically, pursue claims that can be falsified and decisions whose uncertainty is explicit. Technically, maintain a small core of exact semantics with replaceable research components and preserved independent checks. Financially, compare feasible outcomes after costs, financing, exposure and unfinished obligations, retaining no-action or no-adoption when appropriate. As a product, improve a recurring user's decision with a comprehensible, reproducible artifact.

The repository's autonomous-agent goal remains a documented ambition; this investigation recommends the evidence needed to pursue it responsibly and offers alternatives if that case fails. Its existing 8 February 2027 checkpoint remains unchanged. Broader financial intelligence and narrow execution should each have their own user problem, resource case, data rights, validation and operating responsibility. Research sophistication and permission to commit capital remain separate decisions. [Pinned PRODUCT.md; integrated recommendations; alternative futures; operational boundaries]

## 26. What important questions remain unanswered?

The major unknowns are the actual target user and repeated task; time/compute/data budget; immutable point-in-time data inventory and rights; independent regimes and consumed holdouts; current account-specific venue rules; counterfactual fill/impact identification; installed-host qualification; operational ownership; user comprehension; and whether any candidate clears a meaningful prospective utility threshold.

For RL specifically, identify a real sequential problem with material carryover, sufficient data and an evaluable policy. For product strategy, establish why existing tools or a smaller artifact are insufficient. For finance, separate common exposure from incremental skill and test stressed executable outcomes. These questions are explicit gates, not quantities inferred from the repository. [All specialist residual-question sections]

## 27. What did this investigation itself potentially overlook?

The research used multiple fresh agent contexts, but they share model capabilities and may share systematic biases. Frozen baselines reduce anchoring; reviewer agreement is not independent scientific replication. Root was already familiar with the prior audit. External sources were selected rather than exhaustive, some were abstract or section reads, and some recent documents could not be verified. Source counts measure records, not entire papers read.

No framework throughput bake-off, original financial-paper replication, market alpha study, installed Windows qualification, real venue intervention, customer interview or human usability experiment was conducted in this new investigation. Synthetic generators and finite models isolate mechanisms while omitting real-world interactions. The review may underweight proprietary practice, unavailable local-language evidence, unusual legal/data conditions, private datasets, organizational constraints or a user problem not represented in the checkout. The package preserves these limits, negative evidence and open questions so later work can challenge the conclusions.
