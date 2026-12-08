# Multi-timeframe intelligence, trading frequency and economic feasibility

**Specialist assignment 04 · 8 December 2026 · Research and isolated simulation only**

## Principal findings

TradingGYM should coordinate economic horizons through explicit financial contracts, with separate slow exposure decisions, faster execution decisions and independent risk/ledger authority. A timeframe dropdown cannot express this architecture. Observation frequency, feature lookback, prediction horizon, decision cadence, order completion, holding time, settlement/funding and portfolio rebalance are different quantities. The most useful immediate improvement is to make those distinctions consistent across existing interfaces and evidence, then identify which additional actions or observations have positive marginal value after costs.

The repository already contains relevant foundations: causal bar availability, multi-horizon EWMAC sleeves, paper-only hysteresis, forecasts with horizon and decay, target expiry, cost/capacity diagnostics, and a graph separating slow parent exposure from fast execution/skew. These should be preserved and qualified. The separate unmerged repair tree fixes exact bar-child completeness and narrows claims about microstructure features and multiperiod control. It does not establish a profitable strategy, operating HFT business or funded authority [P01–P15].

The actual preregistered experiment confirms the accounting mechanism and its limits. All 5,040 planned synthetic trials completed. With the same causal observations, changing decision frequency changes turnover and net results. At five hypothetical one-way basis points, the persistent-predictor minute rule loses $0.862692 on average; 24-minute decisions earn $0.368168 and a minute-evaluated hysteresis rule earns $0.443698. But that same hysteresis rule loses $0.793090 under a wrong-sign model and $0.089932 under a sign reversal. Lower turnover does not create information or rescue an incorrect investment thesis. These are eight-hour synthetic outcomes, not market return forecasts, and are not annualized [TF-CAD-01].

Genuine HFT feasibility is **not established**. Its prerequisites include actual authorized venue connectivity, appropriate feeds, measured latency and queue behavior, realistic fills/adverse selection, independent deterministic control, operations, capital and net economic evidence. More frequent Python callbacks or finer bars do not establish those conditions. This conclusion leaves room for bounded microstructure and execution research, which can be valuable without an HFT alpha business [S05,S06,S11–S13; P13].

## 1. Scope, independence and evidence standard

The complete user brief and shared recommendation schema were read first. An independent capability baseline was then established from first principles and primary external evidence. It was frozen before inspecting TradingGYM, previous investigations, the attached report, other specialist findings or root conclusions. The freeze is at 2026-12-08T17:13:21.990562+00:00; SHA256 is `f9e2b052e112276197ddb583f2213d9a742b4be33b1af4e74294aa69c917c842`. The baseline and its declaration remain unchanged.

After root authorization, this specialist inspected original main at `3459570ee606ccaf9a794bd7588503891012242f` and the separate unmerged repairs at `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`. Reconciliation is a separate document with 16 claim-scoped, hash-bound project evidence records. No project imports, test reruns, modifications, trades, credentials, deployments or new permissions were used. User timezone Asia/Tehran was not treated as evidence of residence, jurisdiction, market access, wealth or mandate.

There are 23 external primary-source records. Published empirical results are the authors' reported findings; reading them is not independent replication. Official venue documentation supplies specific mechanics, not user eligibility or a negotiated fee. Proposed strategy combinations are hypotheses. The experiment is a synthetic mechanism demonstration with a separately expressed arithmetic oracle; the same specialist wrote both implementations, so independent expression is narrower than independent institutional review. Cross-review by another investigator is a separate step.

## 2. Eight clocks that must not be collapsed

| Quantity | What it means | Example of why it differs |
|---|---|---|
| Observation frequency | When a source is sampled or an event arrives | A monthly allocation can receive second-level margin or depeg alerts |
| Feature lookback | Historical support of a feature, measured in time or events | A 128-bar lookback is not 128 days when bars are hourly |
| Prediction horizon | Future interval over which a conditional forecast has meaning | An earnings forecast may concern a quarter even if the filing is read instantly |
| Decision frequency | When exposure may be reconsidered | A daily model can update its evidence every minute but trade only on a scheduled or material event |
| Execution horizon | Allowed time to complete a specific approved trade | A multi-year investment can be acquired over several hours |
| Holding time | Planned or realized period of economic exposure | A strategy can update its target daily while a lot remains held for months |
| Settlement/funding clock | When cash, securities, claims or collateral become payable or usable | Closing an exposure does not necessarily make cash immediately withdrawable |
| Rebalance cadence | When portfolio targets or allocations are reviewed/restored | Review quarterly, observe daily, trade only outside a tolerance band |

Three additional timestamps are essential within the observation contract: when the underlying event occurred, when the system could know it, and when the system actually received/processed it. A bar ending at 10:00 is not necessarily knowable at exactly 10:00; neither a revised macro observation nor a newly ingested old filing can be backdated into a decision. A publication date without time and receipt provenance is insufficient for a short-latency event strategy. ALFRED's vintage system supports historical availability analysis, while its daily/time-of-loading conventions are not themselves a subsecond news feed [S23].

Instrument clocks must be verified individually. The SEC's T+1 bulletin describes applicable U.S. securities settlement; it does not prescribe every asset or jurisdiction. CME futures have daily cash variation accounting. Deribit's current funding documentation quotes an eight-hour rate while describing continuous accrual and different cash/withdrawal settlement timing. Options add expiry and possible early assignment. FX can retain principal, replacement-cost and liquidity risks between execution and final settlement; payment-versus-payment reduces a specific risk rather than guaranteeing every aspect of settlement [S14,S15,S18–S20].

A common contract should therefore carry units, calendar and timezone, source availability, forecast start/end and decay, admissible decision events, execution deadline, holding/invalidation logic, pending financial obligations and rebalance rule. Planned quantities and realized observations should remain separate. A model's prediction horizon does not authorize an order lifetime or grant permission to borrow cash that has not settled.

## 3. Strategy families need their own economic hypotheses

### Trend, momentum and breakout

The central hypothesis is persistence: a past price or information pattern predicts a future move long enough to act on. Lookbacks, forecast horizon and reaction speed must be jointly tested. Shortening a bar while keeping the same indicator spans changes the economic strategy and effective sample, rather than merely making it faster. Faster response can reduce delay but increase whipsaw, spread crossing and false signals.

Moskowitz, Ooi and Pedersen examine liquid equity-index, currency, commodity and bond futures and report time-series momentum over specified historical horizons, including persistence over one to twelve months. That paper is useful for constructing a medium-term family and baselines; it does not validate minute-level trading, unknown token markets or present returns [S07]. For futures, a consistent strategy also requires contract selection, roll, multiplier, margin and delivery logic [S15].

### Reversion, statistical arbitrage and relative value

A reversion model needs a reason a deviation is temporary and a policy for when it is structural. Pairs and baskets need a relationship, hedge ratio, scale and convergence horizon, plus borrow/financing, leg execution and common risk factors. A statistical spread may remain dislocated longer than financing or loss capacity permits. Historical price correlation is not a contractual guarantee of convergence.

The Gatev–Goetzmann–Rouwenhorst daily equity pairs study supplies a clear baseline family with an explicit historical sample. It does not eliminate current borrow recalls, structural breaks, crowding, costs or selection bias [S09]. Short intraday reversion can also be compensation for liquidity provision and adverse selection; it must not be evaluated with frictionless midprice fills.

### Carry, basis and funding

Carry separates accrual or financing-like components from uncertain price changes. Its net outcome depends on funding, collateral, hedge maintenance, rolls, settlement, counterparties and tail loss. A favorable annualized quoted funding number is not a forecast of persistent net yield. A neutralized price delta does not neutralize liquidity, basis or venue failure.

The carry literature treats multiple asset classes and reports exposure to broad recession, liquidity and volatility risks; it does not provide an unconditional income guarantee [S08]. Perpetual instruments require their own accrual and cash timing; different venues need not use the same event convention [S18]. Commodity basis trades may require delivery, storage or transport capabilities not represented by a futures price. Apparent cross-venue arbitrage may lock capital on each venue and require risky replenishment rather than an instantaneous free cycle.

### Event, fundamental and macro

The forecast may concern a release surprise, later price discovery, a valuation gap or a multiyear thesis. Those are different hypotheses. Very rapid reaction to a public release is a latency problem; a slower investment thesis may depend more on evidence quality, valuation uncertainty and catalyst timing. News/filings must retain their original release and correction history. Revised macro series cannot substitute for what an agent could have known at the time [S23].

Observation can be fast while decisions remain deliberate. A fundamental model can continuously watch for debt covenant, issuer or thesis invalidation events without continually changing its estimate of long-term value. The model must distinguish “new evidence received” from “large enough change in net portfolio utility to act.”

### Market making and execution

Market making combines quoting, uncertain fills, inventory and informed flow. A displayed spread is not expected profit: filled orders are a selected subset, and their subsequent price moves may be adverse. The Avellaneda–Stoikov framework is a useful inventory-control baseline under its assumptions; it is not a complete simulator of current matching queues, competing messages or real adverse selection [S05].

Execution has a different objective: implement an approved parent exposure with an explicit tradeoff between cost, completion and risk while waiting. Almgren–Chriss provides a foundational model of the impact/volatility tradeoff [S04]. A better execution method can reduce cost without forecasting market direction, but missed completion and residual inventory must be included in the comparison. Venue rules matter: Coinbase's current rules distinguish price, displayed interest and time priority, so a generic “first at a price” assumption may be incomplete [S17].

### Volatility and derivatives

A volatility strategy needs a surface and a model of exposure to changes in volatility, price, rates, dividends and time. Hedge cadence is a separate control problem from the horizon of the original option position. Frequent rehedging reduces some exposures while increasing costs; discrete hedging and jumps remain. Short optionality can collect many small premia while retaining large state-contingent obligations. Expiry, exercise, assignment and margin must survive any research end date [S19].

### Systematic and strategic allocation

Strategic allocation should optimize the stated mandate—growth, spending, purchasing power, liability matching or capital preservation—rather than the number of predictions. Simple static allocations, equal-weight benchmarks, hold-current and threshold rebalancing remain strong challengers. Fund structures, tracking, expenses and market spreads matter even at low turnover. ETF shares trade at prices that can differ from NAV; creation/redemption privileges are not assumed for an ordinary investor [S22]. A stablecoin or tokenized claim is not automatically equivalent to the corresponding cash or underlying asset.

## 4. Representative market–instrument–horizon feasibility matrix

The complete matrix has **25 rows** in JSON, CSV and Markdown. Every row specifies all eight clocks, strategy hypothesis, data, latency, turnover/cost, capacity and operational gates. Ranges are design domains, not estimated optimal frequencies or promises of profitability.

| Frequency/horizon domain | Representative candidates | Principal requirements and limits |
|---|---|---|
| Subsecond/tick | Listed equity/futures market making; selected electronic FX or crypto microstructure research | Sequenced message data, matching semantics, measured reaction/cancel latency, queue fills, independent risk and intensive operations |
| Seconds to minutes | Liquidity monitoring, order scheduling, inventory control, event response | Executable data and completion state; monitoring usefulness does not establish short-horizon alpha |
| 1–30 minute decisions | Qualified liquid crypto spot and listed-futures trend/reversion; auction research | Causal bars/releases, adequate forecast lifetime, two-sided friction, realistic sessions, partial fills and intraday loss controls |
| 30 minutes to several days | Intraday-to-swing momentum/reversion; event drift; tactical risk changes | Gap and overnight risk, heterogeneous liquidity, carry/borrow where applicable and protected validation |
| Days to weeks | Spot swing, pairs, basis/funding and cross-sectional hypotheses | Relationship/thesis persistence, scarce-leg capacity, funding/settlement, point-in-time universes and exit conditions |
| Weeks to quarters | Diversified futures trend, macro/carry, factors, credit/curve research | Rolls, variation liquidity, macro vintages, corporate actions and slower but still uncertain forecasts |
| Quarters to years | Strategic ETF/bond/REIT/real-asset exposure and liquidity ladders | Mandate, liabilities, total-return accounting, issuer/claim analysis, taxes where relevant and turnover-aware rebalance |
| Block/event clocks | AMM liquidity and token/chain research | Protocol-specific state, transaction inclusion/finality, fees/gas, changing inventory and security/exit constraints |

Thin/new speculative tokens deserve a separate eligibility and exit-risk treatment. Short history, apparent-volume quality, transfer restrictions and concentrated ownership can make a proposed exposure unevaluable or unexitable. Research may conclude capacity is zero. Similarly, tokenized commodities or real assets require a claim/redemption/custody model; the underlying asset's liquidity does not prove token liquidity. Concentrated-liquidity AMMs allocate capital over chosen ranges and are not centralized order books with a different API [S21].

The frontier is conditional. Daily and multiweek research can be operationally simpler than subsecond activity, but lower frequency does not imply positive expectancy or permission. A low-turnover illiquid credit position can be harder to exit than a liquid futures position. Instrument structure, current data rights, access, fees, financing and mandate remain the admission criteria.

## 5. Economics: frequency, costs, capacity and uncertainty

### Net cash flow before a risk-adjusted objective

Define actual economic net P&L over a horizon as price/income cash flows plus valid valuation changes, less explicit trading friction, financing/borrow, transfer/roll and other applicable expenses. Keep operational fixed costs and the opportunity cost of capital visible. Risk penalties and liquidity shadow prices belong to a decision objective; they must not be silently presented as realized cash expenses.

For a fixed path of trades in a proportional-cost model,

\[
\Pi_{net}(c)=\Pi_{gross}-c\sum_j |\Delta q_j|P_j.
\]

The sum includes buys and sells, including entry and any required terminal exit; it is absolute traded notional, with no one-half turnover convention. This exact identity is the core oracle in TF-CAD-01. It says nothing about whether gross P&L persists when trade size affects prices, or whether the same fills are feasible. If the policy changes its trades when costs change, its net performance need not trace one straight line.

Avoid double counting. If an observed implementation-shortfall measure already contains spread, delay and impact, subtracting those again fabricates pessimistic costs. Conversely, if only commissions are counted, quoting a net return conceals important friction. Maker/taker role, fee tier and partial execution can matter; official venue schedules are not interchangeable with another account's realized terms [S16]. The existing project cost code already makes a useful distinction between spread-bearing bid/ask quotes and additional modeled impact [P07].

### Forecast decay and action cadence

A signal has a useful lifetime, not merely a timestamp. If alpha decays before an order can reach the market or join a viable queue, a seemingly strong forecast may have no executable value. More frequent decisions can capture shorter-lived information but also react to noise. The best cadence depends on forecast decay, confidence, cost, risk, portfolio state and admissible execution, not only on a chosen candle interval.

Gârleanu–Pedersen motivates partial movement toward a forward-looking aim portfolio under a predictable-return/quadratic-cost framework, with slower-decaying signals receiving different treatment. Davis–Norman derives a no-transaction region under a different proportional-cost model. These papers support economic control ideas; neither proves an arbitrary implemented threshold optimal [S01,S03].

A practical first challenger is a deterministic band. Trade only when estimated improvement, adjusted for uncertainty and required future obligations, exceeds incremental cost and risk. Allow an independent override for a genuine constraint violation, mandatory obligation or invalidated thesis. Hysteresis prevents repeated entry/exit around one threshold, but a wide band can also retain a bad position too long. Frequent observation with an unchanged position is a legitimate policy result, not a missed trade.

### Capacity and the capital interval

Capacity is not average daily volume multiplied by a convenient fraction. It is the size supportable under an economic, execution, financing and stress-unwind contract. The relevant constraints include scarce-leg depth, participating without exhausting the opportunity, queue priority, margin/credit, venue and issuer concentration, exit liquidity and incident recovery. Costs vary with trade type, asset, size, time and exchange; institutional execution research reinforces that heterogeneity without supplying a universal coefficient transferable to this project [S10].

There may be both a lower and upper economic scale. Below a certain capital level, data, connectivity and staff can consume the strategy's plausible benefit. At higher scale, impact, participation and unwind constraints can consume its edge. Without observed inputs, no numerical capital minimum or profitable capacity should be asserted. A parameterized feasibility calculation should show gross forecast uncertainty, variable cost bands, fixed expenses and binding capital/exit limits, including an outcome of no feasible interval.

Current capacity code is already explicit about modeled estimates, proxy fits and refusal states [P09]. The next useful evidence is matched actual costs or appropriately authorized observations, not a more elaborate formula attached to the same uncertain inputs.

### Risk changes with horizon too

Risk measured at one horizon does not automatically scale to another. For equally spaced returns with lag covariance \(\gamma_k\), the variance of an h-period sum is

\[
\operatorname{Var}\!\left(\sum_{t=1}^{h}r_t\right)=h\gamma_0+2\sum_{k=1}^{h-1}(h-k)\gamma_k.
\]

The familiar square-root-of-time rule discards the covariance terms under its assumptions. Jumps, changing volatility, asynchronous prices, financing and nonlinear derivatives introduce further limitations. Multi-horizon signals built from overlapping prices also produce dependent forecast errors. More tick observations are not more independent economic trials. Microstructure noise can distort naive high-frequency estimation, while an explicit noise model can improve the use of finer observations [S02].

## 6. When fast observation helps slow decisions

Fast observation can improve a slow policy through liquidity measurement, price/volume quality, drawdown or margin surveillance, detection of a venue outage, issuer/thesis events, and the timing of an already authorized order. It need not trigger a new portfolio target. The economic test is the marginal improvement in risk, execution, decision quality or response time after paying data, compute and operating cost.

An appropriate experiment holds the parent strategy and decision schedule fixed while changing observation granularity. A second factor can change execution. This distinguishes improved sensing from simply taking more trades. TF-CAD-01 deliberately does **not** make this observation-frequency comparison: all its policies receive the same minute stream, isolating decision cadence and a no-trade rule.

Fine data can be harmful when it produces a false sense of precision, exposes a slow model to quote noise it does not model, increases operational load, or encourages adaptive overreaction. A coarse sufficient statistic may preserve the relevant decision at much lower cost. Conversely, dropping all intraday data can conceal liquidation or outage risk in an otherwise slow portfolio. Data collection should follow a measured use case, not an ambition to collect everything.

## 7. Cross-horizon coordination and capital hierarchy

A coherent design has three decision layers with independent financial authority boundaries:

1. A slower portfolio/mandate layer sets strategic exposures, liquidity floors, shared risk budgets and capital reservations.
2. Strategy specialists propose conditional economic intents with a forecast horizon, expected net-benefit distribution, thesis, invalidation and expiry. They do not independently own all account cash.
3. An execution controller implements accepted parent intents within quantity, price, deadline, risk and venue constraints. Fast information may alter its schedule or quote parameters within that authority.

An authoritative ledger records physical holdings, cash, pending orders, settlement and collateral. Virtual sleeves preserve attribution and purpose. A tactical sell can mean reducing its own allocation rather than liquidating strategic holdings. If strategic and tactical sleeves propose opposite changes, an arbiter can reduce unnecessary external turnover after preserving shadow ownership and checking net and gross exposures. A hedge must retain its designated role even if a directional model finds its sign unattractive.

For example, if 80 units belong to a strategic sleeve and 20 to a tactical sleeve, a tactical request to reduce its holdings to 15 is a five-unit external change, subject to all limits; it is not an instruction to flatten the 100-unit account. Internal attribution does not erase real settlement, financing, contract, tax or capital obligations. The portfolio should also detect multiple instruments that share an issuer, currency or factor even when tickers differ.

The existing graph separation and exact 2x2 attribution are valuable starting points [P04]. Test a baseline signal/execution pair, a new signal only, a new execution method only and both together using common starting capital, information, costs and completion accounting. Exact arithmetic attribution is necessary but does not prove the experimental arms are economically comparable.

## 8. Genuine HFT: a conditional feasibility assessment

HFT is a set of competitive activities, not a universal numeric threshold. SEC staff describe common high-speed infrastructure and short-lived opportunities; CME describes matching-engine co-location and specific low-latency access; Nasdaq's order-event feed illustrates richer market semantics than bars [S06,S11–S13]. Timestamp resolution is not achieved reaction latency, and co-location does not by itself create an edge.

| Required evidence | What must be established | Present conclusion |
|---|---|---|
| Economic opportunity | A causal net benefit surviving measured delay, fills, adverse selection and scale | Unknown; neither literature nor toy simulation establishes it |
| Venue/data access | Permitted venue/broker relationship, data rights, appropriate feed, protocol and matching rules | User/project-specific access not established here |
| Timing | End-to-end market-data-to-order and cancel acknowledgement distributions, including tails and clock error | Not measured in this investigation |
| Fill realism | Queue reconstruction or defensible model, competing flow, partial fills, priority changes and residual inventory | Current research features/models are not a live fill certificate |
| Deterministic control | Pretrade limits, order-state reconciliation, cancel races, kill/admission behavior and recovery under failure | Relevant project safety infrastructure exists; funded transport/host qualification remain separate |
| Business capacity | Fixed data/infrastructure/staff costs, margin/inventory reserves, realistic scalability and unwind | No numerical feasible capital interval established |
| Financial authority | Explicit authorization and all applicable eligibility/operating prerequisites | Current source documentation says funded DISARMED and zero funded-loss budget |

Latency components should be instrumented together because their correlations and tails matter. A strategy may be economically sensitive to occasional slow or missing cancellation even if median processing time is excellent. Multi-venue trading adds clock skew, prefunding and non-atomic legs. An LLM can assist research, diagnostics and incident explanation but should not be required for a deterministic subsecond order/risk path.

The justified current position is to defer funded HFT while retaining bounded non-executing research if rights and research value warrant it. A stronger initial product may be cost-aware decision support, execution diagnosis or portfolio/risk coordination across slower horizons. Those can be useful before anyone demonstrates persistent directional alpha.

## 9. Actual experiment: TF-CAD-01

### Design and preregistration

The protocol and configuration were frozen at 2026-12-08T17:14:47.095682+00:00 before generating any price path. Protocol SHA256: `027143a1b7a9535ed9b0f7275ecb5298c17c55dec9cbad669e8a5c518bdfd312`. Configuration SHA256: `c08b972b62be7f197449bc1191cd6ed1c77bd1b0537c2897d9f795a262543013`.

The generator has 480 abstract one-minute intervals, a $100 initial price and $1,000 initial cash. Positions are long/flat with a one-share maximum; a half-share buy-and-hold is a lower-exposure fixed baseline. There is no leverage, interest, dividends, tax, market impact or delayed settlement. An observable clipped AR(1) signal precedes a price increment consisting of a signal component and independent Gaussian noise. Every policy sees the same current signal and price before acting. Future noise and the actual sign-reversal regime are unavailable to policies.

Five cases were planned: persistent predictor, rapidly decaying predictor, no edge, wrong sign and an unannounced halfway sign reversal. There are 24 registered seeds, paired across scenarios. Six hypothetical one-way frictions—0, 0.5, 1, 2, 5 and 10 basis points—cross seven policies: cash, buy-and-hold, half buy-and-hold, sign decisions every 1/6/24 minutes and minute-evaluated hysteresis. Total: 5,040 trials and 120 saved paths.

The hysteresis policy uses a fixed 24-period approximate cumulative forecast and a conservative round-trip cost threshold. It assumes a positive signal coefficient in every case, making it deliberately misspecified in the adverse cases. It is a transparent heuristic, not a dynamic-programming optimum. All holdings are liquidated at the terminal price, and both initial/terminal costs are charged. Every nonzero trade is saved; 118,438 trade rows permit full position reconstruction. No tuning, exclusions or protocol amendment occurred.

### Results

Mean terminal net P&L in USD across the 24 registered seeds, at **five hypothetical one-way basis points**:

| Scenario | Buy-hold | Half buy-hold | Every minute | Every 6 minutes | Every 24 minutes | Hysteresis each minute |
|---|---:|---:|---:|---:|---:|---:|
| Persistent predictor | -0.113295 | -0.056648 | -0.862692 | +0.185860 | +0.368168 | +0.443698 |
| Rapidly decaying predictor | -0.000929 | -0.000464 | -9.502602 | -1.792555 | -0.411028 | 0.000000 |
| No edge | +0.013306 | +0.006653 | -10.459341 | -1.995977 | -0.467832 | 0.000000 |
| Wrong sign | +0.139907 | +0.069954 | -2.556107 | -1.412692 | -0.976614 | -0.793090 |
| Structural break | +0.009089 | +0.004544 | -1.637855 | -0.544896 | -0.220666 | -0.089932 |

Cash is zero in every case. Different policies hold different exposure, so this is not an equal-risk dominance table. Full aggregates contain standard deviations, empirical quantiles, descriptive Monte Carlo standard errors, drawdown, exposure, holding duration, trades, costs and turnover; paired comparisons use the same seeds.

The persistent-predictor minute sign rule evaluates 480 times and averages 34.4167 trades with $3,439.11 absolute turnover. At five basis points, hysteresis also evaluates 480 times but averages 2.9167 trades and $291.50 turnover. It preserves most useful persistent exposure while avoiding many switches in this generator. The fast-predictor minute rule averages 209.5 trades and $20,945.38 turnover; small per-leg friction therefore removes far more P&L from the same maximum share exposure.

Higher decision frequency can help when friction is low. At zero cost, the fast-predictor minute rule averages +$0.970087, versus +$0.285946 for six-minute and +$0.109696 for 24-minute decisions. At one basis point those become -$1.124451, -$0.129755 and +$0.005551. Hysteresis stays flat in the fast case at one basis point and above because its frozen signal clipping, forecast and threshold make entry unattractive.

This also reveals limitations. At one basis point in the fast case, buy-and-hold averages +$0.079111 and beats abstention in the finite sample. In the wrong-sign case, hysteresis is negative even with reduced turnover and can lose to slower fixed rules. At one basis point under the structural break, 24-minute decisions average +$0.059368 while hysteresis averages -$0.026403. A no-edge buy-and-hold sample can be positive by chance. No policy wins universally.

### Arithmetic verification and interpretation

The main simulator updates cash and marks inventory. A separate script reconstructs positions from the persisted trade tape, computes exposure times price changes, subtracts independently recomputed friction and checks 50-digit Decimal cash flows. It imports no simulator functions. All 5,040 trials pass a $1e-8 tolerance. Maximum net-P&L reconciliation error is approximately $1.76e-12; maximum Decimal terminal-cash discrepancy is approximately $1.82e-12. Cash zero, closed-form buy-and-hold/half-hold, fixed-path cost slopes and zero-cost hysteresis/sign equality pass.

This verifies arithmetic and implementation consistency under the stated assumptions. It does not validate the generator, forecast optimality, market fills, capacity, financial safety or real returns. Observations are identical across policies, so the experiment does not show the marginal value of more frequent sensing. No annualized return, Sharpe or trading recommendation is derived. The lawful next empirical stage requires instrument-specific data rights, explicit costs and independent protected confirmation; the existing project's prospective evidence boundaries must remain intact.

## 10. Repository reconciliation and preservation decisions

The current source is more developed than a generic bot with one timeframe parameter. Useful foundations include:

- `BarPoint`/`Snapshot` availability, streaming consolidation and explicit paper strategy warmup [P01–P03,P06].
- Horizon/decay forecasts, target expiry and specialized maker/arbitrage timing contracts [P05,P06].
- Slow parent versus fast execution/skew and exact 2x2 attribution [P04].
- Hysteresis, rebalance cadence/drift controls, opt-in dated costs and capacity refusal states [P03,P07,P09,P10].

The separate repair tree materially improves completeness and honest interpretation. Original minute aggregation permits an 80-percent count threshold; repaired aggregation requires every distinct expected child clock and causal closed state. Microstructure fields are labeled as weighted-mid and observed-aggressor statistics, with no predictive/toxicity certificate. A multiperiod challenger explicitly declares bounded heuristic comparison, no optimality certificate and no funded authority. Carry exits retain finite-depth residual inventory and debt rather than manufacturing full liquidation [P01,P10–P12,P14].

The inherited verification receipt binds the unmerged head and records scoped local checks, including 3,098 default and 3,116 kernel Python passes. This specialist did not rerun them; remaining platform and remote-CI gates are explicit. Such checks do not prove market efficacy or installed-host qualification [P15].

Historical lineage also needs careful treatment. README references `MultiHorizonBook`, but no such class was found in the current inspected Python sources. The repair tree's historical source index pins that file to an earlier commit and states that source verification does not renew conclusions. Historical leveraged/multi-horizon performance claims are not adopted by this report [P13,P16].

The priority is to extend the existing typed seams, preserve the repairs' narrower claims and demonstrate economically relevant end-to-end behavior. There is no reason to replace the entire architecture with a universal model or add separate agents that independently issue conflicting trades.

## 11. Prioritized recommendations

The machine-readable register contains **10 recommendations, TIME-01 through TIME-10**, each with all 17 required substantive fields plus identifier/title. Every record distinguishes original main, separate unmerged repairs and remaining proposals.

| ID | Action | Priority / rationale |
|---|---|---|
| TIME-01 | Adapt existing contracts to normalize the eight clocks | Foundation for every new market or frequency |
| TIME-02 | Evaluate cadence with no-trade and partial-adjustment baselines | Cheap, interpretable challenger before adaptive control |
| TIME-03 | Adapt causal aggregation to sessions and vintages | Preserve availability and honest missingness |
| TIME-04 | Experiment along an instrument–horizon feasibility frontier | Select a bounded subset of the 25 hypotheses |
| TIME-05 | Preserve slow targets and fast execution with factorial attribution | Potential value without requiring new directional alpha |
| TIME-06 | Build empirical uncertainty and fixed-cost economics around existing cost/capacity proxies | Required before claims about feasible scale or net advantage |
| TIME-07 | Adapt shared capital/intent arbitration before external netting | Prevent cross-horizon interference and hidden obligations |
| TIME-08 | Integrate funding, expiry, settlement and emergency monitoring independently of alpha cadence | Slow decisions do not suspend financial obligations |
| TIME-09 | Defer funded HFT pending venue-specific feasibility evidence | Do not mistake research components for operational readiness |
| TIME-10 | Adopt reproducible cadence studies and separate observation-value experiments | Preserve negative findings, all trials and independent checks |

Immediate work should be a narrow coherent vertical slice: one eligible instrument family, explicit clocks, honest data coverage, a shared ledger, fixed and cost-aware policies, realistic net accounting and a frozen comparison. Expansion can then follow evidence. Long-term ambition remains broad: a portfolio intelligence system can allocate attention and capital across horizons, choose specialized models and combine investment research with execution and risk. That ambition is strongest when financial authority stays independent from learned forecasts.

## 12. Negative findings, stopping conditions and unresolved questions

The attractive shortcuts that should be rejected are a universal “faster is better” rule, annualizing toy outcomes into market expectations, transferring monthly futures evidence to minute crypto bars, treating maker spread as free profit, assuming quoted carry persists, labeling a weighted-mid feature a validated micro-price model, treating simulated capacity as funded capacity, or making one learned controller the source of truth for cash and permissions.

A study should stop or change direction when realistic cost uncertainty exceeds its forecast benefit; the opportunity decays before feasible execution; an exit depends on invented liquidity; required data/access cannot be established; a protected confirmation fails; the proposed cadence only increases churn; or fixed operating cost and scale constraints leave no feasible capital range. Hysteresis is not an exception: if model sign or thesis is wrong, abstention/exit and research retirement may be more valuable than threshold refinement.

Important unanswered questions are actual intended mandates, acceptable loss and liquidity requirements, user/instrument eligibility, authorized data rights, actual fee and financing terms, measured executable depth, order/cancel latency tails, operational staffing and incident capacity. None follows from the user's timezone or the presence of a venue name in source code. The amount of incremental value from observation, execution, cost-aware scheduling and capital coordination must be measured independently of directional alpha.

This specialist did not perform a full legal analysis, a complete source audit, an empirical real-market strategy study, a realistic exchange simulator, a live deployment or an independent review of protected prospective outcomes. The matrix is representative rather than every possible instrument/strategy combination. Independent reviewer challenge of consequential claims remains a separate stage. The package preserves all assumptions, code, sources, negative cases and recovery state so that such review does not require reconstructing the investigation.

## Navigation and references

- `independent-baseline.md` and `baseline-freeze.json`: immutable Phase A model and independence evidence.
- `market-instrument-horizon-strategy-matrix.json/.csv/.md`: 25 conditional cases with full clocks and feasibility requirements.
- `project-reconciliation.md` and `project-evidence.json`: actual-main/unmerged/historical/proposal distinctions and source hashes.
- `recommendations.json/.md`: TIME-01–TIME-10 under the shared schema.
- `experiment/protocol.md`, configuration/freezes, simulator, separate oracle, full paths/trades/trials, aggregates, paired comparisons, results and verification: TF-CAD-01.
- `experiment/cost_cadence_synthetic.png`: descriptive mean-cost plot for the two favorable predictor cases; all five cases, including negatives, remain in tables/raw records.
- `sources.json`, `notes.md`, `negative-findings-open-questions.md`, `progress.md` and `manifest.json`: provenance and recovery.

External reference identifiers are resolved to primary URLs, retrieval dates, exact supported claims and limitations in sources.json. Project identifiers P01–P16 resolve in project-evidence.json; TF-CAD-01 resolves in the experiment manifest. No full copyrighted papers were reproduced.

### External primary-source index

- **S01** — Garleanu and Pedersen. [Dynamic Trading with Predictable Returns and Transaction Costs](https://w4.stern.nyu.edu/facdir/lpederse/papers/DynamicTrading.pdf) (2013). Retrieved 8 December 2026.
- **S02** — Ait-Sahalia, Mykland and Zhang. [How Often to Sample a Continuous-Time Process in the Presence of Market Microstructure Noise](https://galton.uchicago.edu/~mykland/paperlinks/sampling.pdf) (2005). Retrieved 8 December 2026.
- **S03** — Davis and Norman. [Portfolio Selection with Transaction Costs](https://pubsonline.informs.org/doi/abs/10.1287/moor.15.4.676) (1990). Retrieved 8 December 2026.
- **S04** — Almgren and Chriss. [Optimal Liquidation](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=53501) (1997). Retrieved 8 December 2026.
- **S05** — Avellaneda and Stoikov. [High-frequency trading in a limit order book](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf) (2008). Retrieved 8 December 2026.
- **S06** — U.S. SEC staff. [Staff Report on Algorithmic Trading in U.S. Capital Markets](https://www.sec.gov/file/Algo_Trading_Report_2020.pdf) (2020). Retrieved 8 December 2026.
- **S07** — Moskowitz, Ooi and Pedersen. [Time Series Momentum](https://www.sciencedirect.com/science/article/pii/S0304405X11002613) (2012). Retrieved 8 December 2026.
- **S08** — Koijen, Moskowitz, Pedersen and Vrugt. [Carry](https://research.cbs.dk/en/publications/carry-2/) (2018). Retrieved 8 December 2026.
- **S09** — Gatev, Goetzmann and Rouwenhorst. [Pairs Trading: Performance of a Relative Value Arbitrage Rule](https://depot.som.yale.edu/icf/papers/fileuploads/2573/original/08-03.pdf) (2006). Retrieved 8 December 2026.
- **S10** — Frazzini, Israel and Moskowitz. [Trading Costs](https://www.aqr.com/insights/research/working-paper/trading-costs) (2018). Retrieved 8 December 2026.
- **S11** — CME Group. [Co-Location and Data Center Services](https://www.cmegroup.com/solutions/co-location.html) (current retrieved page). Retrieved 8 December 2026.
- **S12** — CME Group. [Connectivity Options](https://www.cmegroup.com/solutions/market-access/globex/connectivity-options.html) (current retrieved page). Retrieved 8 December 2026.
- **S13** — Nasdaq. [Nasdaq TotalView-ITCH 5.0 Specification](https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/NQTVITCHSpecification.pdf) (current retrieved PDF). Retrieved 8 December 2026.
- **S14** — SEC Office of Investor Education and Advocacy. [New T+1 Settlement Cycle: Investor Bulletin](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/new-t1-settlement-cycle-what-investors-need-know-investor-bulletin) (2024-03-27). Retrieved 8 December 2026.
- **S15** — CME Group. [Money Calculations for CME-cleared Futures and Options](https://www.cmegroup.com/clearing/files/CME-Money-Calculations-Futures-and-Options.pdf) (2015-06-11). Retrieved 8 December 2026.
- **S16** — Coinbase. [Exchange fees](https://help.coinbase.com/en/exchange/trading-and-funding/exchange-fees) (current retrieved page). Retrieved 8 December 2026.
- **S17** — Coinbase. [Coinbase Markets Trading Rules](https://www.coinbase.com/legal/trading_rules?country=US&currency=USD&japan_bespoke_content=false&logged_in=false&mobile=false) (current retrieved page). Retrieved 8 December 2026.
- **S18** — Deribit. [Funding Specifications](https://support.deribit.com/hc/en-us/articles/31424939178397-Funding-Specifications) (current retrieved page). Retrieved 8 December 2026.
- **S19** — Options Industry Council (OCC-supported). [Leverage and Risk](https://www.optionseducation.org/optionsoverview/leverage-risk) (current retrieved page). Retrieved 8 December 2026.
- **S20** — Bank for International Settlements / Basel Committee. [Foreign exchange risks: consolidated guidelines RMA 20](https://www.bis.org/committees/bcbs/basel-consolidated-guidelines/module/rma/20) (2026-01-01). Retrieved 8 December 2026.
- **S21** — Adams, Zinsmeister, Salem, Keefer and Robinson. [Uniswap v3 Core](https://app.uniswap.org/whitepaper-v3.pdf) (2021-03). Retrieved 8 December 2026.
- **S22** — SEC Office of Investor Education and Advocacy. [Updated Investor Bulletin: Exchange-Traded Funds](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-24) (current retrieved page). Retrieved 8 December 2026.
- **S23** — Federal Reserve Bank of St. Louis. [Download Data Help / ALFRED Help](https://alfred.stlouisfed.org/help/downloaddata) (current retrieved pages). Retrieved 8 December 2026.
