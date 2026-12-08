# Project reconciliation — assignment 01
## Scope and evidence boundary
Read-only comparison performed **after** the independent specialist baseline and root's combined target were frozen. Original baseline SHA256 remains `e6c0c17ef47b830cb6224d6bc4cd0dd66d816b76b1cc4133edc6b8e3743afbde`.

- Original main: `/workspace/scratch/d0ff2123179f/Trade`, commit **3459570ee606ccaf9a794bd7588503891012242f**.
- Separate unmerged repairs: `/workspace/scratch/d0ff2123179f/Trade-follow-through`, commit **3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a**.
- Both HEAD values and clean worktree status were directly observed. No source was changed, no account was accessed and no network/market operation was executed.
- Prior follow-through report and accepted verification manifest were read as prior evidence. Their test counts are not new tests run by this assignment.
- Review scope: direct reads of instrument, valuation, capabilities, RWA/token diagnostics, public metadata, selected adapters and treasury/carry repair diffs; bounded Python-runtime searches for broader asset/legal/protocol semantics. This is not a full repository audit.

The existence of Tehran/TMN conventions and Iranian venue adapters describes software scope. It establishes nothing about the owner's residence, legal status, access or capital.

## 1. Existing main capabilities to preserve
| Area | Directly observed implementation | Evidence |
|---|---|---|
| Exact units and currency denomination | Decimal inputs reject binary floats; `AssetScaleSpec` converts atomic quanta exactly and distinguishes fixed IRR/TMN denomination from market exchange rates. | `gym-core/src/gym/domain/model.py`; `domain/instruments/quanta.py` |
| Identity and instrument vintage | `InstrumentId` has venue/symbol/base/quote/kind. `InstrumentRealityBundle` adds account tier, status, denomination epoch, effective/known clocks, source reference and execution/public-spot policy. Timeline selection validates hashes and bitemporal scope. | `domain/model.py`; `domain/instruments/reality.py`; `adapters/instrument_timeline.py`; `adapters/market_vintages.py` |
| Preliminary cross-asset master | `InstrumentMaster` includes underlying, issuer, product kind, calendar, quantities and custody eligibility. It is not a complete legal-claim model. | `domain/venue_contracts.py` |
| RWA exposure distinctions | AbanTether's research catalog includes tokenized ETF/commodity references, explicitly distinguishes USO oil-futures exposure and COPX mining-equity exposure from physical commodities, and sets `custody_eligible=False`. Supplied OTC quotes have expiry/size; guards include session, NAV deviation and issuer/venue caps. | `adapters/abantether.py` |
| Honest paper capability labels | Workspace output sets `funded_authority=False` and `live_order_submission=False`, identifies spot/margin/trade-credit/OTC paper scopes, and marks account eligibility unverified. Public margin evidence expires rather than granting account permission. | `services/capabilities.py` |
| Public venue evidence | Append-only public fee/rule observations have raw references, digests and availability cutoffs. VenueFacts explicitly says hashes/source labels do not authenticate observations or grant money authority. | `adapters/public_venue_metadata.py`; `services/venue_facts.py` |
| Valuation and encumbrance | `value_account` distinguishes marked, executable, stress and encumbered values; liabilities use asks and available assets bids; missing marks make values unavailable; suspense prevents executable valuation. | `domain/accounting/valuation.py` |
| Token exit diagnostics | Token diagnostics require authentic venue observations, check staleness and finite exit depth, and explicitly output `corporate_actions_modeled=False` and a proxy limitation. | `domain/token_and_margin_audit.py` |
| Risk boundaries | Single-quote spot risk excludes liabilities/suspense from its scope, handles transit as nonspendable, and includes illustrative stablecoin/gold depeg and other shocks. | `domain/spot_risk.py` |
| Reference-market breadth | Bybit reference adapter accepts selected spot/linear fields with publication/receipt distinctions; stored reference groups include quotes, mark/index, funding and open interest. This is observation, not derivative trading authority. | `adapters/global_feed.py`; `adapters/market_vintages.py` |
| Treasury scaffold | Venue liquidity buffers, restricted-status balances, issuer caps and advisory transfer intents already exist. | `services/treasury/treasury_service.py` |
| Authority separation | Arm preflight says READY is not permission and never arms; policy is scoped to Wallex USDT/TMN. | `services/arm_preflight.py` |

These are meaningful reusable financial components. A proposed broad system should extend them with typed claims and specialized adapters, not replace them with a universal model or bypass their provenance and authority boundaries.

## 2. Material unmerged repairs in this domain
### FX denomination
Original `NavReference.fair_quote_price` multiplies by a variable documented as **USD per USDT**. The separate repair divides by it and validates positive finite Decimal inputs and an aware timestamp. This is a material units correction, not a feature-expansion claim.

The independently run, offline source probe uses a USD 100 underlying, one share per token and a USDT quote:

| USD per USDT | Dimensional oracle, USDT per token | Original main | Unmerged repair |
|---:|---:|---:|---:|
| 0.8 | 125 | 80 | 125 |
| 1.0 | 100 | 100 | 100 |
| 1.2 | 83.33333333… | 120 | 83.33333333… |

The code, exact source hashes and raw results are preserved in `experiments/project-nav-probe.py` and `project-nav-probe-results.json`. This is a source-level dimensional check over three inputs in two snapshots, not a market backtest.

### Finite exits and remaining obligations
The repair to `domain/tmn_carry.py` replaces residual filling at the last displayed price with the shared finite-depth liquidation result. It retains partial/unavailable quantities, residual inventory, debt, exit proceeds/fees, stopping time and explicit entry/renewal assumptions. It sets `funded_authority=False`. The current main's prior infinite-depth behavior must not be used as evidence for cross-venue or multi-asset capacity.

This assignment reviewed the diff and prior accepted evidence; it did not rerun the carry suite or obtain real borrowing/exit observations.

### Treasury evidence and source budgeting
The repaired treasury service requires typed scopes and valuations, tracks missing/stale marks and NAV mismatch as unavailable, distinguishes non-reserved suggestions, validates status, and consumes each source surplus across suggestions. These repairs improve the scaffold for MKT-04 and MKT-07. They do not establish issuer reserves, deposit insurance, redemption eligibility, actual transfer feasibility or deployable treasury authority.

### Qualification labels and data rights
The market-quality repair makes observed quote counts explicitly `OBSERVED_QUOTES_NOT_BARS` and labels the result a diagnostic. The follow-through report records unresolved historical acquisition/intended-use entitlements. Those are material limits for market expansion: a current public page or a good local numerical test does not supply a past data grant or a protected prospective cohort.

The accepted verification manifest is tied to the repair commit and reports local suites passed while native Windows, real browser and same-head remote CI remain open. It reports funded authority false. No merge or remote deployment is inferred.

## 3. Gaps relative to the frozen independent target
### Legal claim and permissions
The current master's issuer/product/underlying metadata and custody boolean are useful beginnings, but they do not encode issuer-sponsored ownership versus security entitlement versus unsecured/synthetic exposure, redemption eligibility/queues, default/recovery priority, beneficial rights, or jurisdiction/client/service-specific eligibility evidence.

The public capability service correctly disclaims account permissions. It should remain separate from a future legal/access gate. Build a three-state, effective-dated eligibility record rather than changing paper observations into implied legal permissions. Unknown owner facts must remain unresolved.

### Financial lifecycle and valuation
The inspected runtime provides exact spot/margin and token-reference mechanisms; it does not establish dedicated bond cash-flow/coupon/curve models, option exercise/assignment, futures physical delivery, complete corporate-action entitlements or issuer redemption. Token diagnostics already acknowledge missing corporate-action modeling.

Positive-price guards in `BookTop`, `QuoteSnapshot` and `ValuationMark` are appropriate constraints for their present spot scope. They are an expansion boundary for negative-price commodity derivatives. Removing those guards globally would weaken valid current contracts; add separate instrument/valuation types and associated accounting instead.

Likewise, an asset priced at one in its own numeraire is dimensionally correct. `value_account` returning one for the numeraire is not, on its own, a claim that USDT equals USD. A broader treasury layer must model currency/depeg exposure and redemption outside that identity.

### Specialization and investable breadth
The README and direct code align on a Wallex/Nobitex public-observation and paper-research focus, with USDT/TMN spot and local margin, selected Bybit references, and tokenized exposure diagnostics. Tokenized ETF references do not establish direct equities, ETF, Treasury, commodity or gold ownership. No direct traditional brokerage, bond lifecycle, DeFi lending security, staking/slashing, AMM LP or speculative-contract engine was established by this bounded review.

A bounded search of `gym-core/src/gym` for relevant legal, redemption, coupon, curve, staking, slashing and honeypot terms found corporate-action diagnostics rather than complete new asset engines. This is not proof that no historical prototype, document or experiment exists elsewhere; it is enough to avoid calling these target capabilities implemented.

### Exit and feasibility
The finite-exit and treasury repairs are prerequisites to future economic comparison. Real account fees, restrictions, timestamped market observations, transferable capital, borrowing and custody evidence remain unknown. Code availability and extensive tests do not establish legally accessible liquidity or profitable market-frequency combinations.

### Data and licensing
Bitemporal contracts and metadata hashes should be generalized to filings, corporate actions, issuer terms and legal/access evidence. Preserve the difference between authenticated provenance and a hash of supplied data. New source families need explicit licensing, retention and point-in-time availability. An additional feed connector is not complete financial-instrument support.

## 4. Recommendation reconciliation
All eight final records remain complete under `00-recommendation-schema.json`; `recommendations-phase-a.json` preserves the independent originals.

| ID | Reconciled action | Existing foundation | Critical addition |
|---|---|---|---|
| MKT-01 | Adapt | Exact quanta, InstrumentRealityBundle, InstrumentMaster, bitemporal timelines | Legal claims, lifecycle/valuation types, full product/version coverage |
| MKT-02 | Build | Honest capability and authority disclaimers, source receipts | Exact jurisdiction/client/service/account eligibility with expiry/revocation |
| MKT-03 | Adapt | Current paper research and specialist token/margin/FX references | Distinct equity, bond, derivative, commodity, protocol and long-horizon engines |
| MKT-04 | Adapt | Repaired treasury/scoped valuations and issuer caps | Reserve/redemption/liability evidence and cash/fund/stablecoin distinctions |
| MKT-05 | Experiment | Venue quote/candle/exit diagnostics and risk flags | Adversarial contract/control/supply and failed-token universe; funded use deferred |
| MKT-06 | Experiment | Public observations and treasury primitives | Protocol-specific dependency, liquidation, yield-source and withdrawal models |
| MKT-07 | Adapt | Finite-depth results, accounting, fees and repaired carry | Cross-asset same-horizon utility, capacity/cost intervals and real observations |
| MKT-08 | Adapt | Append-only receipts, bitemporal terms, source clocks | Expanded rights/coverage/vintage and decision-value catalog |

Proposed changes should build on the separately reviewed repair tree only after its normal integration and outstanding acceptance steps. This assignment does not merge it, change checkpoint policy, reopen rejected financial authority or certify a funding decision.

## 5. Immediate evidence sequence
1. Keep original and repaired states distinct and preserve current no-authority status.
2. Adopt the repaired dimensional/finite-exit/treasury contracts through the existing review process; do not claim new market capability from their correctness.
3. Extend the existing instrument master into a small documented claim/lifecycle dossier for representative native crypto, stablecoin, gold token, fund token and derivative examples.
4. Add legal/access and data-rights records with unresolved owner facts explicit.
5. Demonstrate exact lifecycle and stressed liquidity with independently reviewed fixtures before importing new market-return data.
6. Evaluate one newly selected family with permitted point-in-time data, strong baselines and its actual costs; keep institutional breadth as a conditional roadmap.

## 6. Remaining limits
No source changes, paid datasets, live quotes, credentials, trades, transfers, deployment, funded authority or user-specific legal conclusion. The three-input NAV probe is the only project-code execution in this assignment. Prior full-suite counts are retained evidence, not rerun here. The nine Phase A consequential claims plus the project dimensional claim still require independent cross-review in the central investigation.

All project source paths, hashes and commit attribution are in `project-source-evidence.json`. Unknown residency, capital, accounts and access are intentionally unresolved.
