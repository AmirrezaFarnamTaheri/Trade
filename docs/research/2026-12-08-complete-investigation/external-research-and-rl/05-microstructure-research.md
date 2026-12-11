# TradingGYM: execution, microstructure and market-transfer review

**G3 specialist report — completed 8 December 2026.** Repository: Trade at commit 3459570ee606ccaf9a794bd7588503891012242f. This is one independent external review among six general reviewers and two dedicated RL reviewers.

## Decision

**Build on the existing exact accounting, scoped reservations, finite-depth replay and queue uncertainty. The next valuable capability is a common economic completion contract, followed by local calibration.**

The project already implements many capabilities specified in the independent baseline. Its strongest opportunity is to make the different research paths agree about what was filled, what remains owed, what can actually be sold, and which price/fee/access assumptions were known at the time. This produces useful execution and treasury research even if no profitable strategy qualifies.

Three conclusions support that direction:

1. **Cost must be reported with the unfinished objective.** In the predeclared thin-book synthetic case, immediate execution fills 31.89% of a 25-unit buy and incurs 7.91 basis points of filled cost divided by the **parent notional**. TWAP fills 81.44% and incurs 19.92 basis points on that same denominator. Neither meets the declared completion requirement. The smaller number is not evidence that the first policy accomplished the task more efficiently. These are synthetic mechanism results, not measured venue capacity.
2. **Preserve the strong shared kernel and consolidate weaker parallel helpers.** Queue replay, finite-depth consumption, explicit margin liabilities and treasury issuer caps are already present. Separate FX and TMN carry helpers have exact counterexamples documented below. Root identified these as corroborations of earlier same-pin audit findings Q12/Q13 after G3 independently found them; they are not counted as new distinct risks.
3. **A local token premium is a research observation until the full economic route exists.** Issuer access, local venue custody, FX direction, inventory, funding, fees and settlement are separate constraints. Public redemption terms describe services; they do not establish this user's eligibility or an executable conversion path. Historical market-segmentation research reinforces that distinction without estimating today's local opportunity. [M06], [M07], [M08], [M09], [M16], [M18]

Eight full recommendations, each with the required 17 assessment fields, 16 qualitative scores, separate hard prerequisites and explicit disposition, are saved in [05-microstructure-recommendations.md](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-research/05-microstructure-recommendations.md) and its machine-readable JSON companion.

## 1. Independence and evidence boundaries

The complete external research brief and RL brief were read before work began. The outside-in baseline was written before repository, peer-review or old-audit inspection and then frozen. Its SHA256 is f4551f9473bb6e6282b474e4e2d72f050c1ba9e0c7e515423eee42ac055dadce. It remains unchanged.

Research used alphaXiv for paper discovery and selected primary-paper pages, official web documents, public GitHub source inspection, direct pinned repository reads, and isolated reproducible code. Elicit API access was unavailable under the account plan. Two recent discovery candidates could not be verified against accessible primary papers and are not evidence. Wallex Iran's current detailed API pages were not fully readable. One settlement-latency working paper was blocked by a JavaScript proof-of-work page; it is recorded as insufficiently read and supports no final technical claim.

The source register records title, authors, date/version, URL, DOI where verified, source type, read depth, supported claim, limits, project relevance, replication status and conflicts. The source set was bounded by decision value, not citation count. No empirical paper was independently replicated on its original dataset. The synthetic study is an original mechanism experiment, not a replication of any paper.

Evidence labels in this report mean:

| Label | Meaning |
|---|---|
| Independently verified | Direct pinned code observation, exact helper probe, or local repeatable synthetic result |
| Externally supported | A readable primary paper, official document or inspected external source supports the stated scope |
| Theoretically justified | A dimensional, accounting or decision argument; not an empirical performance claim |
| Plausible but untested | A proposed improvement needing project data or an implementation experiment |
| Unverified | Current eligibility, rights, rule details, market calibration or operational reach not established |
| Contradicted in scope | A specific calculation or interpretation fails an exact counterexample; not a claim that the entire system fails |

The main repository was not modified. No trading, credentials, operational deployment, external messages or authority changes were performed. The observed paper/observation-only boundary and zero funded authority remain part of the capability assessment.

## 2. What the repository already does—and where the assessment changes

The independent baseline requested these capabilities before code inspection. Reconciliation shows substantial implementation already exists.

| Capability | Directly observed implementation | Preserve or extend |
|---|---|---|
| Exact units, money and feasibility | AssetScaleSpec, quantity quanta, Fraction/Decimal arithmetic, instrument reality, balance scoping, fee assets and venue minimums | Preserve. Refine FX direction and evidence timestamps in older convenience contracts. |
| Causal events and latency | Trade/book availability clocks; feed, compute, submit, match, cancel and report latency phases | Preserve. Receipt time is sometimes a venue-clock proxy; uncertainty must remain explicit. |
| Finite aggressive execution | Shared depth replay walks levels and tracks consumed displayed liquidity | Preserve. It is not a responsive exchange counterfactual; replenishment assumptions need evidence. |
| Passive execution | Shared queue replay has conservative/central/optimistic cancellation placement, partial fills, post-only rejection, self-trade prevention and replacement constraints | Preserve. Consolidate semantic fixtures across other passive helpers; do not present one queue assumption as identified truth. |
| Reservations and lifecycle | Exact feasibility, private-event reporting, explicit open/cancel states and scoped capital | Preserve. Add parent objective and deadline semantics across reports. |
| Capacity | Scaled lots, independent replay by NAV and queue assumption, fees, replenishment/impact terms, minimum-fill gate | Extend. Largest tested positive assumed-edge NAV is not a measured live capital limit. |
| Cost calibration | Minimum sample checks, constrained spread/square-root fit, chronological holdout, unavailable/nonidentifiable outcomes and explicit public-trade proxy opt-in | Preserve caveats. Evaluate support by side, size and regime; public prints do not identify own-order causal impact. |
| Margin research | Python debt in base/quote, fee currency, accrual, CLOSE_PENDING and CLOSED_WITH_DEBT; optional finite-depth valuation | Preserve. Entry/close replay remains top-level/full-size in this path; the separate TMN carry helper is weaker. Rust liability support is intentionally deferred. |
| Treasury | Issuer caps across spendable, reserved, unsettled and in-transit balances; venue restrictions and buffer requests | Extend joint stresses and access evidence, rather than invent a new issuer-risk subsystem. |
| Cross-market routes | Prefunded scoped legs, shared-depth consumption, settlement/replenishment parameters, reservations and failure/recovery metadata | Preserve. A modeled edge remains unavailable when necessary access or contract evidence is missing. |
| Token-reference analysis | Descriptive premium half-life, causal baselines, token freshness/minimum/depth checks, explicit refusal to infer local liquidity or corporate actions from proxies | Preserve these limits and make them visible in resulting research claims. |

Key inspected paths are under /workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym:

- [execution/depth_replay.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution/depth_replay.py), [queue_replay.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution/queue_replay.py), [capacity_curve.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution/capacity_curve.py), and [execution_costs.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution_costs.py).
- [instruments/reality.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/instruments/reality.py), [venue_contracts.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/venue_contracts.py), and [adapters/nobitex.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/adapters/nobitex.py).
- [margin.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/margin.py), [tmn_carry.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/tmn_carry.py), [treasury_service.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/services/treasury/treasury_service.py), and [arbitrage_route_planner.py](sandbox:/workspace/scratch/d0ff2123179f/Trade/gym-core/src/gym/domain/execution/arbitrage_route_planner.py).

These are implementation observations, not proof of end-to-end integration, current venue equivalence, or installed operational consumption.

## 3. What transfers from established microstructure research

### Interpretable models are baselines with assumptions

| Research | Transferable contribution | What does not transfer automatically |
|---|---|---|
| Almgren–Chriss [M01] | A transparent trade-off between execution cost, exposure risk and a completed parent objective | Its price/impact assumptions, coefficients, continuous schedule or risk aversion are not local venue facts. |
| Obizhaeva–Wang [M02] | Liquidity recovery matters separately from the visible book | Constant book shape and exponential resilience are stylized; an optimal theoretical block/schedule does not calibrate actual replenishment. |
| Avellaneda–Stoikov [M03] | Inventory changes reservation prices and quoting incentives | Stylized arrivals, continuously adjustable quotes and terminal inventory valued at mid omit important completion and execution frictions. |
| Cont–Kukanov–Stoikov [M10] | Order-book event imbalance can organize short-horizon price variation; depth conditions the relation | The US equity sample and contemporaneous relation do not establish forward alpha or the causal effect of the project's own intervention. |
| Stoikov micro-price [M11] | A fitted conditional future-mid estimator is a distinct hypothesis from a weighted mid | The project's weighted-mid formula should not acquire the fitted estimator's empirical claims through its function name. |
| VPIN contrary evidence [M12] | A famous feature still needs baseline, construction and sensitivity tests | A critique of one construction/sample does not invalidate every signed-flow feature; the project's observed aggressor inputs differ from some criticized classifications. |

The appropriate first comparison is mid versus weighted mid versus a simple causal OFI/depth model, evaluated on future outcomes. A same-window price-change regression can be explanatory while being useless as a trade forecast. A passive strategy also needs fill-conditioned adverse markouts: receiving a fill can select precisely the moments when the price moves against the resting order. Gross spread capture and a high fill rate are insufficient.

Inventory control should operate alongside deterministic feasibility and exposure limits. A reward penalty or an inventory-skew formula cannot confer borrow authority, release an unresolved reservation, or turn a mid valuation into a liquidation.

### Replay has a useful but bounded role

HftBacktest's own documentation states that a historical replay cannot change the subsequent market path in response to our simulated order. Its documented default taking behavior can also exceed displayed quantity; a library name is therefore not a realism guarantee. The inspected queue source is useful as a narrow semantic comparison, not a superior ground truth. [M13]

TradingGYM already consumes its own simulated displayed liquidity and exposes three queue assumptions. That is a strength. Its depletion tracker can be conservative when real replenishment occurs at a persistent price, while replay still cannot infer how other participants would react to a large inserted order. Both facts should be reported together.

A contemporary simulator review distinguishes fitting stylized distributions from responding meaningfully to inserted actions. The decision implication is to validate the property needed for a specific experiment. A more realistic-looking synthetic price path does not necessarily make a better execution counterfactual. [M14]

**Build-versus-adopt decision:** keep the present exact financial kernel; use a pinned external replay subset only to resolve a concrete semantic discrepancy. HftBacktest commit 5f3ec40b2afb764e0fea112f941ed85523ef4e88 was inspected, with MIT reported in repository metadata. No installation or benchmark was performed. Its code license does not license external market datasets. No explicit license was observed in the inspected micro-price author-repository listing, so its example data are not proposed for redistribution.

## 4. Financial economics for the actual venue setting

### FX direction, denomination and price decomposition

With an underlying price U in USD per underlying unit, share ratio r in underlying units per token, c in USD per USDT, and e in TMN per USDT, the corresponding reference value is:

\[
V_{\rm TMN/token}=(U r/c)e.
\]

Bid/ask choice, timing and feasible quantity must then reflect the actual conversion direction. A mid-valued reference is not an executable route. IRR and TMN also require a declared scale; a 10× denomination error is independent of the USD/USDT reciprocal error.

An economically useful local price decomposition is underlying value, stablecoin basis, local FX and a residual token/venue basis. The residual may reflect liquidity, access, custody, settlement, demand or data quality. It is not automatically mean-reverting tradable alpha. The project's descriptive cross-market model already makes part of this distinction.

The direct NavReference probe uses the field's documented USD-per-USDT convention. At an underlying price of 100 USD and c = 0.9, the helper returns 90 USDT while dimensional conversion gives 111.111… USDT. At c = 1.1 it returns 110 instead of 90.909…; parity hides the error. The existing test expects multiplication. Direct callers exist in AbanTether guard and quoting-policy research code, but this review did not establish installed live consumption. This is a corroborated, scoped helper issue, not a claim about all pricing paths.

### Venue rules must have a date and a scope

Nobitex's official order documentation distinguishes base quantity and rial quote units and allows a canceled order with positive cumulative matched amount. Its current generic base TOMAN fee row is 25/25 basis points for maker/taker, whereas the pinned helper uses 20/25. The 5-basis-point maker discrepancy requires a dated provenance resolution; the current table does not prove a historical calculation or this user's fee was wrong. Constructor time is not source observation time. [M04], [M15]

Current Wallex Iran details were not fully accessible in this review. The unrelated wallex.asia payments provider was excluded. Exact current fee, aggressor-side, priority, funding, eligibility and redistribution statements remain unverified where readable official evidence was absent. Existing project comments and snapshots are useful local evidence but do not independently establish a present public rule.

### Issuer claims, venue custody and settlement are different risks

| Instrument | Documented distinction used in this review | Research implication |
|---|---|---|
| USDT | Direct issuer service requires verification, has minimums/fees, and terms restrict access and allow interruptions. [M06], [M07] | Separate an exchange balance from a currently usable redemption edge and from USD cash. |
| XAUT | The inspected issuer schedule includes direct-purchase and bar-redemption minimums, fees and delivery conditions. [M08] | A small local token lot does not imply a usable physical redemption route. |
| PAXG | Current terms describe allocated-gold beneficial ownership plus verified-customer conversion/redemption, timing and freeze provisions. [M09] | Underlying reference exposure, issuer claim, custody venue and realizable exit value remain separate. |

These statements describe public documents, not anyone's actual eligibility. The user's timezone establishes no residency, legal status or authorization. No purchase or holding recommendation is made.

Treasury should test joint shocks: stablecoin basis deterioration and local FX widening; gold-token basis and thin venue exits; a frozen venue while an issuer redemption route is unavailable; settlement delays that consume funding and buffer headroom. Different token symbols do not establish independent risk. Conversely, issuer exposure should not be erased merely because holdings move from available to reserved or in transit; existing treasury logic correctly includes those states.

Funding also needs distinct cashflows. A TMN loan extension charge, a perpetual funding payment, futures expiry basis, collateral opportunity cost and rollover expense are not interchangeable. The BIS carry research concerns historical spot/futures markets and risky arbitrage capital; it does not validate local borrowing terms or a current profitable carry trade. [M18] Historical exchange-segmentation evidence supports accounting for capital and access constraints, not importing past cross-country premia as forecasts. [M16]

## 5. Reproducible mechanism experiment

### Design and reproducibility

The frozen configuration precedes the first run. It declares 32 paired seeds, four liquidity regimes, four parent sizes, buy/sell sides, two submission latencies and two transient self-impact settings. Six policies produce 24,576 per-seed rows, 768 scenario/policy summaries and 128 capacity-frontier rows.

The executable policies are depth-bounded immediate IOC, TWAP, catch-up TWAP and a 20% **displayed-depth cap**. The latter is not a traded-volume participation strategy despite the short internal identifier participation_cap. Two diagnostics are intentionally ineligible: arbitrary full mid-price fills and no execution after a parent objective has been committed. No-trade remains valid before discretionary admission; it is incomplete for this conditional execution task.

The model has three finite depth levels, consumption, declared replenishment, optional self-induced transient displacement, latency and cash/inventory reservations. All coefficients are synthetic. Its fixed 10-basis-point quote fee is not a claim about actual received-asset charging; a separate exact fixture handles that distinction.

Configuration SHA256: a267366cdd129b10973ea8ae262eac8e9c31f57f8d1c982a19fc11e5196054a2. Experiment-code SHA256: 45ab53783024aa83211d4bd48450a256cec3c62128ab96e26114b1836a285897. Python standard library only. Root independently reran the script into a separate directory and obtained byte-identical CSVs and result JSON. That confirms repeatability, not empirical validity.

### Metrics and their limits

Let s = +1 for a buy and −1 for a sell, Q the parent base quantity, P₀ the decision mid, qᵢ/pᵢ the fills, and F quote fees.

\[
C_{\rm filled}=\sum_i s q_i(p_i-P_0)+F.
\]

The headline filled-cost metric is \(10^4 C_{\rm filled}/(Q P_0)\), **not** cost per filled notional. The per-filled metric is separately saved. Residual R = Q − Σqᵢ and the terminal mid Pₜ supply a marked residual term \(sR(P_T-P_0)\). This term is an opportunity mark, not a completed trade.

A separately declared 100-basis-point charge on residual terminal notional is a **shadow-cost sensitivity proxy**. It is not an executed terminal cost and cannot establish a policy optimum. A terminal-visible-depth preview checks a fraction of available depth; it neither executes a fill nor increases achieved horizon completion.

The illustrative qualification rule requires at least 99% completion, no inflight order, nonnegative resources and at most 50 basis points of filled cost in at least 95% of the 32 seeds. These thresholds were predeclared for the synthetic demonstration. They are not empirically justified venue requirements or real-world confidence levels.

### Representative results

All rows below use zero submission delay and zero added transient impact; values are means across the same 32 seeds.

| Regime / side / parent | Policy | Completed by horizon | Filled cost / parent notional | Residual base | Marked cost plus residual shadow proxy | Qualifying seeds |
|---|---|---:|---:|---:|---:|---:|
| Thin flat / buy / 25 | Immediate IOC | 31.89% | 7.91 bp | 17.03 | 75.95 bp | 0/32 |
| Thin flat / buy / 25 | TWAP | 81.44% | 19.92 bp | 4.64 | 38.46 bp | 0/32 |
| Thin flat / buy / 25 | Displayed-depth cap | 60.39% | 13.90 bp | 9.90 | 53.46 bp | 0/32 |
| Deep flat / buy / 100 | Immediate IOC | 96.97% | 14.10 bp | 3.03 | 17.15 bp | 21/32 |
| Deep flat / buy / 100 | TWAP | 100.00% | 11.97 bp | 0.00 | 11.97 bp | 32/32 |
| Asymmetric rising / buy / 25 | TWAP | 100.00% | 32.16 bp | 0.00 | 32.16 bp | 32/32 |
| Asymmetric rising / sell / 25 | TWAP | 72.29% | 5.64 bp | 6.93 | 25.57 bp | 0/32 |

The buy/sell comparison in the last rows includes both asymmetric depth and upward drift. It does not isolate a single causal mechanism. Sell feasibility additionally depends on held, unreserved base inventory; a separate fixture rejects an attempted spot oversell.

Sixty of 128 scenario groups have no admissible policy that passes the illustrative rule. A winner under a subjective residual penalty can still be incomplete. Capacity must therefore remain a separate gate or frontier, not a reward label.

The saved raw results contain policy winner counts affected by floating-point ties, especially TWAP versus catch-up TWAP. The separate post-run interpretation uses a 10⁻⁶-basis-point tie tolerance. It finds disjoint best-policy sets in 22/64 paired impact changes and 6/64 paired latency changes. A further **post hoc**, descriptive 1-basis-point materiality check leaves 10/64 and 4/64. None estimates a live effect. Raw unique-label changes should not be cited as substantive reversals.

### Exact fixtures and negative outcomes

The cancel fixture buys seven gross units before cancellation becomes effective, receives 6.993 after a received-asset fee, releases 300 quote, and retains three gross units of unfinished parent objective. A delayed duplicate cumulative fill does not post again. Cancellation ends remaining order exposure; it does not undo inventory, fees or past fills.

The queue fixture gives zero, two or five filled units from the same aggregate cancellations and trades under different ahead-of-order placement assumptions. A separate adverse markout shows why a fill can be economically unfavorable. These are arithmetic illustrations; the experiment does not estimate their real frequency.

All conservation, finite-depth, fill≤requested, reservation and nonnegative spot-resource assertions passed. Every scenario remains in the output. Important negative outcomes are retained: no schedule dominates; TWAP and catch-up often coincide; latency or splitting is not always beneficial; no strategic counterparty or empirical adverse-selection process is present; 32 synthetic seeds establish no market probability.

## 6. Scoped helper probes and consolidation

[05-microstructure-code-probes.py](sandbox:/workspace/scratch/d0ff2123179f/tradinggym-research/05-microstructure-code-probes.py) imports only the pinned local helper modules, disables bytecode writes and performs no network or order action. Its result JSON preserves inputs and actual outputs.

The FX result is described in Section 4. The carry probe starts with 20 base units and 1,000 TMN of debt. A stressed book offers only one bid unit at 10. Finite displayed execution can sell one unit, producing 10 TMN; if all proceeds repay debt, 19 base units and 990 TMN debt remain. The helper extrapolates the remaining base at the last bid and reports LIQUIDATED with zero equity. With enough displayed depth to sell all 20 units, proceeds are 200 and 800 debt remains; the result still has no residual-debt field.

This demonstrates the helper's semantics, not an actual venue's customer recourse, recovery process or loss. Its top-level equity clamp may be a display choice, but it is insufficient as the complete economic state for comparative carry research. The current Python margin path already offers explicit unresolved/debt outcomes. The proposal is to consolidate with those stronger primitives or label the simpler carry output as an analytical mark, and to preserve the spot-only operational boundary.

## 7. Action order, stop rules and knowledge map

Hard prerequisites are not scored against upside. Correct units, cash/inventory/debt conservation, causal event ordering, evidence scope, finite liquidity and permission boundaries come first.

| ID | Disposition | Concrete next output | Stop or rejection rule |
|---|---|---|---|
| G3-R1 | Refine / unify now | Direction-bearing FX and dated fee/rule contract with off-peg fixtures | Stop any interpretation relying on an unresolved denomination, reciprocal or source date. |
| G3-R2 | Extend now | Parent completion ledger and cost/completion frontier | An incomplete order cannot pass because its filled cost is low or its shadow score wins. |
| G3-R3 | Preserve / unify / narrow benchmark | Shared lifecycle fixtures across passive helpers | Stop if cancel/replacement or duplicate reports violate reservations, fills or conservation. |
| G3-R4 | Adapt / experiment after data prerequisites | Side/size/regime calibration and support cards | Reject extrapolation beyond supported depth/size; stop added complexity if simple models are unidentified. |
| G3-R5 | Refine / benchmark | Precise feature names and future-markout baseline study | Reject predictive claims that disappear under realistic costs, queue or construction sensitivity. |
| G3-R6 | Preserve / extend now | Claim/access graph and joint issuer/venue/settlement stresses | Unknown eligibility or a blocked transfer is not an executable edge. |
| G3-R7 | Unify / refine now; defer funded margin | Carry outputs with explicit partial close and remaining debt | Never infer closure or debt forgiveness from a zero displayed equity value. |
| G3-R8 | Later bounded experiment | Transparent execution-controller comparison before optional RL | Stop if gains depend on simulator violations, arbitrary terminal effects or fail untouched blocks. |

The detailed backlog specifies owners, dependencies, artifacts, tests and stop rules in the recommendation JSON and the separate backlog artifact. This review does not authorize implementation, deployment or any change to operational safeguards.

| Knowledge to acquire | Why it matters | First useful exercise | Evidence needed to progress |
|---|---|---|---|
| Dimensions and settlement accounting | Errors can dominate model sophistication | Reproduce reciprocal, received-fee and debt fixtures | Exact identities and traced callers |
| Parent-order evaluation | Completion is part of the objective | Compare filled cost, residual and terminal-depth preview | Clear target/deadline and invariant results |
| Queue inference and adverse selection | L2 data leave order priority uncertain | Run conservative/central/optimistic queue fixtures | Dated event semantics and fill-conditioned markouts |
| Liquidity resilience and impact | Slicing and size interact with market response | Fit depth-only and simple replenishment baselines | Coverage and held-out calibration by side/regime |
| Financial economics of segmentation | A premium may persist because capital cannot move | Draw feasible prefunded conversion paths and blocked edges | Current rules, costs and access scope |
| Issuer and venue dependency | Reference exposure differs from accessible wealth | Joint freeze/depeg/depth stress on existing treasury | Explicit holdings map and documented assumptions |
| Constrained sequential control | Learning can optimize the wrong simulator objective | Compare simple schedules and a bounded recalculating controller | Qualified environment and untouched evaluation |

**Preserve:** exact kernel, causal timestamps, explicit queue assumptions, public-trade-proxy caveats, spot-only gate, debt states, treasury issuer caps and prefunded route planning.

**Consolidate:** FX/fee conventions, order lifecycle contracts, passive evaluation and carry closeout semantics.

**Reject as evidence:** unlimited mid fills, canceled-order amnesia, terminal-mid liquidation, unsupported redemption loops, universal impact coefficients, a fitted-looking VPIN probability, or profitability inferred from synthetic rank.

**Defer:** funded margin, unbounded RL profit agents, large neural market simulators and code/data adoption without a decision-relevant gap and clear rights.

## 8. Reproduction and deliverables

From /workspace/scratch/d0ff2123179f/tradinggym-research:

~~~bash
python 05-microstructure-experiment.py --config 05-microstructure-experiment-config.json --output-dir ./05-microstructure-rerun
python 05-microstructure-code-probes.py --repo ../Trade
~~~

Use the experiment's displayed CLI to select a separate output directory when independently rerunning; retain the frozen configuration unchanged. The main script is standard-library-only. The helper probe requires the pinned repository and imports local research code.

The complete result is distributed across:

- Independent baseline and SHA256 record.
- This completed synthesis.
- Sources JSON with 18 records; M17 is explicitly insufficiently read and unused.
- Recommendation Markdown/JSON with eight complete assessments.
- Frozen experiment config and hash, code, per-seed CSV, scenario summary, capacity frontier, result JSON and tie-aware post-run interpretation.
- Separate code probes and result JSON.
- Backlog and manifest with file hashes.

Raw retrieval files named 05-microstructure-raw-* are working caches and excluded from the final deliverable. The report uses original paraphrases and bibliographic links, not full papers or long copied abstracts.

Remaining uncertainty is substantive: actual venue queue priority and latency, rights to redistribute or commercialize data, account-specific fees and access, issuer/venue recovery, empirical self-impact, stable capacity and policy value. Those unknowns are reasons to bound claims and prioritize measurement; they do not negate the existing research infrastructure.

## Source index

The machine-readable registry is the authority for read depth, conflicts, replication and caveats. The following links are bibliographic pointers, not claims that every source was read in full.

| ID | Source | Date/version |
|---|---|---|
| M01 | Robert Almgren, Neil Chriss. [Optimal execution of portfolio transactions](https://doi.org/10.21314/JOR.2001.041) | 2001 |
| M02 | Anna A. Obizhaeva, Jiang Wang. [Optimal trading strategy and supply/demand dynamics](https://www.mit.edu/~wangj/pap/ObizhaevaWang13.pdf) | 2013; online 2012-09-13 |
| M03 | Marco Avellaneda, Sasha Stoikov. [High-frequency trading in a limit order book](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf) | 2008-03-28 |
| M04 | Nobitex. [Nobitex official API documentation: market orders and status](https://github.com/nobitex/docs-api/blob/master/source/includes/_market_trade.md) | Living documentation; current commit pending pin |
| M05 | Wallex Iran. [Wallex API Reference](https://api-docs.wallex.ir/) | Living documentation |
| M06 | Tether International, S.A. de C.V.. [Tether Token Terms of Sale and Service](https://tether.to/en/legal/?tab=terms) | 2026-02-26 |
| M07 | Tether. [Tether fee schedule and redeem-to-fiat instructions](https://tether.to/en/fees/) | Living pages; accessed 2026-12-08 |
| M08 | TG Commodities, S.A. de C.V.. [Gold Token Fee Schedule](https://gold.tether.to/legal/feeschedule) | 2025-01-27 |
| M09 | Paxos Trust Company, NA. [PAX Gold Terms and Conditions](https://www.paxos.com/terms-and-conditions/pax-gold-terms-conditions) | 2026-12-07 |
| M10 | Rama Cont, Arseniy Kukanov, Sasha Stoikov. [The Price Impact of Order Book Events](https://arxiv.org/abs/1011.6402) | 2014; online 2013-06-07; preprint 2010 |
| M11 | Sasha Stoikov. [The micro-price: a high-frequency estimator of future prices](https://doi.org/10.1080/14697688.2018.1489139) | 2018-09-03 |
| M12 | Torben G. Andersen, Oleg Bondarenko. [VPIN and the Flash Crash](https://doi.org/10.1016/j.finmar.2013.05.005) | 2014-01; working-paper version 2013-05-08 |
| M13 | HftBacktest maintainers. [HftBacktest Order Fill documentation](https://hftbacktest.readthedocs.io/en/py-v2.2.0/order_fill.html) | Documentation version py-v2.2.0; accessed 2026-12-08 |
| M14 | Konark Jain, Nick Firoozye, Jonathan Kochems, Philip Treleaven. [Limit Order Book Simulations: A Review](https://arxiv.org/abs/2402.17359) | 2024-03-01 arXiv v2; first submitted 2024-02-27; manuscript headed October 2023 |
| M15 | Nobitex. [Nobitex trading fee schedule](https://nobitex.ir/pricing/) | Undated live schedule, accessed 2026-12-08 |
| M16 | Igor Makarov, Antoinette Schoar. [Trading and arbitrage in cryptocurrency markets](https://doi.org/10.1016/j.jfineco.2019.07.001) | 2020-02 |
| M17 | Nikolaus Hautsch, Christoph Scheuch, Stefan Voigt. [Limits to arbitrage in markets with stochastic settlement latency](https://www.econstor.eu/bitstream/10419/190979/1/1043477179.pdf) | 2018 CFS Working Paper 616 |
| M18 | Maik Schmeling, Andreas Schrimpf, Karamfil Todorov. [Crypto carry](https://www.bis.org/publications/working-paper-1087-crypto-carry) | 2023-04-04 |

[M01]: https://doi.org/10.21314/JOR.2001.041
[M02]: https://www.mit.edu/~wangj/pap/ObizhaevaWang13.pdf
[M03]: https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf
[M04]: https://github.com/nobitex/docs-api/blob/master/source/includes/_market_trade.md
[M05]: https://api-docs.wallex.ir/
[M06]: https://tether.to/en/legal/?tab=terms
[M07]: https://tether.to/en/fees/
[M08]: https://gold.tether.to/legal/feeschedule
[M09]: https://www.paxos.com/terms-and-conditions/pax-gold-terms-conditions
[M10]: https://arxiv.org/abs/1011.6402
[M11]: https://doi.org/10.1080/14697688.2018.1489139
[M12]: https://doi.org/10.1016/j.finmar.2013.05.005
[M13]: https://hftbacktest.readthedocs.io/en/py-v2.2.0/order_fill.html
[M14]: https://arxiv.org/abs/2402.17359
[M15]: https://nobitex.ir/pricing/
[M16]: https://doi.org/10.1016/j.jfineco.2019.07.001
[M17]: https://www.econstor.eu/bitstream/10419/190979/1/1043477179.pdf
[M18]: https://www.bis.org/publications/working-paper-1087-crypto-carry
