# Portfolio execution evidence

The six-month simulation started with 1,000 USDT. The table pairs archived and canonical balances by execution schedule and week ending date. The maximum difference is in USDT. The final column counts weekly balances within the requested absolute tolerance.

| Schedule | Observations | Archived final | Canonical final | Maximum difference | Within 1e-6 |
|---|---:|---:|---:|---:|---:|
| opening | 27 | 934.500206 | 934.776974 | 0.307692 | 12 |
| six_hourly | 27 | 941.954173 | 943.203042 | 1.567578 | 11 |

The weekly comparison measures the total migration difference. It does not isolate base-asset fee compensation, lot rounding and capacity effects or certify daily NAV parity. The CSVs include each weekly and cumulative return.

## Capacity and strategy disposition

On the 512-day historical path the dual-issuer metals and impact-screen challenger returned 18.86% at 16 bp with 7.96% maximum drawdown. At 40 bp it returned 13.38% with 8.56% drawdown. The median incremental impact-screen benefit across the 25 reset windows was zero at both costs. The earlier 2022–2025 path also weakened the case for promotion. Dual issuers and the impact screen remain challengers. Three historical dates had locked PAXG holdings above the issuer cap. A capped target can leave an overweight holding when no executable liquidity exists.

The November archive supplied 208 symbol-slots. Only 12 had fresh quotes on both venues, all at the same UTC slot. At 100,000 USDT, splitting parent orders increased displayed-depth completion from 24.7% to 26.4% for buys and 34.0% to 36.3% for sells. This sample cannot establish sustained capacity. See [routing and pilot receipts](VENUE_ROUTING_AND_PILOT.md).

The 5 USDT ticket cap yielded no feasible rounded BTC/ETH tickets in the November test. Larger caps enabled tickets using November instrument specifications. The archive lacks contemporaneous specifications for the 512-day pilot replay. Those simulations support policy design only. The executor has zero funded authority.

## Controlled daily ledger comparison

The first comparison used two adapters backed by the canonical planner. The corrected replay replaces the canonical ledger with the original domain self-financing ledger, keeping the panel, targets, fees and schedule fixed. The original ledger reproduced all 27 archived weekly balances per schedule with zero difference. Daily canonical balances differed by more than 1e-6 on 96 of 184 opening days and 105 of 184 six-hourly days. The maximum differences were 0.311573 and 1.630139 USDT, respectively. At the final mark, the canonical path ended 0.276768 and 1.248869 USDT higher. This ablation identifies the ledger migration as the source of the archived discrepancy on the supplied path. It does not isolate the individual planner behaviors that contribute to the difference. [Daily balances](ledger_migration_ablation.csv)

## Monthly market eligibility on the canonical ledger

From May 28 through November 27, 2026, both arms started with 1,000 USDT, paid 40 bp per fill and used opening-hour capacity. Fixed eligibility returned −5.90% with 10.72% maximum drawdown and 76 fills. Monthly eligibility returned −4.86% with 17.13% maximum drawdown and 131 fills. The wider selection recovered 1.04 percentage points at the cost of 6.41 points of additional drawdown. The test limits each month's sleeve breadth, defensive breadth, covariance and eligible forecasts to that month's members. Membership comes from a later catalog and reconstructed candle histories. These results support retaining monthly selection as a research challenger.

This comparison used daily execution with opening-hour participation limits. The opening-slot schedule in the weekly chart separately applies intraday slot accounting and produced a different final balance. [Paired daily balances](canonical_monthly_universe_replay.csv)


## Execution constraints and volatility-efficiency challenger

Candle replay has one settlement implementation. Daily order count and quote-notional budget are independent constraints. The historical pilot counts filled tickets by UTC day, including across slots. The shadow preview uses a paper-account state, the tighter preview quote-age limit and cash available before any planned sells. Observed executor reservations and durable acknowledgment reconciliation remain open. The planner scales eligible orders proportionally when per-side cash or notional is scarce and rounds down to venue lots. It can leave unspent budget when allocations fall below the venue minimum. When a count ceiling binds it ranks same-side candidates by executable notional and uses symbol order as a final tie-break. The shadow path rechecks metals concentration at the execution slot using available sell-side depth.

The daily candle study used 515 dates from July 1, 2025 through November 27, 2026. The efficiency arm multiplied crypto targets by 0.5 + 0.5 × trailing 20-day Kaufman efficiency. The volatility arm capped the proposed portfolio at 12% estimated annualized volatility before the trading band. The estimate uses the existing 20-day horizon covariance and a 365-day annualization convention. The fixed band and metals policy can alter realized exposure after scaling. Opening participation and the same fee setting applied to all arms.

| Fee per fill | Reference return / maximum drawdown | Combined return / maximum drawdown | Reset windows with higher return | Reset windows with lower drawdown | Relative log return excluding two best calendar weeks |
|---|---:|---:|---:|---:|---:|
| 16 bp | +10.03% / 12.41% | +9.94% / 6.87% | — | — | −7.53% |
| 40 bp | +3.43% / 13.63% | +5.02% / 8.67% | 14/25 | 21/25 | −6.07% |
| 65 bp | −0.62% / 15.02% | +0.14% / 10.69% | 10/25 | 20/25 | −6.93% |

The combined arm remains a research challenger. Its drawdown reduction is more consistent than its return uplift. The weekly deletion measures contribution on the realized path. It does not rerun the strategy with weeks omitted. Exposure-matched controls and true unseen-date confirmation would be needed before treating this as independent alpha. No prospective maker return, funding-conditioned return or live pilot execution is established.

The Python suite passed 2,425 tests, with five skips and 35 passing subtests. Coverage measured 93.04% for domain, 89.06% for core and 57.87% for scheduled research. Ruff, the complexity ratchet and Rust workspace tests passed. The executor service was stopped. The previous reference shadow journal was retained and a new disarmed paper cohort was enrolled.

## Disarmed execution and research follow-up

- The reference fixture starts with closed daily candles and a cash-only account. Historical replay and shadow independently derive equal target weights. With the same fee convention and lot rules, the historical fill and shadow intent agree exactly on symbol, side, quantity and fee. The dry-run bridge preserves quantity, and the derived numeric ticket passes the read-only executor contract check. This is one fixture. The Rust workspace covers protected schema behavior separately.
- The durable paper reservation ledger commits reservations and incremental acknowledgments atomically. The fixture covers restart, duplicate acknowledgment, a changed duplicate request, an oversized fill and cancellation. A plan that relies on unconfirmed sale proceeds cannot be reserved. The ledger is a simulated-ticket component and is not wired to protected operator queues or venue acknowledgments.
- Canonical planning, ticket translation, paper reservations and executor contract checks now live under `services/trading`. Existing imports delegate there, and an AST test guards the canonical modules against research imports. The legacy portfolio and allocation commands are labeled in CLI help. Their implementations and the broader domain/platform package migration remain open.
- The prospective universe command selects from effective venue specifications and the last candle revisions knowable at the cutoff. It identified 55 eligible markets among 186 on November 28, 2026 and emitted a top-20 candidate list. The same scan found zero markets with effective specs on the 17 historical monthly cutoffs from July 2025 to November 2026. A historical membership-isolated dynamic-universe replay is therefore unsupported by these archives. Keep the first observation as the prospective baseline. [Current manifest](prospective_universe_manifest.json) · [Historical coverage](monthly_catalog_coverage.csv)
- The matched timing replay found three November parent orders and only one with fresh quotes at midnight, 10:00 UTC, and the deadline. On that sell, cost rose from 34.23 bp for immediate execution to 396.37 bp for the delayed arms. Neither delayed arm earned a passive fill and changing the modeled maker fee from 0 to 5 bp had no effect. Missing archival paths remain in the receipt. [Maker replay](maker_execution_replay.csv)
- The 50% hierarchical risk-parity blend preserves the proposed crypto gross weight and keeps the same forecasts, gold weight and candle constraints. It lagged the reference at all three tested costs. At 40 bp it returned 2.59% vs 3.43%, with 12.66% vs 13.63% drawdown. This tests cluster-aware risk budgeting in the fixed reference universe. Dynamic-universe nested clustered optimization stays open. [Clustered risk-budget replay](clustered_risk_budget.csv)
- The isolated 20 USDT BTC/ETH/XAUT preview policy passed the basic scope and headroom check. The first saved observation emitted zero tickets. XAUT had no executable quote and ten other symbols were outside policy. The owner policy is separate and still blocks funded readiness. The Rust service was stopped. The 14-day end-to-end observation is incomplete. [Preview receipt](spot_preview_receipt.json) · [Paper enrollment](reference_shadow_enrollment.json)

The available local candle and quote databases lack a timestamped global funding, open-interest and basis series suitable for the proposed conditioning experiment. Archived multi-venue routing evidence remains limited to the quote overlap documented in the venue study. Live routing, broad regression across all public sinks and durable operator reconciliation remain open. Preserve the original research inputs where receipts still reference them.

The latest full Python run passed 2,429 tests with five skips and 35 passing subtests. All 17 parity and dependency cases passed in the focused run, including the import guard added after full collection. Coverage reached 93.06% domain, 89.11% core, and 57.87% scheduled research. Ruff, the Python complexity ratchet, and the Rust workspace suite passed. The executor was verified stopped.

## Audit follow-up

- Preflight checks a policy's ticket ceiling against the effective lot specification and the fresh venue ask for each allowed symbol. It fails closed for missing, ambiguous or stale inputs. The test reproduces the 8 USDT order cap against a 95,000 USDT BTC ask and a 0.0001 BTC increment. The 20 USDT fixture was blocked on executable quote coverage for ETH and XAUT. [Observed preview](lot_checked_preview_receipt.json)
- The paper reservation ledger accepts actual simulated fill price and fee, checks the pinned envelope, and releases price improvement while retaining the original reserve for the unfilled balance. Operator-queue and executor receipt ingestion remain open. Request identifiers are checked against the economics of the receipt.
- The opening-time maker ablation crosses sells immediately and lets eligible buys rest post-only at the decision bid for up to 30 minutes. Unfilled quantity remains unresolved. Only one of three parent orders had a fresh opening quote, and it was a sell. Immediate and challenger outcomes were identical on that sell. The archive supplied zero observed buy entries for the post-only comparison. [Opening-time comparison](maker_side_asymmetry.csv)
- The long-history replay used 1,790 daily decisions and modeled next-open candle fills without historical intraday capacity clipping. It selected the nearest static exposure scale from a coarse grid on the first 910 days, matching mean gross exposure approximately. At 40 bp the static control earned 59.30% at 11.36% drawdown over the full path, versus 52.87% at 11.47% for Vol–ER. At 65 bp the static control earned 40.94% at 12.27% drawdown, versus 38.69% at 12.91%. Vol–ER led in the later 880-day segment, but carried higher average gross exposure. This is a seen-replay comparison and the challenger remains off the default path. [Exposure study](exposure_matched_volatility.csv)
- The original ledger already allocated limited buy cash proportionally. It also rounded target weights to eight decimal places, cleared residual units at 1e-12, and applied different reserve logic. The proposed three-toggle explanation omits those differences. Individual migration effects remain unresolved.
- Reusable experiment runners are under `replays/`, with the research directory removed from the staged changes. Original local study inputs were retained. The proof of margin, multi-venue and policy-authorized execution remains outside this paper cohort.

## Capacity, entry timing and lead-market evidence

The optional optimizer limits absolute position changes using a trailing 28-day median of prior opening-slot participation. It requires at least ten observations and uses the previous observed NAV and the last closed price to convert units into trade weights. The execution ledger still applies observed opening-volume clipping. The tested arm retains breadth defense and the trading band. It does not combine volatility, fees and route selection into one solver objective.

| Initial USDT | Reference return / drawdown at 40 bp | Bounded return / drawdown at 40 bp |
|---:|---:|---:|
| 1,000 | +3.43% / 13.63% | +6.44% / 9.55% |
| 10,000 | +2.03% / 13.81% | −5.58% / 13.63% |
| 50,000 | −4.18% / 13.17% | −6.85% / 10.35% |
| 100,000 | −7.75% / 13.78% | −1.43% / 7.66% |

The 100,000 USDT bounded arm beat the baseline in 18 of 25 overlapping resets, with a 0.54 percentage-point median return advantage. It lowered drawdown in 24 windows and made no fills in three. The constraint reduced average gross exposure from 27.18% to 15.10% on the continuous path. A static scale selected against calibration exposure returned −0.38% at 4.92% average gross on the full path. Exposure matching did not persist outside calibration, so these tests do not isolate the contribution of in-solver liquidity. The bounded arm remains a challenger. [Continuous runs](capacity_bounded_optimizer.csv) · [Resets](capacity_bounded_resets.csv) · [Static exposure comparison](capacity_matched_exposure.csv)

Overextension damping improved return from +3.43% to +3.62% at 40 bp, then fell below the reference at 65 bp. The fast volatility brake triggered on ten days, and both the brake alone and its combination with damping worsened return and drawdown at both fee levels. No rule was promoted. [Entry and crash tests](entry_and_crash_controls.csv)

The public Bybit capture observed four spot and four linear reference markets. The receipt preserves exchange response time and independently timestamped local availability. It includes mark/index basis, funding and open interest for linear observations. Historical conditioning, scheduled collection and verified local cross-venue routing remain open. The fee-aware venue adviser evaluates one-symbol venue alternatives under their own account balances. It does not split or submit live orders. [Reference receipts](global_reference_first_receipts.json)

The historical reference and shadow implementations now live under `services/trading`, with compatibility imports for existing callers. Protected operator receipt ingestion, the full domain package migration, and the prospective 14-day validation remain open. The shadow paper account enrolled a new cohort and the scheduled task returned success in the smoke check. Funded authority remains zero.
