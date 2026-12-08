# G3 independent baseline — execution, market mechanics, capacity and financial units

Status: frozen outside-in assessment, written before reading repository contents, other reviewers' findings or old audits. Inputs at this point are the complete external research brief, the complete RL brief, and G3's assignment. This is a set of design hypotheses, not a claim about TradingGYM's implementation or its actual venues. The adjacent SHA256 file is the freeze record. Date: 2026-12-08.

## The fundamental problem worth solving

A useful trading research system should establish which decisions are financially meaningful and executable under uncertainty. Price prediction is a subsidiary problem. A forecast that cannot survive spread, fees, currency conversion, liquidity, inventory obligations, latency and settlement is not a useful trading decision. A system that reports attractive returns by marking an unfilled obligation at the mid-price has changed the question instead of solving it.

The smallest credible product is an evidence-producing execution and accounting laboratory. It should make observed data, assumptions, inferred liquidity, simulated orders and actual exchange acknowledgements distinct. An educational or analytical product may remain valuable even if no profitable strategy qualifies.

## Necessary capabilities, independently specified

1. **Typed economic instruments and units.** Each instrument requires immutable identity, venue, base quantity, quote currency, scale, tick/lot/minimum notional, settlement asset, issuer if any, contract multiplier and validity interval. A number called `price` is insufficient. Currency conversion must declare direction and timestamp. An IRR/TMN scale cannot be inferred safely from a ticker string. A dollar-linked token is a risky instrument, not an unconditional USD cash balance; a gold token is not automatically equivalent to immediately redeemable physical gold.

2. **Conserved accounting and explicit obligations.** Cash, available cash, reserved cash, base inventory, liabilities, fees, pending settlement and open-order reservations must reconcile through every event. Buying consumes quote and creates base inventory. Selling consumes available base unless a separately modeled borrow or margin contract authorizes a liability. Sell capacity therefore differs from buy capacity. An order cancellation request is not a cancellation acknowledgement. A remaining order quantity, borrowed position, or pending withdrawal cannot disappear at an episode boundary.

3. **A venue capability and evidence contract.** Order types, identifiers, replacement semantics, price-time or other priority, matching rules, partial fills, precision, rate limits, fees, timestamp granularity, data fields and reconciliation endpoints are versioned facts with source dates. Public API access is separate from rights to store, redistribute, train on or sell data. Eligibility, redemption and account rights require current official evidence and cannot be deduced from technical reachability.

4. **Causal event order.** Exchange time, receive time and local action time must be distinct. Decisions can use only information available at their decision time. Orders act at arrival time, subject to latency and time uncertainty. Book update gaps, stale snapshots, duplicated trades, crossed books, clock jumps and disconnects should invalidate or degrade inference explicitly rather than quietly producing fills.

5. **Depth-bounded aggressive execution.** A marketable order consumes the opposite book with price-level accounting, fees, rounding and partial completion. Visible depth is a point-in-time upper bound on immediately accessible displayed liquidity, not a promise. Repeated fills must not reuse already consumed displayed volume within a simulation unless replenishment is modeled. Beyond observed depth, either reject/clip execution or report a separate uncertain impact extrapolation.

6. **Honest passive execution.** A touched quote is not sufficient proof of a fill. Queue position, matching priority, trade direction, cancellations ahead, hidden liquidity and latency matter. With market-by-price data, queue position is partially observed; pessimistic and optimistic bounds are more defensible than a single confident fill path. Passive strategies require fill-conditioned markouts to expose adverse selection. Spread capture must be assessed after fees and inventory liquidation, not by counting successful fills alone.

7. **Inventory, completion and risk.** Risk controls must operate on exposure, reserved resources, residual obligations, concentrated issuer claims and liquidation feasibility. Inventory bounds and order admission remain deterministic constraints independent of ML/RL rewards. Liquidation should be a sequence of feasible executions under stressed depth and latency, not merely a mark-price subtraction.

8. **Implementation shortfall and capacity.** Compare decisions at a declared benchmark time and price. Report signed costs for buys and sells; spread, explicit fees, delay, impact, price drift and residual completion terms. Capacity depends on acceptable completion probability, time horizon, adverse liquidity states and capital availability. A single slippage basis-point scalar cannot establish capacity.

9. **Financial-economic decomposition.** Separate underlying asset return, local FX movement, stablecoin premium/depeg, token issuer basis, venue segmentation, funding/carry, transfer fees and settlement delay. A cross-venue price difference is not arbitrage until all required capital, inventory, transfer, account and settlement constraints are satisfied. Collateral correlation and wrong-way risk belong in the same analysis as headline spread.

10. **Scientific evidence tiers.** Distinguish an accounting-correct toy model, a historical event replay, a calibrated model, a shadow experiment and an operational deployment. Replays generally hold the market path fixed and cannot reveal how a new large order would have changed later liquidity or other participants. Synthetic experiments demonstrate mechanisms and failure modes; they do not prove profitability, venue calibration or live readiness.

## Promising alternatives and comparisons

### A. Execution and transaction-cost laboratory

Prioritize accounting invariants, venue adapters, order lifecycle, unit-safe prices and a small set of transparent execution policies. Start with immediate depth-bounded execution, uniform TWAP, participation caps, deterministic price collars and no-trade. This is low conceptual complexity and produces decision-relevant evidence even without predictive alpha. A cost curve and completion frontier may be more useful than another trading indicator.

### B. Stochastic control and optimization

Classical mean-variance execution schedules, transient impact/resilience models and inventory-aware quoting supply interpretable reference policies. Their model assumptions should become explicit sensitivity parameters, not universal market truths. A short-horizon model-predictive controller can recalculate a feasible schedule as liquidity changes while preserving accounting and risk constraints. Fit simple spread/depth/imbalance models before adopting neural simulators.

### C. Calibrated event replay plus bounded uncertainty

For venues with reliable trade and depth streams, replay events and represent uncertain queue position as a range or distribution. Keep an uncalibrated conservative mode when data are insufficient. Compare independent tools as semantic or differential oracles, not as evidence that any engine's default assumptions are correct. A compact adapter over a mature replay engine may beat constructing a full matching engine; a transparent local kernel may be easier to audit for only a few venue types.

### D. RL execution as a later bounded experiment

Execution offers a finite parent-order objective and measurable completion obligation, making it more suitable for controlled sequential learning than unconstrained profit maximization. However, an agent trained on fixed replay can exploit free liquidity, uncancelled order races, terminal inventory truncation, or rewards that ignore unfinished quantity. Only compare bounded policies after deterministic baselines and simulator-fault tests exist. No real-money exploration, reward-based safety substitution, or promotion from a single synthetic win.

### E. Treasury and market-access intelligence

Currency, token issuer and venue constraints can support a useful treasury and exposure product. A local quote may be decomposed into international reference, local currency conversion and a residual basis; the residual is a research observation, not a guaranteed convergence trade. Stress-test blocked redemption, frozen transfers, exchange outages and collateral depegs independently and jointly. This is promising where market segmentation dominates conventional liquid-market microstructure.

## Assumptions to challenge

- Every recorded trade could have been captured by our order.
- Top-of-book prices are available for arbitrary size.
- Missing data imply no price movement or unlimited liquidity.
- A limit order fills when a candle crosses its price.
- A cancel removes exposure at request time.
- The arrival sequence can be reconstructed from coarse snapshots.
- Maker fees compensate for adverse selection in all regimes.
- A token redeemable in principle is redeemable by this user on this venue today.
- Spot sells and buys are symmetric, or sell actions imply legal/technical shorting access.
- A local FX quote, a stablecoin quote and official FX are substitutable.
- A frozen historical path is a valid large-order counterfactual.
- Liquid-market impact coefficients transfer to thin, segmented venues without new calibration.
- A higher return in a simulator proves the policy is better, or the system is ready to trade.

## Independent experiment proposal, before code inspection

Build a small deterministic/synthetic benchmark with fixed seeds and no external trading dependency. Compare naive full fills at mid, depth-bounded immediate execution, uniform slicing and a participation-capped policy. Predeclare size/depth regimes, buy and sell sides, displayed-depth asymmetry, latency, market drift, spread, impact, fees, available quote/base and completion deadline. Track filled fraction, VWAP, explicit cost, unfilled quantity, marked economic shortfall and a separately reported stressed completion penalty. Include a cancel-in-flight partial fill and settlement/issuer stress fixture if feasible.

Primary hypotheses: (H1) ignoring finite depth and residual obligations makes a cost comparison favor non-execution; (H2) thin and asymmetric books yield side-specific capacity; (H3) latency or transient impact can reverse policy rankings; (H4) no single schedule dominates all liquidity states. Accept only arithmetic/mechanism conclusions; do not infer alpha or estimate live capacity from synthetic constants. Preserve all scenarios, including results that do not support the hypotheses.

## Decision gates

Hard prerequisites outrank upside: unit and conservation invariants; current venue/issuer evidence or explicit unknown status; causal order lifecycle; feasible liquidity; explicit residual obligations; permission/data-rights boundary; independently enforced risk. Complex models remain deferred when these fail. Promote methods only for measured gains over transparent baselines under paired data, costs, completion requirements and adverse scenarios. Reject additional complexity whose apparent benefit vanishes under conservative fills or whose maintenance exceeds decision value.

This document must remain unchanged after its SHA256 is recorded. Later evidence belongs in `05-microstructure-research.md` and the recommendation register.
