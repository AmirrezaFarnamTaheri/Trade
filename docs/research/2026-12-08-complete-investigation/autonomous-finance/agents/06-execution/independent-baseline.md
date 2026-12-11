# Independent execution capability baseline — frozen Phase A

As of 8 December 2026. Project code, preceding audits, repair branches, other specialists and parent conclusions are UNINSPECTED. This model is derived from the complete new brief, first principles and the primary sources recorded below. It is an architectural target, not a claim that the owner has authority, access, infrastructure, capital or a profitable strategy.

## 1. Purpose and economic boundary

The execution responsibility is to transform an approved economic intent into externally confirmed positions, cash flows and continuing obligations, subject to independently enforced limits. Discovery asks what deserves attention; research estimates an opportunity and uncertainty; portfolio construction chooses exposure and opportunity cost; execution determines a feasible route and timing. Combining these responsibilities in one unconstrained policy would permit a fill-seeking action to silently change investment intent, leverage or liquidity allocation.

An approved intent must specify instrument identity, direction or target exposure, quantity units, mandate/sleeve, valuation and price benchmark, earliest/latest action times, completion horizon, maximum all-in cost, maximum inventory deviation, eligible venues, constraints and expiry. It must permit abstention, partial completion and escalation. An order is only one possible implementation of the intent. A single order acknowledgment is neither a fill nor final economic settlement.

A useful objective is a distribution of implementation shortfall, completion and residual risk: not simply average fill price. For a buy target Q at decision price P0, with fills qi at prices pi, signed fees F in the reporting numeraire, and remaining quantity Q-sum(qi) marked at an explicit terminal opportunity-price PT, define realized-plus-opportunity shortfall as sum(qi*(pi-P0))+F+(Q-sum(qi))*(PT-P0). That last term is a benchmark-based counterfactual, not a realized cash flow. Financing, settlement delay, gas, hedge cost, collateral lock and liquidation exposure may require separate terms. The decision price and execution-arrival price should both be retained so upstream delay is not hidden in the execution component. Almgren–Chriss provides a model-based cost/risk tradeoff, not universal parameters [EXE-S03].

## 2. A small control core with replaceable policies

1. **Intent authority:** an approved, immutable, versioned intent and its mandate bounds. Learned policies may propose; they cannot alter permissions, reserves or ledger facts.
2. **Resource ledger:** exact instrument/currency quantities, settled and unsettled balances, committed/available resources, margin, debt and collateral. Reservations have intent/order ownership and a state; releases require evidence that the underlying obligation ended. Multi-venue resources remain located at the actual venue/account.
3. **Independent admission:** instrument eligibility, cash/borrow/collateral, aggregate exposure, freshness, venue status, gross and net limits, fee buffers and stress headroom are checked separately from the execution optimizer.
4. **Execution policy:** deterministic schedules and bounded order choices first; sophisticated control only where it improves a stated objective under measured uncertainty. Policy can select size, urgency, eligible route, order type and cancellation within existing authority.
5. **External fact ingestion:** raw acknowledgments, order states, fills, fees, balances, positions, chain receipts and settlement messages are immutable, timestamped facts with source identity and confidence. Missing or contradictory facts remain explicit uncertainty.
6. **Independent reconciliation:** deduplicates events, links client and venue IDs, checks financial conservation and position agreement, marks unresolved discrepancies and controls release/re-entry. A local state machine is not authoritative over an exchange or chain.

Use a modular monolith and typed interfaces initially; physical service separation is justified by authority or reliability boundaries rather than a desire for many agents. Exactly-once economic effects require idempotency and reconciliation; network delivery cannot be assumed exactly once.

## 3. Semantics that must remain explicit

A venue/instrument capability contract should define tick/lot and minimum notional rules, quantity denomination, multiplier, price basis, fee schedule and currency, maker/taker status, matching/allocation rules, supported time-in-force, self-trade prevention, order replacement rules, auctions/halts, margin and settlement model. A symbol string is insufficient instrument identity.

Market orders exchange price certainty for immediacy and may be partially filled or protected/canceled; they do not prove unlimited depth. Limit orders bound execution price but not completion. IOC executes eligible available quantity and removes the unfilled remainder; FOK requires venue-defined immediate full completion or none. Post-only restricts taking liquidity, but rejection/repricing and auction behavior are venue-specific. Stops trigger another action from a specified observation (last/mark/index, venue rules); stop-limit does not guarantee exit. Coinbase is a concrete rules example, not a universal template [EXE-S01]. CME uses multiple allocation algorithms, demonstrating that universal FIFO is unsound [EXE-S02].

Partial fills change actual exposure immediately. Cancellation requests create a pending state while fills can continue; timeouts mean unknown, not canceled. Replacement may lose priority or create overlapping live exposure. Trade corrections, fee adjustments and busts need compensating records. Duplicate/reordered messages and reconnect gaps must not duplicate economic effects. Stopping strategy decisions leaves resting orders, inventory, financing, debt and collateral in place. Safe recovery first determines what exists externally; an emergency exit is a further bounded financial action, not erasure of state.

Base-asset fees reduce received inventory; quote fees reduce cash; a third fee asset introduces another balance and conversion basis. Rebates are signed cash flows, not a reason to ignore adverse selection. Borrow, funding and interest accrue across time and may survive the position's intended horizon. Exact arithmetic and unit-aware rounding are needed for reservations and accounting even if statistical features use floating point.

## 4. Identifiability and honest simulation

OHLC cannot reconstruct the intrabar event order. L1 does not identify all executable depth. L2 aggregates do not reveal private queue position, the ownership of cancellations, hidden liquidity or venue-specific priority details. Even detailed market-by-order data cannot by itself determine future latency, our counterfactual impact or all hidden events. Models should distinguish observed facts, calibrated distributions and unidentifiable intervals.

The first bounded experiment will construct two latent FIFO histories with identical public aggregate observations yet different fills for our order. It will add a small exact-arithmetic state replay for partial depth, fee denomination, cancel/fill races and cross-venue residual exposure. A Fraction/analytical oracle will be independent of the Decimal implementation; deterministic conservative reservation rules provide a strong operational comparator. Wrong optimistic rules will be diagnostic negative controls, not the only baseline. Frozen fixtures cannot establish live reliability, queue calibration, alpha, best execution or general engine fidelity.

## 5. Venue and chain differences

Centralized venues expose order/ack/fill/balance and custody processes subject to connectivity, throttling, operational and counterparty risk. A book snapshot is time-local and does not guarantee executable quantity on arrival. Splitting a route creates multiple obligations, transfers, fee tiers and asynchronous acknowledgments. Cross-venue legs are not atomic; pre-positioned inventory and explicit maximum unmatched exposure/time are essential design choices. Apparent spread profit must be evaluated after funding, inventory rebalancing, withdrawal/transfer limits and failure stress.

An AMM route consumes pool liquidity under protocol-specific state transitions, not a FIFO queue. Minimum output, maximum input, price bounds and deadline are guards; their exact semantics are version-specific [EXE-S07]. Submission, inclusion, successful receipt and finality are distinct states. An on-chain revert can spend gas without producing the desired inventory. Ordering exposes trades to MEV [EXE-S06]. Reorg/finality behavior is chain-specific; Ethereum documents a checkpoint-based finality model, which cannot be projected onto all rollups or bridges [EXE-S05]. Cross-chain claims require separate bridge and finality models. Do not equate protocol composability within one atomic transaction with atomicity across centralized venues or chains.

## 6. Instrument and lifecycle specialization

Equity/ETF execution needs trading sessions, auctions, corporate actions, short locates, dividends and settlement dates. Bonds need face amount, clean/dirty price, accrued interest, day count, coupons, maturity, calls and default/recovery. FX needs pair orientation, deliverable versus rolling products, fixing/value dates, holiday calendars and financing. Futures need multiplier, tick value, variation/initial margin, expiry, roll, first notice/last trade and cash/physical settlement. Options add exercise style, assignment, expiry, contract adjustments, Greeks and potentially unbounded contingent obligations. Crypto derivatives need funding, mark/index and liquidation rules; staking/lending and tokenized claims add redemption, lockup, issuer/protocol obligations and legal rights. Token symbols do not establish ownership of an underlying asset.

Settlement is not universally immediate or identical across countries/instruments. The U.S. T+1 rule and its exceptions illustrate why settlement calendars and instrument scope must be versioned separately from trading fills [EXE-S04]. No jurisdictional conclusion for the owner is made.

## 7. Horizon, latency, capacity and observability

Observation frequency, feature lookback, forecast horizon, decision frequency, execution horizon and holding period are separate. A monthly allocation can justify second-level execution monitoring without becoming a high-frequency strategy. Daily/weekly decisions may need point-in-time prices, actions, calendars and a deterministic scheduler; intraday execution requires consistent quotes, depth where useful, venue timestamps, fill/cancel latency and financing observations. Sub-second market making requires sequencing, clocks, queue/latency uncertainty and operational evidence that a generic cloud loop does not supply. Genuine HFT feasibility is unestablished until measured infrastructure, access, data and economic cost justify it.

Capacity is a function of size, spread, depth, participation, volatility, signal decay, nonlinear impact, financing, venue concentration and exit time. Historical volume or screen depth alone does not establish capacity. Measure implementation shortfall, completion, adverse selection markouts, rejects/cancels, response-time distributions, stale-data episodes, unresolved resource-time and stress liquidation cost. Benchmarks include no action, immediate bounded crossing, deterministic TWAP/participation schedules and transparent cost-risk control. Learned execution should be a challenger within the same intent and hard constraints, with shadow comparison and protected evaluation.

## 8. External-engine role and promotion

Frameworks are candidates for reuse of adapters, event models, simulations and scheduling; none substitutes for approved financial authority, authoritative accounting or independent reconciliation. LEAN exposes fill reality models [EXE-S09]; Nautilus exposes backtest orchestration and replaceable execution-related components [EXE-S08]. Four framework documentation reviews will evaluate scope, interfaces, licensing, version assumptions and financial limits, not infer performance from marketing or transfer an old pinned result to a new version.

Near-term success is a falsifiable execution contract, typed ledger/reservations, reproducible semantic tests, reconciliation and observable shadow operation. Promotion to any funded use requires separate authorization, eligibility, adapter/instrument-specific validation and independent operational review. The ambitious long-term destination is a portfolio-aware, uncertainty-aware execution and lifecycle service across eligible instruments, not a universal learned trader with unilateral access to all funds.

## Baseline evidence and status

EXE-S01–EXE-S09 are defined in sources.json with exact URLs, retrieval date/version assumptions, supported claims and limitations. All project capability fields remain UNINSPECTED. This baseline will not be edited after freezing; later refinements belong to separate amendments and the final report.
