# Research notes
## Batch 1 — legal claims and access, 2026-12-08
Primary sources already falsify the idea that a common ticker, chain, market price, or official register gives common ownership rights or access. MiCA authorization is service-and-location-specific; registered whitepapers are not regulator approval. SEC staff's January 2026 taxonomy separates issuer-sponsored securities from third-party structures, with important limitations on legal force. Circle's October 2026 non-EEA terms condition direct redemption on eligible Mint access and distinguish secondary token holding. Paxos's December 2026 gold terms distinguish fractional allocated ownership from account access and large physical redemption units.

These establish requirements, not eligibility for this user. User jurisdiction, investor status, legal entity, capital and current account permissions remain unknown. Issuer documents are primary contractual evidence but not independent proof of reserves, legal enforceability in insolvency, or operational redemption under stress.

Negative findings: no source establishes project eligibility; no universal token-equals-underlying equivalence; no basis to count USDC as insured cash or to pass reserve interest automatically to holders.

Next: traditional market lifecycle and instrument semantics; protocol and venue access; authoritative risk/data sources.

## Batches 2–4 — lifecycle, protocol, access and data
Traditional assets require settlement, corporate-action, credit and physical-delivery fidelity. A stock chart, token chart and futures chart cannot share all financial semantics: instrument price domains can include zero/negative values and liabilities can exceed posted margin. Record clean/dirty bond price, multiplier, denomination, calendars and funding conventions explicitly.

Protocol documents confirm that Aave withdrawals depend on unborrowed liquidity, while staking exit depends on protocol and provider mechanics. A liquid staking token has secondary-market exit risk distinct from underlying withdrawal. Uniswap explicitly does not guarantee complete/accurate warning coverage; absence of a warning is not a screen pass. 'Audited' is evidence of a past process, not proof of present contract safety.

Access research produced a consequential negative result: October 2026 Coinbase/Deribit migration documentation coexists with older International Exchange onboarding pages. The admission registry must version actual legal counterparty, venue, contract and API route; uncertain conflicting documentation blocks execution until resolved. Never hard-code product access from a brand.

UK official sources also disprove a simplistic blanket statement that all retail crypto exchange-traded products are prohibited: certain listed cETNs and crypto derivatives now have different treatment. EEA provider derivative questionnaires/tax information are separate from MiCA cryptoasset-provider registration.

Data research: public SEC APIs can seed research, but current aggregate financial facts require accession/knowledge-time reconstruction. TRACE trades do not establish executable quotes. Exchange non-display licensing can cover analysis/risk use, so a retail quote subscription is not assumed to license an autonomous institutional engine. No project-specific cost quote established.

## Batch 5 — complete market taxonomy
Saved 30 distinct market/product rows. Listed/private REITs, ETF/ETN structures, cash/deposits/funds, private restrictions, FX settlement, commodity delivery and negative price domains require specialized lifecycle and valuation. FINOS CDM offers a relevant composable schema/lifecycle reference, with adoption subject to fit evaluation. No current instrument, operator or account access was verified. Additional evidence supports technology-neutral financial-instrument classification in the EEA.

## Phase B read-only reconciliation — first code findings
Root authorized reconciliation only after the combined target freeze. Verified original main HEAD 3459570ee606ccaf9a794bd7588503891012242f and unmerged repair HEAD 3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a. Both status checks were clean; no AGENTS.md found in applicable roots or source trees.

Original source is richer than a generic price bot: exact quanta, scoped ledger valuation separating marked/executable/stress/encumbered balances, bitemporal InstrumentRealityBundle, append-only public rules/fees, instrument issuer/underlying metadata, paper-only capability disclosures, observed-depth token diagnostics and RWA OTC guards already exist. Preserve and adapt them. The original source explicitly reports corporate_actions_modeled=False for token diagnostics. Its OTC catalog distinguishes oil futures and copper-miner ETF exposure from physical commodity exposure and sets custody_eligible=False.

Material limits: InstrumentMaster has no full legal-claim/redemption/default-rights model; InstrumentRealityBundle covers product/account-tier identity and public spot execution, not jurisdiction/client/service eligibility. A bounded runtime keyword search found no dedicated bond-coupon/yield-curve, on-chain honeypot/staking/slashing, or issuer-redemption machinery. This is bounded evidence, not proof that no prototype exists anywhere. Model/valuation positive-price constraints fit the present spot scope and must not be weakened globally to add negative-price futures. Numeraire self-price=1 is dimensionally correct and is not by itself a stablecoin/USD peg assumption.

The separate repair diff corrects NavReference's USD/USDT conversion direction, preserves finite-depth exit residuals/debt in TMN carry, and improves treasury mark provenance, scoped source budgets and unavailable status. The repairs remain unmerged; their accepted verification manifest is prior evidence, not a fresh test run by this assignment.
