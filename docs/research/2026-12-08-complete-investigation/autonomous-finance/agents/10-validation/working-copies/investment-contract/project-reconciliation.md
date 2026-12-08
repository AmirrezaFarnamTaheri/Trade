# Investment-intelligence project reconciliation

## Inspection boundary

The independent baseline was frozen at 2026-12-08T17:13:36.977285+00:00 with SHA256 `c98fd7bd2dc35788e89a16ae40a564de95710109871811bd47f45a96e8302e83`. Root then explicitly authorized read-only Phase B. Exact heads were verified:

| Tree | Commit | Status in this investigation |
|---|---|---|
| `Trade` | `3459570ee606ccaf9a794bd7588503891012242f` | Current original main inspected read-only |
| `Trade-follow-through` | `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a` | Separate unmerged repair tree inspected read-only |
| `agents/05-investment` | Local research artifacts | Proposed contract/design and isolated synthetic experiments; not project implementation |

No repository files, frozen project policies, account state or credentials were modified. No runtime database or live endpoint was used. `project-source-evidence.json` records 14 exact file hashes, paths, commits and supported claims. Findings are source inspection, not a complete runtime or deployment audit.

## What exists and should be preserved

| Source evidence | Observed main capability | What it does not establish | Proposed connection |
|---|---|---|---|
| INV-P01 `services/fair_price.py` | Append-only public mark journal; event and available clocks; staleness; explicit non-executable/unauthenticated/no-funded-authority flags | Intrinsic value, issuer rights, authenticated evidence or executable price | Reuse causal/storage distinction; keep market mark separate from fundamental valuation |
| INV-P02 `domain/venue_contracts.py` | Instrument issuer/product/calendar/custody fields and underlying/token share-ratio/FX reference model | Full security terms, redemption eligibility, beneficial ownership, reserves or solvency | Add a linked versioned ClaimProfile, not unstructured text on a ticker |
| INV-P03 `domain/forecasts/proposals.py` | `SignalProvenance`, `ThesisForecast`, `TargetExposure`, capital requests and related typed objects | A long-term documentary investment thesis | Keep `ThesisForecast` for event/barrier forecasts; introduce a distinct `InvestmentThesis` with explicit mapping |
| INV-P04 `domain/accounting/lot_projection.py` | Immutable lot identity with thesis attribution and basis-preserving internal transfer checks | Research argument or validity of the thesis associated with the ID | Link immutable lot/thesis references without allowing analyst agents to write the financial ledger |
| INV-P05 `services/research_grounding.py` | Numeric VALUE/DIFFERENCE/RATIO checks against native paper artifacts with matching units/inputs | Semantic grounding, source authenticity, causal explanation or forecast validity; source explicitly says these are unverified | Generalize extraction checks cautiously; do not rename a numeric checker as an investment analyst |
| INV-P06 `domain/strategies/defensive_macro.py` | Return-based factor projections, stablecoin-depeg target adjustments, offline margin/carry stress | Economic release analysis, monetary-policy reasoning, statement analysis or validated safe-haven allocation | Add scenario transmission as research; require issuer/claim and portfolio review for hedge candidates |
| INV-P07 `scripts/token_premium.py` | Descriptive comparison of token closes with proxies; explicitly warns of UTC versus NY close mismatch | Simultaneous executable arbitrage, true issuer NAV or holder-rights equivalence | Retain as descriptive diagnostic with time, proxy and rights limitations |
| INV-P08 `adapters/market_vintages.py` | Bitemporal instrument records and field-level market-reference vintages, with explicit causal clocks | Company-report/macro vintages or a general evidence store | Reuse the pattern for statements, terms and macro releases with appropriate domain timestamps |
| INV-P09 `domain/forecasts/decision_frame.py` | Content-addressed decision header and immutable scope/version references | Provenance authenticity or authority of any future research model | Reference thesis/evidence version in decision frames; do not bypass owner-policy state |
| INV-P10 `domain/accounting/valuation.py` | Exact simulated-account marking, liability treatment, missing-mark propagation and attribution waterfall | DCF, credit valuation, economic fair value or suitability | Preserve account NAV as authoritative accounting; store analytical value ranges separately |
| INV-P14 `services/research_ledger.py` | Persistent paper hypotheses, jobs, reports and alerts, with no execution authority | Full research-document lifecycle or investment promotion | Extend/adapt scheduling and audit patterns after a typed thesis service exists |

### Bounded negative search

Source/scripts/contracts were searched for `InvestmentThesis`, thesis classes, `EDGAR`, `companyfacts`, `ALFRED`, `FRED`, `DCF`, free cash flow, terminal value, balance sheet and income statement. Existing `ThesisForecast` and `ThesisLot` matched; a dedicated fundamental statement/EDGAR/ALFRED/DCF subsystem was not located. This is a scoped negative finding, not proof that no related logic exists anywhere in the repository or prior evidence.

## Separate repairs and their limits

INV-P11 corrects the `NavReference` dimensional operation from multiplication by a documented USD-per-USDT basis to division, with positive finite Decimal checks and timezone-aware observation validation. For a USD-valued underlying, dividing by USD/USDT is required to express its value in USDT before conversion to the venue quote currency. That repair is present in the separate unmerged tree; it is not credited to original main. No additional probe was run here because the root/market assignment already covers the conversion mechanism. The code diff was directly inspected.

INV-P12 refines offline carry stress so a mark-based survival ratio is distinguished from a complete executable exit with resolved debt. This improves the meaning of the reported stress result; it does not create investment underwriting or authorize borrowing.

INV-P13 is the dated data/dependency rights inventory. It explicitly records unresolved acquisition-bound data permissions. It should inform source-entitlement fields in a future evidence store. It is not a clearance for all existing data or future fundamental/on-chain/news collection. The follow-through report also records that its change set was not merged or deployed; this specialist does not restate its broad test counts as independently rerun evidence.

## Proposed gaps, not current features

The following remain proposals in this assignment: a full ClaimProfile/holder-rights graph; primary statement and footnote ingestion; accounting-quality review; company/sector models; asset-appropriate DCF/comparable/bond/redemption/adoption models; macro release vintages and scenario transmission; chain-state and token-supply/economic evidence; stablecoin/RWA underwriting; thesis monitoring and invalidation; research value-of-information budgeting; and the `InvestmentThesis/1.0` contract.

The local schema, fictional example, 15 contract checks and the 21-case/9-grid synthetic experiment are research artifacts in this directory. They were not imported into either project tree. They do not establish production security, complete semantic validation, extraction accuracy, predictive performance, suitability, operational readiness or funded authority.

## Reconciliation decision

Preserve the existing exact accounting, scoped proposal boundaries, chronological market data and paper evidence patterns. Build the first investment capability as a research-only service linked by immutable identities and evidence hashes. Integrate mature financial parsers/valuation libraries selectively after independent domain tests. Maintain separate fields for implementation, scientific evidence, operational readiness and financial authority. A proposed thesis may inform a portfolio review; it must never become an order by being assigned a high confidence score.
