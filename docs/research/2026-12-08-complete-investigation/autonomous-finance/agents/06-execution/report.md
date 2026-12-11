# Execution, market structure and external engines — specialist report 06

**As of 8 December 2026. Research and design only.** No accounts, credentials, venue calls, project imports, trades, deployment or new financial authority were used. The frozen independent model preceded project reconciliation. Exact external sources are EXE-S01–S35 in sources.json; inspected project/previous-study/new-experiment receipts are EXE-P01–P10 and EXE-X01 in project-evidence.json.

## Principal finding

TradingGYM can plausibly evolve toward a portfolio-aware execution and instrument-lifecycle service, provided its strongest existing boundaries are preserved: independent authority, exact currency accounting, explicit unresolved obligations and separation of order state from settlement. The next step is a shared financial contract and qualified component integration. Current evidence does not justify replacing the financial core with a trading engine or giving a learned policy direct order authority.

The economically important unit is an **approved intent plus its continuing obligations**. A strategy may stop while an order remains live, a partial fill leaves inventory, funding accrues, a loan remains outstanding or collateral remains locked. A local status, callback or process shutdown cannot erase those obligations. The new synthetic experiment makes three useful facts concrete: the same aggregate book/trade trace can yield different private fills; a terminal cancel acknowledgment can leave an unbooked known execution obligation; and a profitable matched spread can coexist with a losing unmatched position. [EXE-X01]

## 1. Responsibility boundaries

Opportunity discovery identifies a potential allocation; research supplies evidence and uncertainty; portfolio authority chooses the exposure, size, horizon and constraints; execution chooses feasible timing/routes/order types. These responsibilities have different objectives. An execution policy must not increase an investment target to improve fill statistics, spend another sleeve’s reserve, remove a hedge because it conflicts with a short-horizon signal, or change financial permissions.

| Contract | Required content | Authority boundary |
|---|---|---|
| ApprovedIntent | Mandate, instrument identity, desired net exposure, exact units, signed direction, size, eligible venues/accounts, decision benchmark/time, deadline, maximum cost, unmatched exposure/time limits, expiry and policy version | Portfolio/mandate approval; immutable afterward, with explicit replacement/amendment |
| ResourceReservation | Currency/instrument, account/venue location, settled/unsettled source, fee buffer, margin/gas/borrow/collateral requirements, owner IDs, quantity quanta and release evidence | Deterministic ledger and independent admission; not strategy bookkeeping |
| ProposedChildOrder | Intent ID, client ID, venue/account, quantity, order type/TIF, price/trigger, self-trade setting, expiry and maximum resource consumption | Policy proposes within existing bounds; cannot create authority |
| ExternalFact | Raw message/receipt, source, venue/client/execution IDs, event/receive/knowledge times, sequence, gross/net quantity, fee currency, correction/reorg links and confidence | External observations remain immutable and may be incomplete or contradictory |
| ReconciliationDecision | Expected/observed balances, fill coverage, outstanding orders, settlement state, duplicate/correction handling, discrepancy state and justified reservation release | Independent economic reconciliation; source of authoritative projections |

A modular monolith can implement these boundaries initially. Additional services are warranted when isolation or independent failure behavior is useful; more AI agents are not themselves a safety mechanism. Learned execution, if eventually useful, chooses among allowed child actions. It must not own authentication, permission changes, account facts, money arithmetic, event truth or release decisions.

The existing Rust order state already distinguishes lifecycle, effect, settlement and cancellation; cancel acknowledgment alone does not close the obligation. Pure admission advice explicitly cannot grant funded authority. Those foundations align with the independent target and should be generalized carefully. [EXE-P03, P04]

## 2. Execution objective and transaction-cost analysis

Measure execution against an explicit decision benchmark and arrival benchmark, with completion and risk alongside price. Keep decision-to-arrival delay separate from venue execution. A VWAP comparison can be useful but may reward postponement or omit an unfilled opportunity; a low average fee can conceal adverse selection. Best execution can also have jurisdiction-specific process obligations. FINRA’s covered-member rule illustrates a multifactor assessment including order terms, market conditions and quotation accessibility; this is not a determination that the owner is subject to that rule. [EXE-S25]

For a bounded spot buy, a useful unit-consistent accounting definition is:

`shortfall = C + (Q − N) × PT − Q × P0`

Here Q is the **net base target**, N is net base actually received after base-denominated fees, C is net quote outflow including quote fees and a separately declared treatment of third-asset costs, P0 is the decision price and PT is an explicit terminal opportunity-price benchmark. The remaining-target term is counterfactual opportunity cost, not a realized cash posting. A base fee changes N and must not also be charged a second time in C. For multiple currencies, derivatives, financing or corporate actions, use a full benchmark-wealth/cash-flow comparison rather than stretching this spot formula. This refines the frozen baseline’s shorthand by making net-unit and fee-conversion choices explicit.

Almgren–Chriss motivates a tradeoff between expected execution cost and price risk under explicit assumptions. It does not supply universal coefficients for today’s assets. Order-flow/depth research and queue-reactive models motivate finer information and calibration, but their empirical findings or stochastic assumptions cannot be transplanted automatically to another venue or horizon. [EXE-S03, S34, S35]

The initial execution baselines should be no action when intent permits, immediate bounded crossing, deterministic TWAP/participation schedules and transparent cost-risk control. Compare the same intent, information cutoff, constraints and terminal treatment. Report implementation shortfall distributions, completion/deadline failures, inventory markouts, rejects, cancellation outcomes, unresolved quantity-time, resource utilization and stress exit cost. Do not select only fully completed orders: rejected/unfilled attempts are part of policy outcomes.

## 3. Order and matching semantics

| Instruction | What it constrains | What remains uncertain |
|---|---|---|
| Market | Requests immediate access to liquidity under venue protections | Available depth/arrival price; partial completion, price bands, throttling or venue rejection |
| Limit | Execution-price bound under the venue’s rules | Whether/when it fills and how much; maker versus taker classification |
| IOC | Immediate eligible execution followed by removal of residual under the specific contract | Quantity filled before residual removal; actual fees and acknowledgment timing |
| FOK | Immediate full execution or no execution under venue-defined semantics | Whether eligible full liquidity exists at processing time; routing and hidden-liquidity treatment |
| Post-only | Restricts taking liquidity under venue policy | Rejection/repricing/auction differences and later queue position |
| Stop / stop-limit | Trigger condition and resulting action | Trigger basis, gaps, limit nonfill and protection behavior |
| Cancel / replace | Requests a change to an existing obligation | Fills in flight, unknown outcome, priority loss and overlap until confirmed |

Coinbase rules supply one concrete example of these distinctions, including price protections, stop-limit non-guarantees and venue-specific priority. CME’s multiple allocation algorithms show why a universal FIFO assumption is insufficient. Neither source establishes owner access or the mechanics of every instrument. [EXE-S01, S02]

Instrument capability metadata must include tick/lot and minimum notional constraints, order units, multipliers, fee currency and tier dates, maker/taker rules, matching/allocation, order modification priority, TIF support, self-trade prevention, auctions/halts, sessions, calendars, settlement and margin. A metadata hash establishes identity of a claim, not correctness of its contents. Unknown capabilities should block that requested behavior or return explicit unsupported status.

Fees can be in base, quote or a third asset, and can be negative rebates. A fee valuation in the reporting numeraire does not turn it into that currency’s cash flow. Funding, financing and borrow are time-dependent obligations. Coinbase’s documented product distinguishes funding calculation from clearing cash posting; broker borrow availability can change and recalled stock can force a buy-in. These are product-specific examples of the required lifecycle model. [EXE-S30, S33]

## 4. What public observations cannot prove

OHLC does not reveal intrabar event order. L1 does not show all depth. L2 aggregation hides queue identities and cancellation locations; market-by-order data improves observation but does not reveal all hidden liquidity, future latency or counterfactual impact. More data can reduce uncertainty without identifying an exact fill.

In the frozen witness, five 2-X orders at 100 have latent order A,B,C,OUR,D. Two of A/B/C/D cancel, then 4 X sells. All six histories produce public depth10→6→2 and the same 4-X trade. If two orders ahead cancel, OUR fills 2 X; if one ahead and D cancel, OUR fills 0 X. A single public observation hash therefore has two valid private outcomes. The 3-versus-3 count is combinatorial, not a 50% empirical fill probability. [EXE-X01]

Simulators should output a declared scenario distribution or identified set, with parameters estimated only from appropriately detailed data. A label such as conservative or adversarial must specify which uncertainty it bounds. Missing favorable fills and retained adverse fills affect PnL differently, so a lower fill count is not universally a lower performance bound. Prospective own-order evidence is required to calibrate private execution when later separately authorized; public replay alone cannot provide it.

Main’s passive simulator already implements a displayed queue-ahead proxy, print capacity, fee denomination and cancel/repeg scenarios. Those are useful explicit models. They do not establish true queue rank. Its optional crossing non-post-only branch assumes a full requested-size fill at touch without an explicit depth cap; that assumption requires qualification for any thin-market claim. No project execution was performed to expand this static finding. [EXE-P02]

## 5. Residual orders, split routing and DEX execution

A cancellation request leaves the original obligation exposed until external evidence narrows it. A timeout is unknown. A duplicate fill must be economically idempotent; a correction needs a compensating event rather than silent mutation. When terminal cumulative quantity exceeds locally booked unique fills, reserve the known missing obligation or conservatively retain more until evidence resolves it.

The synthetic canceled-order fixture reports cumulative 3 X while only 2 X has arrived in local fill details. With maximum price 101 and quote fee 0.001,101.101 USD remains reserved despite terminal order status. After the delayed unique 1-X fill is booked, the hold can close. The reviewer confirmed this mechanism and separately identified missing general validation in the toy replay; production intake needs stricter checks. [EXE-X01; reviewer-amendment.md]

Multi-venue routing requires actual per-account resources. Consolidated net exposure does not make an asset on venueA immediately deliverable on venueB. Pre-positioned inventory, funding, transfer time/cost, withdrawal limits and counterparty concentration belong in the plan. Define maximum unmatched amount/time, allowed hedges and authority for completion or unwind. If one leg fails, the remaining leg is a position requiring management; an “arbitrage” label does not close it.

The fixture buys 3 X at 100 on A and sells 2 X at 101 on B with quote fees. The matched 2-X spread is 1.598 USD, but the route leaves +1 X and -98.502 USD incremental cash. Marked incremental wealth is +1.498 USD at 100 and -18.502 USD at 80. This is a mechanism demonstration, not an estimate of actual spread opportunities. [EXE-X01]

DEX routes require separate contracts. Uniswap swaps act against protocol-specific pool state with router/pool protections rather than an order-book queue. Submission, successful inclusion and finality are distinct. Gas is a separate currency/resource cost; reverted execution can still consume it. MEV exposes transaction ordering to adverse behavior, and finality/reorg rules are chain-specific. Cross-chain bridges or CEX/DEX combinations are not made atomic by the ability to combine calls within one on-chain transaction. [EXE-S05–S07, S31]

Require pinned chain/pool/token/router identities, token decimals and transfer behavior, approvals/allowances, nonce management, gas limits, exact-input/output semantics, minimum output/maximum input/deadline, receipt and finality state, reorg compensation, and independent balance reconciliation. Fee-on-transfer/rebasing tokens, hooks, contract upgrades, bridges and tokenized claims should be separately eligible, not admitted merely by finding a symbol or quoted pool.

## 6. Asset lifecycle requirements

| Asset/product | Execution/lifecycle specialization | Minimum accounting consequence |
|---|---|---|
| Equities / ETFs | Sessions, auctions, corporate actions, locates/borrow, dividend and settlement timing | Positions/orders/cash entitlements change under splits, distributions, symbol changes and delistings; adjusted prices must not double-count cash |
| Bonds / bills | Face amount, clean/dirty price, accrued interest, coupon/day count, maturity/calls/default | Acquisition payment and cash-flow schedule differ from a simple price×token quantity |
| FX | Pair orientation, product type, value date/calendars, rollover and payment mechanism | Distinct currency obligations; PvP removes a principal mismatch mechanism but does not guarantee completion or eliminate liquidity/replacement risk |
| Futures | Multiplier/tick value, initial/variation margin, expiry/roll, first notice/last trade and cash/physical settlement | Margin is collateral, not purchase notional; settlement and delivery obligations survive strategy stops |
| Options | Exercise style, assignment, expiry, contract adjustment, premium/margin and underlying obligations | Short assignment or exercise can create new positions/cash obligations; closing the software does not end them |
| Perpetual / margin crypto | Mark/index, funding, collateral haircuts, liquidation and debt repayment | Funding/accrual posting and free collateral are distinct from spot PnL |
| Tokenized / staking / lending claims | Issuer/protocol rights, redemption, lockup, coupons/yield, slashing and contract/bridge state | The token may represent a different claim from direct underlying ownership; receipt tokens and liabilities require separate valuation and settlement |

Evidence anchors are corporate-action interface documentation [EXE-S12], Treasury accrued interest [S29], BIS FX settlement [S28], CME settlement [S26], OCC assignment [S27], funding/borrow [S30, S33] and SEC staff tokenization taxonomy [S32]. These examples motivate instrument-specific contracts; they are not universal legal or accessibility determinations. The U.S. T+1 rule also has scope and exceptions and must not be projected onto all markets. [EXE-S04]

## 7. Horizon, latency, capacity and economics

Observation cadence, feature lookback, forecast horizon, decision cadence, execution horizon, holding period and rebalancing cadence must be separate fields. A monthly allocation can have second-level execution monitoring. A fast market-data loop does not itself produce a high-frequency strategy.

| Decision/holding context | Useful execution information | What must be demonstrated |
|---|---|---|
| Monthly/quarterly or multi-year investment | Point-in-time instrument actions, current tradability, quotes/spreads, sessions and settlement | Turnover/cost-aware schedule, no stale-data execution, funding/settlement liquidity, benchmark attribution |
| Daily/weekly tactical | Timely quotes and participation/depth where size requires it; own-order status | Completion/cost distribution, overnight/session gaps, cash and borrow constraints |
| Minutes/hours intraday | Sequenced quotes/trades, latency distributions, financing and actual fills | Edge after spread/fees/impact, cancel/reject risk, capacity and adverse-selection sensitivity |
| Seconds | Event ordering, depth updates, gap detection, clock/receive-time discipline | Robustness to latency variance, stale quotes, outages and inventory accumulation |
| Sub-second / market making | Detailed event data, reliable timestamps, measured gateway/venue latency and queue uncertainty | Connectivity/access advantage, fees/rebates versus adverse selection, operational staffing and economically sufficient capital; currently unestablished |

Capacity is not average daily volume multiplied by a universal percentage. It depends on execution size and speed, volatility/depth/spread, impact, alpha decay, financing, collateral, venue concentration and the time/cost of exiting under stress. Calibrate per market and show sensitivity outside observed size. A static replay that does not alter historical liquidity cannot prove our own impact or arbitrarily scalable returns.

A transparent feasibility calculation separates variable cost from fixed research/data/infrastructure/operational cost. For executed notional V, fixed cost C contributes 10,000×C/V basis points under the declared turnover denominator. If the conservative gross opportunity estimate does not exceed variable costs and risk constraints, increasing capital is not a solution; impact may make it worse. No owner capital, eligibility, infrastructure or staffing assumptions were supplied, so concrete capital requirements and HFT feasibility remain undetermined.

Execution observability and reconciliation can be valuable without directional alpha: preventing unit errors, identifying fee/currency drift, reducing unnecessary turnover, measuring avoidable implementation shortfall, detecting stranded resources and giving a portfolio manager credible completion/cost evidence. Any business-value estimate still requires a measurable baseline and implementation/maintenance costs.

## 8. Four-engine benchmark and project gap

The detailed verified matrix is technology-benchmark.md/.json. LEAN is a candidate multi-asset research/reference component; Nautilus a candidate precisely pinned execution-model experiment; Hummingbot a candidate source of crypto connector/controller patterns; Freqtrade a bounded candle-research comparator. None is financial authority. Current documentation limitations are explicit, and licenses/releases are separate from implementation performance. [EXE-S08–S24]

The earlier Nautilus 1.221.0 study is a scoped negative unmodified-adoption result, primarily reflecting fee policy and selected lifecycle semantics. It is not a blanket engine rejection. Current v2-context documentation and Rust workspace 0.70.0 must not be substituted for that Python wheel. Installed engine/fee/license hashes and the reconstructed frozen native source were inspected. No current external-engine runtime benchmark was performed here. [EXE-P08–P10]

Main already has meaningful currency/fee/timing/capacity models, a shared receipt boundary, optional exact kernel and independent order/authority states. Separate unmerged repairs fix validation-before-mutation in CashBook.post. These are not assumed merged or deployed. The native operator source remains documented as disarmed/unpublished/host-unqualified, with a 2027-02-08 checkpoint and manual LIMIT scope. This investigation changes none of those commitments. [EXE-P01–P07]

## 9. New study, challenge and stopping criteria

The frozen study returned 17 supported outcomes, 244 exact field comparisons with zero oracle mismatches, three unsupported requests and one byte-identical repeat. A separate reviewer confirmed 70 independently derived fields and 12 cancel prefixes. Its outside-fixture probes found negative fill prices were accepted and contradictory terminal cumulative quantities were not quarantined. Those findings are retained in reviewer-amendment.md. The toy code is not an input-validation library or production simulator and must not be adopted as one.

The study has no empirical fill rates, confidence intervals, profit estimates or production claims. No entire engine was duplicated. No further optional experiment was added after the fixed mechanism study, rerun and independent challenge. The practical next gates are qualified typed contracts, exact reservations, input/discrepancy validation, transactional posting/reconciliation and a single pinned external component comparison under identical economics.

## 10. Priorities and decisions

The machine-readable recommendation register provides all17 requested substantive fields. Immediate priorities are to preserve authority/lifecycle separation, define intent and capability contracts, label fill uncertainty, and close the economic reconciliation/input-validation boundary. Then add transparent transaction-cost/capacity evidence and instrument-specific accrual/settlement support. Engine integration, multi-venue routing, DEX operations and learned execution remain conditional on those prerequisites. Genuine HFT expansion is deferred until access, latency, data, costs and capacity are measured.

The defensible ambition is a progressively qualified financial execution and lifecycle service that can serve investment, tactical allocation, hedging and trading under shared portfolio constraints. Its differentiator would be credible economic obligations and measurable execution quality across strategies. Its ability to recognize unsupported certainty and abstain is part of that capability.
