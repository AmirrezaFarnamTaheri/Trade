# Independent capability model — frozen Phase A baseline
## Independence boundary
Prepared from the assignment and first-principles financial reasoning. No TradingGYM repository, prior investigation, specialist conclusion, or remediation workspace has been inspected. This is a target specification, not a claim about implementation, profitability, legal eligibility, or authority. This file is frozen before any project reconciliation; subsequent findings belong in separate amendments.

## Central proposition
A comprehensive system needs a common financial control plane with specialized instrument, market, venue, and horizon engines. An asset name or ticker does not identify a tradeable product, a legal claim, a settlement path, or a permission. Discovery may be broad; financial admission must be narrower and evidence dependent. The system should be able to research a market while abstaining from recommending, simulating inaccurately, or executing a product that it cannot faithfully represent.

## Required capability domains
1. Identity and ownership: represent economic reference, actual instrument, issuer/counterparty, legal claim, wrapper, custody chain, beneficial rights, settlement asset, venue product and contract version separately.
2. Eligibility: resolve operator, client, entity, jurisdiction, instrument, service, venue, account permissions, investor qualification, sanctions constraints, source-of-funds requirements, tax context, data rights, expiry and provenance. Unknown mandatory facts deny financial admission; never infer them from timezone.
3. Specialized intelligence: distinguish monetary/crypto networks, equity cash flows, bond promises, commodity carry, FX relative-money exposure, option convexity, stablecoin reserve/redemption mechanics, protocol credit and staking rewards, and speculative-token reflexivity.
4. Lifecycle fidelity: corporate actions; maturities and calls; options exercise and assignment; futures delivery and roll; swaps/perpetual funding and liquidation; token forks, redenominations, migrations, unlocks and governance; staking cooldowns; withdrawal gates.
5. Economic comparison: compare implementable distributions of terminal wealth, liability satisfaction, stress liquidity and capital utilization after all costs, using consistent base currency and funding opportunity cost while preserving distinct horizons and legal risks.
6. Evidence-aware discovery: point-in-time universes, delistings and failures; verified identifiers; independent sources; event/knowledge time; source confidence; manipulability; licensing; executable liquidity rather than reported volume.
7. Risk and capacity: issuer/custodian/chain/protocol/bridge/venue dependency graph, gross and net exposures, nonlinear stress, liquidation paths, capital and liquidity reservation, correlated failures.
8. Market operation: calendars, auction phases, tick/lot and minimum constraints, clearing/settlement, trading halts, chain finality, borrow availability, collateral haircuts and funding costs.
9. Horizon alignment: separate observation interval, feature lookback, forecast horizon, decision cadence, execution horizon, holding period and rebalancing interval. Fast observation can support slow investment; frequent observation never justifies unnecessary turnover.
10. Safe abstention: reject unavailable access, unknown payoff/legal claims, unobservable material risk, untrustworthy data, absent exit capacity, uneconomic net benefit, inadequate operational capability or broken reconciliation.
11. Institutional expansion: retain potential for licensed datasets, legal review, clearing and custody integration, fixed-income analytics, cross-asset risk, derivatives valuation, event-driven accounting, institutional execution and business continuity even when inaccessible today.
12. Independent authority: research proposes; deterministic admission and risk rules constrain; accounting and reconciled ownership remain authoritative; learning cannot alter eligibility, permissions, settlement semantics or safety constraints.

## Shared versus specialized
Common: identifiers and provenance; typed monetary quantities and units; event/knowledge clocks; signed mandates and permissions; state transitions; accounting postings; exposure dependency graphs; scenario outcomes; evidence/uncertainty; execution intentions; reconciliation; decision audit trails.
Specialized: legal rights and recovery priority; valuation and payoff; settlement and lifecycle; order mechanics; funding, borrow and tax; market calendars; protocol security; concentration/unlock data; corporate actions; physical delivery and storage; option exercise; default/recovery; redemption gates.
Never share a scalar called 'cash', 'price', 'volume', 'return', 'leverage', 'liquidity' or 'yield' without its units, contract, provenance and temporal meaning.

## Market family model
- Major native crypto spot: network/adoption/security and monetary/supply theses, momentum/volatility/microstructure research, continuous market coverage, venue and custody fragmentation.
- Less-liquid, governance and new tokens: token-specific rights, unlocks, holder control, contract powers, transfer/sell feasibility, manipulability and end-to-end liquidation; discovery does not imply tradability.
- Stablecoins: a redemption and reserve/issuer/currency/counterparty exposure problem; distinguish native from bridged representations and lending claims; mark to executable price and redemption eligibility.
- Tokenized/RWA/gold: legal wrapper and holder rights first; distinguish actual security ownership, beneficial/custodial entitlement, issuer debt, synthetic price exposure, and fractional allocated gold. The chain is a registry/settlement layer, not a substitute for off-chain enforceability.
- DeFi and staking/lending: cash-flow sources, variable rates, bad debt, collateral/oracle/liquidation, utilization, contract/admin/governance powers, withdrawal queues, bridges, slashing and rehypothecation.
- Equities, ETFs and REITs: residual claims, earnings/accounting quality, distributions, corporate actions, benchmark exposures, fund structure, liquidity transformation and valuation/NAV.
- Bonds and money markets: contractual cash-flow schedules, yield conventions, curve, spread, credit/recovery, duration/convexity, accrued interest, callability, minimum lots, settlement and executable dealer liquidity; distinguish deposit claims, sovereign bills and fund shares.
- FX: currency-pair exposure, base/quote convention, domestic/foreign funding, spot settlement, forwards/swaps/roll, macro regimes, convertibility and jurisdiction-specific access.
- Commodities: physical supply/demand and storage/seasonality; spot/allocated holdings versus futures, fund or synthetic claim; curve/roll/delivery/position constraints.
- Derivatives: contract-specific payoff and greeks, multiplier, exercise/expiry, margin/liquidation, collateral denomination, funding and settlement; linear-looking exposure can hide nonlinear insolvency paths.
- Alternatives/frontier/illiquid assets: documents, valuation uncertainty, locks/gates/capital calls, sparse trading, local FX/control/tax/ownership conditions; analysis and strategic allocation may be feasible even when algorithmic execution is not.

## Initial admission and stopping doctrine
Allow broad monitored research with provenance. Require appropriate legal, data, valuation, cost, liquidity, accounting and operational models before faithful simulation. Permit decision proposals only within a declared mandate and uncertainty budget. Financial execution requires separate authorization and demonstrated capability for the exact account/product/venue/strategy/horizon tuple. An unavailable or missing required dimension cannot be overridden by expected alpha.
