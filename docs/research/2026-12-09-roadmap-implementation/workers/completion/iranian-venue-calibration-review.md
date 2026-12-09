# Wallex and Nobitex calibration and integration review

## Scope and status

Completed read-only review of existing source and retained experiments in `/workspace/scratch/ccc213fb78bf/Trade`, initially pinned at `569466c17afe4981d5878fb053eb30f742ae5f22` on 9 December 2026. No new market observations were fetched, no existing fixtures were changed, and no market/account operation was invoked. Dates and numerical results below describe the retained historical evidence, not current venue conditions. The scope was source and evidence discovery with independent arithmetic over retained CSVs, not an exhaustive audit of every adapter or a rerun against the absent original market databases.

## Immediate findings

1. The repository already has venue-specific public adapters, point-in-time Wallex rule/fee observations, exact feasibility, canonical financial accounting, shared-cash portfolio replay, cross-venue route primitives and treasury/liquidity projection. These are the appropriate integration seams; another independent financial ledger would duplicate existing authority.
2. The retained experiments demonstrate substantial symbol, side, size and timing variation. Their measured spreads/depth can constrain scenarios, but their assumed discounts, completion models and simulated returns cannot be promoted into observed execution facts.
3. There is useful retained L2 data in `docs/architecture/astra-review/market-extension/venue_routing_books.csv`. The original `data/live/market.db`, `data/live/multi_venue_quotes.sqlite3`, fee snapshots and raw archives are **not present in this checkout**. The source repeatedly points to the original Windows workspace `D:/Github/Trade/data/live/`.
4. The stronger November 24–28 capacity study has very sparse contemporaneous Nobitex coverage. It cannot establish a stable venue-routing advantage or scalable capital capacity.

## Retained measurements and their interpretation

### November 24 paired public-book comparison

Sources: `evidence/studies/execution-and-venues/venue-execution-cost.json` and the adjacent Markdown report. Generated at `2026-11-24T13:51:53.225578+00:00`, maximum timestamp match skew 15 seconds, approximately 5.4 hours of observations.

| Market | Matched pairs | Wallex median spread, bp | Nobitex median spread, bp |
| --- | ---: | ---: | ---: |
| BTCUSDT | 306 | 16.71 | 12.03 |
| ETHUSDT | 305 | 24.24 | 12.52 |
| SOLUSDT | 301 | 32.44 | 18.89 |
| USDTTMN | 307 | 1.03 | 2.10 |
| XRPUSDT | 305 | 27.01 | 17.32 |

The JSON also retains symbol-specific depth in quote currency: for BTCUSDT, 713.21 / 1,318.93 USDT on Wallex/Nobitex; for ETHUSDT, 1,869.44 / 687.43 USDT. The USDTTMN depth is in TMN, not USDT; unlike quote currencies must not be pooled as comparable dollar liquidity.

These are retained aggregate observations, not the underlying raw tape. The report's all-in taker costs and annual savings additionally assume a **30% Nobitex discount** and a 12.4-times annual turnover model. They are derived scenarios. The current native `nobitex_fee_schedule` defaults to zero discount, and the `FeeSchedule` contract documents that a discount needs an account receipt. No account receipt proving the old discount was found in the artifacts inspected so far.

### November 24–28 scheduled capacity audit

Primary retained files:

- `docs/architecture/astra-review/market-extension/venue_routing.py` — exact read-only analysis and filters.
- `docs/architecture/astra-review/market-extension/venue_routing_books.csv` — 832 rows of retained book views.
- `docs/architecture/astra-review/market-extension/venue_routing_orders.csv` — 6,656 modeled parent scenarios.
- `evidence/studies/portfolio-execution/venue_routing_summary.csv` and `venue_routing_capital.csv` — derived aggregation.
- `evidence/studies/portfolio-execution/VENUE_ROUTING_AND_PILOT.md` — qualifications and interpretation.

The grid runs from `2026-11-24 12:00 UTC` through `2026-11-28 06:00 UTC`, every six hours, over 13 markets: 208 symbol-slots. Each slot appears for both venues and both strict/receipt-only alternatives. Those alternative rows are not independent additional observations. Valid books require positive uncrossed prices and quantity, ordered unique top-five levels matching the recorded top, no flags, and receipt/event ages no greater than 30 seconds; the strict branch also requires an event timestamp.

Independent recomputation from the retained CSV:

| Strict view | Valid slots / scheduled | Median spread, bp | Median bid depth, USDT | Median ask depth, USDT |
| --- | ---: | ---: | ---: | ---: |
| Wallex | 131 / 208 | 39.341839 | 1,761.3691812 | 1,343.2596770 |
| Nobitex | 13 / 208 | 22.983174 | 1,729.6468000 | 2,041.7958436 |

All 13 valid Nobitex records belong to one slot, midnight UTC on November 28; only 12 symbol-slots have both venues. Receipt-only sensitivity raises the paired count to 25, but does not establish missing exchange-clock freshness.

**Additional clock qualification:** all 131 valid Wallex rows in this retained CSV have `ts_event == ts_avail`. The documented Wallex depth protocol lacks an independent exchange timestamp/sequence. A historical column named ts_event is therefore not sufficient to certify an independent venue clock. Preserve this as legacy/receipt-clock evidence when adapting the CSV. Current `BookTop` and native capture contracts keep unknown event clocks and clock status separate.

The script applies 13-bp published USDT taker fees for both venues, received-base fees on buys and quote fees on sales, walks top-five levels, and uses one common arrival midpoint. Its 65-bp unresolved-dollar penalty is a stress assumption. Inventory is assumed prefunded and hypothetical competing parents independently reuse the same displayed books. It does not simulate funding transfers or a continuing portfolio.

For 10,000-USDT parents, the retained report gives scheduled buy completion 17.0% → 18.6% and sale completion 19.6% → 21.2% when adding the second venue. Only 3/12 paired buys and 2/12 paired sales complete. For scaled archived orders at 100,000-USDT account size, mean dollar completion rises from 24.75% to 26.37% on buys and from 33.96% to 36.35% on sales. These are displayed-capacity counterfactuals, not observed fills or a capital recommendation.

## Local-data locations and availability

Verified absent in this checkout: `data/`, `gym-core/data/`, `data/live/market.db`, `data/live/multi_venue_quotes.sqlite3`, `data/live/models/` and `data/research-archives/market-extension/`.

Source clues:

- `gym-core/scripts/cross_venue_arb_audit.py` defaults to `D:/Github/Trade/data/live/market.db` and `D:/Github/Trade/data/live/multi_venue_quotes.sqlite3`.
- `gym-core/scripts/record_multi_venue_quotes.py` defaults to `../data/live/multi_venue_quotes.sqlite3` and `../data/live/market.db` when run from gym-core.
- Portfolio study runners resolve repository-relative `data/live/market.db`; the routing study also reads `data/live/structured_fees.json`.
- `evidence/studies/portfolio-execution/archived_inputs.json` identifies `data/research-archives/market-extension/rare_precision_events.csv.gz` (7,834,406 bytes; SHA-256 `269b81d36c15a47d8ab6158c003da91b737195030c4e793631f66f47935dc1a6`) and `wide_events.csv.gz` (8,865,738 bytes; SHA-256 `a97ea088abcd740213b18cf545e7165414db03ba0841698aa622712aa880f6f8`). These are location/identity clues, not files verified present here.
- `evidence/forward/operational-health.json`, dated November 25, reports 7,739 multi-venue quote rows, 20 fresh Nobitex symbols and 268 liquidity-pool rows on that historical host. It does not establish current host health or current data availability.

## Additional studies that should inform implementation

### Side, size and fill uncertainty

`evidence/studies/execution-and-venues/smart-execution.json` and `.md` were generated at `2026-11-25T20:26:59.808998+00:00`. They model 250-USDT legs using up to five displayed levels, a 15-second matching tolerance, and a 300-second causal book check for a passive Nobitex buy followed by a taker fallback. Examples include:

| Market / side | Samples | Wallex taker cost, bp | Nobitex taker cost, bp | Modeled smart taker, bp | Modeled passive-buy rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| BTCUSDT buy | 1,196 | 21.65 | 16.45 | 14.28 | 38.9% |
| BTCUSDT sell | 1,196 | 23.23 | 17.08 | 15.44 | — |
| ETHUSDT buy | 1,214 | 24.34 | 18.40 | 16.98 | 34.5% |
| XAUTUSDT buy | 367 | 18.01 | 27.71 | 14.01 | 18.1% |
| XAUTUSDT sell | 367 | 36.71 | 11.00 | 11.00 | — |

These are retained modeled execution outcomes on public books. The report's phrase “live passive fill check” does not establish an authenticated account fill or queue priority. Its aggregate outputs are useful scenario leads, but the stricter later study's coverage and common-arrival controls must be retained. XAUT's buy/sell asymmetry alone rules out treating Nobitex as uniformly cheaper.

The later `evidence/studies/portfolio-execution/REPORT.md` records only three archived parent orders for the matched maker timing replay, with one fresh comparison. That sell cost 34.23 bp immediately versus 396.37 bp in delayed arms, with no modeled passive fill; changing maker fee from 0 to 5 bp had no effect. The opening-side ablation found zero observed eligible buy entries. These later limitations preclude interpreting the older passive-buy percentages as validated deployment fill rates.

### Lot rules and ticket feasibility

`docs/architecture/astra-review/market-extension/pilot_ticket_specs.csv` retains 253 Wallex specification rows. The last rows inspected cover `2026-11-28 02:58:27.891684 UTC` through `08:58:28.993441 UTC`:

| Symbol | Quantity decimal places | Minimum quantity | Minimum quote notional |
| --- | ---: | ---: | ---: |
| BTCUSDT | 8 | 0.00000001 | 1 USDT |
| ETHUSDT | 5 | 0.00001 | 1 USDT |
| XAUTUSDT | 5 | 0.00001 | 1 USDT |

These are dated Wallex rows, not current rules or Nobitex rules. `pilot_ticket.py` separately imposes an **internal 5-USDT floor** using `max(5, venue_min_notional)`, after flooring each proposed quantity. A 5-USDT ceiling can round below that internal floor. The report's zero feasible 5-USDT tickets therefore does not prove a universal venue minimum above 5 USDT.

The 512-day July 2025–November 2026 pilot replay had no complete contemporaneous specification vintage for any positive ticket intent; its strict arm stayed in cash. Reusing the observed November 28 specifications retrospectively was explicitly labeled a design sensitivity. This distinction must survive adaptation: a current rule must not become a historical rule merely because the symbol matches.

### Treasury, liquidity deadlines and FX

`evidence/studies/v3-adaptive-engine/treasury-liquidity-and-fx-receipt.json` and `.md`, generated `2026-11-26T08:34:45.156251+00:00`, contain four **modeled** studies:

- A fixed 1,000-USDT prefunding sweep reduced modeled normal cost from 38.50 bp with all funds at Wallex to 22.88 bp with all at Nobitex. Missed opportunities still ranged around 80%. Under an assumed 25% Nobitex outage, the all-Nobitex missed share rose to 86.3%. The 25% outage frequency is a stress assumption, not an observed outage estimate.
- Gold-token substitution over 842 overlapping closed-bar days and 49 switches gave 138.49% with a same-close upper bound, 86.85% with next-open execution and 47.29% with next-close execution. The extreme timing sensitivity is a reason to require explicit clocks, not a forecast of switching profitability. The minus-3% issuer shock is a scenario.
- For a modeled BTC/ETH/XAUT 10,000-USDT book, 5-minute recovery was 74.7%, versus 99.8% after one hour. At 50,000 USDT, those figures fell to 36.1% and 67.8%. Residual inventory is not cash; these public-book liquidation scenarios do not guarantee settlement by the stated deadline.
- The 1,632-day 2022-06-01–2026-11-18 decomposition reported USDT buy-and-hold up 777.59% in TMN, versus modeled strategy gains of 2,114.38% in TMN and 152.33% after stripping the FX factor. Whatever the strategy result, the lesson for reporting is concrete: separate trading PnL, USDT/TMN depreciation, venue basis, fees and external cash flows.

`docs/architecture/astra-review/market-extension/fx/REPORT.md` provides a more explicit route experiment. For 5–25 November recorded books, a 10-USDT-equivalent size, 30-second age bound and two-second leg delay produced 1,852 eligible decisions out of 13,104, 284 proposed switches and only 248 comparable switches. The modeled mean saving was 12.83 log bp per comparable switch, 1.99 log bp across comparable intents, with 16-bp fees assumed per conversion. Two-leg cash settlement and unpriced/missing paths remain material. Its historical candle experiment explicitly says the earliest stored hourly USDTTMN vintage for the five-quarter interval arrived on November 15, 2026; ordered historical bars do not prove historical installation knowledge, L2 liquidity or executable fills.

### Margin and liquidity pools

`gym-core/docs/wallex-margin.md` records public probes from November 5, 2026 UTC: 35 returned markets, coefficient grid 1 through 10 in steps of 0.5, liquidation margin 0.15, maximum age 1,814,400 seconds, and a 14,400-second extension period in inspected previews. For a particular BTC/USDT ratio-2 request with 100-USDT collateral, the long preview returned a 200-USDT loan; the calculator's 50–850-USDT collateral range applied to that request. Fees differ by direction and currency. These values must come from each saved public preview, not become global constants or personal account entitlement.

`evidence/studies/execution-and-venues/nobitex-margin-vs-wallex-credit.json`, generated `2026-11-25T12:31:07.580838+00:00`, records public-list eligibility for 13/13 and 18/18 tested symbols, a reported 0.0005 daily borrow rate and 0.0264 idle-pool APR. Its levered returns, annualization and pool earnings are simulated. The inspected artifact does not contain authenticated borrow, pool subscription, withdrawal or settlement receipts. A public capacity/APR field is not spendable cash, a guaranteed yield or a transfer-time observation. Wallex per-position margin and package-based trade credit also have different collateral and liability semantics and must remain distinct products.

## Concrete reuse map

All paths in this section are under `gym-core/src/gym/` unless stated otherwise.

| Concern | Existing source | Appropriate integration use and boundary |
| --- | --- | --- |
| Wallex public protocol | `adapters/wallex.py`; `services/collector.py`; `services/collector_catalog.py` | Reuse venue-specific parsing, reseeding, backoff and catalog rules. Depth snapshots have receipt clocks; do not fabricate provider sequence or exchange time. |
| Nobitex protocol and denomination | `adapters/nobitex.py` | Existing REST and Centrifugo parsing, separate trade/book records, IRT-wire price division by 10 into TMN, explicit unknown event time. No generic symbol substitution can replace this normalization. |
| Positioned Nobitex capture | `services/nobitex_capture.py`; `services/nobitex_replay_inputs.py` | Connection epochs, publication offsets, raw references, receipt clocks and replay matching already exist. Offset gaps, connection changes, missing frames and duplicate conflicts are explicit failures. Current native capture roster is BTCIRT, ETHIRT, USDTIRT, BTCUSDT, ETHUSDT; expanding it is a deliberate tested adapter change. |
| Public rule/fee vintages | `adapters/public_venue_metadata.py`; `services/collector_catalog.py` | Immutable Wallex MARKET_RULES/FEE_SCHEDULE rows bind received_at, known_from, raw_ref, raw SHA-256, parsed body and observation digest. Query as of the decision cutoff. Preserve unreadable/currently missing metadata separately from an older known spec. |
| Account and modeled cost | `services/cost_defaults.py`; `services/execution_calibration.py`; `services/external_journal.py` | Prefer explicit overrides or dated account GET receipts, with maker/taker and fee asset distinguished. Public feed delay is a lower-bound proxy; paper slippage is circular and display-only. |
| Exact market feasibility | `domain/execution/feasibility.py`; `domain/execution/venue_rules_codec.py`; `domain/instruments/quanta.py` | Feed observed venue/account/instrument rules and actual side-specific depth into exact lot/tick/notional/reserve calculations. Partial-fill fee reserves already account for multiple fee ceilings. |
| Single-order venue alternatives | `services/trading/venue_adviser.py` | Rank one-symbol alternatives at a common cutoff/quote currency using each venue's own balances and constraints. It does not split orders, move cash or submit an order. |
| Joint prefunded routes | `domain/execution/arbitrage_route_planner.py`; `services/trading/arbitrage_workflow.py` | Existing exact spot cycles model per-venue/account/asset nodes, shared depth depletion, primary and recovery reservations, observation skew, unhedged notional/time, replenishment and failure assumptions. Do not treat a top-of-book cross-gap as an executable atomic arbitrage. |
| Financial effects | `adapters/persistence/financial_store.py`; `services/trading/workflow_oms.py`; `services/trading/capital_arbiter.py` | Keep one canonical scoped ledger and native grants/admission/fill/settlement. Scope sequence and risk checks must remain attached to each account; decision context is not itself a capital approval. |
| Shared-cash and mixed-currency replay | `services/portfolio.py`; `services/portfolio_replay/`; `services/data_portal.py` | Existing snapshot-consistent chronological replay handles shared cash, pending buys, point-in-time rules and separately denominated cash. Current portability tests exercise a second venue and EUR/GBP with reconciliation; the engine is not fundamentally restricted to Wallex or one naming suffix. |
| Allocation objective | `domain/target_portfolio.py`; `domain/target_portfolio_planner.py` | Existing target inputs distinguish buy/sell costs, taker fee, impact, horizon volume, holding cost, venue cash, locked inventory, issuer caps and factor constraints. External optimization libraries can supply candidate targets or peer checks while canonical exact feasibility and accounting remain downstream. |
| Treasury buffers and issuer exposure | `services/treasury/treasury_service.py` | Uses scoped balances, available/restricted status, per-venue/account/asset buffers, issuer caps, suggested transfers and unfunded shortfalls. Timestamped canonical valuation is required for usable issuer ratios. Default transfer fee 0 and settlement 1,800 seconds are configuration assumptions, not measurements. |
| Dated obligations and settlement | `services/treasury/liquidity_contracts.py`; `liquidity_ladder.py`; `liquidity_io.py` | Existing exact account/owner/asset/deadline contracts and verified FinancialStore projection distinguish available cash, receivables, reserved/in-transit assets, gross debt and buffers. Baseline uses current available cash; conditional earliest/latest settlement scenarios are separate and do not guarantee fulfillment. |

The current narrow `services/decision_workflow*.py` demonstration is cash-only PAPER with a two-symbol contract. It is not a suitable place to silently relabel `paper` as Wallex/Nobitex or assume eight decimal places for every base asset. The generic market-data, portfolio, feasibility and scoped financial contracts above are the stronger starting points for the user's broader multiasset/treasury objective.

## Cost facts versus defaults

The current source contains these published L1 rate tables, expressed as basis points:

| Venue / quote | Maker | Taker | Status in this review |
| --- | ---: | ---: | --- |
| Wallex / USDT | 10 | 13 | Retained published schedule constant; use an actual vintage/account receipt for a measured dated rate. |
| Wallex / TMN | 25 | 30 | Same qualification. |
| Nobitex / USDT | 10 | 13 | Same qualification; zero discount is the native default. |
| Nobitex / TMN, IRT or RLS normalized to TMN | 20 | 25 | Same qualification; denomination normalization is required. |

`FeeSchedule.effective_rates` may apply a supplied discount and a verified volume tier; it does not authenticate the evidence for that input. `cost_defaults.calibrated_cost` uses at most 24-hour-old suitable account GET evidence when available. Without evidence or explicit published-fee selection, its legacy fallback is 0.001 fee and 500 ms latency. Those defaults cannot be described as measured current venue costs. The static published-fee builders can stamp construction time; adapters should retain the source kind as a published assumption instead of treating that construction timestamp as a fetched observation.

`execution_calibration.calibration_report` requires at least 20 nonnegative samples, a declared freshness bound and no negative clock samples for a per-symbol latency candidate. Whole-market percentiles deliberately produce no common execution-latency candidate. Fee and slippage remain null in that report, automatic application is false, and public trade-event-to-local-receipt timing is explicitly not authenticated order round-trip latency.

One specific reuse hazard remains in older research tooling: `gym-core/scripts/record_multi_venue_quotes.py::compare_live_wallex_vs_nobitex` hardcodes a 30% Nobitex discount, one unit filled on both legs, zero transfer cost and zero residual unwind cost. It selects a latest Wallex row without an explicit age check. `scripts/cross_venue_arb_audit.py` similarly defaults to a 30% discount and a 1-USDT replenishment assumption. These functions are exploratory comparisons, not calibrated execution authority. Reuse the parsers and native route/feasibility contracts instead.

## Implementable integration recommendations

1. **Adapt explicit supplied data paths through existing readers.** Support original MarketDB snapshots, the older multi-venue quote SQLite schema and the retained routing CSV as distinct source kinds. Open originals read-only, begin a stable snapshot where applicable, hash input bytes/rows and write derived outputs separately. Refuse missing paths instead of letting SQLite create an empty database. The retained CSV's strict/receipt-only alternatives need deduplication by the actual source snapshot, not by treating each alternative as a new sample.
2. **Carry venue, instrument, denomination, receipt and source identity through every normalized record.** Separate received, available, event and publication clocks; keep unknown values unknown. Preserve the IRT/RLS-to-TMN conversion and its unit epoch. The retained float-rendered CSV cannot recover original raw-frame precision or prove raw provenance; label the artifact and uncertainty honestly.
3. **Build symbol/side/size/time-conditioned scenario costs.** Reuse actual bid/ask and displayed levels where retained, and summarize spreads/depth only within a declared window and freshness/quality policy. Published fee tables, account discounts, latency, outage frequencies, settlement delays and impact parameters need separate source/status fields. Aggregate spread medians alone cannot reconstruct a sequence of executable quotes. OHLCV may feed return/covariance features; it cannot silently supply historical L2, queue fills or account fees.
4. **Route existing allocation intents under local venue budgets.** Begin with `rank_venue_alternatives` for independently feasible choices and native exact feasibility. Use `ArbitrageRoutePlanner` only when the request actually needs a jointly funded multi-leg route and has explicit recovery/funding assumptions. Enforce shared depth depletion and per-venue prefunded cash; never reuse one observed book independently across competing orders inside an account simulation.
5. **Connect targets, execution and treasury through the canonical store.** A statistical or optimization provider should return forecasts/candidate weights and diagnostics. Native risk, lot rules, fees, budgets and OMS should decide the executable effects. After every committed event, project balances into treasury and the liquidity ladder, preserving reserved assets, unsettled receipts, transfer delays, currency and owner scope. A lower modeled fee is insufficient reason to drain a venue's cash below its upcoming obligations.
6. **Use ordinary libraries where they replace a real maintenance burden.** Current runtime dependencies already include aiohttp, sqlite3 in the standard library, zstandard, cryptography and tzdata; research extras include NumPy/scikit-learn, while CVXPY/skfolio are already declared verification peers. Retained study scripts use pandas for tables. These can support transport, ingestion, statistics and allocation experiments without owning money or venue authority. The repository's portfolio technology matrix already recommends selective integration of Riskfolio-Lib/skfolio/Cvxportfolio references with explicit transaction-cost and timing limitations; package capability is not a substitute for local venue calibration.
7. **Validate adaptation against retained observations and explicit failure cases.** Useful acceptance cases include 10× Rial/Toman confusion, missing event clock, source mismatch, stale/future or crossed books, duplicate levels, insufficient side depth, historical rule-vintage gaps, unjustified discounts, competing cash reservations, delayed second-leg fills, unavailable withdrawal paths and liabilities due before settlement. Compare independently calculated quote cash, base inventory, fees and residuals with canonical projections. Preserve each prior study and declare any changed model or rule assumption as a new run identity.

## Delivery and residual unknowns

The implementation agent received the exact retained CSV/JSON paths, recomputed counts and medians, clock and denomination qualifications, dated lot values and absent raw-data paths. The review did not install a provider, fit new models, fetch new quotes, rerun original-host studies, or alter the captured evidence.

Remaining unknowns are the location and integrity of the original host's current databases/raw archives, current account-specific maker/taker discounts and permissions, observed order/cancel/fill/settlement latency, reliable transfer-time distributions, current borrow/pool terms and independent prospective execution performance. These should be represented as explicit missing inputs or labeled scenarios. They do not prevent using the existing architecture and retained data to implement and test the broader autonomous portfolio/treasury path.
