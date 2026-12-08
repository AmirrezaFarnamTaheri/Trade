# J. Financial risk, treasury, custody and survival

![Independently derived liquidity bounds for manually specified synthetic scenarios. Prepositioning preserves total initial wealth; the remaining shortfalls are unavoidable within the declared routes.](figures/treasury-shortfall.png)

**Artifact location.** The preserved specialist section refers to files under `agents/08-risk/` unless otherwise stated. The independent reviewer reconstructed all 52 stage ledgers across 26 runs and derived optimistic resource bounds. Common dependency impairments are manually specified scenarios, not a validated general propagation engine. See `N-independent-review-amendments.md` and the central cross-review register.

# Financial risk, treasury, custody and operational resilience

**TradingGYM autonomous financial intelligence investigation — assignment08**  
**As of 8 December 2026. Research and design review; no personal eligibility determination or financial authority.**

## Principal finding

TradingGYM’s financial control system should answer a more demanding question than whether a strategy forecasts positive returns: **can each legal owner meet every obligation, in the required currency and location, by the due time, without violating custody or authority constraints?** That requires exact books, dated liabilities, finite liquidation routes and independent permission controls. A forecast may improve a risk estimate; it cannot establish a balance, erase debt, make collateral eligible, authenticate a principal or authorise its own deployment.

The completed synthetic study demonstrates why. Under the joint shock, the declared treasury waterfall leaves **20,300 of immediate shortfall despite 67,900 of positive marked equity**. Under debt acceleration it leaves **37,300 unpaid**, with **51,000 of residual assets and zero accessible cash**. Moving 12,000 of existing cash before the joint shock reduces shortfall to 8,300 but does not eliminate it. All 26 registered runs are retained, and an independent reviewer reconstructed all 52 stage ledgers exactly. These are mechanism results, not estimates of actual capital, loss probabilities or investment returns. [Experiment report](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/experiments/report.md), [independent review receipt](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/experiments/independent-review-receipt.json).

Read-only reconciliation finds substantial foundations worth preserving: scoped exact accounting, reservations, capital leases, partial-fill risk bounds, explicit liabilities and advice-only authority boundaries. Separate unmerged repairs improve treasury budget conservation, mark handling, NAV units and the distinction between marked survival and a complete exit. Those repairs are not credited to original main. Source documents describe a DISARMED/uncertified posture; the currently installed host was **UNOBSERVED**. A stop acknowledgement does not establish that remote orders, inventory or debt have disappeared. [Project reconciliation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/project-reconciliation.md).

## 1. Evidence, independence and scope

The complete user brief was read before developing an independent target model. That baseline was frozen at `2026-12-08T17:37:42.889372+00:00`, SHA256 `b6dd3d2e5975a5b0e4811b58058e9081b586bc3066fedc8bc79ec50eb744a92f`, before inspecting repository, earlier-report or other-specialist conclusions. Phase B followed explicit parent release. The original baseline is immutable; subsequent reconciliation is separate. [Baseline](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/independent-baseline.md), [freeze receipt](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/baseline-freeze.json).

The package contains 41 independently checked primary sources, 20 hashed project/evidence artifacts, 18 claim reviews and 12 recommendations with all 17 required substantive fields. The experiment is deliberately bounded and synthetic. No account data, credentials, venue calls, real trades/funds, project imports, repository changes or deployment were used. UTC timezone provides no evidence of residence, legal jurisdiction, eligibility, capital or actual accounts. [Source registry](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/sources.json), [project manifest](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/project-source-manifest.json), [cross-review](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/cross-review.json).

Primary sources inform principles and documentary distinctions, with their limits preserved. BCBS operational resilience, intraday liquidity and risk aggregation publications are bank-focused guidance or standards; they are used here as design references, not a claim that the project is a bank or meets banking obligations. FSB crypto/stablecoin recommendations address authorities and financial stability, not personal product clearance. NIST publications inform technical controls, not solvency. [RISK-S01](https://www.bis.org/bcbs/publ/d516.htm), [RISK-S02](https://www.bis.org/publ/bcbs248.htm), [RISK-S03](https://www.bis.org/publ/bcbs239.htm), [RISK-S04](https://www.fsb.org/2023/07/high-level-recommendations-for-the-regulation-supervision-and-oversight-of-global-stablecoin-arrangements-final-report/), [RISK-S05](https://www.fsb.org/2023/07/high-level-recommendations-for-the-regulation-supervision-and-oversight-of-crypto-asset-activities-and-markets-final-report/).

## 2. First-principles financial state

### 2.1 Preserve five different quantities

A complete state must retain **gross assets, gross liabilities, net marked equity, accessible payment cash and encumbered/uncertain assets**. Net equity alone loses information about funding and default. A long and short exposure may cancel a price sensitivity while still requiring two margin balances, two counterparties and two settlement obligations. An asset can be valuable, fully owned and temporarily unusable for the payment that matters.

The balance-sheet identity is:

\[
E^{\mathrm{marked}}_t=A^{\mathrm{marked}}_t-L^{\mathrm{gross}}_t.
\]

That identity does not imply cash feasibility. For each owner, account, currency and payment location, project the cash path using only receipts that can actually arrive by the relevant deadline:

\[
C(h)=C_0^{\mathrm{available}}+
\sum_{j:\,\tau_j\le h}\mathrm{settled\ inflow}_j
-\sum_{k:\,\tau_k\le h}\mathrm{cash\ payment}_k.
\]

Each inflow needs a route with capacity, fees, restrictions, a settlement window and evidence status. A sale agreement, trade fill, clearing receivable and unrestricted bank credit are different states. A projected transfer does not reserve funds; a reservation does not settle them. Time-zone and holiday differences, redemption cutoffs and chain finality belong to this model. BCBS’s intraday work specifically treats timely payment/settlement capacity as distinct from an end-period liquidity metric; the proposed design adapts that distinction. [RISK-S02](https://www.bis.org/publ/bcbs248.htm).

Track overdue contractual cash, unfulfilled margin calls and the reserve target separately. In the study, unpaid margin is a separate demand for encumbered cash, not automatically a new balance-sheet debt. Posting margin transfers an asset from accessible to pledged status; it does not repay principal. If a contract instead accelerates principal, the claim must change explicitly without counting both alternative settlement demands. These accounting choices depend on actual terms when real products are involved.

### 2.2 Define failure in the owner’s mandate

The eventual owner must define loss tolerance, minimum resources for essential obligations, allowed borrowing, concentration, currencies, horizon and acceptable recovery disruption. The system should then monitor at least three failure boundaries: breach of a wealth/resource floor, inability to meet a dated obligation and loss of authorised custody/control. None can be inferred from a Sharpe ratio or an attractive paper return.

No ruin probability is estimated in this investigation. Rare-event frequencies, recoveries and liquidity regimes are insufficiently specified. Scenario losses and cash feasibility are defensible here; an invented probability is not. Statistical risk estimates should carry their sampling/domain uncertainty and be supplemented by identified failure mechanisms.

### 2.3 Measure both exposure and dependencies

Maintain gross long/short notional, net factor sensitivities, nonlinear scenario P&L, borrow/funding commitments and collateral requirements. Alongside those, maintain an exposure graph linking instruments to issuer, custodian, venue, bank, bridge, chain, oracle, administrator, legal agreement and source of liquidity. Net market exposure does not remove shared custody risk; multiple tickers do not establish independent claims.

The stress fixture illustrates a shared issuer and a bridge dependency:

```mermaid
flowchart TD
  I["Issuer S"] --> N["Native stablecoin"]
  I --> W["Bridged stablecoin"]
  B["Bridge Q"] --> W
  N --> R["Conditional exit routes"]
  W --> R
  R --> C["Settled payment cash"]
  T["Bank and settlement receipts"] --> C
  C --> O["Debt, margin and bills"]
```

This is a declared synthetic dependency map. Its shocks were manually specified; the experiment does not demonstrate a general propagation engine. Exposure totals over overlapping dependencies must not be summed as though they are independent assets. FSB recommendations identify interconnections and combined service functions as material concerns; an implementation still needs exact product-level facts. [RISK-S05](https://www.fsb.org/2023/07/high-level-recommendations-for-the-regulation-supervision-and-oversight-of-crypto-asset-activities-and-markets-final-report/).

## 3. Risk coverage and controls

The following is a proposed control matrix, not a claim that all capabilities already exist.

| Risk family | State and failure mechanism | Independent admission and ongoing control |
|---|---|---|
| Market and concentration | Prices, volatility, factors, common shocks, concentrated losses | Gross/net exposure, scenario loss and mandate limits; preserve uncertainty and model versions |
| Convexity, basis and correlation | Options, inverse/leveraged products, imperfect hedges, basis widening | Specialised payoff repricing and joint shocks; do not infer risk from delta/net notional alone |
| Currency and convertibility | Assets, liabilities and collateral in different currencies; conversion restrictions | Currency-specific cash ladders, explicit quote units, conversion capacity/cutoffs and basis stress |
| Credit and issuer | Principal, coupon/redemption claim, seniority, default/recovery | Exact beneficiary and legal terms; issuer concentration and uncertain recovery; no assumed par redemption |
| Market liquidity | Finite depth, gaps, spread, adverse selection, crowding and slow liquidation | Quantity-dependent executable routes, participation/cost limits and remaining inventory; reject unlimited exit depth |
| Funding and financing | Borrow recall, changing rates, rollover, haircuts, fees and dated debt | Full principal/interest ledger, maturity ladder, conservative funding stress and explicit borrowing authority |
| Leverage and collateral | Initial/variation margin, wrong-way collateral, liquidation and cross-default | Eligible collateral list owned independently; haircuts and cash calls; preserve residual debt and liens |
| Counterparty, custodian and venue | Omnibus ownership, liens, segregation, rehypothecation, withdrawal halt | Exact entity/account terms, gross counterparty claims, accessible-versus-local cash status and recovery path |
| Stablecoin and tokenized asset | Reserve/issuer claim, depeg, redemption eligibility, wrapper mismatch | Instrument-specific claim and route record; separate secondary price, direct redemption and reserve ownership |
| Protocol, contract and administrator | Code defect, upgrades, pause/blacklist, malicious/mutable token behaviour | Versioned contract evidence, bounded exposure and independent security review; warnings are incomplete signals |
| Oracle, bridge and network | Incorrect valuation, cross-chain claim loss, congestion/censorship/finality | Independent pricing checks, dependency limits, stressed unavailable routes and finality/rollback policy |
| Settlement and transfer | Fills in flight, one-sided settlement, failed deposits, cutoffs, unknown orders | Exact lifecycle states, durable reservation, reconciliation and settlement-time cash constraints |
| Operational and resilience | Host/process/provider failure, missing operator, corrupted state | Critical-service map, incident ownership, trustworthy backups and verified recovery before resumption |
| Model and measurement | Leakage, stale assumptions, calibration drift, mistaken confidence | Independent benchmarks, causal data, versioned validation and monitoring; models cannot relax authority |
| Security and supply chain | Compromised dependency, secret leakage, injected instructions, privilege escalation | Isolated principals/secret service, artifact provenance, bounded parsers and external policy enforcement |
| Aggregate survival | Combined failures exceed obligations/resources despite acceptable isolated metrics | Joint stresses, reserve and debt feasibility, explicit stopping/escalation and no hidden obligation write-off |

Protocol documentation itself acknowledges contract, oracle, collateral, liquidation, bridge/network and withdrawal-liquidity risks. That is evidence that a protocol’s published risk description is broader than an interest rate; it is not an independent audit or a quantified loss model. [RISK-S39](https://aave.com/docs/resources/risks). Similarly, historical specialised futures notices show why settlement/payoff logic cannot be inferred from a generic positive-price spot object. [RISK-S40](https://www.cmegroup.com/notices/ser/2020/05/SER-8595.pdf).

A common interface is useful for identity, clocks, claims, observations, proposals, reservations and events. It must coexist with specialised payoff/lifecycle models. FINOS CDM’s product/process documentation supplies a relevant vocabulary and explicitly leaves some process implementations partial. It does not certify local implementations or establish one universal learned trading model. [RISK-S30](https://cdm.finos.org/docs/product-model/), [RISK-S41](https://cdm.finos.org/docs/process-model/).

## 4. Treasury and custody require instrument-specific rights

An asset’s label does not determine the cash flow owed to the holder. A claim registry should record beneficiary, issuer, custodian, seniority, segregation, liens/rehypothecation, voting/distribution rights, dilution, redemption conditions, transfer constraints, governing terms and their version. Unknown material rights remain unknown.

| Balance or exposure | What must be established | Why a nominal value is insufficient |
|---|---|---|
| Bank deposit | Actual bank, ownership/category, coverage conditions and access restrictions | Coverage and a payment route are separate questions |
| Money market fund share | Fund type, NAV, liquidity fees, redemption conditions and account route | A fund share is not an insured deposit or unconditional instant cash |
| Treasury bill | Security ownership/custody, maturity payment, secondary route and settlement | Maturity value does not guarantee a current costless exit |
| Stablecoin | Issuer obligation, exact token/chain, redemption eligibility, freeze powers and bank path | Secondary price, reserve assets and direct holder rights are distinct |
| Tokenized fund/security | Governing claim, holder class, custodian, transfer eligibility and exit rules | Token form may encode ownership, a third-party claim or synthetic exposure |
| Governance/protocol token | Specific holder entitlement and economic flow mechanism | Protocol fees, reserve interest, purchases or burns are not automatically holder distributions |

Official FDIC materials distinguish insured-bank deposits from securities, funds and crypto assets; actual coverage still requires the account facts. SEC’s money-market bulletin distinguishes fund shares and their liquidity tools from deposit accounts. TreasuryDirect explains bill pricing and maturity cash flows, not a broker’s current withdrawal route. [RISK-S26](https://www.fdic.gov/deposit-insurance/deposit-insurance-glance-brochure-english.pdf), [RISK-S27](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/updated-12), [RISK-S25](https://www.treasurydirect.gov/marketable-securities/understanding-pricing/).

Circle’s current non-EEA terms condition direct redemption on the relevant eligible onboarding/status and do not give holders reserve interest. The EEA retail redemption policy has a separate conditional application route. Those distinctions must not be collapsed into a universal “only institutions can redeem” or “any holder can immediately redeem” claim. A bridged representation also needs its own supported route evidence. [RISK-S11](https://www.circle.com/legal/usdc-terms), [RISK-S12](https://www.circle.com/legal/mica-redemption-policy).

Current Uniswap documentation describes UNI burn mechanisms associated with protocol fees; Aave’s AAVE documentation describes purchased tokens retained in an ecosystem reserve for governance-approved uses. These mechanisms differ and neither establishes a direct cash dividend to every token holder. An unsupported direct-holder DCF does not imply zero market value; it means that valuation needs the correct indirect/conditional mechanism and uncertainty. [RISK-S13](https://developers.uniswap.org/docs/get-started/concepts/fees), [RISK-S14](https://aave.com/docs/ecosystem/aave).

SEC’s tokenized-securities document is a staff statement, explicitly without legal force. ESMA classification guidance requires case-specific characteristics; a token’s technology alone does not resolve its category. OUSG’s issuer page describes qualified-access fund interests and routes, not automatic ownership of a specific Treasury security or guaranteed stress liquidity. [RISK-S07](https://www.sec.gov/newsroom/speeches-statements/corp-fin-statement-tokenized-securities-012826-statement-tokenized-securities), [RISK-S08](https://www.esma.europa.eu/sites/default/files/2025-03/ESMA75453128700-1323_Guidelines_on_the_conditions_and_criteria_for_the_qualification_of_CAs_as_FIs.pdf), [RISK-S15](https://ondo.finance/ousg).

## 5. Separate intelligence, records, risk decisions and authority

The target architecture assigns different responsibilities to components:

| Responsibility | Permitted role | Boundary |
|---|---|---|
| Learned forecasting/research | Estimate prices, uncertainty, liquidity, funding, scenarios; propose actions | No accounting truth, custody keys, eligibility approval or limit override |
| Exact accounting/reconciliation | Record verified economic events, liabilities and unresolved breaks | A recommendation cannot masquerade as an external fill or cash receipt |
| Treasury/portfolio planner | Propose feasible allocations, routes and buffers under a mandate | A plan is not a reservation or financial grant |
| Independent risk guard | Evaluate current and potential fills, constraints and cash feasibility | Cannot accept a model’s self-declared exemption or relax its own hard policy |
| Authority service | Authenticate principal, artifact, action, scope, limit, expiry and revocation | Hashes, booleans, role labels and confidence are not self-authenticating |
| Custody/execution service | Perform only the precisely granted action and reconcile its outcome | No arbitrary documents, model tools or permission edits in the privileged path |

Admission uses inventory **plus** working, partially filled, unknown and proposed orders. It must check commitments again at execution time and at each child action, because resources and permissions can change after a proposal is produced. Reservation and durable action records need atomic semantics. Unknown orders retain conservative resource holds; expiry of an internal lease cannot prove cancellation at a venue.

Ongoing monitoring includes exposure, drawdown, collateral, outstanding borrow/funding, market depth, quote/mark age, transfer availability, redemption windows, contract/admin changes and reconciliation health. A single “venue available” flag cannot represent local trading, withdrawals, deposits, custody and account restrictions. Independent controls should prefer the smallest action scope that addresses the known risk.

A risk-reducing action still needs authority. A reduce-only label alone does not establish correct quantity, absence of an unknown same-instrument order, sufficient settlement funds, a safe destination or acceptable cost. Some hedges increase gross notional while reducing one sensitivity; they need explicit mandate treatment instead of an ad hoc model waiver. When the evidence does not establish a safe action within existing scope, preserve the uncertainty and escalate to the named owner.

## 6. Shutdown, incidents and business continuity

### 6.1 A kill switch changes behaviour, not external obligations

A credible shutdown procedure first inhibits new risk, then inventories remote working/unknown orders, in-flight fills, positions, debt, margin, transfers, settlement and custody recovery. It must distinguish “command sent,” “acknowledged,” “effective at venue,” “fully settled” and “reconciled.” A canceled-order acknowledgement can coexist with a fill already in flight; a closed strategy can coexist with residual inventory or a debt maturity.

The inspected STOP contract is deliberately restrictive and its ACK is a mode change. It has no general flatten/cancel/order command, and HALT also stops automatic protective exits. That is a source contract, not evidence that a current host or remote account is flat. [Project reconciliation, P14/P15](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/project-reconciliation.md).

### 6.2 Assign owners to the obligations that remain

| Owner role | Accountable work during an incident |
|---|---|
| Financial mandate owner | Decide permitted loss, emergency scope, borrowing/limit changes and resumption authority |
| Treasury obligation owner | Track cash availability, calls, debts, bills, funding and settlement deadlines |
| Risk/incident commander | Coordinate exposure containment and priorities using verified state |
| Custody/security owner | Protect/revoke credentials, validate destination and signing integrity, preserve forensic evidence |
| Reconciliation owner | Resolve account/order/transfer discrepancies without deleting uncertainty or debt |
| Independent recovery reviewer | Verify restored artifacts, balances, permissions and readiness before re-arming |

These roles can be implemented proportionately, but responsibility cannot disappear into “the agent.” BCBS resilience guidance supports critical-operation/dependency mapping and continuity; NIST incident guidance supports preparation, response and recovery. Their use here is a proposed operating model, not certification. [RISK-S01](https://www.bis.org/bcbs/publ/d516.htm), [RISK-S06](https://csrc.nist.gov/pubs/sp/800/61/r3/final).

Recovery needs immutable observations and event sequences, duplicate-safe replay, explicit unresolved breaks, trustworthy backups and verified external state. Restoration must not resubmit stale orders or recreate already-paid transfers. Critical payment/reconciliation monitoring should remain available when research is stopped. Recovery objectives and tolerable outage duration depend on actual obligations and providers; this investigation does not invent an achievable number.

### 6.3 Protect the financial boundary from untrusted content

Research documents, tool responses, model artifacts and source code are data, not permission instructions. Keep research, build, validation and privileged execution identities separate. Secrets remain outside model context; privileged services use narrowly scoped keys, allowed destinations and independent policy. Record dependency/build provenance and isolate parsers with resource limits. NIST zero-trust and secure-development publications support explicit authentication and disciplined software practices, but reading them does not establish that a host or artifact is secure. [RISK-S36](https://csrc.nist.gov/pubs/sp/800/207/final), [RISK-S37](https://csrc.nist.gov/pubs/sp/800/218/final).

Model-driven self-improvement may propose code, experiments or maintenance. It must not self-approve a new custody route, turn an unverified source into a trusted signer, widen its financial limits or write off a reconciliation discrepancy to pass a health check.

## 7. Registered stress study and independent challenge

### 7.1 Design

The fixture begins with 135,000 in hypothetical assets and 52,000 in gross liabilities. Assets include cash at differently timed locations, native and bridged stablecoin claims, finite-depth risky assets, pledged collateral and a settlement receivable. Funding and short debt fall due at 6h, an operating bill at 24h and long principal at 72h. Baseline equity is 83,000.

Thirteen scenarios cover baseline, depeg, issuer redemption freeze, exchange withdrawal freeze, collateral haircut, funding/settlement delay, shared issuer failure, bridge failure, cash restriction, joint shocks, debt acceleration and conserved-wealth prepositioning. Each is evaluated under NO_ACTION and a fixed WATERFALL route order. Exact rational arithmetic preserves assets, cash collateral, debt and sale losses; separate stateful and cumulative-flow implementations agree. The original protocol/code/configuration freeze and every raw result are retained. [Protocol](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/experiments/protocol.md), [verification](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/experiments/verification.json).

The table below gives terminal WATERFALL results. The experiment report contains **all 26** outcomes and both early and terminal deadline failures. Residual assets exclude accessible cash but include posted cash collateral. Gross liabilities include debt not yet due; shortfall includes unpaid matured liabilities and unmet cash collateral demand separately accounted in the raw results.

| Case | Mechanism | Accessible cash | Residual assets | Gross liabilities | Shortfall | Marked equity |
|---|---|---:|---:|---:|---:|---:|
| S00 | Baseline | 23,000 | 90,000 | 30,000 | 0 | 83,000 |
| S01 | Stablecoin depeg only | 23,000 | 82,000 | 30,000 | 0 | 75,000 |
| S02 | Redemption freeze only | 23,000 | 90,000 | 30,000 | 0 | 83,000 |
| S03 | Exchange withdrawal freeze | 22,000 | 91,000 | 30,000 | 0 | 83,000 |
| S04 | Higher collateral haircut | 22,000 | 90,909.09 | 30,000 | 0 | 82,909.09 |
| S05 | Funding increase and delayed receipts | 5,000 | 104,000 | 30,000 | 0 | 79,000 |
| S06 | Joint depeg, freezes, haircut and shallow exits | 0 | 102,900 | 35,000 | 20,300 | 67,900 |
| S07 | Common issuer failure alone | 23,000 | 50,000 | 30,000 | 0 | 43,000 |
| S08 | Bridge failure alone | 23,000 | 75,000 | 30,000 | 0 | 68,000 |
| S09 | Issuer/collateral impairment plus joint constraints | 0 | 51,000 | 37,300 | 32,300 | 13,700 |
| S10 | Original bank cash source restricted | 22,000 | 90,929.29 | 30,000 | 0 | 82,929.29 |
| S11 | S09 with long debt accelerated | 0 | 51,000 | 37,300 | 37,300 | 13,700 |
| S12 | S06 with existing cash prepositioned | 0 | 102,900 | 35,000 | 8,300 | 67,900 |

### 7.2 Results that constrain the design

Four WATERFALL runs and seven NO_ACTION runs miss a deadline. Fixed exit routes do not manufacture enough cash in the severe joint cases. In S06, the remaining shortfall is 5,000 matured debt/payables plus 15,300 unmet collateral; in S12 it is 5,000 plus 3,300. In S11 it is 37,300 matured debt with no simultaneous margin call. The exact distinction prevents debt disappearance or collateral double counting.

Late cure is not success at the original deadline. Under NO_ACTION, S04 misses 14,000 at 6h before curing by 24h; S10 misses 12,000 before curing. Conversely, issuer failure alone destroys 40,000 of marked value without causing an immediate payment miss in this particular cash ladder. Solvency losses and cash failure are different dimensions.

Assignment10 independently reconstructed the frozen study. It also bounded proceeds from all declared routes and verified that terminal shortfalls of 20,300, 37,300 and 8,300 in S06/S11/S12 cannot be removed by choosing a better combination of those same routes. This is a feasibility bound for the fixture, not a general optimality theorem. [Independent review receipt](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/experiments/independent-review-receipt.json).

### 7.3 Limits

WATERFALL sees the scenario at time zero. It is a conditional feasibility experiment, not evidence of causal shock prediction. Its soft 5,000 buffer is an input, not a recommended reserve. Route prices, depths, maturity, haircut, marks and impairment are synthetic. The horizon stops at 24h while some debt matures at 72h. Legal priority, dynamic cross-default/liquidation, market feedback, adaptive adversaries, tax, multi-currency conversion, gas/MEV and calibrated recovery/probability are not established. These limits prevent the results being promoted into a trading or leverage approval.

## 8. Reconciliation with actual project evidence

Original main was inspected at `3459570ee606ccaf9a794bd7588503891012242f`; separate unmerged repairs at `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`. The repair head was verified not to be an ancestor of main, and both working trees were clean. No source was changed. [Hashed project evidence](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/project-source-manifest.json).

| Capability | Observed main | Separate repairs or proposed gap |
|---|---|---|
| Accounting/valuation | Exact scoped postings, liability classes, missing/unresolved mark treatment | Bid-based value still needs finite size/time/permission evidence; broader payoff models proposed |
| Capital leases | Drain-only revocation and no release with unsettled linked orders | Full dated obligations and cross-location cash feasibility proposed |
| Treasury | Buffers/statuses, issuer concentration and transfer suggestions | Unmerged valuation/status/budget fixes; suggestions remain unreserved |
| Risk envelope | Exact partial-fill bounds and named stresses | Nonlinear products, financing feedback, route capacity/time and common dependency coverage proposed |
| NAV conversion | Main multiplies a documented USD-per-USDT basis | Unmerged repair divides; independent dimensional arithmetic supports repair |
| Carry survival | Offline mark/maintenance analysis | Unmerged repair separates marked survival, complete exit and debt clearance |
| Authority/STOP | Pure advice/role floor, disabled margin authority, restrictive stop contract | No current host/custody qualification observed; source status remains distinct from runtime |

The accepted earlier repair verification records broad local tests, but this assignment did not rerun them and does not treat them as current-host or merged-main evidence. The full source-by-source reconciliation preserves those boundaries. [Project reconciliation](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/project-reconciliation.md).

## 9. Independent source and authority cross-review

The 18 records comprise ten market claims, five investment claims, two architecture authority claims and one dated-obligation claim. Sixteen are supported with stated limits; two are narrowed; one source-title component fails. None approves a user’s eligibility or grants funded authority. [Complete claim review](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/cross-review.json).

The material correction concerns MKT-S18: its URL points to **Coinbase User FAQs**, despite an institutional title in the original source list. The separate institutional FAQ and Deribit institutional guide independently corroborate the narrower institutional migration claim. Cohort, broker, custodian, execution venue and legal counterparty must remain distinct; actual agreements and account migration are still unknown. [RISK-S16](https://help.coinbase.com/en/international-exchange/deribit/coinbase-faqs), [RISK-S18](https://help.coinbase.com/en/international-exchange/deribit/institutional-faqs), [RISK-S19](https://support.deribit.com/hc/en-us/articles/39354139215389-Institutional-Client-Migration-Guide).

The second narrowed claim concerns the proposed InvestmentThesis contract. Its false/zero authority constants and non-order decisions are supported. Static review nevertheless finds unconstrained model inputs, a truthiness-based holder-bridge flag, a calibration reference that need not resolve to evidence, and expiry tested against artifact `as_of` rather than use time. These are hardening requirements for a research proposal, not discovered funded execution paths. The original 15 finite checks were inspected, not independently rerun. Consumer-side authority, trusted evidence, strict types and current-time/revocation checks remain necessary. [Review and exact input hashes](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/cross-review-input-manifest.json).

Other consequential qualifications are retained. UK qualifying retail cETNs and cryptoasset derivatives have different rule branches; eligibility needs exact facts. MiCA white-paper listing is not official approval. Public APIs, source vintages, use rights and executable quotes are separate gates. The current Federal Reserve model-risk guidance expressly excludes generative and agentic AI, so it cannot be cited as agentic approval. [RISK-S09](https://handbook.fca.org.uk/handbook/cobs22/cobs22s6), [RISK-S10](https://www.fca.org.uk/news/statements/information-firms-offer-crypto-exchange-traded-notes), [RISK-S23](https://www.esma.europa.eu/esmas-activities/digital-finance-and-innovation/markets-crypto-assets-regulation-mica), [RISK-S31](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [RISK-S35](https://www.federalreserve.gov/frrs/guidance/supervisory-guidance-on-model-risk-management.htm).

Independent arithmetic review of existing specialist fixtures reproduces five AMM/yield cases, six information-vintage/conflict cases, nine DCF grid points and three NAV unit comparisons. The DCF sensitivity range and late-known revision mechanism are supported only in those synthetic definitions. No empirical alpha, calibrated probability or real-security valuation follows. [23-case arithmetic review](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/cross-review/arithmetic-review.json).

## 10. Decision and implementation sequence

All recommendations include problem, benefit, scope, evidence, project state, architecture, alternatives, data/compute, economics, dependencies, failure modes, effort, verification, stopping criteria, confidence and priority. [Complete recommendations](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/recommendations.md), [machine-readable records](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/08-risk/recommendations.json).

| Recommendation | Decision | Sequence and practical purpose |
|---|---|---|
| RISK-01 Exact accounting and separate treasury/valuation repairs | Adapt | Foundation: preserve books, resolve known unit/headroom defects through project workflow |
| RISK-02 Dated liquidity/liability ladder | Build | Before added risk: know which obligation can be paid where and when |
| RISK-03 Claim and dependency registry | Build | Before widening universe: establish actual claim and shared exposures |
| RISK-04 Independent admission/ongoing guard | Adapt | Preserve vetoes; bind each action to current resources and scope |
| RISK-05 Finite exits/collateral/residual debt | Build | Before leverage expansion: require payment/exit evidence, not marked survival |
| RISK-06 Scoped reduction and shutdown authority | Build | Distinguish halt, cancel, close, repay and transfer responsibilities |
| RISK-07 Reconciliation, incidents and continuity | Adapt | Maintain obligations and trustworthy recovery independently of research |
| RISK-08 Secrets, supply chain and untrusted content | Integrate | Keep privilege small and external to generated content |
| RISK-09 Learned risk forecasts | Experiment | Later: demonstrate useful calibrated improvement within hard constraints |
| RISK-10 Source/access registry | Integrate | Preserve legal force, cohort, version, rights and unresolved eligibility |
| RISK-11 Treasury optimisation/prepositioning | Experiment | Later: compare causal policies with conservative baselines and full costs |
| RISK-12 Model-controlled books, overrides and custody changes | Reject | Permanent boundary: proposals cannot authorise themselves |

The economic starting point is a small, well-understood scope with affordable data, custody and recovery obligations. More markets increase legal, lifecycle, settlement and maintenance costs. Buffers have opportunity costs, but strategies must be evaluated using capital that remains after dated obligations and reserves, not hypothetical fully reusable NAV. Broader autonomy should follow demonstrated benefit and affordable operations; no source here establishes actual owner resources, product access or profitable HFT.

The bounded assignment is complete once the evidence and its limits are preserved. The next development decisions are concrete: reconcile the known separate repairs, specify a dated obligation/route contract, create a versioned claim/dependency record, and connect proposals to independent current-state guards. These are design and project-work recommendations. They do not change the current permissions or establish an operationally qualified, funded system.
