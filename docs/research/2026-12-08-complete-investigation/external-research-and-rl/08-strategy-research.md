# G6 — TradingGYM strategy, product, economics, and innovation review

Status: complete. Written incrementally throughout the review; final integrity checks recorded in the worklog.

Scope: independent target capability model; six coherent product futures plus external adoption and no-build; falsifiable strategic hypotheses; opportunity cost; cross-disciplinary transfer; economic and user validation. No real-money actions, deployment, repository modifications, secret access, or authority changes.

Evidence classes and unresolved claims are explicit. Both original briefs were fully read before the independent baseline was frozen.

## Incremental findings — first reconciliation checkpoint

The immutable baseline is `08-strategy-independent-baseline.md`, SHA256 `7d9e559e73d3f95905cf92074c34eb8657fbd551774b2de00714e8a2e610e5d1`. Both briefs were fully read first. The pinned checkout is `3459570ee606ccaf9a794bd7588503891012242f`; `git status --short` returned no changes.

The repository names one actual intended user: an individual researcher monitoring Wallex and paper results. PRODUCT.md explicitly says there are no customer claims, testimonials, or qualified live-trading results. Its current capability document separates in-source, installed, qualified, and armed states. These are valuable existing foundations, not missing recommendations.

The roadmap's statement that the observatory becomes the product if no edge is demonstrated is an **unvalidated strategic fallback**, not an observed product result. It can be rational as a personal research/learning tool; it does not establish a repeated external user problem, a sustainable maintenance budget, or willingness to pay. The conservative decision is to keep the useful local workflow while running one bounded artifact-level validation, not to infer product-market fit from safeguards.

The existing checkpoint and limit of two active registered trials reduce uncontrolled expansion. Their effectiveness is not measured by this reviewer, and a count limit does not identify which two trials have the greatest decision value. A complementary pair can have value even when each study alone looks worthless. This motivates one exact synthetic counterexample before proposing a value-of-information scheduler.

Early external evidence includes primary texts for scientific entrepreneurship, cognitive-forcing decision support, FIX Orchestra, FINOS CDM and official user-discovery guidance. Important limitation: these support methods or establish prior art, not demand for TradingGYM. OpenBB's current product page and licensing FAQ contain inconsistent signals about a permissive-license announcement versus AGPL text; an adoption decision must read the exact component/version license rather than assume the branding settles it.

**Resolved version check:** GitHub repository ID 323048702 resolves to `openbq-org/OpenBB`; commit `97d575ea360144bafb71e986040f27f9df5d6cef` has an Apache2.0 LICENSE and matching README. The AGPL FAQ is not a reliable description of that pinned code. Third-party dependencies and data rights remain separate. [STR15–STR16]

## Challenge to the emerging synthesis

1. Evidence contracts can reduce semantic mistakes, but they can also make an unused product more expensive. A user must successfully use a concrete evidence packet or conformance case before a generalized platform is justified.
2. No-edge evidence does not imply positive observatory value. Trading effectiveness and research-tool usefulness require separate tests.
3. Value-of-information scores are conditional on the assumed action set, payoffs, prior, likelihood and useful horizon. Root's metareasoning direction is promising, but early automation risks optimizing the owner's unmeasured assumptions. Start with a visible decision model and sensitivity ranges; compare manual/fixed allocation.
4. A matched external-engine comparison can justify adopting an existing tool instead of building a larger native workbench. The comparison should permit wholesale retirement of a nonessential local research component, not only produce a new adapter dependency.
5. Prior art already contains machine-readable financial lifecycle semantics and protocol-conformance rules. Novelty cannot rest on naming an evidence contract or standardizing a trace; it may lie in demonstrated coverage of an underserved local workflow.

## 1. Strategic conclusion

**Continue only a narrow, useful local decision workflow while buying a bounded option on a more ambitious research product. Do not treat the observatory as the automatic commercial successor to an unproved trading strategy.** The most promising expansion hypothesis is a portable local-venue comparison and conformance instrument, but its user value and superiority to existing tools are unmeasured. An advanced decision laboratory is scientifically defensible if it is funded and evaluated as research; it is not yet a demonstrated business.

The ambitious question is not simply which model makes the best backtest. It is: **which financial or research decision remains preferable when the data, execution assumptions, model, and available time are wrong in plausible ways—and what smallest additional observation could change that decision?** A useful answer could help a researcher reject a false strategy, an integrator find a semantic mismatch, or an operator explain why a proposed action is presently unsupported. That is a concrete family of tasks, but it still requires users who repeatedly need it.

This changes the emerging root synthesis in four ways. First, call the financial decision laboratory a leading **research direction**, not an established product advantage. Second, begin with a single artifact and a measured decision task, not a universal evidence schema. Third, let an external tool or a manual method win and actually reduce local ownership. Fourth, a research-priority rule must handle costs, expiring decisions, complementary inputs, model uncertainty and the possibility that no scarce-resource scheduling problem exists.

No customer interview, willingness-to-pay estimate, TAM, local market capacity, lawful eligibility, trading return, or actual project budget was established. The source and recommendation registers separate external methodological evidence, local source observations, exact synthetic results, and proposals.

## 2. What the code and documents change

The independent baseline anticipated that a first useful artifact might be absent. Inspection corrected that assumption. `services/portable_report.py` already produces a self-contained, script-free paper summary, exact inspected values, a digest and prominent paper-only limits. A minimum decision packet should extend that path only if its current content fails a user task. Creating another dashboard would introduce a second ownership burden before showing a problem. [STR90]

The code also distinguishes two different limits: `research_jobs.py` has a capacity-16 durable FIFO worker queue, while `trial_governance.py` separately enforces a two-active-trial research budget. A scheduler optimization must identify which constraint is binding. A queue of homogeneous jobs with no missed deadlines may not benefit from learning. A restriction on scientific trials has selection-bias and evidence-consumption implications that a compute scheduler cannot silently redefine. [STR90]

The paper conversion-route service exposes a useful narrower problem than general autonomous trading: compare direct conversion with two-leg alternatives for a stated amount, mark displayed-size limits, disclose quote age and fees, and submit no order. This does **not** establish actionable savings or customer demand. It does show how an existing bounded decision could anchor a user test: can the owner correctly decide that a comparison is unsupported because capacity or freshness is missing? The report does not propose extending transport or changing authority. [STR90]

| Target capability from frozen baseline | Observed project foundation | Strategic gap, not alleged defect |
|---|---|---|
| Declared user and decision | Individual researcher; paper/observation workflows | Repeated task frequency and benefit unmeasured |
| Clear authority and evidence states | Product/capability stage distinctions | Whether the intended user understands these distinctions in actual tasks |
| Small reusable output | Existing portable paper report and journals | Whether output supports an actionable research choice faster or more correctly |
| Bounded research | Trial registration, retained failures, FIFO jobs | Which uncertainty or resource is currently binding; value of the next trial |
| Replaceable machinery | Modular source and independent oracle patterns documented by G2 | Full workflow replacement economics, including migration and semantic mismatches |
| Sustainable product | Local dependency-light application | Ongoing maintenance hours, external users, support expectations and data-use rights |

G2's preservation and narrow-integration stance is well supported by its selected code reading. Its proposed conformance workbench remains a hypothesis. Root's VOI/metareasoning work supplies strong conceptual tools, but nominal expected-value rankings can conceal invented priors and utility scales. G6 therefore adds a sensitivity-first decision worksheet and a measured contention gate before automated research allocation.

## 3. Alternative futures: coherent choices, not a maturity ladder

All resource judgments below are planning estimates, not measured staffing or quotations. These futures can share reusable artifacts without becoming one combined roadmap.

| Future | Intended user and recurring job | Minimum valuable artifact | Differentiation hypothesis | Decisive evidence and stop rule | Burden / present disposition |
|---|---|---|---|---|---|
| **F1 Local decision support** | Owner decides whether a paper conclusion warrants further investigation, or whether a conversion comparison is supported | One existing report with comparator, units, knowledge cutoff, uncertainty and next decision | Familiar local instruments and explainable constraints, usable in EN/FA | Repeated owner use improves task correctness or saves enough time to exceed upkeep; stop new features if no repeated task | Lowest incremental burden; preserve and refine |
| **F2 Advanced scientific workbench** | Small research team compares rules, optimization, ML/RL and assumptions without silently changing the problem | Reproducible benchmark packet containing a baseline, negative cases, all attempts and an independent evaluator | Credible comparisons under local semantic and data constraints | A second researcher reproduces and correctly interprets the result without maintainer assistance; stop generalization if only the author can use it | Medium/high research burden; stage as optional research infrastructure |
| **F3 Venue/data/conformance instrument** | Connector or research-engine maintainer diagnoses a discrepancy before accepting an integration | A finite rights-cleared synthetic/recorded trace with expected money, timing and lifecycle outcomes | Reusable tests for local venue/denomination gaps that generic frameworks do not cover well | External user resolves a real discrepancy and returns for a second case; stop if demand is only curiosity or trivial schema conversion | Medium engineering and persistent refresh burden; strongest product experiment, not proven winner |
| **F4 Execution-focused platform** | A known operator completes a specified parent obligation with acceptable costs and risks | Read-only post-trade or paper completion/cost comparison for one workload | Locally calibrated completion and cost models, not generic algorithm breadth | Identified workload, authenticated outcomes, usable data, capacity and completed-task benchmark; funded operation requires separate existing gates and authorization | Very high operational burden; defer platform commitment |
| **F5 Broad financial intelligence** | A user repeatedly reconciles currency, issuer, instrument and scenario exposures | One portfolio/instrument exposure explanation with source-specific unknowns | Local denomination and issuer semantics that a broad data terminal misses | Measurable workflow gap versus an existing platform plus spreadsheet; stop broad data ingestion if no recurring decision changes | High semantic, data and support burden; narrow prototype only after user problem |
| **F6 Existing tools plus a thin local layer** | Same owner/researcher completes work using established engine/data tooling | Reproduce one representative workflow with a small local adapter and exported evidence | Local layer carries only semantics the substitute cannot represent | Equal relevant correctness and lower total ownership effort; reject adoption if invasive forks, rights or unreconciled semantics dominate | Moderate migration, potentially lower long-run burden; must be allowed to win |
| **F7 No further platform build** | Owner needs an answer, a learning record, or occasional analysis rather than a maintained product | Archived reproducible research, a plain report, existing tools and a manual checklist | No differentiation needed | No material repeated workflow benefit, or maintenance exceeds the declared budget; resume only on a demonstrated unmet task | Rational baseline, not project failure |

F3 is most credible when the customer is a maintainer who repeatedly pays integration costs in time, not an unspecified trader attracted by returns. F2 is strongest when scientific output and reproducibility are valuable independent of commercialization. F1 may remain the best lifetime outcome for one researcher. F4 is not the inevitable end-state of any of them. F5 needs a different research and data-maintenance business case.

**What would make the observatory paperwork?** Users never consult it before a decision; reports repeat information already visible elsewhere; provenance is complete but the decisive assumption remains unknown; negative findings do not terminate work; or the artifact requires its author to explain every interpretation. In those cases, keep only the parts required for reproducibility and reduce the product surface. A large evidence archive can be a valuable research record without justifying a continuously maintained application.

## 4. Economics and resource allocation

### 4.1 Value model

For a defined workflow, compare the baseline and proposed process on the same decisions. The relevant benefit is reduced decision loss or time saved, minus acquisition, integration, refresh, support, review and migration cost. If the loss cannot be credibly monetized, retain a vector of outcomes: task correctness, time, false confidence, coverage, recurring operator hours and direct expenditure. Do not manufacture a monetary ROI by assigning arbitrary prices to avoided incidents.

For a development option, a useful accounting identity is:

`lifecycle effort = setup + migration + validation + months × (maintenance + review + support) + exit effort`.

For financial research, add data cost and compute charges, but do not treat capital return as known. For an external product, add actual acquisition, onboarding and support costs only when observed. Sunk code does not disappear from future maintenance and does not count as a reason to expand it.

As a purely illustrative calculation, 80 setup hours plus 6 monthly hours costs 116 hours over six months; a substitute requiring 24 setup hours plus 2 monthly hours costs 36 hours. The 80-hour difference is an assumption-driven break-even exercise, **not an estimate that any named framework saves 80 hours**. If the substitute cannot preserve required semantics, it is ineligible regardless of that arithmetic. A native system can win the same comparison.

### 4.2 Explicit resource scenarios

| Hypothetical available envelope | Reasonable allocation option | What it could support | What must stop or wait |
|---|---|---|---|
| **8–16 owner hours/month** | First measure current observation/maintenance cost; use remaining time on one report/task improvement | Local decision support and preserved frozen research | New framework/runtime, generalized platform, model search and broad data acquisition |
| **40–80 hours/month** | A bounded four-to-eight-week option: workflow measurement, one artifact, one comparison and review | One product/usefulness test or narrow external-tool comparison | Running several futures in parallel; service-level promises |
| **Two familiar engineers/researchers for one quarter** | After selecting a user problem, divide semantics/fixtures from independent evaluator/user tasks; reserve explicit maintenance capacity | A small conformance corpus or reproducible workbench pilot | A full multi-venue execution business or universal financial terminal |
| **Dedicated funded program** | Requires named research owner, engineering owner, operator/support capacity, data budget and explicit nonfinancial objectives | Longer-horizon robust-decision and adaptive research studies | No inference that staffing alone satisfies execution, demand, data-rights or safety prerequisites |

These are mutually informative scenarios, not a recommendation to hire. If current upkeep already consumes an envelope, the correct response is scope reduction, external adoption, or deliberate pause. For each research option, choose a budget cap before work, an evidence milestone, an expiry date and the next-best use of those same hours. Maintenance reserve is an owner choice to measure, not an arbitrary percentage claimed optimal.

### 4.3 Research options and the no-build threshold

The next tranche should purchase information about one consequential uncertainty. A trial that can only decorate an already-fixed decision has low immediate decision value, though it may have explicitly budgeted scientific or educational value. A project may choose to study something intellectually interesting, but should name that utility honestly.

Stop a branch if its minimum artifact fails to improve a declared repeated task, a suitable existing tool wins the same task at lower ownership cost, required data/rights cannot be obtained within budget, or the only continuation argument is sunk work. Preserve its code/evidence and a precise reopening condition. Camuffo and colleagues' larger experiment is useful here because the original simple more-pivots story did not survive unchanged; termination and focused changes matter. This does not transfer their estimated business outcomes to TradingGYM. [STR01]

## 5. Additional data: decide what uncertainty it resolves

| Candidate evidence | Decision it might change | Minimal comparison | Why it may have little value |
|---|---|---|---|
| Historical fee/catalogue/borrow terms with availability times | Whether apparent net advantage survives actual rules | Replay identical actions with current assumptions versus known historical terms | Incomplete rights, no matching period, or a result already decisively negative |
| Depth, trades, receipt/latency and completion outcomes | Whether a stated size/deadline is feasible and which execution comparison is meaningful | Match side, size, horizon and parent completion; use conservative bounds for unknowns | More depth does not supply queue position, counterfactual impact or actual fill receipts |
| Publication/revision histories | Whether information was available when the decision was made | As-known versus reconstruction comparison on the same decision | A richer current series cannot reconstruct missing vintages |
| Operator task and maintenance logs | Whether the tool saves work and which bottleneck warrants optimization | Same task with current workflow, minimum packet and external alternative | Self-reported preference can disagree with performance; logging itself costs attention |
| Funding/open interest/global basis | Whether non-price information changes a particular local action | Freeze simple rule/linear baseline, equal data/costs, held-out decision utility | Global signal does not establish local tradability or incremental value |
| Broader issuer/macro/news feeds | Whether an exposure or scenario conclusion changes | One named question with explicit data deletion and source-ablation tests | More text may enlarge uncertainty and review workload without changing any choice |

This is a **conditional order**, not a purchased data list. For credibility repairs, fee/vintage/completion evidence can dominate another predictive feature. For product selection, actual task/maintenance observations can dominate another market feed. Complementary bundles should be explicit: depth without timing, or economic quotes without denomination/rules, may each be insufficient. Never estimate value only on the same selected trials used to justify the purchase. [STR90–STR91; G2/G3 scoped findings]

## 6. Executed experiment: what information and greedy scores miss

The preregistration, exact standard-library implementation, all outputs and code hashes are preserved in `08-strategy-experiment-*`. No market data or project code was imported. All probabilities, utilities and perfect sensors were deliberately constructed before running. Root independently read the design/code, checked the arithmetic, and reran an isolated copy; the three CSV files and result JSON matched byte-for-byte (`10-root-strategy-reproduction.json`).

| Constructed test | Result | Permitted conclusion |
|---|---|---|
| Relevant binary evidence versus irrelevant 16-state stream at prior 0.4 | Relevant stream: 0.971 bits and +1.4 net utility; irrelevant stream: 4 bits and −0.2 | Total-state entropy is not a universal decision-value objective |
| Two fair bits jointly determine the favorable state by XOR | Each study alone has net EVSI −0.2; greedy stops at value 0.5. Pair costs 0.4, reaches terminal value 1.6 and adds 1.1 | One-step net-EVSI stopping can miss complementary evidence |
| Fixed six-prior, five-cost, three-horizon grid | 90 complete cells: 24 buy, 66 stop; zero useful horizon never has positive value | Useful horizon and cost can change the purchase decision |

These are existence examples, not measured frequencies or an estimate of actual acquisition benefit. They do not prove that the local data streams are complementary, that an RL scheduler helps, or that greedy selection is generally bad. Adaptive-submodularity theory explicitly concerns structural conditions for greedy guarantees; the local acquisition problem has not been shown to satisfy them. [STR08–STR09, STR91]

Practical consequence: begin with a transparent worksheet describing action, plausible loss, decision deadline, evidence cost, confidence in the evidence model and at most a few justified input bundles. Use ranges where probabilities are unsupported. Compare to a fixed/expert queue. A learned allocator is a later experiment only after a repeated scarcity problem and usable outcomes exist.

## 7. Cross-disciplinary transfer, including deliberate rejection

This is a screened transfer map, not a claim that every discipline received a full literature review. Depth differs and is recorded in the source register.

| Discipline | Concrete transferable question or method | Bounded disposition and falsification |
|---|---|---|
| **Operations research** | Allocate scarce attention/compute among tasks with deadlines, dependencies and costs | Adopt small scheduling/knapsack or enumeration baselines; learn only if observed queue contention leaves measurable residual loss |
| **Decision theory and experimental design** | Value evidence by changes to feasible actions; include study bundles and expiry | Adopt transparent calculation/sensitivity; reject precise VOI rankings based on invented utility/prior data [STR08–STR09, STR91; ROOT02/07] |
| **Robust decision making** | Identify futures in which a proposal fails; choose actions with explicit acceptable-loss/regret ranges | Adapt scenario stress tests; reject scenario win-rate as a calibrated probability or proof of coverage [STR06–STR07] |
| **Causal measurement** | Did the interface or process change task outcomes, separate from user skill and task difficulty? | Counterbalance paired tasks, randomize interface order when feasible, keep untouched evaluation tasks; no causal claim from before/after enthusiasm [STR01–STR02] |
| **Human-computer interaction** | Can a user reject an attractive but unsupported conclusion and understand what evidence is missing? | Test outcome accuracy and false confidence; selective prompts may help but universal friction can harm adoption [STR02–STR03] |
| **Information retrieval** | Which sources reduce time to a correct, traceable decision? | Adapt source selection/citation navigation and information-foraging task measures; reject citation volume as value [STR12] |
| **Telecommunications** | Preserve message identity, timing, ordering and useful information under limited bandwidth | Transfer explicit channel/error budgets and freshness accounting; entropy/compression is not financial utility [STR09] |
| **Cybernetics** | Does the controller's modeled action/fallback set cover the disturbances it claims to handle? | Use scope reduction and explicit abstention; reject requisite-variety slogans as a reason for more autonomous complexity [STR10] |
| **Systems biology** | Which efficiency improvements create fragility to off-design conditions? | Borrow perturbation/robustness thinking; reject biological-network optimizers without task-specific advantage [STR11] |
| **Neuroscience** | What opportunity cost arises from time spent computing or seeking information? | Ordinary average-reward/decision models suffice; reject literal dopamine-based trader or scheduler architecture [STR14] |
| **Game theory** | Would counterparties respond differently to the proposed policy, invalidating passive replay? | Screen opponent-response and adversarial sensitivities; defer equilibrium claims without observed interactions/payoffs. Game-theoretic empirical review not performed |
| **Complex adaptive systems** | Could interacting agents and feedback change impact or stability? | Agent-based simulation can generate stress hypotheses; synthetic populations are not calibrated market truth [STR13] |
| **Statistical physics** | Can scaling/criticality ideas beat ordinary volatility, change-point and tail-risk baselines on a declared task? | Defer; no local scaling law established. Reject universal phase-transition labels as regime truth. Dedicated literature review not performed |
| **Control theory** | Does the action affect future constraints, inventory or backlog? | Benchmark DP/MPC and deterministic feedback before RL; detailed derivations belong to RL tracks, not a biological analogy |
| **Safety-critical and reliability engineering** | What claim fails under a concrete disturbance, and what independent observation detects it? | Preserve existing independent gates; use finite fault scenarios proportionately. Conformance success cannot authorize real capital [G5; STR90] |
| **Distributed consensus** | Is there genuinely distributed authority requiring consensus? | Defer new consensus machinery for a local owner; message identity/reconciliation are relevant without inventing a blockchain |

The most useful combination is mundane enough to be credible: decision theory chooses what evidence matters; OR limits resource expenditure; robust analysis challenges the model; HCI checks whether the person actually uses the result correctly; conformance tests keep tool substitution honest. Novelty, if any, must come from a demonstrated new result or previously unmet workflow, not a list of disciplines.

## 8. Prioritized innovation and prior-art map

The literature search found substantial prior art for the attractive concepts. No scientifically original algorithm or patent-level novelty is established by this investigation. The opportunity is to test useful combinations and local coverage that prior art does not automatically supply.

| Priority | Candidate idea | Prior art and novelty judgment | What would constitute a useful new result |
|---|---|---|---|
| 1 | A decision packet exposes comparator, unknowns, expiry and what would change the conclusion | Existing local report; HCI/discovery methods [STR02–STR03, STR90]. Adaptation | Users make fewer important misclassifications or finish a repeated task with less effort |
| 1 | Local denomination/lifecycle conformance cases portable between tools | FIX Orchestra/CDM, G2 fixtures [STR04–STR05]. Established technique, local coverage hypothesis | A reproducible discrepancy that matters to another maintainer, resolved with less work |
| 1 | Data acquisition includes useful horizon and explicit bundles | VOI, adaptive optimization, root metareasoning [STR08–STR09, STR91]. Established principles | Real decisions improve after all acquisition/maintenance cost; not just more information |
| 1 | A research branch records the best alternative use of its budget | Experiment-based business decisions and existing trial governance [STR01, STR90]. Refinement | Actual termination/reallocation prevents further low-value work without losing essential evidence |
| 2 | Evidence gaps directly identify minimum diagnostic observation bundles | Active learning from counterexamples and abstraction refinement are established [STR17–STR18]; local combination untested | H-STR9 beats fixed diagnostics on untouched failure families while preserving independent truth and allowed read-only scope |
| 2 | Robust decision output shows failure regions, not a universal model winner | RDM and constrained decision methods [STR06–STR07]. Adaptation | A user correctly changes a consequential decision or requests decisive evidence under model uncertainty |
| 2 | Selective interface friction targets unsupported claims | Cognitive forcing and user-task evaluation [STR02]. Prior art, transfer uncertain | Objective error reduction without unacceptable burden; benefit survives unseen tasks and language needs |
| 2 | Replace a complete nonessential workflow rather than accumulate adapter layers | Existing data/engine tools [STR16; G2]. Conventional but strategically important | Equal mandatory semantics and lower measured ownership cost, with actual code retirement possible |
| 3 | Broad autonomous research/financial intelligence | Extensive existing frameworks and root/RL literature | Requires a specific unmet task, credible data and evaluation; model breadth alone is not differentiation |

The closest new-to-project hypothesis is H-STR9: a failed conformance trace becomes a **costed request for a minimal missing evidence bundle**, then the diagnostic result is tested on a separate failure family. This links conformance, active measurement, decision value and human diagnosis. Prior-art search found Angluin's query/counterexample learning and Aarts et al.'s counterexample-guided abstraction refinement, so the general idea is not new. Their formal assumptions also matter: a real venue does not provide a perfect equivalence oracle or cheap reset, and arithmetic financial state exceeds the restricted equality-only setting described in the latter source. The project-specific combined advantage remains falsifiable, not established. [STR17–STR18]

A recent process-mining paper also challenges the notion that a conformance interface is self-evidently useful: its primary abstract organizes visualization tasks by their analytical purpose. G6 inspected its abstract/metadata rather than the whole study; its relevance is to specify the actual diagnosis task, not to claim finance validation or a measured UI benefit. [STR19]

## 9. Falsifiable next studies

`08-strategy-hypotheses.json` contains nine complete records with baseline, method, data, metrics, acceptance, failure, stopping rule, prior art and recommendation mapping. These are **proposals**, not completed user studies. Numeric pilot thresholds are design targets to fix before outcomes, not empirical effects or universal safety criteria.

| Study | Baseline and question | Main acceptance / rejection decision |
|---|---|---|
| H-STR1 | Existing report versus minimal decision packet | Target meaningful task-time or accuracy improvement on untouched tasks; no observed critical misconception; small pilot does not certify safety |
| H-STR2 | Existing maintainer tests/docs versus portable local trace pack | Mandatory semantics agree or reject visibly; independent user resolves a real discrepancy and returns for a second case |
| H-STR3 | No data, expert choice and single feeds versus decision-based bundle | Net decision benefit remains positive across justified cost/prior sensitivity; stop when only forecast accuracy changes |
| H-STR4 | Existing research choices versus budget/expiry branch review | Actual reallocation follows evidence within cap; stop scheduler engineering when no measured contention exists |
| H-STR5 | Nominal ranking and simple conservative bounds versus failure regions | Better declared decision loss/understanding after compute/review cost; reject if scenario construction creates the gain |
| H-STR6 | Current UI and explanation-only versus selective judgment prompt | Fewer important errors without unacceptable time/burden; retain unaided/no-advice comparator |
| H-STR7 | Native and notebook workflow versus one pinned existing tool | All mandatory semantics pass and total ownership effort improves sufficiently; stop invasive glue/fork work |
| H-STR8 | Minimal maintenance/no-build versus observatory/product continuation | Repeated actual task value or explicitly funded scientific purpose justifies ongoing cost |
| H-STR9 | Static diagnostics/all-data inspection versus counterexample-directed bundles | Lower diagnostic cost at equal correctness on untouched fault families; no fabricated oracle or live action |

User discovery should begin with the owner already identified by PRODUCT.md. A small external diagnostic pilot, if later authorized, should recruit people who actually maintain connectors/research engines, observe their current workflow, and test the artifact without author coaching. Ask for the next real case or a defined pilot commitment rather than relying on praise. A few useful sessions support a next small tranche; they do not establish willingness to pay, retention, support economics or market size. No contacts or messages were sent during this review.

## 10. Conservative and ambitious roadmaps

### Conservative: one useful local workflow

**First bounded option, roughly 12–32 familiar-maintainer hours:** preserve current collection, evidence and authority constraints; select a repeated decision; record current time/error/maintenance burden; produce a task protocol and only the report changes necessary to test it. Existing scientifically material defects identified by specialist reviews remain correctness priorities when they affect that selected workflow; product validation is not a reason to postpone necessary safeguards.

**Next option, contingent on usefulness:** choose either one external-tool comparator or one conformance corpus, not both by default. Keep the existing trial governance intact and record all experiments. Estimate recurring ownership, not only installation success. The result can be keep-native, integrate-thinly, replace-one-component, or no further build. Prefer explicit output files over a new service when they solve the task.

**At the existing project checkpoint and the new option deadline:** separately assess trading evidence, user value, and research purpose. G6 does not change the existing checkpoint or authorize execution. A failed trading case can still justify local research; a failed usefulness case should reduce product work. Do not endlessly pivot from autonomous trading to observatory to terminal merely to keep every module active.

### Ambitious: a scientifically useful decision laboratory

**Stage A — credible problem and corpus.** Under an explicitly funded team scenario, validate the user problem, define one finite local semantic contract, establish reproducible data rights/provenance, and demonstrate independent use. Target a small set of informative failure cases, not exhaustive venue coverage.

**Stage B — comparative research.** Add a small shared baseline frontier and one external integration. Join statistical, portfolio, ML/RL and execution evaluations only where they answer the same declared decision. A new model must beat simpler alternatives after costs, uncertainty, maintainability and evaluation effort. Independent oracles stay independent.

**Stage C — evidence-guided experimentation.** Explore robust failure regions and H-STR9. Measure whether targeted observations improve decisions under model error. A scheduler may first rank options transparently; bandits/DP/RL enter only after repeated task scarcity, delayed consequences and supportable evaluation are established. Preserve representative falsification/evaluation effort to avoid optimizing only within the model's favorite region.

**Stage D — sustainable product or scientific infrastructure.** Productize only the validated recurring workflow, with a named refresh/support owner and verified use-specific rights. Alternatively, release a finite research corpus and findings rather than operate a service. An execution-focused program remains a separate decision requiring its own workload, economics, venue qualification, recovery and authority evidence.

This ambitious route can produce meaningful scientific contributions even if no profitable strategy emerges: empirical findings about which local assumptions change method rankings, reproducible counterexamples, conformance gaps and evidence-selection policies. Those claims must survive external replication and task-relevant comparison. They do not require a universal trading agent.

## 11. Build, adopt, unify and retire decisions

| Disposition | What deserves it | Condition |
|---|---|---|
| **Preserve** | Exact local semantics, separate authority, temporal evidence, useful reports and independent checks | Source observations do not imply every runtime path is qualified |
| **Refine** | Decision packet, selected uncertainty labels and workflow explanations | A real task or scientific-validity gap justifies the change |
| **Unify** | Duplicate research identity/branch metadata and semantic definitions | Preserve deliberately independent oracles, paper/funded ownership and historical reproduction |
| **Adopt / adapt** | Established decision analysis, conformance vocabulary and task-based HCI methods | Use proportionate parts; avoid importing entire institutional stacks |
| **Extend** | A narrow reusable local trace corpus or diagnostic request | First external/owner use demonstrated; rights and scope explicit |
| **Benchmark** | One complete external-tool workflow against native and simple manual alternatives | Identical mandatory information, meanings and expected outputs |
| **Replace** | Nonessential custom commodity component | Measured net ownership advantage with semantic parity and reversible migration |
| **Retire** | Active runtime reachability of losing/unused duplicated components | Dependency evidence and archived reproduction path retained |
| **Defer** | Broad intelligence, generalized robust lab, learned scheduler, execution platform | Named user/workload, data, evaluation and owner capacity missing |
| **Reject now** | Automatic observatory-market assumption, scope justified by sunk work, algorithm-count competition, literal neuroscience trading model, uncalibrated universal market criticality | Reopen only on new task-specific evidence; no blanket claim the fields are useless |

Eight significant recommendation records, each with all 17 required assessment fields and 16 ordinal axes, are in `08-strategy-recommendations.json`. Economic value is explicitly **UNVERIFIED** for every record. The scores are judgments about scoped opportunities and burdens; they are not summed. Any hard authority, financial-correctness, scientific-validity or data-use failure makes the corresponding option ineligible regardless of upside.

## 12. Curated knowledge map and selected bibliography

| Resource | Learn for this project | Exercise with a stopping point |
|---|---|---|
| Camuffo et al. 2024 [STR01] | Hypotheses, termination and focused changes | Write one branch's falsifying result before funding another tranche |
| Buçinca et al. 2021 [STR02] | Why explanations, preference and correct decisions differ | Compare current packet and one prompt on wrong-advice tasks |
| GOV.UK discovery [STR03] | Separate user problem from solution | Describe the owner task without naming a dashboard, model or architecture |
| FIX Orchestra and FINOS CDM [STR04–STR05] | Existing financial/protocol semantics and interoperability | Map five local meanings and identify what existing standards cannot express cheaply |
| Lempert 2019 / RAND 2003 [STR06–STR07] | Decision vulnerability under deep uncertainty | Build one small failure-region table; do not attach invented scenario probabilities |
| Golovin–Krause 2011 [STR08] | Conditions behind greedy acquisition guarantees | Explain why the G6 complement example lies outside a diminishing-returns intuition |
| Angluin 1987 / Aarts et al. 2012 [STR17–STR18] | Learning from queries/counterexamples and limits of abstractions | List which oracle/reset/arithmetic assumptions a local venue cannot supply |
| Pinned OpenBB README/LICENSE [STR16] | An existing data-workflow alternative and version-specific identity | Reproduce one noncustodial query workflow before designing a new data layer |

Selected primary links (the JSON register carries the full authors, dates, read depth, limitations and conflicts):

- [Camuffo et al., large-scale replication and extension](https://doi.org/10.1002/smj.3580).
- [Buçinca, Malaya and Gajos, To Trust or to Think](https://arxiv.org/abs/2102.09692).
- [GOV.UK, How the discovery phase works](https://www.gov.uk/service-manual/agile-delivery/how-the-discovery-phase-works).
- [FIX Orchestra](https://fixtrading.org/standards/orchestra/) and [FINOS CDM overview](https://cdm.finos.org/docs/next/cdm-overview/).
- [Lempert, Robust Decision Making](https://doi.org/10.1007/978-3-030-05252-2_2).
- [Golovin and Krause, Adaptive Submodularity](https://doi.org/10.1613/JAIR.3278).
- [OpenBB pinned source and license](https://github.com/openbq-org/OpenBB/tree/97d575ea360144bafb71e986040f27f9df5d6cef).
- [Angluin, Learning regular sets from queries and counterexamples](https://doi.org/10.1016/0890-5401(87)90052-6).
- [Aarts et al., Automata learning through counterexample-guided abstraction refinement](https://sws.cs.ru.nl/publications/papers/fvaan/CEGAR12/).
- [Rehse et al., A task taxonomy for conformance checking](https://doi.org/10.1016/j.is.2025.102605).

## 13. Evidence limits, disagreements and recoverability

The frozen baseline precedes repository/peer reading and remains unchanged. Later source inspection changed the initial plan: the minimum report, bounded queue and trial governance already exist; the right proposal is task-specific refinement. The root synthesis and G2 report were read after freezing; their methodological direction is largely credible, while product/differentiation claims remain conditional. G6 did not audit every specialist's source or repeat every experiment.

The external search is substantial but selected. Full primary-text reading was concentrated on entrepreneurship/HCI findings, pinned OpenBB files, and local workflow source; several cross-disciplinary foundations were screened at abstract/excerpt level. Statistical physics and game-theoretic empirical applications were explicitly screened, not reviewed exhaustively. Private institutional practice, competitors' actual support burden, local user demand, use-specific legal permissions, actual market capacity and future venue/API changes remain unknown.

Raw tool retrievals are retained for interruption recovery but contain substantial third-party text and should not be included in the delivered report bundle. Deliver the original concise reports, source annotations, recommendations, proposed studies, preregistration, code and exact results. No credentials were accessed or exposed, no external messages were sent, no service was deployed, no order or funding action occurred, and the main repository was not modified.

### Owned artifact index

- `08-strategy-independent-baseline.md` and `.sha256`: immutable outside-in model.
- `08-strategy-research.md`: strategic synthesis, alternatives, economics, prior art and roadmaps.
- `08-strategy-worklog.md`: incremental recovery record.
- `08-strategy-sources.json`: annotated primary/local/experiment evidence.
- `08-strategy-recommendations.json` and `.md`: eight complete 17-field / 16-axis assessments in machine-readable and human-readable forms.
- `08-strategy-hypotheses.json`: nine fully specified proposed studies.
- `08-strategy-experiment-preregistration.md`, `08-strategy-experiment.py`, result JSON and three CSVs: exact non-funded calculation and every result.
- Root's separate `10-root-strategy-reproduction.json`: independent review/rerun corroboration, not an independent market replication.
- `08-strategy-integrity.json`: baseline, source-reference and assessment-schema verification.
