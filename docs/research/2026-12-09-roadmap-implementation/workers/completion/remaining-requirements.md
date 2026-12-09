# TradingGYM remaining-work review

Review date: 9 December 2026 (Asia/Tehran). Source observed: audit branch `455ad4f84d5a47fc77138e5ecb432946f76b15a2`, stacked on roadmap branch `ce898683bb47588738cfdf31ad31dddbf11c030b`.

## Finding

The supplied progress review identifies a concrete next software acceptance criterion: a reproducible **paper** workflow from evidence plus a declared task mandate through proposals, portfolio choice, independent risk admission, simulated execution, reconciliation and attribution, without bypassing existing controls. The repository has most of those pieces. The current gap is a recoverable, publicly callable composition tying evidence and mandate identity to the canonical simulated financial path. The current thesis tick alone does not close that gap.

This review does not certify every source file. It reads the complete original roadmap, current progress tracker, all 133 recommendation and 28 capability remaining-work clauses, the supplied progress review, architecture decisions, and the specific integration modules listed below. No remote or repository changes were made by this reviewer.

## Exact reusable integration components

| Component | Existing path | Scope and integration consequence |
|---|---|---|
| Immutable source observations, time/rights resolution | `gym-core/src/gym/services/research_protocol.py` | Reuse the native evidence journal. Resolve actual receipt and consumption rights before a new decision. An arbitrary hash is not source verification. |
| Owner, mandate, purpose, evidence and eight clocks | `gym-core/src/gym/domain/decision_contracts.py` | `DecisionContext` already binds owner/mandate/account/instrument, evidence hashes, financial sequence/hash and `DecisionTiming`. Its current production consumers are forecast/target paths, not a complete documentary-to-OMS paper workflow. |
| Directional/target proposals | `gym-core/src/gym/domain/forecasts/proposals.py` | `DirectionalForecast` and `TargetExposure` accept typed contexts. Do not equate documentary DCF values with calibrated returns or substitute the separate `ThesisForecast` semantics. |
| Target normalization and planning | `gym-core/src/gym/domain/target_portfolio_planner.py`, `domain/target_portfolio.py`, `services/trading/reference_target_inputs.py` | Existing target solver and timed forecast/market vintages are available. No new optimizer is necessary to demonstrate the first integrated paper case. |
| Feasibility and exact allocation | `gym-core/src/gym/domain/execution/feasibility.py`, `domain/accounting/capital.py`, `services/trading/capital_arbiter.py` | Reuse denomination-aware feasibility and scoped capital leases. Capital requests cannot cross account/venue/asset boundaries. |
| Canonical simulated financial effects | `gym-core/src/gym/services/trading/workflow_oms.py`, `adapters/persistence/financial_store.py` | OMS handles admission, send-state observations, fills, settlement, holds and immutable breach evidence. FinancialStore enforces optimistic sequence checks, idempotency, exact postings and reconciliation freezes. No second balance store. |
| Independent deterministic risk | `gym-core/src/gym/domain/spot_risk.py` | `SpotGrossRiskPolicy` checks supported spot scenarios and outstanding orders. Existing admission must receive the policy; a precomputed allowed Boolean cannot replace transactional enforcement. |
| Full existing financial integration | `gym-core/src/gym/services/trading/reference_v2.py` | Composes target planning, feasibility, risk, capital leases, OMS fill/settlement, lots, attribution and account projection. Scope is BACKTEST/wallex/reference-spot-v2 with bar-open simulation. Reuse its native modules or intentionally extend its interface; do not silently relabel it as general multi-asset paper support. |
| Read-only reconciliation/projection | `gym-core/src/gym/services/trading/account_twin.py`, `domain/accounting/valuation.py` | Rebuild from verified canonical journal; retain marks, source refs, lot identity and per-commodity conservation. |
| Research run persistence/recovery | `gym-core/src/gym/services/experiment_registry.py`, `services/investigation_checkpoint.py` | Use existing immutable research history for input/output lineage, while FinancialStore remains the sole financial state. Recovery records must not authorize retransmission or mint opening funds on retry. |
| Periodic thesis reevaluation | `gym-core/src/gym/services/thesis_lifecycle.py` | The new bounded tick is invocation-based. It does not install a daemon, authenticate a reviewer or deliver notifications. |

Evidence of the missing composition: repository searches for `DecisionContext`, `mandate_id`, `evaluate_thesis`, `WorkflowOMS` show separate paths. `tests/test_offline_workflow_composition.py` integrates fake venue facts, a manual probe budget, review and conversion diagnostics, but does not exercise evidence/mandate through portfolio and canonical OMS. `tests/test_portfolio_workflow.py` covers portfolio replay and deterministic checkpoint resume; `tests/test_workflow_oms.py` covers late-fill/UNKNOWN/settlement recovery. These existing tests should be reused as constraints, not counted as proof of the new composition.

## Finite immediate completion queue

| Item | Required result | Acceptance evidence | Dependency |
|---|---|---|---|
| C01 Current source CI | Record exact latest #114/#123 heads and full applicable job conclusions. | Provider run/job IDs, exact source SHA, required default/native/Windows/security results; scheduled skips remain explicit. | CI reviewer. |
| C02 Independent critical review | Review new monitor and critical paper-composition interactions, fix demonstrated defects. | Findings, narrow regressions, explicit inspected source inventory and limitations. | Source available locally now. |
| C03 Integrated paper entry point | Strict request schema that binds existing evidence, explicit synthetic/declared mandate, supported target proposals, finite budget and fixed financial scope. | One runnable reproducible success case plus rejected evidence/owner/clock/scope/risk cases. | Supported spot contracts only. |
| C04 Idempotent paper recovery | Persist lineage with stable operation IDs and resume from canonical financial state after each interruption boundary. | Fault injection before/after reserve, fill, settlement and research-result publication; exact retries do not duplicate cash, reservations, fills or attribution. | C03 and FinancialStore. |
| C05 Integrated explanation | Retain source IDs, mandate/context digest, accepted/rejected proposal reasons, risk receipt, financial sequence/hash, settlement and attribution in one reviewable record. | Readback verifies actual records/hashes, per-commodity oracle and immutable history. | C03/C04. |
| C06 Monitor operational contract | Describe and validate how an external local scheduler invokes the bounded tick and how local results are retained. | Deterministic cadence, expiry, budget, concurrency and crash regressions. Real notification sending is a separate authorized operation. | Monitor reviewer. |
| C07 Merge qualification dossier | Exact source identity, CI/review findings, residual gates, rollback, protected negative decisions. | Durable current report and PR state; no invented human approval, installed-host proof or merge receipt. | C01/C02 and any new code. |
| C08 Current docs/PR/Page | Synchronize current status once tested code is stable, while preserving historical immutable receipts. | No stale “pending” for a verified current code result; no “all original gates complete” from bounded tests. | C01–C07. |
| C09 Exact lost continuation export | Verify only if the original bytes with the expected external anchor can be recovered. | Expected anchor f37f21b54f80a126f3af8db009e4819220f3844ea55812114fc4b5b5a27022a3 plus exact DB/history hashes. | Current evidence says original bytes unavailable; earlier recovery exports are not substitutes. |

### Paper acceptance matrix

The first supported integration should demonstrate all of these in the same software path:

1. Evidence is resolved by the native reader with point-in-time validity and current permitted usage; wrong subject/instrument, missing/conflicted/stale/future/revoked evidence abstains before new financial mutation.
2. Declared mandate, owner, account, purpose, proposed instrument and horizon agree. Synthetic labels cannot become real eligibility or permission.
3. Proposal arbitration is deterministic, bounded and explainable. Empty or conflicting proposals can produce no action.
4. Planned portfolio exposure is constrained by actual journal balances and declared cash/gross/budget limits.
5. The existing independent risk policy runs at admission under the actual financial sequence, so concurrent mutation or an unresolved reconciliation break cannot be bypassed.
6. Simulated external events use the existing typed OMS operations and observed-fact quarantine; no venue SDK/network call or financial authority is introduced.
7. Partial/late fills and uncertain delivery preserve holds; terminal reports do not silently settle unmatched facts.
8. The verified account projection and independent exact per-commodity oracle agree, including fees, lots and residual holds.
9. Repeating an identical run, restarting after injected failures and concurrently submitting the same operation do not duplicate effects; conflicting reuse of identity is rejected.
10. A durable report ties evidence/context/proposal/rejection/risk/order/fill/settlement/attribution to actual journal receipts and exposes unresolved states.
11. Unsupported asset classes, counterfactual fill assumptions and prospective benefit remain explicitly outside this bounded implementation.

## Broader software still not implemented

These are real feature gaps, not automatically external-only blockers. They should remain a gated backlog after the finite supported paper integration.

| Group | Representative recommendation/capability IDs | Missing software and required selection |
|---|---|---|
| Specialized product lifecycles | MKT-01/04/06, EXE-08, PORT-02, VAL-08, CAP-02/11/15/18/19 | Redemption/default, corporate actions, maturity/accrual, derivatives financing/assignment/roll, DeFi and wrapper-specific cash-flow/ownership models. Select one concrete product and its terms before implementing an adapter. |
| Broader data/statement intelligence | INV-02/04/05, DATA-01/02/04, CAP-04/05/06 | General Inline XBRL/PDF/footnotes/taxonomies, historical universes and corporate actions, valuation conventions, semantic graphs. Current bounded XBRL does not imply these exist. |
| General cross-horizon portfolio coordination | PORT-03/04/05/06/08, ARCH-04, TIME-01/07, STRAT-04, CAP-08/12/13/14/20 | General dated marginal utility, purpose-aware netting, contingent/collateral risk, all-consumer temporal migration and calibrated multi-stream arbitration. The first paper adapter may integrate one supported case without claiming all these. |
| Continuous intelligence and delivery | INV-11, ARCH-08, STRAT-02, CAP-05 | Running scheduler/service, event-driven ingestion, retained delivery, portfolio materiality ranking and measured review priority. Bounded tick is a partial implementation only. |
| New intelligence adapters | MKT-03/05, INV-06/07/08/09 | Broader market, token adversarial screening, macro/FX, on-chain, stablecoin/RWA and event/sentiment functionality. Requires chosen source/task, appropriate contracts and conformance. |
| Independent institutional evaluation | ARCH-05, RL-11, DATA-06, VAL-01, CAP-09/10/23 | External independent principals/protected evaluator storage and promotion custody are not implemented or proven by local hashes. Engineering can prepare interfaces; actual independent custody is external. |
| Capability taxonomy | ARCH-03, CAP-24 | Proposed twelve-dimension/nine-level capability grant taxonomy is not delivered; existing proposal review and native six dimensions remain. No permission expansion is necessary to close software CI. |
| Conditional research/solver adapters | RL-04/05/09/10/13, DATA-09/10/11, VAL-07, STRAT-13 | New forecasters, detectors, offline learners, external framework adapters and information-value optimizers remain conditional. Negative frozen results and stopping rules prevent automatic continuation. |
| Architecture/product completion | Architecture OV-03/08/11; supplied progress review | External consumer inventory and staged compatibility removal, reusable traversal if justified, complete workspace integration, all-file semantic review/performance work remain open. No blanket deletion or large rewrite is justified. |

## External evidence that code cannot fabricate

W04: actual task owner, recurring materials, selected objective, permitted source use, full budget/cost, rubric and stop decision. W06/W07: actual product/venue/account terms, fee tier, observed fills/depth, liabilities, access, currencies and custody rights. W08: separately controlled prospective cohort, authorized reviewers, actual outcomes and real measured utility. W11: installed binary/config/policy identity, Windows SCM/access, native recovery/STOP, operator coverage, venue/account evidence. W12: separately scoped owner/account/instrument/venue/artifact/budget/expiry authorization. Exact lost export bytes are an artifact recovery dependency, not an implementation omission.

The frozen RL0/RL1 study and external comparison are completed bounded experiments. Their no-adoption/no-replacement outcomes are valid completion results for those studies. They cannot be reopened merely to achieve a green project-wide status.

## Per-record remaining clauses

The following is exhaustive by identifier for the pinned published crosswalk: 133 recommendations and 28 capabilities. It preserves the authored scope states and remaining-work statements. These are not 161 independent bugs, and classifications below are not current implementation acceptance. The crosswalk source is pinned to recovered public source `272aeff297256138195ae89772679a202967df73`; this review separately observes the monitor additions at `455ad4f...`.

| ID | Published scope | Remaining work or blocker |
|---|---|---|
| MKT-01 | PARTIAL | Broad payoff, default, redemption, assignment and corporate-action adapters remain unimplemented; select and independently qualify each actual product. |
| MKT-02 | BLOCKED | Actual owner, jurisdiction, legal eligibility, account/product rights and expiry evidence are missing; no complete legal eligibility registry is claimed. |
| MKT-03 | DEFERRED | No broad multi-asset intelligence engine was installed; a concrete permitted instrument/task and lifecycle conformance must justify an adapter. |
| MKT-04 | PARTIAL | Bank deposits, funds, stablecoin redemption, insurance and tokenized treasury legal claims are not interchangeable or modeled as verified cash. |
| MKT-05 | PARTIAL | Contract/admin/holder/unlock analysis and a real failed-token corpus remain absent; speculative-token financial admission is unqualified. |
| MKT-06 | DEFERRED | No staking, slashing, AMM, bridge or protocol-redemption engine is delivered; actual need, rights and product-specific loss/exit semantics are prerequisites. |
| MKT-07 | PARTIAL | A real joint capital-cost-capacity frontier, account financing/fees and executable stressed exits remain unmeasured. |
| MKT-08 | PARTIAL | Actual provider entitlements, authentication, legal instrument mappings and complete historical universes remain unverified. |
| PORT-01 | BLOCKED | A real owner-approved IPS, goals, risk capacity, benchmark, tax/account perimeter and budget must be supplied and ratified. |
| PORT-02 | PARTIAL | Broad maturity/corporate-action posting templates and beneficial-owner product rules need separate contracts; the ladder does not post simulated receipts to live accounting. |
| PORT-03 | PARTIAL | A general dated marginal utility optimizer and independently calibrated multi-horizon utility are not implemented. |
| PORT-04 | PARTIAL | One interoperable strategic/tactical/execution owner-purpose and eight-clock contract across all consumers remains open. |
| PORT-05 | PARTIAL | These witnesses do not implement a general purpose-aware hedge/netting optimizer or prove compatible tax/beneficial-owner scope. |
| PORT-06 | PARTIAL | A consolidated derivative, contingent-liability, collateral and counterparty dependency model is not implemented or calibrated. |
| PORT-07 | EXPERIMENT | No replacement adopted; robust cross-horizon or Black-Litterman use needs a scoped instrument, uncertainty model and independent usefulness result. |
| PORT-08 | PARTIAL | Actual goals/liabilities, calibrated reserve policy, jurisdiction and individualized tax-lot planning remain unknown or unimplemented. |
| PORT-09 | DEFERRED | No learned allocator was installed; require a distinct sequential allocation problem and positive matched-control evidence before a new study. |
| PORT-10 | PARTIAL | Actual liability and access schedules, funding and redemption rights, and observed treasury usefulness remain external gates. |
| PORT-11 | PARTIAL | Mandate-wide capital shadow costs, actual staffing/tax inputs and measured marginal portfolio attribution remain unqualified. |
| PORT-12 | EXPERIMENT | Two preset gates fail; direct replacement is rejected, and broader valuation/portfolio adapters remain conditional on need and conformance. |
| ARCH-01 | PARTIAL | Installed/native/venue qualification, broad product lifecycle support and real reconciliation remain open. |
| ARCH-02 | PARTIAL | No universal cross-product mandate/payoff/lifecycle model is claimed; each new legal claim needs separate reviewed semantics. |
| ARCH-03 | PARTIAL | The proposed twelve-dimension/nine-level capability grant model is not implemented, and no expanded financial grant is issued. |
| ARCH-04 | PARTIAL | General joint dated utility, cross-product coordination and actual benefit over simpler allocation remain unestablished. |
| ARCH-05 | PARTIAL | Separate external principals, protected evaluator storage and a malicious-agent-resistant promotion boundary are not established by local hashes. |
| ARCH-06 | BLOCKED | No real task corpus, budget owner or independently measured multi-agent advantage exists; a paid/useful deployment claim is premature. |
| ARCH-07 | DEFERRED | Keep this deferral until measured isolation or throughput evidence justifies extraction and migration/rollback cost. |
| ARCH-08 | PARTIAL | Broad statement extraction, broad assets, actual entitlements, continuous delivery and prospective thesis usefulness remain open. |
| ARCH-09 | EXPERIMENT | No custody/accounting engine replacement; new adapters require exact lifecycle, units, costs, rights and rollback acceptance. |
| ARCH-10 | BOUNDARY | Preserve the boundary for future agents; actual externally authorized account grants must never be inferred from agent orchestration. |
| TIME-01 | PARTIAL | Every-consumer migration and qualified calendars across all products, mandates and horizons remain incomplete. |
| TIME-02 | BLOCKED | No new permitted real-data cadence study was run; require matched paths, actual costs and independent path-level uncertainty. |
| TIME-03 | PARTIAL | Complete market-calendar, historical-universe, corporate-action and reporting-session coverage remains product/data dependent. |
| TIME-04 | BLOCKED | No owner-specific access, cost, data or capacity frontier is supplied; broader supported/executable universes remain unqualified. |
| TIME-05 | PARTIAL | New independent factorial attribution over actual matched flow, costs and horizon changes remains to be demonstrated. |
| TIME-06 | PARTIAL | Empirical own-fill, fee tier, financing, latency, market impact and fixed operating costs remain unmeasured. |
| TIME-07 | PARTIAL | No general cross-account/external-order netting or mandate-compatible multi-horizon optimizer is introduced. |
| TIME-08 | PARTIAL | Actual funding/expiry/corporate-action monitoring, continuous operator coverage and installed emergency drills remain unqualified. |
| TIME-09 | DEFERRED | A measured venue-specific latency/fill/fee/capital/rights/operator dossier is absent; no HFT deployment work is justified. |
| TIME-10 | PARTIAL | No new independent real-data net-accounting cadence or observation-value result is claimed. |
| INV-01 | PARTIAL | Broad holder/default/redemption legal graph semantics and authentic holder-rights adjudication remain open. |
| INV-02 | PARTIAL | Broad primary filings/releases, extraction provenance and independently adjudicated statement cases remain incomplete. |
| INV-03 | PARTIAL | It is not a full analyst pipeline or portfolio-consequence engine; real task value and owner scope remain unknown. |
| INV-04 | PARTIAL | General Inline XBRL, PDF, footnote, sector and taxonomy coverage plus independent filing labels, source rights and expert accounting adjudication remain open. |
| INV-05 | PARTIAL | Other assets, curves, accruals and complete lifecycle valuation remain unsupported until separate adapters and conventions pass conformance. |
| INV-06 | DEFERRED | No macro/curve/FX transmission engine was built; select a lawful actual task and validate economic channels before implementation. |
| INV-07 | DEFERRED | On-chain supply, holder control, validator/bridge and yield-quality intelligence remain unimplemented and require product-specific source/rights evidence. |
| INV-08 | DEFERRED | No verified stablecoin/RWA reserve, legal redemption or recovery analysis is delivered; actual product documents and rights remain required. |
| INV-09 | BLOCKED | No event/sentiment provider, consented corpus, benchmark or incremental decision benefit was selected or measured. |
| INV-10 | BLOCKED | No real conditional information value, joint source dependence or justified acquisition budget is established; do not schedule from fictional utility. |
| INV-11 | PARTIAL | Continuous scheduling and delivery, materiality ranked by real holdings and independently measured review priority remain open. |
| INV-12 | BOUNDARY | Personalized suitability, actual legal rights and separately authorized execution require owner/account/jurisdiction evidence. |
| EXE-01 | PARTIAL | Broad product intent/lifecycle generalization needs new reviewed contracts and cannot inherit spot permissions. |
| EXE-02 | PARTIAL | Actual account tier, order semantics, sessions, fees, execution rights and full native transport qualification remain external or product-specific gates. |
| EXE-03 | PARTIAL | Public L2 still cannot identify own queue fills; real venue-calibrated completion/fill bounds are not established. |
| EXE-04 | PARTIAL | Actual venue reconciliation, adjudication of impossible facts and complete multi-product correction workflows remain unqualified. |
| EXE-05 | BLOCKED | No actual own-flow, account fee, depth/latency/impact or financing evidence is supplied; adaptive execution economics cannot be certified. |
| EXE-06 | EXPERIMENT | Failed conformance prevents replacement; select and qualify one narrow external lifecycle adapter only when its task is justified. |
| EXE-07 | DEFERRED | No multi-venue or DEX financial execution expansion; finality, bridge, leg, custody, transfer and recovery rights remain unresolved. |
| EXE-08 | DEFERRED | Derivatives, borrow/roll/assignment, corporate actions and new funding lifecycles need independent templates before any asset-family expansion. |
| EXE-09 | EXPERIMENT | No consistent learner advantage; real offline support and venue-calibrated execution remain blocked, with no live coupling. |
| EXE-10 | DEFERRED | Require measured microstructure economics, access, capacity, host protection and operator continuity before a new implementation mandate. |
| RL-01 | BOUNDARY | Any later adapter must preserve independent native admission and demonstrate scoped constraints on actual data. |
| RL-02 | PARTIAL | The benchmark lacks real behavior-policy identification, asynchronous market lifecycle and calibrated external observations. |
| RL-03 | EXPERIMENT | No consistent learned advantage; DP pooling and Q representation differences are disclosed, and no general superiority claim is made. |
| RL-04 | DEFERRED | No new forecast/ensemble adaptation study or measured switching-cost benefit was run; requires a separate frozen hypothesis and permitted task. |
| RL-05 | DEFERRED | That is not a calibrated change detector; dependent-data false alarms, detection delay and intervention cost remain unmeasured. |
| RL-06 | BLOCKED | No real research-job utility/dependence/cost distribution exists; no bandit scheduler is installed or justified. |
| RL-07 | PARTIAL | Real offline overlap, behavior propensities, counterfactual identification and uncertainty are not established; RL2 remains blocked. |
| RL-08 | EXPERIMENT | Frozen results are negative/mixed versus matched and simple controls; no trading adoption, RL3 shadow or retuning from final paths. |
| RL-09 | DEFERRED | No frictional hedging learner or actual authorized liability/hedge task is supplied; a distinct protocol and matched classical hedge are prerequisites. |
| RL-10 | PARTIAL | No external RL framework adapter is installed; select only when it adds measured value beyond the current oracle-controlled harness. |
| RL-11 | PARTIAL | Independent external evaluator principals/storage and prevention of all unlogged experiments remain unproven. |
| RL-12 | BOUNDARY | Preserve this permanent boundary; no universal autonomous financial authority follows from a successful study. |
| RL-13 | DEFERRED | State dependence, switching cost, stationarity and incremental utility have not been established for a real selection task. |
| RISK-01 | PARTIAL | Actual account reconciliation and broad product/currency lifecycle qualification remain separate gates. |
| RISK-02 | PARTIAL | Actual owner obligations, entitlements, settlement distributions and measured planning value remain unknown. |
| RISK-03 | PARTIAL | Actual enforceability, beneficial ownership, entitlement, holdings, recoverability and broader contagion/netting models remain unobserved or unqualified. |
| RISK-04 | PARTIAL | Installed effect-boundary/venue/operator qualification and broad-product ongoing protection remain unresolved. |
| RISK-05 | PARTIAL | Real exit/collateral/funding evidence and calibrated survival probabilities are not established by the synthetic models. |
| RISK-06 | BOUNDARY | No actual host STOP/containment result or proof of flat-and-settled account state is available. |
| RISK-07 | PARTIAL | Investigation export is not native custody/venue recovery; real operator incidents, installed reconciliation and continuity drills remain unobserved. |
| RISK-08 | PARTIAL | Exact-head security CI and actual host custody/credential/operator evidence remain separately assessed; source syntax does not authenticate documents. |
| RISK-09 | DEFERRED | No learned risk-forecast deployment is delivered; calibrated risk accuracy and decision value require a separate study. |
| RISK-10 | PARTIAL | Actual licenses, transfer/redemption eligibility and independent source authenticity remain unverified. |
| RISK-11 | PARTIAL | No automatic transfer, borrowing or broad treasury optimizer; actual rights and benefit must be demonstrated first. |
| RISK-12 | BOUNDARY | Do not permit future models to change ledger truth, limit policy or custody; source review cannot confer actual account rights. |
| DATA-01 | PARTIAL | Actual gold source data, authenticity and all historical economic contexts remain unqualified. |
| DATA-02 | PARTIAL | Global issuer/beneficial-owner/wrapper mappings, historical universe and cross-product exposure identities remain incomplete. |
| DATA-03 | PARTIAL | No parser or hash establishes actual license/authenticity; real provider contract review is required. |
| DATA-04 | PARTIAL | General decision-relevant relationship graphs, portfolio impact ranking and externally adjudicated truths remain incomplete. |
| DATA-05 | BLOCKED | No real joint information-value model, job value or approved budget exists; no economic acquisition scheduler is installed. |
| DATA-06 | PARTIAL | Local records cannot prove there were no hidden trials or independent evaluator custody; external final confirmation remains open. |
| DATA-07 | BOUNDARY | Future retrieval/model adapters require adversarial evidence handling and the same authority separation; no rights are inferred from text. |
| DATA-08 | PARTIAL | Actual provider/model training and adaptation evidence, independent outcomes, representative contamination studies and frozen prospective predictive efficacy remain unverified. |
| DATA-09 | DEFERRED | No Qlib adapter installed; require actual source rights, historical universes, revision/corporate-action parity and a concrete benefit. |
| DATA-10 | DEFERRED | No provider connector installed; entitlements, maintained ownership, units/vintages and task usefulness remain prerequisites. |
| DATA-11 | DEFERRED | No solver-backed scheduler or real joint task utility is implemented; validate against exact small optima and simpler rules first. |
| VAL-01 | PARTIAL | Independent authorized evaluators and exact prospective/owner evidence are absent; checkpoint acceptance is not financial promotion. |
| VAL-02 | PARTIAL | Real venue fact authentication, uncertain transport and installed reconciliation must still be independently qualified. |
| VAL-03 | PARTIAL | Actual authoritative source adjudication and final integration review remain necessary; prototype findings are not assumed universal main-source defects. |
| VAL-04 | PARTIAL | Common-equity synthetic conformance does not validate real statements, broad asset valuation or calibrated scenario probabilities. |
| VAL-05 | EXPERIMENT | No consistent net learner advantage supports promotion; any new hypothesis must register separately and cannot retune the retained final paths. |
| VAL-06 | PARTIAL | Counts and local hashes cannot certify unlogged-trial absence, external holdout secrecy or independence beyond declared units. |
| VAL-07 | DEFERRED | No market-calibrated sequential detector was implemented or tested for dependent false alarms, delay, turnover and intervention costs. |
| VAL-08 | PARTIAL | General held-asset maturity, collateral/funding and product transitions require additional canonical postings and actual schedules. |
| VAL-09 | PARTIAL | No calibrated real portfolio dependence, collateral or credit-risk model is delivered; scenario feasibility is conditional on inputs. |
| VAL-10 | BLOCKED | No actual joint research value/dependence or measured acquisition benefit exists; preserve the no-acquisition alternative. |
| VAL-11 | BLOCKED | Actual benchmark, taxes, financing, labor, capital, stressed liquidity and empirical edge/capacity intersection are missing. |
| ECON-01 | PARTIAL | A real annual benchmark-relative financial case and independently verified inputs remain absent. |
| ECON-02 | PARTIAL | No actual owner budget, setup resources, operating runway or deployable capital is assumed or approved. |
| ECON-03 | BLOCKED | No real joint cost-capacity-capital/stressed-exit frontier is estimated; hypothetical prior-study figures are not owner economics. |
| ECON-04 | BLOCKED | Actual staffed coverage, escalation, installed custody/recovery and funded continuity remain UNOBSERVED. |
| ECON-05 | BLOCKED | Actual provider entitlements and measured marginal decision value are absent; no purchase or data commitment is made. |
| ECON-06 | PARTIAL | Actual users, task corpus, demand, retention/support cost and prospective value remain unmeasured. |
| ECON-07 | BOUNDARY | No observed net edge, actual mandate or installed operational qualification supports financial promotion. |
| ECON-08 | DEFERRED | No complete business case, own-flow/latency evidence, rights, capital or continuous operator coverage has been supplied. |
| ECON-09 | PARTIAL | Real maintenance/opportunity costs and owner-approved research investment budget still require measurement. |
| ECON-10 | BLOCKED | No actual owner utility, tax status, after-tax alternatives or broad dated joint optimizer is implemented. |
| STRAT-01 | PARTIAL | A complete owner IPS and broad cross-asset claim/obligation decision contract remains open. |
| STRAT-02 | PARTIAL | Continuous delivery, portfolio-impact review ranking and measured monitoring usefulness require actual holdings, permitted documents and task outcomes. |
| STRAT-03 | PARTIAL | Actual liabilities and measured reserve option value or optimized portfolio allocation remain unknown. |
| STRAT-04 | PARTIAL | No general purpose-aware multi-stream orchestration is added; justify it only after multiple independently validated streams exist. |
| STRAT-05 | PARTIAL | No new actual-flow factorial contribution study, own-fill identification or broad counterfactual economics is established. |
| STRAT-06 | BLOCKED | No real portfolio-sensitive information value is known; bandit/solver scheduling remains a gated hypothesis. |
| STRAT-07 | BOUNDARY | Additional capability grants and operational autonomy require separately qualified scope and authentic authorization. |
| STRAT-08 | PARTIAL | Actual economic hurdles, budget and prospective value still need owner facts and measured evidence. |
| STRAT-09 | DEFERRED | No individualized tax, tax-lot optimization or substitution engine is built before actual eligibility and after-tax economics are known. |
| STRAT-10 | EXPERIMENT | No broad integration or replacement is accepted; each selected adapter needs a task, rights, exact version, parity and rollback evidence. |
| STRAT-11 | BLOCKED | No owner-specific executable/profitable multi-market or frequency frontier is qualified. |
| STRAT-12 | PARTIAL | No selected customer segment, recurring demand, willingness to pay or measured differentiation is established. |
| STRAT-13 | DEFERRED | No decision-focused-learning advantage is established; new learning studies require valid baselines, costs and a separate frozen question. |
| STRAT-14 | PARTIAL | External institutional independence, evaluator custody and product demand are not proven by local records or fresh agent labels. |
| CAP-01 | BLOCKED | No actual IPS, owner goals/benchmark/risk capacity, liability schedule, tax or account perimeter is supplied or approved. |
| CAP-02 | PARTIAL | Broad wrapper, holder, default and redemption lifecycle semantics and legal adjudication remain incomplete. |
| CAP-03 | PARTIAL | Actual legal/account/product/data eligibility and externally issued entitlements remain UNOBSERVED; no general jurisdiction registry is implemented. |
| CAP-04 | PARTIAL | Genuine gold documents, full historical universes/corporate actions, source authenticity and actual rights remain open. |
| CAP-05 | PARTIAL | General knowledge graphs, authenticated source claims, independently demonstrated model contamination controls and continuous delivery remain unestablished. |
| CAP-06 | PARTIAL | General statement extraction/accounting-quality adjudication, broad asset valuation and measured real analyst usefulness remain incomplete. |
| CAP-07 | PARTIAL | No broad adversarial discovery engine, legal executable universe or permission-complete new-token screening is established. |
| CAP-08 | PARTIAL | General marginal portfolio utility, nonrepeatable opportunities, correlated uncertainty and actual economic capacity remain unmeasured or unimplemented. |
| CAP-09 | PARTIAL | Real research value, complementary acquisition costs and independently controlled evaluator/promotion principals remain missing. |
| CAP-10 | PARTIAL | No independent prospective cohort, external custody or empirical decision benefit is obtained; local records cannot prove absence of hidden experiments. |
| CAP-11 | PARTIAL | Complete curves/accruals/Greeks/issuer rights/corporate-action/product lifecycle valuation is not implemented or qualified. |
| CAP-12 | PARTIAL | Owner mandate, calibrated uncertainty, tax/currency goals and independently useful strategic allocation remain missing. |
| CAP-13 | PARTIAL | Complete cross-product coordinator, every-consumer migration and qualified calendars remain incomplete; no netting rights inferred. |
| CAP-14 | PARTIAL | General collateral/product/dated-resource admission and actual installed-host/venue conformance remain open. |
| CAP-15 | PARTIAL | Broad instrument accrual, corporate actions, external corrections and actually reconciled venue state remain unqualified. |
| CAP-16 | PARTIAL | Actual account fee tiers, own-fill/latency/impact/borrow/tax/ops costs and size-dependent prospective capacity are absent. |
| CAP-17 | PARTIAL | Actual routing/transport permissions, venue semantics, own-flow completion evidence and operational qualification remain open. |
| CAP-18 | PARTIAL | Broad venue corrections, assignment/exercise/roll/corporate actions and qualified installed protective management remain incomplete. |
| CAP-19 | PARTIAL | Actual schedules/redemption rights, broad collateral/haircut/funding models and contingency resources remain unverified. |
| CAP-20 | PARTIAL | Calibrated systemic contagion, nonlinear collateral/convexity and stressed wealth remain incomplete or unqualified. |
| CAP-21 | PARTIAL | Investigation export does not certify native custody/venue recovery; actual incident coverage, corrections and installed reconciliation remain UNOBSERVED. |
| CAP-22 | EXPERIMENT | Mixed/negative results provide no consistent adaptation advantage; real offline support, stability, switching and prospective efficacy remain open. |
| CAP-23 | PARTIAL | External independent promotion principals, protected custody, actual deployment rollback and prospective approval are not established. |
| CAP-24 | PARTIAL | The proposed twelve-dimension/nine-level capability grant taxonomy is not implemented, and no new operational grant is inferred. |
| CAP-25 | PARTIAL | Final-head CI must be separately recorded; actual native installed-host, venue/operator continuity and custody recovery remain unqualified. |
| CAP-26 | PARTIAL | A complete real evidence-to-target-to-fill-to-settlement explanation and independent marginal contribution study remain incomplete. |
| CAP-27 | PARTIAL | Owner-specific operating budget/runway, capital, capacity, staffing, actual rights and calibrated research value remain unknown. |
| CAP-28 | BLOCKED | Actual mandates, licensing, legal/custody/clearing interfaces, independent oversight, staffing and ongoing funded authorization are absent. |

## Source references

- [Current audit source](https://github.com/AmirrezaFarnamTaheri/Trade/tree/455ad4f84d5a47fc77138e5ecb432946f76b15a2)
- [Roadmap progress](https://github.com/AmirrezaFarnamTaheri/Trade/blob/ce898683bb47588738cfdf31ad31dddbf11c030b/docs/research/2026-12-09-roadmap-implementation/progress.json)
- [Original roadmap](https://github.com/AmirrezaFarnamTaheri/Trade/blob/ce898683bb47588738cfdf31ad31dddbf11c030b/docs/research/2026-12-09-roadmap-implementation/roadmap-source.md)
- [Architecture decisions](https://github.com/AmirrezaFarnamTaheri/Trade/blob/ce898683bb47588738cfdf31ad31dddbf11c030b/docs/research/2026-12-09-roadmap-implementation/architecture-decisions.md)
- [Pinned crosswalk](https://github.com/AmirrezaFarnamTaheri/Trade/blob/ce898683bb47588738cfdf31ad31dddbf11c030b/docs/research/2026-12-09-roadmap-implementation/workers/qualification-traceability/recommendation-traceability.json)
- [Bounded monitor increment](https://github.com/AmirrezaFarnamTaheri/Trade/blob/455ad4f84d5a47fc77138e5ecb432946f76b15a2/docs/research/2026-12-09-roadmap-implementation/workers/coordinator/scheduled-thesis-monitor.md)

Next action: coordinator chooses the narrow paper-integration file ownership, implements against the existing contracts, and assigns an independent cross-module review after meaningful integration regressions pass. Record exact current CI separately. Keep every broader remaining clause visible.
