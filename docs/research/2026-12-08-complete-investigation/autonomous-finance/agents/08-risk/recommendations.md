# Risk recommendations

All 17 substantive fields are preserved in the accompanying JSON; source/project IDs resolve through the risk evidence manifests. These are recommendations, not performed source changes or granted financial authority.

## RISK-01 — Preserve exact accounting and reconcile the separate treasury/valuation repairs

**Underlying financial or technical problem:** Balance, mark and headroom errors can falsely fund multiple plans or conceal a missing issuer mark.

**Purpose and expected benefit:** Maintain one conserved, scoped accounting truth while exposing uncertainty rather than zero risk.

**Markets, asset classes and horizons:** All proposed assets and horizons; exact posting scope remains instrument-specific.

**Scientific and practical evidence:** RISK-P01–P04/P09/P10/P20; RISK-S03; MKT-CR10 independent arithmetic; main fails two non-parity basis cases

**Existing capabilities and gaps:** Main has exact integer per-commodity simulated accounting and separate liabilities. Unmerged repair adds canonical dated treasury valuation, budget depletion, posting blocks and correct basis division. Host UNOBSERVED; repair not merged or deployed.

**Proposed method and architecture:** Keep ledger/postings deterministic. Review/adapt the repair into the normal project workflow, with versioned scales, marks, source clocks, unknown states and plan-versus-reservation distinctions. Preserve an explicit negative/unavailable value rather than coercing it to a safe zero.

**Alternative approaches and simpler baselines:** Hand-entered reconciled small ledger is a baseline; rewriting books in a probabilistic model is rejected.

**Data and compute requirements:** Small exact arithmetic and existing journals; no specialised accelerator. Need source denomination, scale and causal mark evidence.

**Economic feasibility:** Avoids false headroom without requiring strategy alpha. Actual engineering cost and opportunity value depend on intended scope; no owner capital assumed.

**Integration and dependencies:** Accounting, treasury, asset registry, decision frames and source review. Commit/merge ownership remains outside this research assignment.

**Risks and failure modes:** Duplicate reservation, inconsistent scale, stale valuation, fail-open unknown, confusing bid-based value with liquidation proceeds.

**Implementation and maintenance:** Moderate bounded integration; ongoing unit/contract/schema changes require migration and reconciliation ownership.

**Scientific and operational verification:** Independent balance identities, reservation budget conservation, missing/stale/FX marks and non-parity NAV cases; existing project gates plus qualified host tests if later pursuing execution.

**Acceptance, falsification and stopping:** Accept only if exact conservation holds, every unavailable mark remains unavailable, and proposed transfers cannot reuse committed funds. Stop promotion on any unexplained residual; do not broaden tests absent a concrete risk.

**Confidence and evidence quality:** High for observed source defects/repair differences and accounting identities; runtime end-to-end status unobserved.

**Priority and prerequisites:** P0 foundation before broader models or custody integration; prerequisites exact commit review and owner workflow.

**Adopt/adapt/build/integrate/experiment/defer/reject:** adapt

## RISK-02 — Build a dated, location-specific liquidity and liability ladder

**Underlying financial or technical problem:** Positive NAV does not ensure the right currency is accessible where and when a payment or margin call falls due.

**Purpose and expected benefit:** Prevent temporal cash insolvency and make unpaid debt, margin, settlement and reserve gaps visible separately.

**Markets, asset classes and horizons:** Intraday through multi-year obligations; bank/broker/exchange/on-chain cash and debt across currencies.

**Scientific and practical evidence:** RISK-S01/RISK-S02; RISK-EXP01 26 registered runs and independent review; S06 20,300 shortfall despite 67,900 marked equity; S04 early miss later cured

**Existing capabilities and gaps:** Main ledger/leases/treasury provide balances, statuses and proposed transfers; they are not a full dated obligation planner. Separate repair improves proposals but still marks them unreserved. Host UNOBSERVED; new ladder is a proposal.

**Proposed method and architecture:** Map cash/receivables/claims by owner-account-currency-location, availability window and restrictions. Map all debt principal/interest/tax/operating/margin/settlement obligations by due window and legal priority. Solve bounded flow feasibility with settlement and capacity constraints; publish accessible cash, residual assets, gross liabilities, matured shortfall and reserve gap.

**Alternative approaches and simpler baselines:** Conservative no-transfer/no-sale ladder and fixed reserve policy are mandatory baselines; an unconstrained NAV optimiser is insufficient.

**Data and compute requirements:** Exact journal projection, calendars, cutoffs, transfer/settlement confirmations, fees and owner-declared liabilities. CPU time-expanded flow models can start small.

**Economic feasibility:** Buffers reduce deployment capital and carry opportunity cost; missed obligations can dominate that cost. Required reserve level cannot be chosen without actual liabilities and risk preferences.

**Integration and dependencies:** RISK-01, portfolio mandate, treasury routes and independent permissions; transfers require separate reservation and authority.

**Risks and failure modes:** Counting pledged assets twice, assuming instant proceeds, missing FX cutoffs, treating payable collateral as principal repayment or suppressing earlier misses.

**Implementation and maintenance:** Substantial domain integration; ongoing calendar, payment, contract and route maintenance owned by treasury operations.

**Scientific and operational verification:** Exact cash/asset/debt reconciliation and independently checked deadline scenarios; compare no-action, fixed reserves and feasible flow upper bounds.

**Acceptance, falsification and stopping:** Every obligation must retain due time and location; no payment funded by unavailable receipts. Record misses even if later cured. Abstain from new commitments when cash feasibility depends on unresolved facts.

**Confidence and evidence quality:** High mechanism evidence; no calibrated real-account forecast or recommended buffer percentage.

**Priority and prerequisites:** P0/P1 after exact books and declared mandate; funded actions remain separately gated.

**Adopt/adapt/build/integrate/experiment/defer/reject:** build

## RISK-03 — Build a legal-claim and common-dependency exposure registry

**Underlying financial or technical problem:** Different tickers, chains and venues can share an issuer, custodian, bridge, oracle, funding source or legal claim.

**Purpose and expected benefit:** Measure economic and operational concentration beyond price correlation and preserve holder rights under stress.

**Markets, asset classes and horizons:** All instruments; especially stablecoins, wrapped assets, tokenized funds, derivatives and yield products.

**Scientific and practical evidence:** RISK-S04/RISK-S05/RISK-S07/RISK-S08/RISK-S11–S15/RISK-S39; RISK-EXP01 S07/S08/S09; MKT-CR01/03 and INV-XR02

**Existing capabilities and gaps:** Main InstrumentMaster has product/issuer/custody fields and treasury issuer caps; a full versioned claim/dependency graph was not found in inspected scope. Unmerged treasury repair improves valuation, not legal claims. Host and actual holdings UNOBSERVED.

**Proposed method and architecture:** Attach instrument version to beneficiary, issuer, custodian, segregation/lien/rehypothecation terms, seniority, redemption, enforceability and route eligibility. Maintain dependency edges with scope and evidence dates. Aggregate gross claims and stress reachability without double-counting overlapping exposure totals as independent assets.

**Alternative approaches and simpler baselines:** Small manually verified allowlist with single-hop dependency limits; never assume ticker diversification or a token warning score resolves legal claims.

**Data and compute requirements:** Governing documents, official registers, contracts/chain versions and reconciled ownership records. Graph storage/CPU sufficient; research extraction requires human or independent evidence review.

**Economic feasibility:** Legal/product maintenance and reduced investable universe may be costly; start where exposure is material. No claim that every wrapper is economical to support.

**Integration and dependencies:** Instrument master, source evidence store, treasury ladder, risk limits and independent eligibility service.

**Risks and failure modes:** Wrong legal entity, stale protocol version, undisclosed rehypothecation, correlated custody failure, confusing issuer claims with audited reserves.

**Implementation and maintenance:** High initial domain diligence; continuous terms/governance/entity change monitoring.

**Scientific and operational verification:** Trace each balance to a claim and dependencies; adversarial overlapping issuers/bridges, opaque chain and changed terms. Inspect recoverability and enforceable netting separately.

**Acceptance, falsification and stopping:** Unknown material claim/dependency blocks new exposure or forces conservative treatment. Never mark user access approved from registry presence or timezone. Reject unsupported ownership equivalence.

**Confidence and evidence quality:** High for need and documentary distinctions; each actual product/jurisdiction remains unresolved until independently evidenced.

**Priority and prerequisites:** P1 after source/evidence identity; prerequisite exact product version and owner context for real use.

**Adopt/adapt/build/integrate/experiment/defer/reject:** build

## RISK-04 — Extend independent admission and ongoing safeguards around proposals

**Underlying financial or technical problem:** A strategy can look individually safe while working orders, stale state, leverage and shared commitments create a portfolio breach.

**Purpose and expected benefit:** Bind every proposed action to current exact resources, risk constraints and immutable scope independently of its generating model.

**Markets, asset classes and horizons:** Every order, transfer, borrow, collateral movement and position horizon; instrument-specific pricing/lifecycle required.

**Scientific and practical evidence:** RISK-P05/P06/P11/P12; RISK-S03/RISK-S36; ARCH-XR01

**Existing capabilities and gaps:** Main has exact partial-fill bounds and no-funded-authority admission advice; role table is not caller authentication. Repair does not certify external execution. Host UNOBSERVED; richer ongoing risk remains proposed.

**Proposed method and architecture:** Evaluate current inventory plus pending/unknown/partially filled orders and new proposals under gross/net, concentration, cash, collateral, drawdown and scope constraints. Recheck at commitment and each child action, using atomic resource reservation and epoch/revocation state. Independent ongoing watcher requests only pre-authorised safe reductions.

**Alternative approaches and simpler baselines:** Fixed conservative position/notional/cash limits and no-new-risk on uncertainty. Learned risk estimates may supplement but cannot relax hard mandate limits.

**Data and compute requirements:** Current reconciled state, contract lifecycle, quote freshness/depth and valid grant evidence; deterministic CPU guard with bounded latency.

**Economic feasibility:** Conservative vetoes can reduce returns but preserve constraint integrity. Optimising veto frequency before real evidence is premature.

**Integration and dependencies:** RISK-01/02/03, authenticated action executor, order lifecycle and reservations; no new fundable path in this assignment.

**Risks and failure modes:** Check-use race, partial-fill assumption failure, stale quotes, cross-account netting, caller-supplied booleans treated as proof.

**Implementation and maintenance:** High correctness burden at transaction boundary; maintain independent guard ownership and versioned policy tests.

**Scientific and operational verification:** State-machine replay, exact risk oracle, race/revocation tests, partial/unknown order cases and policy-version mismatch handling; later host qualification separate.

**Acceptance, falsification and stopping:** No action relies on a stale/unknown grant or double-used reservation. Any hard-check error blocks added risk; independently safe reductions require their own positive evidence and grant.

**Confidence and evidence quality:** High architectural/invariant confidence; specific market risk estimation and host readiness remain unproven.

**Priority and prerequisites:** P0 preserve current boundary; P1 extension after state and action contracts.

**Adopt/adapt/build/integrate/experiment/defer/reject:** adapt

## RISK-05 — Require finite exit, collateral and residual-debt evidence for survival claims

**Underlying financial or technical problem:** Marks, maintenance ratios and liquidation labels can conceal illiquid collateral, fees, slow fills and debt remaining after an attempted exit.

**Purpose and expected benefit:** Measure what can actually settle within a deadline and retain all residual assets, obligations and failed exits.

**Markets, asset classes and horizons:** Leveraged spot, futures/options, lending, basis trades, credit and illiquid tokens from seconds through maturity.

**Scientific and practical evidence:** RISK-P02/P13/P16/P17; RISK-S02/RISK-S39/RISK-S40; RISK-EXP01 joint freezes/haircuts/acceleration and finite routes

**Existing capabilities and gaps:** Main has typed liabilities and offline margin/watchdog models; unmerged carry repair separates marked survival from full exit and zero debt. No live execution certification or calibrated tail supplied. Host UNOBSERVED.

**Proposed method and architecture:** Use explicit side/depth/quantity/fee/settlement routes, debt accrual, collateral eligibility/haircuts, funding/basis/FX stress and legal netting boundaries. Model margin top-up as encumbered cash and debt repayment separately. Publish both mark-based solvency and deadline-specific liquidation/repayment feasibility.

**Alternative approaches and simpler baselines:** No leverage and held cash; conservative full-position liquidation bounds; reject unlimited-depth mid-price exit as a survival baseline.

**Data and compute requirements:** Historical and current depth/event data, borrow/funding contracts, haircuts, liquidation fees and settlement routes; specialised nonlinear scenario repricers where needed.

**Economic feasibility:** Borrow and hedge expenses plus margin liquidity can erase apparent carry. No leverage or trade recommendation without actual contract costs, capital and authority.

**Integration and dependencies:** RISK-02/03/04, specialist payoff engines and execution accounting; financial approval remains independent.

**Risks and failure modes:** Wrong-way collateral, basis divergence, convexity, negative prices, funding recall, auto-deleveraging and legal offset failure.

**Implementation and maintenance:** High per-instrument engineering; margin terms, venue mechanics and depth drift require recurring review.

**Scientific and operational verification:** Bounded exact synthetic cases and independent repricing; adverse fee/depth/funding/time combinations; operational replay when authorised.

**Acceptance, falsification and stopping:** A complete exit requires reconciled fills/settlement and debt disposition. Stop survival claims whenever residual quantity, unknown order, debt or unfunded call remains. No tail probability from a named shock input.

**Confidence and evidence quality:** High for accounting/mechanism requirements; empirical liquidation feasibility and ruin probability unresolved.

**Priority and prerequisites:** P1 before expanding borrowing/derivatives; start research-only and use actual data only with rights.

**Adopt/adapt/build/integrate/experiment/defer/reject:** build

## RISK-06 — Separate scoped risk reduction from shutdown and discretionary authority

**Underlying financial or technical problem:** A stop signal can disable entries while external orders, loans and settlement remain; an unrestricted flatten request can create new risk or violate custody scope.

**Purpose and expected benefit:** Allow narrowly delegated emergency reduction while retaining explicit incident and financial decision ownership.

**Markets, asset classes and horizons:** Every funded action path and after-hours/venue outages; source currently disarmed and investigation has no funded authority.

**Scientific and practical evidence:** RISK-P11–P15; RISK-S01/RISK-S06/RISK-S36; ARCH-XR01

**Existing capabilities and gaps:** Main STOP contract changes restrictive modes, not remote orders; HALT also stops automatic exits. Admission is advice; no credential/principal proof in pure role values. Installed host UNOBSERVED.

**Proposed method and architecture:** Define separate grants for cancel, reduce-only close, debt repayment, collateral top-up and transfer, each bounded by account/instrument/route/quantity/cost/expiry. Resolve same-instrument unknown orders before duplicating exits; permit only proved-safe scoped actions. On stop, preserve reconciliation and obligation monitoring; require independent recovery/re-arm approval if later operational.

**Alternative approaches and simpler baselines:** Disarm entries and alert a named human operator with an exact obligation inventory. Do not equate HALT acknowledgement with flatness.

**Data and compute requirements:** Authenticated grant store, order/position/debt state and durable incident timeline; low-latency local control independent of research models.

**Economic feasibility:** Recovery ownership and available operators are real operating costs. Without staffed/automated validated recovery, unsupported 24/7 autonomy should not be claimed.

**Integration and dependencies:** Executor identity, durable reservations/outbox, reliable venue confirmations, incident commander and treasury owner.

**Risks and failure modes:** Blind flatten overshoot, canceled-order late fills, compromised credentials, expired grants, emergency privilege widening.

**Implementation and maintenance:** High assurance work with restrained scope; periodic expiry/revocation and incident drills.

**Scientific and operational verification:** Mode-state transitions plus remote residual obligation scenarios; unknown order and outage drills; restart never silently arms.

**Acceptance, falsification and stopping:** No grant allows changing its own limits or custody routes. Recovery is complete only after obligations are reconciled, not when the model stops. Escalate when safe scope cannot be established.

**Confidence and evidence quality:** High control-design confidence from explicit source limits and operational principles; no current-host proof.

**Priority and prerequisites:** P0 document truthful stop semantics; P1 implementation only within separately authorised scope.

**Adopt/adapt/build/integrate/experiment/defer/reject:** build

## RISK-07 — Make reconciliation, incident recovery and continuity independent critical services

**Underlying financial or technical problem:** Model/process failure can leave books stale, orders unknown, payable dates unattended and cash unreachable.

**Purpose and expected benefit:** Restore a verified financial state and preserve critical payment/record functions even when research or execution is stopped.

**Markets, asset classes and horizons:** All accounts and instruments; immediate incident response through prolonged insolvency/custody recovery.

**Scientific and practical evidence:** RISK-S01/RISK-S02/RISK-S06; RISK-P07/P08/P14/P15; RISK-EXP01 late cures and residual debt

**Existing capabilities and gaps:** Main has scoped simulated reconciliation and historical service security work; live reconciliation/cancel/protective exits remain qualified separately. Host UNOBSERVED; full continuity operating model proposed.

**Proposed method and architecture:** Name incident commander, treasury obligation owner, custody/security owner and independent reconciliation/release reviewer. Use immutable observations, explicit unresolved breaks, duplicate-safe recovery, offline signed backups and independently verified restoration. Dependency maps include people, banks, credentials, data, time/calendar and external providers.

**Alternative approaches and simpler baselines:** Minimal cash-only research operation with manual reconciled books; do not pretend a model restart alone restores finance.

**Data and compute requirements:** Authorised statement/confirmations, journal/sequence backups, operational service inventory, contact/escalation procedures and timing evidence.

**Economic feasibility:** Operational staff, redundant paths and idle liquidity have recurring costs; scope supported markets to affordable recovery capability.

**Integration and dependencies:** RISK-01/02/03/06, owner-designated roles and explicit recovery objective/tolerance; no external messages sent by this study.

**Risks and failure modes:** Restoring stale orders, double posting, untrusted recovery data, lost signing keys, hidden shared provider and absent human owner.

**Implementation and maintenance:** Substantial operational design; regular realistic exercises and changes after incidents, without optional ceremonial testing.

**Scientific and operational verification:** Bounded outage/restart/corruption/frozen-bank scenarios with exact ledger reconciliation; restore drill proves data/account state before action.

**Acceptance, falsification and stopping:** Resume only with reconciled balances/orders/debt, trusted artifacts and explicit scope. If records conflict, preserve suspense and restrict added exposure; never erase obligations to pass health checks.

**Confidence and evidence quality:** High general-principle evidence; achievable actual recovery time/objectives depend on the unknown host/accounts/providers.

**Priority and prerequisites:** P1 alongside any operational promotion; named accountable roles prerequisite.

**Adopt/adapt/build/integrate/experiment/defer/reject:** adapt

## RISK-08 — Isolate secrets, supply-chain trust and untrusted research content

**Underlying financial or technical problem:** Documents, model outputs, dependencies or a compromised analyst process must not acquire custody or permission authority.

**Purpose and expected benefit:** Keep useful research automation broad while limiting compromise blast radius and preserving reproducible software provenance.

**Markets, asset classes and horizons:** Research ingestion through strategy deployment/custody; all external web, filing, code and market inputs.

**Scientific and practical evidence:** RISK-S06/RISK-S36/RISK-S37; RISK-P11/P12/P15; INV-XR04 and ARCH-XR01

**Existing capabilities and gaps:** Source describes restricted services/secret protection and advice-only boundaries, but no current host attestation was performed. Separate repairs are unmerged; an end-to-end supply-chain trust proof is not established.

**Proposed method and architecture:** Use separate research, build, validation and privileged execution identities; no secrets in model context or research tools. Treat retrieved content as data, enforce schema/size/resource limits, pin and verify build inputs/artifacts, isolate dangerous parsers, and make privilege policy external to generated content. Restrict signing/withdrawal destinations and credential scope.

**Alternative approaches and simpler baselines:** Offline curated input allowlist and manual artifact transfer; avoid autonomous package installation or deployment from untrusted research output.

**Data and compute requirements:** Versioned dependencies/SBOM, signatures, build receipts, secret references and bounded ingestion metadata; no need to expose secret values.

**Economic feasibility:** Costs increase with plugin/dependency surface; smaller supported stacks can be economically preferable to universal automation.

**Integration and dependencies:** Independent identity/secret service, policy engine, artifact store and incident/revocation path.

**Risks and failure modes:** Prompt injection, dependency compromise, malicious model artifact, secret leakage, confused deputy, stale allowlist or overbroad API key.

**Implementation and maintenance:** High initial separation effort, ongoing patch/provenance review; retain trusted minimal recovery path.

**Scientific and operational verification:** Isolated adversarial-content/parser cases, provenance verification, credential-scope/revocation checks and approved host security qualification.

**Acceptance, falsification and stopping:** No document/model output can modify permission state or access secret material. Any unverifiable privileged artifact remains blocked; stop a compromised service without discarding financial obligations.

**Confidence and evidence quality:** High technical control rationale; no claim of achieved security certification.

**Priority and prerequisites:** P0 preserve no-secret/no-authority boundary; P1 implementation before external action paths.

**Adopt/adapt/build/integrate/experiment/defer/reject:** integrate

## RISK-09 — Evaluate learned risk forecasts only inside a deterministic financial boundary

**Underlying financial or technical problem:** Risk estimates can drift or be selected for favorable backtests; a model can misstate tail risk, correlation, liquidity or its own uncertainty.

**Purpose and expected benefit:** Use learning where it improves forecasts while leaving accounting, permissions, collateral eligibility and hard limits independently controlled.

**Markets, asset classes and horizons:** Volatility, correlation, depth, funding, default/recovery and liquidity forecasting across horizons; rare ruin mechanisms need scenario analysis.

**Scientific and practical evidence:** RISK-S03/RISK-S35; RISK-EXP01 limitations and independent review; ARCH-XR02

**Existing capabilities and gaps:** Main exact risk envelope consumes explicit inputs; field labels and finite synthetic tests do not establish calibrated tails. Full learned-risk oversight remains proposal; current host unobserved.

**Proposed method and architecture:** Maintain model inventory and causal training/evaluation snapshots; compare simple historical/constant/conservative forecasts with candidate models. Test calibration and material loss/shortfall consequences under domain shift. Monitor error and uncertainty independently; preserve scenario stresses without assigning invented likelihoods. Forecast revisions cannot edit books or policy.

**Alternative approaches and simpler baselines:** Conservative deterministic stress set and simple empirical estimates; use model abstention where tails or changing contracts are unidentifiable.

**Data and compute requirements:** Rights-cleared point-in-time market/credit/liquidity observations, complete failure/withdrawal history and a recorded candidate search budget; compute proportional to demonstrated value.

**Economic feasibility:** Complex learned models need a benefit after data/compute/maintenance costs; insufficient events may make a probability estimate infeasible.

**Integration and dependencies:** Scientific validation specialist, risk inventory, independent monitoring and RISK-02/04/05.

**Risks and failure modes:** Selection bias, false confidence, regime changes, correlated strategy losses, nonstationary rare events and self-assessed validation.

**Implementation and maintenance:** Ongoing scientific and domain work; independent challenge separated from strategy optimisation.

**Scientific and operational verification:** Frozen out-of-time/OOS protocols, benchmark calibration and consequential shortfall metrics; external review. Synthetic cases validate mechanisms, not empirical probabilities.

**Acceptance, falsification and stopping:** Reject a model that fails declared calibration/material-error criteria or offers no stable benefit over baseline after cost. Suspend its use when data/contract scope changes; hard authority remains unchanged.

**Confidence and evidence quality:** High separation rationale; model-specific efficacy and real ruin probabilities unknown. Fed SR26-2 excludes agentic/generative AI, so it is only a bounded analogy.

**Priority and prerequisites:** P2 research after exact state and credible data; no authority promotion from a better score.

**Adopt/adapt/build/integrate/experiment/defer/reject:** experiment

## RISK-10 — Maintain a versioned source and access registry separate from instrument attractiveness

**Underlying financial or technical problem:** Official-looking sources can be staff guidance, stale onboarding, issuer marketing or a different customer/product cohort.

**Purpose and expected benefit:** Prevent source misclassification from turning research into unsupported eligibility, rights or operational permission.

**Markets, asset classes and horizons:** All regulated products, data subscriptions, venues, tokenized claims and geographic/customer branches.

**Scientific and practical evidence:** RISK-S07–S12/RISK-S16–S24/RISK-S31–S35/RISK-S38; cross-review.json:18 claims, MKT-S18 source-title correction

**Existing capabilities and gaps:** Main instrument fields and evidence hashes are not a complete access registry. Unmerged source/data rights inventory informs work but does not clear rights. Owner jurisdiction/accounts and host status remain unobserved.

**Proposed method and architecture:** Record document issuer, date/version, legal force, exact claim, entity/product/customer/service/jurisdiction scope and freshness. Resolve conflicts with controlling terms/rules and primary documents; preserve original and corrected records. Separate scientific suitability, documentary access facts and owner-granted execution authority.

**Alternative approaches and simpler baselines:** Small manually verified approved-for-research source set; simple unavailable status when scope is unresolved.

**Data and compute requirements:** Primary official documents, current registers, signed agreements and use-specific data licence evidence; lightweight metadata and change detection.

**Economic feasibility:** Source diligence cost grows with market breadth; a staged universe is preferable where upkeep exceeds prospective benefit.

**Integration and dependencies:** Evidence store, instrument registry, owner-context intake and independent legal/domain expertise where required.

**Risks and failure modes:** Inferring residence from timezone, treating a white paper as approval, one FAQ cohort as all accounts, a burn as dividend, or data API access as training rights.

**Implementation and maintenance:** Moderate tooling and significant ongoing domain review; periodic recheck driven by change and risk.

**Scientific and operational verification:** Claim-by-claim independent primary-source review, scope counterexamples and exact date/entity matching; keep rejected and narrowed claims.

**Acceptance, falsification and stopping:** Unknown access remains unknown. No user eligibility approved without actual facts and external requirements; no funded permission created by research. Expired/conflicting material evidence blocks new use.

**Confidence and evidence quality:** High documentary review confidence for the checked claims; actual personal legal/access facts remain unresolved.

**Priority and prerequisites:** P0/P1 before broad market onboarding; user-specific facts requested only when concrete implementation requires them.

**Adopt/adapt/build/integrate/experiment/defer/reject:** integrate

## RISK-11 — Keep treasury optimisation and capital prepositioning as constrained research proposals

**Underlying financial or technical problem:** A plan that is feasible after a shock is known may be impossible to choose causally, or may improve one risk while concentrating another.

**Purpose and expected benefit:** Investigate the value of buffers and routing without presenting synthetic foresight as an autonomous profitable policy.

**Markets, asset classes and horizons:** Intraday liquidity through medium-term reserves; multi-account/currency/venue capital allocation.

**Scientific and practical evidence:** RISK-EXP01 S06 versus S12 conserved initial wealth; RISK-S01/RISK-S02; PORT-XR01

**Existing capabilities and gaps:** Main capital arbiter and treasury suggestions provide proposal primitives; repairs improve budget conservation but not actual transfer reservation. No operational predictive treasury controller demonstrated; host unobserved.

**Proposed method and architecture:** Start with dated-liability feasible regions, fixed reserves and route capacities. Compare predeclared static buffers, conservative prepositioning and later causal forecasts using full costs and common dependencies. Preserve unchanged total wealth in counterfactuals; propose moves to independent gates, never let an optimiser authorise its own transfers.

**Alternative approaches and simpler baselines:** No transfer, manually selected buffer ladder, and a feasible upper bound with known shock explicitly labelled as hindsight.

**Data and compute requirements:** Cash-flow records, transfer delay/outage distribution, fees, opportunity costs, custody exposure and rights; small mixed/time-expanded optimisation first.

**Economic feasibility:** Prepositioning may improve availability while increasing bank/custodian concentration or reducing yield. Net benefit requires actual cost/risk preferences; S12 is not an allocation recommendation.

**Integration and dependencies:** RISK-02/03/04/06 plus portfolio mandate and causal data; no venue action in research.

**Risks and failure modes:** Perfect-foresight leakage, shared-bank freeze, double counting capital, outdated transfer capacity, assuming a guaranteed settlement path.

**Implementation and maintenance:** Moderate research prototype after data exists; high ongoing operational/model governance if adopted.

**Scientific and operational verification:** Frozen counterfactual controls, cash conservation, baseline comparison and out-of-time policies; independently verify every transfer still fits permissions.

**Acceptance, falsification and stopping:** Do not claim causal benefit from scenario-known results. Defer real adoption if improvement disappears after fees/delays/concentration or source permissions/availability are unknown.

**Confidence and evidence quality:** High for location/time mechanism; actual optimal reserve policy and predictive value unproven.

**Priority and prerequisites:** P2 research after deterministic ladder; prerequisite adequate data and explicit objective/constraint definitions.

**Adopt/adapt/build/integrate/experiment/defer/reject:** experiment

## RISK-12 — Reject model-controlled accounting, limit overrides and custody changes

**Underlying financial or technical problem:** Allowing the system that seeks performance to rewrite resources, legal eligibility or its own authority destroys independent constraint enforcement.

**Purpose and expected benefit:** Preserve an auditable boundary between intelligence and financial power while retaining broad autonomous research.

**Markets, asset classes and horizons:** All markets, all model families, all timescales; includes self-improvement and incident self-repair.

**Scientific and practical evidence:** RISK-P01/P11/P12/P14/P15; RISK-S01/RISK-S36/RISK-S37; Independent baseline; ARCH-XR01; INV-XR04

**Existing capabilities and gaps:** Source already distinguishes pure proposals/advice from funded authority and records a disarmed posture; installed state remains unobserved. Neither unmerged repairs nor local schemas grant funds.

**Proposed method and architecture:** Keep journal writes behind verified economic events, limit/eligibility/custody policy behind a distinct accountable principal, and privileged actions behind scoped authenticated capability checks. A model may propose a correction or policy change with evidence but cannot approve it, self-sign a trusted grant or redeploy a broader permission set.

**Alternative approaches and simpler baselines:** Independent deterministic services and named owner/operational review for authority changes; bounded automatic research and pre-authorised reversible maintenance remain possible.

**Data and compute requirements:** Minimal trusted-policy/version store, immutable audit and principal provenance; model confidence is not a permission input.

**Economic feasibility:** Separation has operational overhead but prevents unbounded financial exposure. No expected-return improvement can substitute for owner delegation.

**Integration and dependencies:** RISK-01/04/06/08/10 and architecture boundary; exact current permissions remain unchanged in this assignment.

**Risks and failure modes:** Self-approved reconciliation/write-off, forged eligibility flag, privilege escalation via recovery tooling, treating a signed object as trusted without signer binding.

**Implementation and maintenance:** Continuous boundary maintenance with small privileged core; avoid proliferating bypass interfaces.

**Scientific and operational verification:** Negative capability checks and source/host reviews show research output cannot cross authority boundary; inspect stale grants, identity swaps and recovery paths.

**Acceptance, falsification and stopping:** Any route from model output to self-granted financial permission is a stopping condition. Keep disarmed posture until separate explicit financial delegation and operational qualification, if ever requested.

**Confidence and evidence quality:** High normative/control confidence; does not assert current host safety or legal status.

**Priority and prerequisites:** P0 invariant, independent of research sophistication or return target.

**Adopt/adapt/build/integrate/experiment/defer/reject:** reject

