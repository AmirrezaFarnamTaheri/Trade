# Recommendation register: timeframes and frequency economics

All records implement the shared 17-field framework (plus identifier and title). Original main, separate unmerged repairs and remaining proposals are distinguished. JSON is the canonical machine-readable register.

| ID | Recommendation | Priority | Decision |
|---|---|---|---|
| TIME-01 | Normalize the eight financial clocks in existing decision contracts | P0 foundation; follow source/repair review and preserve immutable baseline and existing governance. | adapt |
| TIME-02 | Evaluate cadence with cost-aware no-trade and partial-adjustment baselines | P0 research baseline after causal accounting; no financial promotion from the toy experiment. | adapt |
| TIME-03 | Generalize causal aggregation across sessions and information vintages | P0 prerequisite for new markets; existing unmerged exact-clock change requires normal review, not assumed merged status. | adapt |
| TIME-04 | Use an instrument–horizon feasibility frontier for strategy research | P1 after clock/accounting/eligibility foundations; selected experiments only. | experiment |
| TIME-05 | Preserve slow exposure control and fast execution overlays with factorial attribution | P1 after existing authority and execution evidence gates; research-only until separately authorized. | adapt |
| TIME-06 | Extend proxy cost and capacity diagnostics with empirical uncertainty and fixed-cost economics | P0 for economic claims, P1 for expanded empirical collection; no new credential or funded data access is authorized. | build |
| TIME-07 | Coordinate cross-horizon intent, reservations and gross exposure before external order netting | P0 before concurrent financial proposals can reach execution; current investigation remains read-only. | adapt |
| TIME-08 | Make funding, expiry, settlement and emergency monitoring independent of alpha cadence | P0 for derivative/carry research integrity; any funded operation remains outside this assignment. | integrate |
| TIME-09 | Defer funded HFT pending a measured venue-specific feasibility dossier | Conditional long-term option; defer funded HFT now, retain bounded non-executing research if rights and value justify it. | defer |
| TIME-10 | Adopt reproducible net-accounting cadence studies and separate observation-value experiments | P0 scientific requirement; preserve existing protected confirmation schedules and never silently re-open them. | adopt |

## TIME-01 — Normalize the eight financial clocks in existing decision contracts

**Underlying financial or technical problem.** Bar resolution, forecast horizon, target expiry and cash availability can be confused when the same strategy is reused across markets or timeframes.

**Purpose and expected benefit.** Make an exposure decision interpretable and replayable in actual time and financial units; prevent causal leakage and use of unavailable cash.

**Markets, asset classes and horizons.** All markets and horizons, including strategic portfolios with fast surveillance.

**Scientific and practical evidence.** S01, S02, S14, S15, S18, P01, P05, P06

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "DirectionalForecast already has horizon_seconds and decay_half_life_s; TargetIntent has decided_at/expires_at; Snapshot and BarPoint distinguish closed/available observations."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Exact child-clock closure is repaired, but this does not establish one complete end-to-end eight-clock specification."}; proposal_or_remaining_evidence: An interoperable specification for observation, lookback, prediction, decision, execution, holding, settlement and rebalance timing remains to be demonstrated across old and new interfaces.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Extend existing typed forecasts/intents and registry metadata with units, market calendar, lookback basis, availability cutoff, forecast start/end, allowed decision events, execution deadline, expected holding/invalidation, settlement/funding obligations and rebalance policy. Keep realized clocks separate from planned clocks.

**Alternative approaches and simpler baselines.** A narrow single-market/single-decision-frequency interface is acceptable when every assumption is explicit; do not require a universal learned temporal representation.

**Data and compute requirements.** Instrument master, exchange calendars, timezone-aware event/knowledge time, release vintages and deterministic metadata validation; modest compute, substantial semantic discipline.

**Economic feasibility.** Primarily correctness infrastructure; no quantified return claim. Reduced silent mismatch is valuable even if no strategy has alpha.

**Integration and dependencies.** Existing BarPoint, Snapshot, DirectionalForecast, TargetIntent, registry, ledger and instrument metadata. Preserve compatibility adapters and independent risk admission.

**Risks and failure modes.** Incorrect units, stale calendars, treating bar count as elapsed time, overcomplicated mandatory metadata, confusing model horizon with legal settlement.

**Implementation and maintenance.** Medium cross-interface implementation and ongoing calendar/instrument maintenance; scope migration to one existing strategy before broad adoption.

**Scientific and operational verification.** Replay causal cuts, holiday/session boundaries, asynchronous releases, horizon expiry, partial fills and funding/settlement events; reject an event available only after the decision.

**Acceptance, falsification and stopping.** Accept when every promoted research strategy can state all applicable clocks or explicit not-applicable reasons and reproduce decisions without future inputs. Stop expansion if unknown clocks are silently defaulted or compatibility loses cash/authority semantics.

**Confidence and evidence quality.** High confidence in semantic necessity; medium confidence in exact extension design until interface-level integration review.

**Priority and prerequisites.** P0 foundation; follow source/repair review and preserve immutable baseline and existing governance.

**Adopt/adapt/build/integrate/experiment/defer/reject.** adapt


## TIME-02 — Evaluate cadence with cost-aware no-trade and partial-adjustment baselines

**Underlying financial or technical problem.** More decision opportunities can create needless turnover; a forecast that is useful before friction may be uneconomic when repeatedly chased.

**Purpose and expected benefit.** Choose when to leave holdings unchanged and when to adjust, with signal decay, costs, uncertainty and risk obligations explicitly priced.

**Markets, asset classes and horizons.** Intraday through strategic allocation; rule parameters must be instrument and horizon specific.

**Scientific and practical evidence.** S01, S03, S10, TF-CAD-01, P03, P10

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "SlowS1Trend already has a configurable hysteresis band; PortfolioPolicy exposes rebalance cadence, drift thresholds and cost-aware options."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Multiperiod challenger explicitly compares bounded glide, cash-glide and hold candidates without claiming optimality."}; proposal_or_remaining_evidence: Existing thresholds are not independently established optimal economic boundaries; a disciplined paired cadence/threshold evaluation is needed.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Start with deterministic drift or forecast-benefit bands and a cost/uncertainty buffer. Use proportional-cost no-trade bands and quadratic-cost partial adjustment as different model baselines. Permit urgent deterministic risk/thesis invalidation overrides with separate attribution.

**Alternative approaches and simpler baselines.** Cash, buy-hold, fixed decision grids, hold-current, fixed allocation, simple band rebalancing and a properly specified constrained optimization baseline; no RL requirement.

**Data and compute requirements.** Causal forecast decay, marked holdings, two-sided friction, financing, realized turnover and uncertainty. All comparison arms receive the same information and starting state.

**Economic feasibility.** TF-CAD-01 shows a mechanism, not market profitability: at synthetic 5 bps slow-edge minute sign loses while hysteresis gains, but hysteresis loses under wrong-sign and structural-break cases. Actual costs and protected market evidence are still required.

**Integration and dependencies.** Existing paper strategy and target/intents, cost models, independent ledger, risk override and trial registry.

**Risks and failure modes.** Wide bands can delay a necessary exit; model bias survives turnover reduction; transaction cost changes also change policy paths; optimistic forecast scaling can force trades.

**Implementation and maintenance.** Low/medium baseline integration, medium validation effort; ongoing cost and forecast recalibration with versioned thresholds.

**Scientific and operational verification.** Chronological paired runs, complete cost sensitivity, terminal holdings/cost parity, exposure/risk comparisons, negative-model cases and independent arithmetic oracle.

**Acceptance, falsification and stopping.** Accept only if a frozen candidate improves mandate-relevant net utility or reliable risk reduction versus simple alternatives within uncertainty. Reject universal frequency claims; stop if realistic costs, stale execution or confirmation erase the benefit.

**Confidence and evidence quality.** High confidence in tradeoff and accounting identity; low/unknown confidence in any market optimum. Synthetic oracle checks arithmetic only.

**Priority and prerequisites.** P0 research baseline after causal accounting; no financial promotion from the toy experiment.

**Adopt/adapt/build/integrate/experiment/defer/reject.** adapt


## TIME-03 — Generalize causal aggregation across sessions and information vintages

**Underlying financial or technical problem.** Clock-count completeness, UTC buckets and latest revised values can misrepresent what was knowable, especially across exchange holidays, sparse markets and macro releases.

**Purpose and expected benefit.** Preserve valid multi-resolution features and honest unavailable states without creating fictitious information or trading opportunity.

**Markets, asset classes and horizons.** Crypto bars, session-based equities/futures, cross-market signals and slow macro/fundamental research.

**Scientific and practical evidence.** S02, S13, S23, P01, P02, P14

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "Timeframe panel and streaming bars already track availability and coverage; original minute aggregation can call 80-percent coverage complete."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Exact distinct expected child clocks, one symbol and causal closure are implemented in the separate repair tree and covered by explicit defect fixtures."}; proposal_or_remaining_evidence: Review/adopt the scoped repair through existing process, then add instrument-calendar-aware expected observations and release-vintage semantics rather than treating every missing minute as equivalent.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Extend as-of joins and aggregation to exchange session calendars, auctions, DST/holidays and unscheduled halts. Keep clock completeness, trading activity, source missingness and statistical usability separate. Macro observation date and release/receipt time must remain distinct.

**Alternative approaches and simpler baselines.** Use verified native daily bars for a slow study where that is enough; retain high-frequency data only when incremental risk/execution/statistical value justifies it.

**Data and compute requirements.** Raw event identifiers, receive times, provider revision metadata, calendar versions and full provenance. Message-level storage is larger; evaluate compressed sufficient statistics and retention rights.

**Economic feasibility.** Data and compute costs can outweigh small decision improvements. A paid low-latency feed is not justified by a slow model without marginal-value evidence.

**Integration and dependencies.** Existing consolidators, exact-clock helper, input eligibility, forecast frames and data-quality refusal states.

**Risks and failure modes.** Overstrict grids can reject legitimate no-trade periods; loose padding can invent tradability; date-level vintage is not intraday delivery time; timezone conversion may change event ordering.

**Implementation and maintenance.** Medium implementation; ongoing exchange/calendar/source maintenance. Avoid mass migration until one mixed-frequency replay is correct.

**Scientific and operational verification.** Calendar and publication-time adversarial cases, duplicates, gaps, late arrivals, revisions and no-future-join assertions; compare coarse and fine observations with fixed decisions/execution.

**Acceptance, falsification and stopping.** Accept when aggregation and decision replay preserve availability under all supported calendars and missingness is explicit. Stop higher-resolution acquisition if its marginal net decision/risk value is unmeasured or absent.

**Confidence and evidence quality.** High confidence in causal requirements; medium on specific retention/sampling choices until use-case experiments.

**Priority and prerequisites.** P0 prerequisite for new markets; existing unmerged exact-clock change requires normal review, not assumed merged status.

**Adopt/adapt/build/integrate/experiment/defer/reject.** adapt


## TIME-04 — Use an instrument–horizon feasibility frontier for strategy research

**Underlying financial or technical problem.** A common strategy label or timeframe setting can conceal incompatible data, financing, market-structure and exit assumptions.

**Purpose and expected benefit.** Concentrate research on combinations whose economic mechanism, data, costs and operational prerequisites can be tested, while preserving a broad long-term vision.

**Markets, asset classes and horizons.** All 25 representative combinations in market-instrument-horizon-strategy-matrix.json; each is conditional, with no user eligibility assumption.

**Scientific and practical evidence.** S07, S08, S09, S15, S18, S19, S20, S21, S22, P03

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "The paper strategy registry already contains multiple technical and cross-market families and specialized slow sleeves."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Cost/carry and scientific labeling repairs improve truthfulness but do not validate new instrument or horizon combinations."}; proposal_or_remaining_evidence: A shared research admission/ranking record should state economic thesis, asset identity, forecast decay, executable cost/capacity and specific evidence gaps for each combination.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Create versioned market–instrument–horizon cases. Rank by expected information value and falsifiability as well as economic potential; allow no eligible opportunity. Specialize trend, reversion, carry, event, market making, derivatives and strategic allocation behind common risk/accounting interfaces.

**Alternative approaches and simpler baselines.** Begin with one authorized liquid spot universe and daily/multiweek comparisons; cash/hold/simple trend or reversion rules are adequate challengers. Avoid expanding all 25 rows at once.

**Data and compute requirements.** Point-in-time universe and metadata, corporate actions or contract rolls where needed, adequate sample length and protected validation data. No uniformly required expensive ML compute.

**Economic feasibility.** Daily/multiweek research can be operationally simpler than subsecond activity, but profitability remains unknown. Total fixed and marginal costs, scarcity of history and exit feasibility determine priority.

**Integration and dependencies.** Eligibility/instrument services, data rights, scientific trial registry, cost/ledger contracts and mandate configuration.

**Risks and failure modes.** Category transfer error, survivorship, undocumented borrow/roll, fake liquidity, hidden issuer or settlement claims and research dilution across too many variants.

**Implementation and maintenance.** Low initial matrix/registration effort; potentially high instrument-adapter and empirical maintenance costs. Bound each study before collection.

**Scientific and operational verification.** Instrument-specific cash-flow and lifecycle checks, strong simple benchmarks, chronology, all trial cases and cost/capacity stress.

**Acceptance, falsification and stopping.** Admit a research case only with a plausible falsifiable economic mechanism and knowable inputs; do not promote if exit, rights, permission or realistic costs remain unknown. Retire a family when confirmation repeatedly fails under its own frozen stop rule.

**Confidence and evidence quality.** Medium/high confidence in specialization; unknown current edge or accessible market set.

**Priority and prerequisites.** P1 after clock/accounting/eligibility foundations; selected experiments only.

**Adopt/adapt/build/integrate/experiment/defer/reject.** experiment


## TIME-05 — Preserve slow exposure control and fast execution overlays with factorial attribution

**Underlying financial or technical problem.** Faster liquidity information can improve execution yet silently alter strategic exposure or be credited with a signal effect it did not create.

**Purpose and expected benefit.** Let long-term investing and short-term execution intelligence cooperate without losing objective ownership or attribution.

**Markets, asset classes and horizons.** All liquid instruments; strategic/swing parent targets with seconds-to-hours execution children.

**Scientific and practical evidence.** S01, S04, S05, P04, P06, P08

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "MultiModalForecastGraph already separates parent forecasts and fast overlays; run_2x2_attribution computes exact signal, execution and interaction differences."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Repairs elsewhere improve semantics and terminal honesty; they do not prove the overlay adds net value."}; proposal_or_remaining_evidence: Generalize and validate the existing decomposition instead of creating parallel independent order-generating agents.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Approved parent intent fixes signed quantity, budget, thesis and deadline. Fast controller chooses permissible schedule/venue/limit parameters within those bounds. Compare baseline signal+execution, new signal only, new execution only and both under common state and constraints.

**Alternative approaches and simpler baselines.** Immediate execution, fixed schedule, simple limit/timeout with explicit residual inventory, and hold/no parent order; compare a single controller only as a transparent baseline.

**Data and compute requirements.** Timestamped executable quotes/trades, order acknowledgements, completion/residual records, parent benchmarks, modeled or observed fees and actual latency.

**Economic feasibility.** Potential benefit can exist without directional alpha, but it must exceed data, infrastructure, adverse-selection and missed-completion cost. No empirical magnitude inferred from source formulas.

**Integration and dependencies.** TargetIntent versioning, execution schedule/passive models, independent risk admission, reservations, authoritative ledger and TCA.

**Risks and failure modes.** Fast overlay changes inventory beyond mandate, double-counted costs, stale parent versions, parallel children overshooting target, proxy fill optimism and attribution contaminated by different capital.

**Implementation and maintenance.** Medium integration, substantial execution-data and operations maintenance at faster horizons.

**Scientific and operational verification.** Matched 2x2 comparisons including capital use, completion, tail shortfall and latency stress; restart/cancel race and stale-version cases; independent ledger audit.

**Acceptance, falsification and stopping.** Accept if the overlay improves predeclared execution utility at equal parent authority and does not create unauthorized inventory. Stop if residual-risk/tail loss or infrastructure cost removes benefit.

**Confidence and evidence quality.** High confidence in responsibility split and accounting attribution; unknown economic overlay value.

**Priority and prerequisites.** P1 after existing authority and execution evidence gates; research-only until separately authorized.

**Adopt/adapt/build/integrate/experiment/defer/reject.** adapt


## TIME-06 — Extend proxy cost and capacity diagnostics with empirical uncertainty and fixed-cost economics

**Underlying financial or technical problem.** Fees alone, historical volume or a point impact estimate cannot identify whether an opportunity survives scale, delay and business overhead.

**Purpose and expected benefit.** Make frequency and capital decisions depend on net economics, executable depth and uncertainty, with explicit unavailable results.

**Markets, asset classes and horizons.** All active strategies; particularly intraday, relative-value, cross-venue and HFT candidates.

**Scientific and practical evidence.** S04, S10, S11, S12, S16, TF-CAD-01, P07, P09

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "Cost models already have dated public-print proxy provenance, spread double-count prevention and no-funded-authority labels. Capacity diagnostics explicitly refuse several invalid cases and label estimates modeled."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "No inspected repair adds actual funded fills, negotiated fees or capacity proof."}; proposal_or_remaining_evidence: Preserve current caution and add a structured empirical evidence layer rather than converting proxy diagnostics into economic certification.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Decompose measured implementation shortfall into mutually consistent components; include fees, spread, impact, delay, adverse selection, financing/borrow, transfer/roll and operational fixed costs without double counting. Build size/urgency/state cost bands, stress exits and parameterized capital break-even scenarios.

**Alternative approaches and simpler baselines.** Conservative flat per-leg cost and finite-depth cap; hold/cash; vendor or maintained execution engine calibration where rights permit. Use measured all-in cost if decomposition is unreliable.

**Data and compute requirements.** Permissioned order/fill/quote timestamps, actual fee schedules and financing terms, incident histories and cost allocation. Store estimation uncertainty and fit validity domain.

**Economic feasibility.** For illustrative proportional friction, net=gross-c*absolute turnover; fixed infrastructure creates a low-capital hurdle, while nonlinear impact may create a high-capital ceiling. No numerical real-capital interval is currently established.

**Integration and dependencies.** Existing execution_costs, strategy_capacity, quote qualification, portfolio ledger and operating budget/treasury model.

**Risks and failure modes.** Fee-tier extrapolation, rebate treated as risk-free revenue, unrealistic liquidity reuse, impact model beyond calibration, double counting shortfall or ignoring inventory exit.

**Implementation and maintenance.** Medium data-contract/model effort; high ongoing calibration burden for HFT or many venues. Prefer one measured market first.

**Scientific and operational verification.** Out-of-sample cost residuals, adverse cases, matched notional/urgency, terminal liquidation/residuals, stress financing and independent unit/currency checks.

**Acceptance, falsification and stopping.** Accept a capacity range only inside observed/calibrated support with net-benefit uncertainty and stress-unwind constraints satisfied. Stop when uncertainty exceeds expected benefit or no authorized empirical inputs exist.

**Confidence and evidence quality.** High confidence in accounting/economic structure; low confidence in capacity without observed fills and actual terms.

**Priority and prerequisites.** P0 for economic claims, P1 for expanded empirical collection; no new credential or funded data access is authorized.

**Adopt/adapt/build/integrate/experiment/defer/reject.** build


## TIME-07 — Coordinate cross-horizon intent, reservations and gross exposure before external order netting

**Underlying financial or technical problem.** Independent horizon sleeves can double-spend cash, cancel strategic positions, duplicate issuer/factor risk or hide opposing gross obligations.

**Purpose and expected benefit.** Allow short-term trading, hedging and strategic holdings to coexist under a single mandate and authoritative accounting state.

**Markets, asset classes and horizons.** Multi-strategy portfolios spanning intraday to multiyear holdings, especially shared instruments and collateral.

**Scientific and practical evidence.** S01, S04, P04, P05, P06, P10, P16

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "Typed forecasts, target versions and some capital/slow-reserve interfaces exist; historical MultiHorizonBook lineage is referenced separately from current source."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Historical source index correctly pins removed lineage; local repair tests do not establish a general live multi-horizon capital controller."}; proposal_or_remaining_evidence: Integrate explicit sleeve ownership and shared resource arbitration at existing financial boundaries; do not infer present funded implementation from historical research performance.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Each sleeve proposes economic intent, holding horizon, invalidation, confidence and required cash/collateral reservation. Central deterministic constraints enforce net and gross exposure, liquidity floor and protected mandates. Net compatible child orders only after attribution and residual ownership are recorded.

**Alternative approaches and simpler baselines.** Single shared portfolio with deterministic priority rules; physically separate accounts only when legal, operational or risk isolation warrants them. A universal learned agent is unnecessary.

**Data and compute requirements.** Authoritative cash/holdings/orders/settlement state, factor/issuer/currency mapping, lot/sleeve attribution and covariance/scenario evidence at relevant horizons.

**Economic feasibility.** Internal netting can reduce external friction but does not erase financing, tax lots, contract obligations or hedge purpose. Benefit depends on actual overlap; no fictitious free capital.

**Integration and dependencies.** Portfolio allocation/treasury specialist architecture, existing target/proposal schemas, versioned reservations, ledger, independent risk and execution controller.

**Risks and failure modes.** Net-only risk hides leverage, false attribution, stale intents, order offsets erasing intended hedge, or urgent-liquidity policy consuming protected reserves.

**Implementation and maintenance.** Medium/high integration depending on current ledger coverage; ongoing mandate and instrument lifecycle maintenance.

**Scientific and operational verification.** Conflict scenarios: strategic hold vs tactical sell, duplicate capital requests, opposing orders, partial fills, hedge preservation, emergency liquidity and replay/restart concurrency.

**Acceptance, falsification and stopping.** Accept only with exact conservation of holdings/cash/reservations and explicit deterministic conflict results. Stop distributed autonomy expansion if shared ledger or aggregate exposure is not authoritative.

**Confidence and evidence quality.** High confidence in conservation/authority requirements; medium on exact architecture and current breadth pending integration review.

**Priority and prerequisites.** P0 before concurrent financial proposals can reach execution; current investigation remains read-only.

**Adopt/adapt/build/integrate/experiment/defer/reject.** adapt


## TIME-08 — Make funding, expiry, settlement and emergency monitoring independent of alpha cadence

**Underlying financial or technical problem.** A slow signal or closed research window does not suspend margin, debt, funding, redemption, expiry or liquidity obligations.

**Purpose and expected benefit.** Keep slow investments operationally safe and compare instruments using complete cash-flow timing and residual obligations.

**Markets, asset classes and horizons.** Futures, options, FX, crypto perpetual/carry, stablecoins, bonds and strategic portfolios.

**Scientific and practical evidence.** S14, S15, S18, S19, S20, P12, P13

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "Carry and risk-clock modules exist as research assumptions; funded execution remains disarmed and protective-exit transport is not certified."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Carry simulator now compares at common stopping time and exposes finite-depth residual/debt, with explicit assumed entry/renewal labels."}; proposal_or_remaining_evidence: Expand instrument-specific lifecycle calendars and event monitoring while retaining honest unavailable execution states.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Use an event scheduler for funding/accrual, margin, corporate actions, expiry, exercise, settlement, redemption and withdrawals. Risk observation can be frequent while alpha decisions remain slow. Separate markable inventory, liquidatable inventory, settled cash and reserved collateral.

**Alternative approaches and simpler baselines.** Simple calendar alerts and deterministic risk thresholds with human handling; use unlevered spot or cash-only research until lifecycle evidence supports complexity.

**Data and compute requirements.** Official instrument/venue terms with effective dates, current positions and obligations, settlement status, executable exit depth and reliable timestamped monitoring.

**Economic feasibility.** Carry must cover financing and tail/liquidity risks, not merely show positive quoted accrual. Frequent monitoring consumes operations resources even for low-turnover holdings.

**Integration and dependencies.** Ledger/treasury, instrument master, independent risk, existing carry/scheduler and incident escalation. No automated funded exit authority is created by monitoring.

**Risks and failure modes.** Wrong funding convention, expiry/holiday mismatch, withdrawal unavailable despite venue balance, overstated terminal wealth or omitted remaining debt.

**Implementation and maintenance.** Medium instrument-specific work with high importance of maintenance; start with one lifecycle and reconcile exactly.

**Scientific and operational verification.** Boundary funding events, common-stopping comparisons, missed settlements, margin calls, expiry/assignment, partial liquidation and residual debt; independent cash-flow oracle.

**Acceptance, falsification and stopping.** Accept only when every obligation survives restart and end-of-study accounting, with unavailable exits explicit. Reject carry/economic promotion if promised liquidity or settlement access is unverified.

**Confidence and evidence quality.** High confidence in clock separation; actual terms/access and operational response remain unverified.

**Priority and prerequisites.** P0 for derivative/carry research integrity; any funded operation remains outside this assignment.

**Adopt/adapt/build/integrate/experiment/defer/reject.** integrate


## TIME-09 — Defer funded HFT pending a measured venue-specific feasibility dossier

**Underlying financial or technical problem.** Subsecond code, microstructure features and high bar counts can be mistaken for competitive HFT infrastructure or a viable business.

**Purpose and expected benefit.** Avoid committing capital and engineering effort before the latency, queue, cost, data, staffing and authority conditions are evidenced.

**Markets, asset classes and horizons.** Subsecond market making, liquidity taking and very fast relative-value trading; distinguish slower execution research.

**Scientific and practical evidence.** S05, S06, S11, S12, S13, P02, P11, P13, P15

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "Bar/microstructure research and a source-only limited order path exist; current documentation explicitly states funded DISARMED and unresolved cancellation/protective exits."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Scoped local tests and corrected feature labels do not measure installed latency or validate real-market fills/alpha."}; proposal_or_remaining_evidence: Genuine HFT technical and economic feasibility is NOT ESTABLISHED; no claim that it is permanently impossible.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Only if strategically justified, register a dossier: authorized direct feed and venue/broker access; matching and queue semantics; clock synchronization; market-data-to-order and cancel acknowledgement latency distributions; independent risk; realistic fills/adverse selection; tail recovery; fixed/variable economics; staffing and capital reserve.

**Alternative approaches and simpler baselines.** Low-frequency research, fast monitoring, execution/TCA services, historical message replay and deterministic order scheduling can create value without an HFT alpha business.

**Data and compute requirements.** Order-level historical/live research data with rights, measured p50/p95/p99/worst conditions, proper protocol simulation, deployment-specific clock/network and incident support. General-purpose LLM calls stay outside deterministic subsecond loops.

**Economic feasibility.** No minimum capital or profitable rate estimated. Break-even must cover infrastructure/data/clearing/staffing plus inventory/margin loss reserve at measured post-cost capacity; co-location alone supplies no alpha.

**Integration and dependencies.** Eligibility/rights, execution certification, independent controls, operational monitoring and external approval process beyond present authority.

**Risks and failure modes.** Tail latency, queue loss, stale cancel state, overestimated maker fills, costly arms race, outage inventory and unknown participant restrictions.

**Implementation and maintenance.** High specialized engineering and continuous operations; potentially unjustified for a research-first project.

**Scientific and operational verification.** Prospective frozen message replay and shadow comparison with latency/queue sensitivity; independent execution/incident audit and cost/capital stress. Paper fills alone cannot qualify funded HFT.

**Acceptance, falsification and stopping.** Stop if measured edge decays before feasible reaction, net benefit fails under realistic fills/tails, fixed-cost break-even exceeds capacity, or permissions/certification are unresolved. Only separate authorization may change financial authority.

**Confidence and evidence quality.** High confidence that requirements are material; actual project feasibility remains unknown rather than disproven.

**Priority and prerequisites.** Conditional long-term option; defer funded HFT now, retain bounded non-executing research if rights and value justify it.

**Adopt/adapt/build/integrate/experiment/defer/reject.** defer


## TIME-10 — Adopt reproducible net-accounting cadence studies and separate observation-value experiments

**Underlying financial or technical problem.** Frequency selection is easily overfit and comparisons can hide turnover, terminal inventory, unequal information or lucky samples.

**Purpose and expected benefit.** Make a research conclusion falsifiable and distinguish faster sensing, better forecasting, more actions and better execution.

**Markets, asset classes and horizons.** Every new market–horizon or adaptive-cadence study; synthetic mechanisms followed by permitted historical/prospective evidence.

**Scientific and practical evidence.** S02, TF-CAD-01, P04, P14, P15

**Existing capabilities and gaps.** original_main: {"commit": "3459570ee606ccaf9a794bd7588503891012242f", "observed": "Paper research, prospective registrations and attribution infrastructure exist; current source evidence does not justify extending a historical result to every frequency."}; separate_unmerged_repairs: {"commit": "3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a", "observed": "Forward registration and accounting repairs in the separate branch improve evidence binding; inherited local tests do not replace prospective market confirmation."}; proposal_or_remaining_evidence: Use TF-CAD-01 as an isolated arithmetic/experimental pattern, not a production strategy or market result. Future observation-frequency studies must hold decision/execution rules fixed or factorially separate them.; evidence_scope: Read-only source/artifact inspection. Inherited test receipts were not rerun by this specialist. No funded authority.

**Proposed method and architecture.** Preregister units, cash/holdings, information arrival, clocks, all parameter cases/seeds, cost components, terminal treatment, baselines, chronological partitions and stopping criteria. Keep all raw paths/trades and independent oracle. Compare observation vs decision cadence as separate factors and record negative value-of-information outcomes.

**Alternative approaches and simpler baselines.** Analytical fixed-path cost slopes, cash/buy-hold/fixed cadence/no-trade baselines and simple held-out comparisons before complex adaptive/RL selection.

**Data and compute requirements.** Permissioned point-in-time data with isolated confirmation custody; trial census, reproducible configs and executable manifests. Small synthetic runs can establish mechanisms at low compute cost.

**Economic feasibility.** TF-CAD-01 completed 5,040 trials and independently expressed arithmetic checks, but excludes market impact, realistic fills, financing and fixed operations costs. Real economic promotion requires new instrument-specific evidence.

**Integration and dependencies.** Scientific validation owner, immutable protocols, source/data hashes, cost/ledger contracts, future cohort governance and external review.

**Risks and failure modes.** Same-person oracle shares conceptual blind spots, favorable generator design, omitted market mechanisms, protected-data reuse, arbitrary annualization or declaring a point mean a market expectation.

**Implementation and maintenance.** Low for deterministic synthetic checks; medium/high for clean historical/prospective trials and independent custody. Avoid repeating optional tests once a concrete risk is resolved.

**Scientific and operational verification.** Independent cash-flow and exposure-P&L identities, terminal and cost sensitivity, no-edge/wrong-sign/break cases, all trial counts, blinded holdouts and source/implementation hashes.

**Acceptance, falsification and stopping.** Accept only claims supported by the evidence class. Reject promotion based on toy returns, missing terminal costs, hidden trial variants or unmatched information. Stop a new frequency study when preregistered economic/confirmation criteria fail.

**Confidence and evidence quality.** High confidence in reproducibility/accounting; limited same-author oracle independence explicitly disclosed; market efficacy remains unknown.

**Priority and prerequisites.** P0 scientific requirement; preserve existing protected confirmation schedules and never silently re-open them.

**Adopt/adapt/build/integrate/experiment/defer/reject.** adopt

