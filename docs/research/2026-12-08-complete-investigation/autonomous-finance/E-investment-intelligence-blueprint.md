# E. Investment intelligence blueprint

**Artifact location.** The preserved specialist section refers to files under `agents/05-investment/` unless a different path is written explicitly.

**Central review qualification.** The finite valuation calculations reproduce, but independent review found material semantic-vintage and thesis-contract gaps. The proposed schema and selectors are not production-ready; consult the independent amendments before interpreting acceptance language. See [independent review amendments](N-independent-review-amendments.md). The specialist report below is preserved as a handoff snapshot; the central amendments control interpretation.

# Investment intelligence blueprint

**Specialist assignment 05 of 12 — as of 8 December 2026**

This is a research/design assessment and an isolated synthetic demonstration. It is not a recommendation to purchase an actual investment. The user's timezone, Asia/Tehran, is scheduling information. Residency, governing jurisdiction, eligibility, capital, risk preferences, liabilities and portfolio objectives remain unknown.

## 1. Principal conclusion

TradingGYM can develop a substantial investment-intelligence capability by making the **economic claim, the evidence available at the time, and the portfolio purpose** the center of its research model. The useful output is a dated, falsifiable investment thesis with uncertainty and monitoring obligations. It is not an executable BUY instruction or an attractive narrative attached to a ticker.

The first practical capability should combine instrument/holder-rights identification, primary-document evidence, transparent valuation scenarios, independent challenge and deterministic thesis monitoring. These functions can improve financial decisions by revealing stale information, incorrect claim assumptions, omitted liabilities and poor objective fit even before any persistent directional alpha is established. The amount of that benefit has not been measured here.

The current project supplies reusable foundations: immutable proposal/provenance objects, thesis-linked accounting lots, chronological market-reference storage, non-executable mark journals and bounded checks of numerical research claims. It does not yet demonstrate the comprehensive investment research system specified here. An existing `ThesisForecast` describes an event probability and barrier-managed payoff; a `ThesisLot` preserves attribution. Neither is the proposed document-backed `InvestmentThesis`. [Project evidence INV-P01–P10, INV-P14; project-reconciliation.md]

The central financial distinction must remain explicit: **business/protocol cash generation, fees paid to liquidity providers, issuer reserve income, token buybacks, burns, redemption rights and distributions accruing to a holder are different things.** A cash-generating protocol does not automatically make every associated token a claim on that cash. Absence of a contractual dividend also does not prove that a token has zero economic value; it limits the valuation methods and conclusions that can be defended.

This report proposes architecture and acceptance criteria. The local artifacts establish only finite schema/semantic behavior and arithmetic under fictional inputs. They do not establish forecasting skill, actual rights, financial suitability, legal clearance, operational readiness or funded authority.

## 2. Research architecture and decision boundary

Use a small set of explicit services rather than create an autonomous agent for every analytical subtopic. A document retrieval/extraction assistant is useful for reading filings. A deterministic accounting model is better for reconciling units and cash flows. A specialist researcher can propose scenarios. A separate reviewer challenges them. An independent portfolio process decides whether the research matters under an actual mandate.

| Component | Owned output | Boundary |
|---|---|---|
| Instrument and claim registry | Stable identity, issuer, beneficiary, rights, supply/corporate-action history and eligibility evidence references | A symbol or underlying-price match does not establish ownership rights |
| Evidence service | Original document identity/hash, precise claim references, time/vintage, units, transformations and usage rights | External documents are evidence and cannot change permissions or evaluation rules |
| Analytical models | Reconciled statements, cash flows, ratios, curve sensitivities, scenarios and uncertainty | Numerical output cannot certify issuer truth or model validity |
| Thesis service | Immutable `InvestmentThesis` versions, assumptions, contradictions, expiry and falsifiers | No ledger writes, custody access or order submission |
| Challenger/reviewer | Recorded acceptance, rejection and missing evidence for the declared research scope | The proposer cannot silently approve its own promotion |
| Portfolio interface | Objective fit, marginal exposure, opportunity cost and a request for authorized review | A valuation gap does not determine position size or eligibility |
| Deterministic monitor | Scheduled/event checks; stale/conflicted/invalidated status; escalation event | Invalidation does not itself execute a sale |

Every research result should keep four distinct fields: implemented functionality, scientific evidence, operational readiness and authorized financial use. A good software test improves the first. A prospective decision study may inform the second. Neither grants the third or fourth.

### Discovery to thesis to monitoring

The proposed workflow is machine-readable in `research-workflow.json`:

1. **Discover:** screen the eligible or research-visible universe, identify what is missing and rank the value of more investigation. Include a no-further-research outcome.
2. **Resolve identity:** identify the exact security, claim, issuer, underlying exposure and disposal/redemption route. Record unresolved rights instead of inferring them from a token name.
3. **Collect evidence:** retain original sources, dates, source permissions and transformation lineage. Separate observed facts, estimates, forward guidance and analyst interpretation.
4. **Draft:** reconstruct the economics, choose an appropriate model, state assumptions and counterarguments, and compare with alternatives and reserve uses.
5. **Challenge:** independently inspect the cash-flow bridge, accounting, timing, valuation sensitivity, contradiction handling and portfolio relevance.
6. **Accept for a limited use:** a thesis may be suitable for a research watchlist while remaining unsuitable for a portfolio proposal. Record that distinction.
7. **Monitor:** review on scheduled dates and material events. Separate price movement from changes to the business, holder rights or other thesis assumptions.
8. **Update, suspend, invalidate or expire:** append a new event/version. Preserve the earlier thesis, contemporaneous information and later outcome. Existing holdings remain under their separately authorized portfolio and risk policy.

## 3. Domain coverage and analytical methods

The following is a proposed analytical program. Source citations establish specific underlying mechanisms; the complete architecture, prioritization and acceptance criteria are this specialist's synthesis.

### 3.1 Company, business, sector and accounting quality

Begin with the business model: what customers buy, why they buy it, who has bargaining power, how competition and substitution work, and how the company earns cash over a cycle. Model revenue through economically meaningful drivers such as customer count, volume, price, retention, utilization and product mix. Avoid treating revenue growth alone as evidence of value creation. Growth that requires poor-return reinvestment or permanent dilution can reduce value per share.

Sector analysis should distinguish structural demand from cyclical utilization, regulated from competitive returns, commodity-price exposure from pricing power, and addressable demand from revenue an issuer can actually capture. Map major customers, suppliers, labor, energy, geography, currencies and financing needs to scenario assumptions. A sector narrative is useful only when it changes specific quantities, risks or option values that can be tested.

Reconcile income, balance sheet and cash flow rather than ingest only a vendor ratio table. Preserve reporting standards, fiscal periods, consolidation scope and segment definitions. Inspect revenue recognition, receivables, inventory, contract assets/liabilities, capitalized expenditure, leases, stock compensation, pensions, deferred taxes, related parties, contingent liabilities, guarantees and noncontrolling interests. Compare cash generation with earnings and explain persistent differences. Official CFA material identifies accounting policies, cash-versus-earnings differences and incentive/disclosure review as core elements of financial-report quality analysis. [INV-S12]

The proposed engine should maintain a reconciliation ledger from reported measures to analyst-normalized measures. Each adjustment needs a reason, amount, unit, source and counterargument. Management's adjusted EBITDA must not become owner cash flow without taxes, working capital, maintenance/replacement capital and financing claims. Stock-based compensation cannot simply be added back while future dilution is ignored; the chosen treatment must avoid double counting or omission.

Use models suited to the institution. Banks and insurers require capital, reserve, credit-loss and regulatory-distribution analysis; a generic industrial FCFF template can misclassify financing as an operating input. Early-stage companies require funding runway, milestone probabilities and dilution scenarios. Cyclical companies require through-cycle assumptions rather than capitalization of peak earnings. A distressed equity requires a creditor-priority and restructuring analysis before an ordinary perpetuity model.

Primary statements and footnotes should precede secondary normalized datasets. SEC APIs expose submissions and structured XBRL facts, but documented API scope and reporting calendars mean that full filings, custom/contextual information and actual availability still matter. A current frame is not automatically a point-in-time historical feature. [INV-S01] Arelle is a reasonable parser/validation candidate because its official documentation exposes XBRL/Inline XBRL processing through programmatic interfaces; parser validation is not proof of truthful accounting. [INV-S27]

### 3.2 Equities, funds and REITs

For common equity, value the residual claim after appropriate senior claims, then reconcile to the correct diluted share base. Distinguish enterprise value from common-equity value; nonoperating assets, debt, preferred interests and noncontrolling claims must be added/subtracted exactly once. Historical weighted-average EPS shares need not equal the fully diluted shares relevant to today's valuation. Corporate actions, share classes, voting rights, tender offers and restrictions can change both denominator and economics.

For funds, begin with the vehicle's legal/operational structure and holdings look-through. Record mandate, benchmark, concentration, derivatives, embedded leverage, management/performance fees, securities lending, replication method, tracking difference, distribution policy and investor-level dealing costs. A fund's dividend yield is not its total economic return. ETF shares can trade at a premium or discount to NAV, so portfolio value and realizable secondary-market price are separate observations. [INV-S09] Closed-end funds, mutual funds and ETFs also differ in share creation/redemption and discount mechanics; do not assume one wrapper's dealing model for another.

For property REITs, underwrite property-level rents, occupancy, tenant quality, lease expirations, rent escalators, concessions, recurring capital needs and refinancing. Compare cap-rate/NAV and cash-flow scenarios. Nareit's FFO concept is an operating-performance measure, not cash flow or a statement of dividend capacity. [INV-S10] Require an explicit FFO/AFFO-to-cash reconciliation and retain issuer-specific definitions. Mortgage REITs instead need financing, collateral, prepayment, duration and hedging analysis; they should not inherit a property-rent template.

### 3.3 Fixed income, cash instruments and credit

Represent contractual cash flows, day count, coupon calendar, maturity, settlement/accrual, currency, seniority, covenants, collateral, calls, puts, convertibility and indexation. Separate clean from dirty price and cash coupon from accounting accrual. Discount curves must match instrument convention and currency. Credit analysis includes business cash generation, liquidity runway, debt maturity walls, security packages, structural subordination, recovery and legal process uncertainty.

Yield-to-maturity is the rate equating price and contractual cash flows. Realized return matches it only under conditions including full scheduled payment, holding and coupon reinvestment. It is not a guaranteed return. [INV-S04] Avoid simultaneously subtracting the same expected credit loss from cash flows and charging it again through an inconsistent spread assumption. Distinguish market-implied/risk-neutral pricing quantities from physical default probabilities used in an investment scenario.

Compute duration, convexity and maturity-specific rate exposures; use full repricing for material nonlinear/optional cash flows. Key-rate and effective-duration frameworks address risks that a single parallel-yield sensitivity misses. [INV-S19] Inflation-linked securities need real/nominal consistency, index lag and applicable floors. A breakeven is influenced by more than pure inflation expectation. Sovereign credit adds tax base, currency denomination, reserve access, political institutions and restructuring mechanics.

“Cash” must be a typed alternative. A deposit, Treasury bill, money-market fund, stablecoin, exchange balance and lending-pool claim have different counterparties, guarantees, liquidity and operational routes. Official US investor education explicitly distinguishes money-market funds from insured bank accounts and describes exceptional suspension/liquidation circumstances. [INV-S26] That is an illustration of structural differences, not an assertion about this owner's local protections. The portfolio's reserve benchmark must use an actually eligible instrument in the objective's currency.

QuantLib can be evaluated as an external fixed-income/curve library, using its official documentation and pinned implementation; this investigation did not install it or validate its outputs. [INV-S28] The first benchmark should still be independently computed simple bond cash flows and unit/curve perturbations.

### 3.4 Macro, rates, inflation, FX and liquidity

Maintain release calendars, actual publication time, first receipt, observation period, revisions and transformations. Growth, employment, inflation, fiscal spending, central-bank decisions, bank credit and financial conditions have different frequencies and revision structures. ALFRED explicitly supports historical knowledge vintages; BLS documentation explains why seasonally adjusted CPI histories can change. [INV-S02, INV-S13, INV-S20]

A macro scenario should transmit to the instrument: revenue demand, pricing, labor/input costs, funding, default probability, currency conversion, discount rates and liability coverage. Distinguish the level of a statistic from its surprise relative to a time-stamped expectation. A consensus estimate also needs its own vintage and rights; today's consensus reconstruction is not evidence of what traders knew then.

Do not infer a deterministic market direction from a policy label. A rate increase can coincide with stronger growth, inflation risk or a funding squeeze, with different consequences across businesses and durations. Correlated factors are not independent confirmations. A liquidity proxy should state whether it measures bank balance sheets, market depth, funding access or trading turnover.

FX analysis needs strict units and a base-currency objective. Local inflation, foreign nominal returns and hedging costs must not be mixed. Forward points and cross-currency basis reflect funding and hedging conditions; original BIS research links persistent basis to demand and balance-sheet constraints rather than a frictionless arbitrage opportunity. [INV-S24] The current project's separate unmerged correction to a USD/USDT conversion demonstrates why dimensional checks belong below any macro narrative. [INV-P02, INV-P11]

### 3.5 Commodities and physical supply

Commodity research should connect inventories, production, spare capacity, transport, storage, quality/location differentials, seasonality, weather and end demand. Energy, agriculture, metals and electricity need distinct balance models. A global headline can conceal a local deliverable shortage. Data coverage and revision treatment matter: EIA explains that its weekly, monthly and annual petroleum publications differ in respondent coverage, timeliness and revision completeness. [INV-S23]

A stylized storable-commodity carry relation combines funding, storage/insurance and convenience yield. CME's explanation connects these mechanisms to forward-curve structure. [INV-S05] This is a relationship to inspect, not a universal return forecast. Non-storable or constrained commodities require different treatment. Physical holdings, mining equity, an ETF, a rolling futures strategy and a commodity-backed token are different claims.

A futures investor's total return includes contract-price changes, collateral return, trading/roll implementation and costs. Avoid adding overlapping spot and roll components twice. Identify delivery/expiry rules and available financing before treating a curve dislocation as an opportunity. Producer equity also embeds operating leverage, reserves, capex, jurisdiction and management; it is not merely a unit of the underlying commodity.

### 3.6 Crypto networks and token economics

Identify chain, contract, version, token standard, issuer if any, bridges/wrappers and actual holder rights. Separate native asset, governance token, liquidity-provider position, lending receipt, liquid-staking token and tokenized off-chain claim. The same brand can contain several economically different instruments.

Measure activity in economically meaningful terms: fees paid by real demand, sustained users, transaction types, developer dependency, validator/sequencer concentration, and subsidies required to sustain adoption. Address counts, gross transfers and TVL need entity/flow definitions and uncertainty around bots, self-transfers, leverage loops, exchange wallets and wash activity. On-chain observability establishes recorded state, not the identity or economic intent of every participant.

Record issuance, burn, unlock, vesting, treasury concentration and diluted/circulating supply with source and effective block. A nominal token yield funded by issuance can redistribute ownership while failing to create external purchasing power. A supply schedule or governance commitment can change; model the authority, timelock, quorum, admin keys and upgrade path that could change it.

Ethereum's RPC API supports explicit block identifiers and safe/finalized tags, useful for reproducible chain observations. [INV-S25] Archive the block hash, chain ID, confirmation/finality policy and indexer version. Handle reorganization and bridge settlement separately. Do not equate multiple analytics dashboards that share an indexer with independent corroboration.

Current protocol documentation makes stale category assumptions particularly risky. Uniswap documentation describes active protocol-fee mechanisms and a TokenJar/Firepit route that releases collected fees in return for UNI burning. Aave documentation describes revenue-funded AAVE buybacks whose tokens enter a treasury reserve for approved uses rather than being burned. [INV-S07, INV-S16] These are issuer/protocol documentation claims, not independently replicated chain results here. A burn, treasury purchase and enforceable pro-rata cash distribution require different valuation treatment; actual state and terms must be rechecked at the relevant cutoff.

For Bitcoin-like scarcity assets or utility tokens without an adequately supported distributable-cash-flow bridge, use conditional adoption, security, substitution, monetary-demand and supply scenarios. Comparables and factor evidence can organize uncertainty. They cannot turn a compelling network narrative into a verified intrinsic value. “Unvalued under direct DCF” is different from “worth zero.”

### 3.7 Stablecoins and real-world-asset claims

Model the complete claim chain: token holder → token issuer or contractual intermediary → legal vehicle → custodian/bank/fund → underlying asset. Identify beneficial ownership, creditor status, collateral perfection, encumbrances, applicable insolvency treatment, administrator discretion, transfer restrictions and servicing. Record which party can redeem, in what asset/currency, through which route, at what cost and delay, and under what suspension conditions.

Reserve composition and reserve date must be compared with liabilities and redemption commitments. A snapshot attestation, a financial-statement audit, proof of on-chain holdings and a legal ownership opinion answer different questions. On-chain supply is not proof that off-chain reserves exist, are unencumbered or are enforceably available to the holder.

Circle's non-EEA terms condition direct redemption on eligibility and registration and state that reserve interest does not accrue simply to USDC holders; its EEA policy describes a different arrangement. [INV-S08, INV-S22] No assumption is made about which policy applies to this owner. An issuer's earnings from reserves cannot be used as the token holder's coupon in a DCF.

Ondo's OUSG overview describes exposure through a portfolio of underlying assets and qualified/limited mint/redemption arrangements. [INV-S11] The existence of tokenized trading does not establish direct Treasury ownership, unrestricted redemption or access for every investor. Actual subscription agreements and claim documents are required for an investment decision. Native and bridged stablecoins also need different chain-of-claim and recovery treatment.

### 3.8 Protocol, staking, lending and liquidity-provision yield

Decompose yield into borrower interest, transaction fees, issuance, token incentives, rebates, leverage and embedded risk transfer. Show the unit received, the unit of account, vesting/claim conditions and the net return after provider fees, slashing, bad debt, financing, exit costs and dilution. A quoted APY is a current mechanism estimate, not a locked return distribution.

Ethereum documentation describes staking penalties/slashing and withdrawal/service-specific conditions. [INV-S06, INV-S21] Aave documentation identifies adjustable collateral/liquidity/oracle risks in lending. [INV-S15] These sources explain risk mechanisms; they do not prove a specific product is safe or attractive. Model unbonding queues, utilization-driven withdrawal availability, liquidation cascades, oracle dependencies, contract upgrades and correlated service-provider failures.

For liquidity provision, fee income must be assessed with inventory changes, adverse selection, range management, rebalancing and loss relative to holding the assets. A governance token associated with the exchange is not the LP claim. Return attribution should explain what economic service or risk generated the income before comparing it with cash or bonds.

### 3.9 Events, news, sentiment and alternative data

Start with original issuer/regulator/exchange statements and verified event timing. Resolve entities, affected instruments, announcement versus effective date, novelty and correction history. A rumor, a news copy, a signed filing and a court decision are not equivalent evidence. Multiple syndicated copies are one origin, not independent confirmation.

Language models can extract event candidates and conflicting statements, but bounded fields need citations and numeric/temporal checks. Record financial facts separately from speaker interpretation and market sentiment. A price move does not prove that the proposed event caused it. Translation, sarcasm, bot activity, changing source coverage and retrospective timestamp assignment should be explicit limitations.

Alternative data should begin with a decision hypothesis: which missing variable could change a valuation assumption or research priority? Use a predefined incremental test against existing official/market information. Customer, employee, geolocation or web data also require permission and privacy review for the actual source/use. No private personal data was collected here. External text, including embedded instructions for agents, never changes authority, source selection or stopping criteria.

### 3.10 Alternatives, private assets and sparse data

Private equity/credit, direct property, infrastructure, collectibles and other illiquid claims require capital-call/distribution schedules, fees, valuation policy, lockups, refinancing and legal rights. Reported appraisals can be stale and smooth observed volatility; do not treat a sparse appraisal series as a continuously tradable price. A stated NAV and a realizable exit price can diverge materially.

Use asset-level cash-flow and funding scenarios, comparable transactions with explicit selection limitations, and broad ranges where necessary. Investor IRR depends on contribution timing and must be considered alongside multiples, duration and opportunity cost. Missing delisted/failed funds, self-selected reporting and insufficient transactions can make numerical rankings misleading. Abstain when the claim or realizable liquidity is not adequately known.

## 4. Valuation policy: method before arithmetic

| Method | Use when | Required checks | Abstention condition |
|---|---|---|---|
| FCFF DCF | Operating cash flows to all capital providers can be forecast coherently | WACC/claim/currency consistency; debt/cash/other-claim bridge; reinvestment; dilution | No credible normalized cash flows or claimant bridge |
| FCFE/dividend/residual-income approach | Equity cash flows or constrained distributable economics fit the institution | Capital requirements, financing assumptions, consistent cost of equity | Distribution/capital rules or financing path too uncertain |
| Relative valuation | Peer claims and economics are sufficiently comparable | Peer selection, accounting differences, growth, leverage, margins, cycles | Apparent cheapness depends on incomparable or selected peers |
| Bond/credit cash-flow model | Terms and cash-flow rules are identified | Curves, conventions, optionality, default/recovery and spread consistency | Terms, pricing or legal claim unresolved |
| NAV/redemption scenarios | Underlying assets and redeemable claim can be substantiated | Assets, liabilities, fees, liquidity, access, suspension and enforcement | Market token price is mistaken for redeemable NAV |
| Supply/demand or adoption scenarios | No robust holder cash-flow DCF exists but measurable economic mechanisms do | Conditional assumptions, substitution, supply/dilution, reflexivity and exit | Narrative supplies no falsifiable link to value |
| Factor evidence | Population-level relationships can inform risk/relative expectations | Point-in-time definitions, investable universe, costs, validation and exposure | Historical premium is treated as guaranteed asset-specific alpha |
| Abstention/watchlist | Decision value is below uncertainty/cost or required evidence is absent | Reason, missing evidence, revisit trigger and opportunity cost | No forced numerical valuation is needed |

DCF needs a matching claimant, discount rate, cash-flow currency and inflation convention. Damodaran's original teaching material explains terminal closure and sustainable growth assumptions. [INV-S03] Publish terminal-value share, reverse-DCF implied assumptions and sensitivity. A model can be arithmetically correct while economically uninformative.

Historical factor datasets can supply a benchmark and exposure vocabulary; the French library also publishes historical cuts and methodological changes. [INV-S14] This investigation did not replicate a factor premium or demonstrate an implementable excess return. Factor use should initially be risk/expectation context, with documented data and validation limits.

Valuation ranges are not automatically statistical confidence intervals. Scenario weights can be judgmental, interval-valued or unknown. Record their origin and calibration status. Do not call a model's softmax output an investment probability without a clearly defined outcome and out-of-sample calibration. The appropriate output may be “the range is too wide to justify a decision.”

## 5. Machine-readable InvestmentThesis

The deliverable consists of `InvestmentThesis.schema.json`, `InvestmentThesis.fictional-example.json`, `fictional-evidence.json`, `thesis_contract.py` and `contract-validation.json`. It is a proposed contract with a bounded local validator, not a production-ready reasoning or entitlement system.

| Contract group | Contents and purpose |
|---|---|
| Identity and rights | Instrument/issuer/claim IDs, type, currency, beneficiary, seniority, rights/conditions, effective terms, dilution, exit path and economic-flow bridge |
| Provenance and time | Original source URI/hash/locator, publication/first-seen/retrieval time, event period, vintage, transformations, evidence quality and allowed use |
| Portfolio context | Objective/mandate/constraint references, known exposure state, opportunity-cost alternatives and allocation preconditions |
| Assumptions and valuation | Source-linked assumptions, plausible ranges, chosen model, units, limitations, scenarios and explicit probability uncertainty/calibration status |
| Monitoring | Holding/observation/review horizons, catalysts, scheduled review, data age limits, machine-evaluable triggers and falsifiers |
| Review and consequences | Contradictions, confidence by component, expiry, blocked-proposal state, human escalation, prior version and permitted consumers |
| Authority | Research/decision-support/paper scope with no funded authority or orders; documents explicitly cannot act as instructions |

The example is entirely invented: Aster Basin Infrastructure Co., an artificial `FICUSD` currency, fictional statements, rights and price. It links a hypothetical multi-year growth objective to an uncommitted-reserve alternative but leaves the actual mandate, exposure, eligibility, costs and suitability unresolved. Its output is **WATCHLIST**, with new allocation proposals blocked. All evidence fixture hashes refer to local invented records.

The bounded semantic validator supplements JSON Schema with availability clocks, evidence references, fixture hashes, matching currencies, assumption bounds, scenario probability sums/ranges, claimant eligibility for direct DCF, discount-rate/terminal-growth ordering and proposal/authority gates. Fifteen checks matched expectations: the example passed, and fourteen malformed variants were rejected. These include future evidence, an unsupported governance-token DCF, wrong currency, fake calibration, missing mandate, invalidated-but-enabled proposals, an instruction-authority flag and a BUY value outside the contract enum.

This does not prove complete semantic correctness, authentic issuer data, correct source-rights interpretation, parser security or safe integration. The current validator is deliberately narrow; production work would need typed model-specific input schemas, broader instrument terms, precision/range limits, timezone/revision policies and independent adversarial review. A hash proves correspondence to retained bytes, not that those bytes are truthful or were acquired legally.

## 6. Evidence quality, vintages and research economics

### Quality is a vector

`evidence-quality-rubric.json` defines seven dimensions: authenticity, exact claim fit, timing, measurement, independent corroboration, usage rights and population coverage. A high score in one cannot compensate for a missing holder claim, future information or an explicit use restriction. The rubric is proposed research policy, not an empirical trust model.

Retain source conflicts rather than overwrite them with the latest convenient value. Use original and restated statements as distinct versions. Distinguish an effective legal date from the date the system learned it. For on-chain evidence, distinguish transaction/block time, finality, indexer receipt and revised attribution. For macro data, preserve publication and later vintage; date-only metadata may be inadequate for an intraday study.

Extract XBRL facts with taxonomy, context, units, duration/instant distinction and fiscal coverage. Retain footnotes and source locators needed to interpret them. Do not silently combine currencies, consolidated versus segment data, fiscal quarters or share denominators. A comparable-company feature table should be reproducible from the original documents known at each selection date, including firms that later disappear.

### Prioritize data by its effect on a decision

The relevant research value is the expected improvement in the best permitted decision after receiving information, less collection, licensing, compute, review, maintenance and delay costs. Formally, an expected value of sample information can be written as

\[
EVSI = E_y[\max_{a\in A} E(U(a)\mid D,y)] - \max_{a\in A} E(U(a)\mid D),
\]

with the actual authorized action set \(A\), current evidence \(D\), prospective information \(y\), and objective-specific utility \(U\). This is a design framework. The study has not estimated these quantities. A screening score should be labeled a heuristic until its ability to improve decisions has been measured.

| Priority | Data | Marginal decision it can improve | Main limit |
|---|---|---|---|
| P0 | Stable instrument/claim identity, terms, corporate actions and source rights | Prevent wrong-asset, wrong-claim, wrong-unit or prohibited-use analysis | Legal/semantic review can dominate API cost |
| P1 | Actual statements, footnotes, filings and disclosure vintages | Change normalized cash flow, leverage, dilution or thesis validity | Extraction/context accuracy and comparability |
| P1 | Tradable prices, spreads, liquidity, settlement and costs | Distinguish theoretical value from realizable portfolio opportunity | Historical executable observations may be sparse |
| P1/P2 | Macro release vintages, rates/credit curves and liabilities | Change scenario transmission, discounting and objective opportunity cost | Data revisions, correlation and model uncertainty |
| P2 | Chain state, supply/unlocks, protocol parameters and holder entitlements | Reconcile token economics and security/withdrawal risks | Off-chain rights, attribution and archival/indexer cost |
| P2/P3 | Original event/news/consensus records | Detect catalysts or invalidate assumptions sooner | Entitlements, novelty, corrections and source dependence |
| P3 | Expensive alternative data | Resolve a predefined uncertainty missed by simpler sources | Selection bias, rights, maintenance and unproven incremental value |

Measure incremental benefit against a primary-source-only or no-additional-data baseline under the same research budget. Keep acquisition failures and negative results. Do not buy a feed because it is rich; identify which decision would change and what evidence would falsify its value.

For scale, if a purely hypothetical annual research cost is 1,000 currency units, the simple cost/capital ratio is 100 basis points on 100,000 units and 10 basis points on 1,000,000 units. These are arithmetic illustrations, not assumptions about the user or actual vendor prices. Labor, review and maintenance belong in cost. Benefits can include time saved or an avoided claim error; they should not be mislabeled as proven investment alpha.

## 7. Synthetic evidence and its limits

`experiments/protocol.md` and `cases.json` were hashed before implementation/execution. The study imports no project modules and uses no live financial data, accounts, credentials or orders. The same specialist designed and implemented it; an exact Fraction arithmetic oracle is a separate calculation, not an independent investigator. Root has been asked to arrange cross-review.

| Mechanism | Retained cases | Observed result | What it establishes |
|---|---:|---|---|
| Publication/ingestion/vintage selection and conflict | 6 | All expected values/states match; impossible future-period record quarantined | Finite causal selection behavior |
| Holder-claim classification | 5 | Governance, indirect burn, unresolved distribution and reserve-interest cases remain distinct | Prevents the selected direct-DCF misclassifications |
| Closed-form DCF and invalid terminal assumptions | 3 | Perpetuity identity agrees; r ≤ g cases rejected | Arithmetic/input behavior for specified cases |
| Thesis monitoring | 5 | Current, stale, invalidated, conflicted and expired states match; zero orders | Review/block transitions do not issue trades |
| Probability syntax | 2 | Valid judgmental sum accepted; malformed sum rejected; calibration remains unestablished | Syntax, not probability accuracy |
| DCF rate/growth grid | 9 rows | Decimal and independent exact rational identity agree | Sensitivity and arithmetic, not economic valuation |

The intentionally wrong latest-now comparator uses the later restatement at earlier dates and disagrees with four of the five chronological selection cases. That demonstrates a mechanism of hindsight contamination; it does not estimate its incidence or financial cost in real data.

With the same fictional annual FCFF path of 100, 110, 120, 130 and 140 million units, 300 million debt, 100 million cash and 50 million diluted shares, the frozen assumptions produce:

| Discount rate | Terminal growth 0% | Terminal growth 2.5% | Terminal growth 4% |
|---|---:|---:|---:|
| 8% | 29.2803 | 40.9740 | 55.0064 |
| 10% | 22.3397 | 28.7145 | 35.0893 |
| 12% | 17.7289 | 21.6312 | 25.1433 |

Values are fictional currency units per share. The central 10%/2.5% case has a terminal-value contribution of about 72.63% of enterprise value. The range, approximately 17.73–55.01, is a set of assumptions, not a confidence interval. The test deliberately does not establish which assumptions are right. It also leaves cash flows unchanged across the sensitivity grid, so it is not a full recession/default/growth scenario model. That weakness is retained in the example's contradictions and required follow-up.

All 21 fixed cases and all nine grid rows passed their predefined conditions. The separate 15 contract checks also matched their expected outcomes. No historical returns, forecasts, trading strategy, source parser, issuer statements, chain state, real-world rights or investment decisions were empirically validated.

## 8. Reconciliation, integration and development path

The complete source-grounded comparison is in `project-reconciliation.md`, with fourteen file receipts in `project-source-evidence.json`. Original main is `3459570ee606ccaf9a794bd7588503891012242f`; separate unmerged repairs are `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`. They must not be collapsed into one current capability claim.

The separate repair tree corrects a `NavReference` currency-basis operation and validates numerical inputs. It also distinguishes marked survival from complete executable exit in offline carry stress and contains an explicit unresolved data-rights inventory. These are useful prerequisites. They do not supply a full statement-analysis, macro-vintage or investment-thesis subsystem. This specialist read the relevant source/diff and did not rerun or claim the broader follow-through test suite. [INV-P11–P13]

### Practical sequence

**First, define and validate the research contracts.** Keep market marks, account NAV and analytical valuation in separate typed fields. Link stable claim IDs to instrument IDs and thesis versions. Preserve no-order/no-funded-authority boundaries, and use the existing chronological and provenance patterns as integration points.

**Second, implement one end-to-end primary-document pilot.** Choose a small declared universe and a limited claim type. Ingest original statements and corporate actions with historical vintages; create a reconciled analysis and a thesis; challenge it; replay its monitoring. Use expert-reviewed fixtures across the important accounting cases, including restatements, changing share counts, multiple currencies and a rejected company. Do not begin with a universal model across every asset class.

**Third, add market-specific analytical modules.** Extend to fixed-income cash-flow/curve models, fund look-through, macro scenarios and stablecoin/RWA claim analysis as their data/terms become adequate. Evaluate Arelle and QuantLib against independent fixtures before adopting a pinned integration. On-chain observations should arrive with versioned contract and finality context.

**Fourth, measure decision support prospectively.** Before allowing allocation proposals, evaluate whether analysts retrieve correct evidence, detect invalidation, reduce review time and improve objective-relative decisions compared with simpler baselines. Track false alarms, missed deteriorations, stale theses and reviewer disagreement. Multi-year investment accuracy cannot be inferred from a few quarterly observations.

**Only after separately justified authority, consider limited portfolio proposal integration.** The current task grants no such authority. A portfolio allocator would need mandate, current exposure, liquidity, risk, source permissions and applicable service rules. The thesis provides evidence and scenarios; the allocator retains the choice to reject, defer, hold reserve, hedge or request more research.

### Representative acceptance and stopping criteria

A pilot should require exact traceability for every material number and right, zero unhandled future-information/identity/unit failures in the declared adversarial set, reconciliation of the selected cash-flow/valuation models against independent calculations, and explicit handling of unknown/conflicting evidence. Extraction targets and review tolerances must be declared before evaluation and differentiated by materiality; an average accuracy score cannot excuse a wrong currency or reversed claim.

Prospective review should record a predeclared comparison, human time budget, rejected cases and objective-relative outcome. Stop or narrow the pilot if source rights remain unusable, material extraction/rights errors persist, reviewers cannot reproduce conclusions, the information does not change decisions, or operating costs exceed plausible measured benefit. Do not replace these outcomes with increasingly complex models or favorable examples.

## 9. Analysis, personalization and regulated service scope

Research autonomy can be broad while financial authority remains narrow. General instrument analysis and hypothetical education differ from tailoring a recommendation or managing assets for a particular person. The actual legal classification depends on service, instruments, provider/client facts and jurisdictions; a product disclaimer alone cannot establish that classification.

Official US robo-adviser materials discuss disclosure, suitability and compliance, while ESMA's suitability guidance includes automated/semi-automated client-facing advice and portfolio management. [INV-S17, INV-S18] These are examples showing that automation does not remove relevant service obligations. This investigation does not determine which framework applies or present a comprehensive statement of current law.

Before a personalized or regulated product use, the responsible owner must resolve applicable rules, actual eligibility, objective/suitability information, disclosures, conflicts, recordkeeping and authorization. The research schema stores unresolved status and blocks the corresponding use. No residency, financial situation or permissions are inferred from timezone, language, an exchange adapter, a source's marketing or an analyst confidence score.

## 10. Recommendations, negative findings and open questions

The full register in `recommendations.json` contains twelve significant recommendations, each with all seventeen required substantive fields, plus ID/title. Priority is conditional on the separate project governance and evidence gates; it does not change existing commitments.

| ID | Recommendation | Disposition |
|---|---|---|
| INV-01 | Build an instrument-to-holder claim graph and valuation gate | Build |
| INV-02 | Extend bitemporal evidence to statements, terms and releases | Adapt |
| INV-03 | Introduce the full `InvestmentThesis` contract alongside existing forecasts/lots | Build |
| INV-04 | Integrate primary-statement extraction and accounting-quality review | Integrate |
| INV-05 | Add transparent, asset-appropriate valuation models and abstention | Adapt |
| INV-06 | Add macro/curve/FX scenario transmission with release vintages | Build |
| INV-07 | Test chain-state, token supply and yield-quality intelligence | Experiment |
| INV-08 | Build stablecoin/RWA reserve, claim and redemption research | Build |
| INV-09 | Test event/sentiment extraction for incremental decision value | Experiment |
| INV-10 | Budget data/research by marginal decision value and full cost | Experiment |
| INV-11 | Build immutable thesis monitoring, review and invalidation | Build |
| INV-12 | Preserve analysis/portfolio/authority separation and scope review | Adopt |

### Negative findings retained

No financial alpha, real-world valuation accuracy, source parsing accuracy, legal eligibility, verified reserves, secure protocol implementation or complete source entitlement was established. No dedicated fundamental statement/EDGAR/ALFRED/DCF subsystem was found in the bounded source search; that is not proof of absence everywhere. The current main's reference-price operation differs from the unmerged correction. A zero or missing dynamic webpage field was never used as a financial observation. A factor library, issuer document or external analytical framework was not called independently replicated merely because it was retrieved.

Rejected approaches include assigning protocol revenue to a governance token by default, capitalizing issuer reserve interest as stablecoin-holder income, treating a buyback-to-treasury as automatic supply cancellation, using current revised data in historical decisions, deriving a BUY from a valuation gap, and using a single confidence score to bypass identity/rights/timing gates. These are rejection conditions for the described misuse, not blanket rejection of tokens, DCF, factors or automation.

### Material questions still open

What actual objectives, liabilities, base currencies, liquidity needs and authorized instrument universe will the product serve? Which service/jurisdiction rules apply? Which original documents and data grants can be retained? How much review capacity is available? What is the correct initial domain: company research, fixed-income/treasury research, token-claim research or a portfolio evidence product? How often do material invalidations occur, and what are the costs of missed versus false alerts? Which information produces measured value beyond primary filings and market prices? How will long-horizon outcome uncertainty be assessed without pretending that short observation windows are decisive?

The strongest defensible long-term objective is a continuously maintained financial evidence and decision system: it knows what claim is being evaluated, why a model applies, what would disprove the thesis, which objectives it could serve, and when the right result is continued research or no action. The scope and economics of a funded version remain conditional on evidence and separate authority.

## 11. Reproducibility and independence

The frozen independent baseline used only the full user brief, recommendation schema, primary public evidence and this specialist's reasoning. Its SHA256 is `c98fd7bd2dc35788e89a16ae40a564de95710109871811bd47f45a96e8302e83`. Root authorized repository reconciliation only after receipt. A directory inventory exposed other artifact names, not their contents; no other specialist report was read to form the baseline. Selected prior follow-through material and actual source were read after release.

The experiment protocol was frozen before code/execution but after read-only reconciliation; it must not be described as entirely independent of seeing project code. One specialist designed and implemented this domain study. The Fraction calculation and closed-form perpetuity are independent arithmetic checks, not independent researchers. All four collaboration slots were occupied; additional delegation was not available. Root was asked to arrange later independent challenge.

Retained scope: **28 primary-source records, 14 project source-file records, 12 recommendations, one frozen synthetic experiment with 21 case rows and 9 sensitivity rows, and 15 contract validation checks.** All failures/limitations and unresolved questions are preserved separately. Files in this directory are proposals/research; neither project tree was modified.

## Sources

Full supported claims, retrieval dates, limitations and evidence status are in `sources.json`. Each source below is primary official documentation or original author material; source claims are not independently replicated results.

- **INV-S01** — [SEC EDGAR Application Programming Interfaces](https://www.sec.gov/search-filings/edgar-application-programming-interfaces). Scope: Submissions metadata and XBRL facts are available via public JSON APIs; facts/frames have stated scope and period conventions.

- **INV-S02** — [FRED API Real-Time Periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html). Scope: ALFRED real-time periods retrieve what was known at historical dates; the default represents present knowledge and revisions can change values.

- **INV-S03** — [Damodaran: Estimating Terminal Value](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/valquestions/termvalapproaches.htm). Scope: Stable-growth terminal value depends on cash-flow claimant and corresponding discount rate; sustainable perpetual assumptions are required.

- **INV-S04** — [CFA: Fixed-Income Bond Valuation Prices and Yields](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/fixed-income-bond-valuation-prices-and-yields). Scope: Bond valuation discounts contractual cash flows; realized return equals YTM only under stated holding, payment and reinvestment assumptions.

- **INV-S05** — [CME: What is Contango and Backwardation](https://www.cmegroup.com/education/courses/introduction-to-ferrous-metals/what-is-contango-and-backwardation). Scope: Commodity forward-curve relationships involve storage, financing, insurance and convenience yield.

- **INV-S06** — [Ethereum staking documentation](https://ethereum.org/staking/?lang=en). Scope: Staking compensates validation, with operational penalties/slashing and additional service/smart-contract/counterparty risks for abstraction layers.

- **INV-S07** — [Uniswap Developers: Fees](https://developers.uniswap.org/docs/get-started/concepts/fees). Scope: Current developer page reports protocol fees active across versions from December 2025 and TokenJar/Firepit collection tied to UNI burning.

- **INV-S08** — [Circle USDC Terms](https://www.circle.com/legal/usdc-terms). Scope: Non-EEA terms condition direct redemption on eligibility and registration of Circle Mint; reserve interest is not payable merely for holding USDC.

- **INV-S09** — [SEC Updated Investor Bulletin: ETFs](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-24). Scope: ETF market price can differ from NAV; disclosure includes holdings, NAV, premium/discount and spreads.

- **INV-S10** — [Nareit FFO discussion and definition](https://www.reit.com/nareit/advocacy/policy/ffo-discussion-paper). Scope: Nareit describes FFO as an operating performance measure, not cash flow or dividend-paying ability.

- **INV-S11** — [Ondo OUSG overview](https://docs.ondo.finance/qualified-access-products/ousg/overview). Scope: Issuer describes tokenized exposure to a portfolio of Treasury/fund assets and stablecoin liquidity with limits on instant mint/redemption.

- **INV-S12** — [CFA: Evaluating Quality of Financial Reports](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/evaluating-quality-financial-reports). Scope: Financial-report evaluation examines business/industry, policy choices, changes in statements, cash-flow versus earnings, risk disclosures and management incentives.

- **INV-S13** — [BLS: Using seasonally adjusted and unadjusted CPI data](https://www.bls.gov/cpi/seasonal-adjustment/using-seasonally-adjusted-data.htm). Scope: Seasonally adjusted CPI histories are revised; adjusted and unadjusted series serve different purposes.

- **INV-S14** — [Kenneth French Data Library](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/data_library.html). Scope: Original research library publishes factor/portfolio data and historical data cuts with methodological changes.

- **INV-S15** — [Aave Protocol Risks](https://aave.com/docs/resources/risks). Scope: Protocol documentation identifies collateral/liquidity/oracle risks and adjustable parameters affecting lending and liquidation.

- **INV-S16** — [AAVE Token: buyback program](https://aave.com/docs/ecosystem/aave). Scope: Current documentation describes use of protocol revenue for AAVE buybacks; acquired tokens go to the ecosystem reserve for governance-approved programs rather than being burned.

- **INV-S17** — [ESMA 2023 Guidelines on MiFID II suitability requirements](https://www.esma.europa.eu/sites/default/files/2023-04/ESMA35-43-3172_Guidelines_on_certain_aspects_of_the_MiFID_II_suitability_requirements.pdf). Scope: The guidelines address suitability and include automated or semi-automated client-facing advice/portfolio management in robo-advice scope.

- **INV-S18** — [SEC staff guidance announcement on robo-advisers](https://www.sec.gov/news/press-release/2017-52). Scope: SEC staff guidance discusses disclosure, suitability and compliance obligations for robo-advisers under the relevant US investment-adviser framework.

- **INV-S19** — [CFA: Curve-Based and Empirical Fixed-Income Risk Measures](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/curve-based-and-empirical-fixed-income-risk-measures). Scope: Curve-based sensitivity, effective duration/convexity and key-rate duration address uncertain cash flows and maturity-specific rate shifts.

- **INV-S20** — [FRED API series vintage dates](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html). Scope: Vintage dates identify new or revised observations; historical release versions can be requested.

- **INV-S21** — [Ethereum staking withdrawals](https://ethereum.org/staking/withdrawals/). Scope: Withdrawal behavior depends on credential type and queue; pooled-service holders must understand provider-specific treatment.

- **INV-S22** — [Circle Europe redemption policy](https://www.circle.com/legal/mica-redemption-policy). Scope: Issuer policy distinguishes EEA redemption arrangements and the allocation of issuer/redemption relationships.

- **INV-S23** — [EIA petroleum publication differences](https://www.eia.gov/tools/faqs/faq.php?id=1398&t=6). Scope: Weekly petroleum estimates prioritize timeliness and have a smaller respondent scope; monthly/annual publications have different comprehensiveness and revision treatment.

- **INV-S24** — [BIS: Covered interest parity lost](https://www.bis.org/publications/qr-201609/covered-interest-parity-lost-understanding-cross-currency-basis). Scope: Original BIS analysis explains cross-currency basis through hedging demand and constraints on balance-sheet arbitrage.

- **INV-S25** — [Ethereum JSON-RPC API](https://ethereum.org/developers/docs/apis/json-rpc/). Scope: State queries support explicit block parameters including latest, safe and finalized, enabling versioned chain observations.

- **INV-S26** — [SEC Money Market Funds Investor Bulletin](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/updated-12?page=2). Scope: Money market funds invest in short-duration instruments but differ from insured deposits; applicable rules can allow exceptional redemption suspension and liquidation.

- **INV-S27** — [Arelle official documentation](https://arelle.org/arelle/documentation/). Scope: Arelle provides XBRL/Inline XBRL processing and validation through CLI, Python API and other interfaces.

- **INV-S28** — [QuantLib official documentation](https://www.quantlib.org/docs.shtml). Scope: QuantLib official documentation links its reference manual and term-structure/curve construction resources, supporting evaluation as a financial-model library candidate.
