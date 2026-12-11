# Independent economic and strategic capability baseline

**Specialist:** 11 — Economics, capital, capacity and strategic alternatives.  
**As-of:** 8 December 2026. **Phase:** Independent A.  
**Project state:** UNINSPECTED. No repository, prior investigation, peer report, central conclusion or experiment result has been read. Only the current full investigation brief, recommendation schema and external primary evidence have been used.

## 1. Normative objective

A capable autonomous financial intelligence system should optimize an explicitly authorized investor objective subject to solvency, liquidity, risk, information, legal, human and operational constraints. It should not equate profitable market exposure with value added, nor technical sophistication with an economic advantage. Its economic control plane should be able to decline a trade, a strategy, a dataset, a market integration, a model upgrade, or a proposed increase in autonomy when the incremental value is not adequately supported.

The target should produce auditable decisions about capital and scarce research resources across at least five coherent alternatives: research-only; investment intelligence and decision support; lower-turnover paper/shadow research and separately conditional funded operation; intraday or continuous-market operation; and an institutional high-frequency/capital-intensive frontier. These are alternative mandates and operating businesses, not simply additional switches on one bot. An ambitious future can unify economic reporting, financial state, uncertainty and capital governance while keeping instrument-specific costs and operational requirements explicit.

No owner capital, jurisdiction, team, eligible account, risk tolerance, financing arrangement or tax status is known. Costs and staffing will be transparent scenarios, not claims about the owner or vendor quotations. Economic feasibility is a conjunction: sufficient resources, permissible operations, independently supported edge or other measured utility, executable capacity, and operational reliability. Passing an arithmetic cost hurdle establishes none of the other conjuncts.

## 2. Accounting semantics required before any economic claim

Define strategy equity E separately from operating runway W and initial build expenditure I. A deployment fraction d allocates active equity A=dE; the remaining R=(1-d)E is a treasury reserve. Gross instrument notional can differ from A and is reported as X=L A. Margin is an encumbrance of capital, not a recurrent expense equal to its face amount. Posted margin, free collateral, stressed variation margin, settlement cash and liquidity at each venue are separate balances; inaccessible collateral cannot cover a same-day obligation elsewhere.

Define annual one-way turnover T as the sum of absolute executed instrument notional across all legs divided by average active equity A. A complete equal-size entry and exit consumes two units. Use per-side incremental cost c in decimal return per dollar traded. Thus annual execution drag is T c, and annual dollar cost is A T c. A round-trip cost may instead multiply round-trip count, but these conventions must never be mixed. Fees charged per share, contract or order require instrument-specific conversion; the common notional formula is a reporting reduction, not a replacement for such conversion.

Separate commission, exchange/clearing/regulatory charges, bid-ask crossing, impact, timing, adverse selection, failed/partial execution, cancellations when charged, financing, borrow, derivative funding, custody, transfer, settlement, data and operating expense. Implementation shortfall is an aggregate measurement: do not subtract a full shortfall estimate and then subtract the spread/impact components already inside it. Maker rebates do not establish profit and passive fills need queue and adverse-selection evidence.

Let g be annual **gross benchmark-relative edge on A**, not an absolute portfolio return. Choose a feasible risk-appropriate comparator in advance. Let f be actual incremental financing/borrow/funding expense per A, with signed carry reported separately where appropriate. Let k be the comparator's return less the reserve return. k=0 is valid when the benchmark has the same mandated reserve mix. With recurrent annual full resource cost F, the simplified pre-tax excess-dollar accounting is:

Δ = A(g - T c - f) - R k - F.

g_required = T c + f + (R/A) k + F/A.

The hypothesis of an available g does not become true because E makes this equation positive. Absolute wealth additionally depends on comparator returns, market exposure, drawdowns and time paths. A single annual ratio cannot establish solvency or expected utility. The model will be linear, scenario-based arithmetic, not simulated return evidence.

Opportunity cost belongs either in the chosen benchmark/reserve differential or in a properly specified alternative-use comparison. Do not subtract a risk-free benchmark again as a generic cost of capital. Actual interest on borrowed balances can coexist with a benchmark-relative comparison. Do not subtract a notional financing charge for fully paid cash positions. Taxes must be a separate investor-specific, path-dependent after-tax comparison; absence of tax parameters means unmodeled, not tax-free. Setup spending is presented separately and, if levelized over an assumed useful life, not counted a second time in the same annual profit calculation.

## 3. Capital-capacity frontier

Scale can dilute fixed cost but worsen implementation and capacity. The model must preserve both a minimum equity implied by a hypothesized edge and a maximum equity implied by liquidity, exit, inventory, counterparty and mandate limits. A narrow or empty intersection is a negative result, not a reason to raise assumed alpha.

A first screening constraint is annual traded notional <= permitted participation × eligible market notional per day × active days. Eligible volume is accessible and independently reliable volume, not all reported global volume. A separate stressed exit bound limits gross outstanding notional by accessible stressed depth/volume within the authorized liquidation window. These are dimensional upper bounds, not fill models. A much stronger gate is prospective, venue-specific implementation evidence including uncertainty and liquidity withdrawal.

Stress tests should vary costs, reserve share, financing, fixed expense, actual availability, venue fragmentation and capital. Low-cap assets, token launches and bridge-dependent arbitrage may have no defensible scalable capacity despite attractive displayed returns. Strategies may need cash or collateral pre-funded at several venues; simultaneous capital use cannot be netted away because the consolidated ledger records a synthetic hedge.

Berk and Green provide a theoretical primary model of decreasing returns to scale in active management; this motivates testing capacity, not estimating this project's capacity [ECON-S02]. Frazzini, Israel and Moskowitz document substantial execution-cost variation in institutional live-trade data; their institution's experience cannot be transplanted into a retail crypto or HFT cost assumption [ECON-S03]. Sharpe's arithmetic supports comparison with feasible passive alternatives and the necessity of costs, without proving that every active manager fails [ECON-S01].

## 4. Full resource and continuity budgets

A scenario ledger should show annual cash expenditure, unpaid owner labor at a stated shadow rate, setup cash, setup labor, separate runway, and contingent loss buffers. Paid staff and owner labor must not be double counted. Existing sunk development expenditure is irrelevant to the incremental continue/stop decision, while avoidable future maintenance and replacement work are not.

Include research data and corrections; display/non-display/distribution rights; storage, backups, requests and egress; CPU/GPU/inference; redundant connectivity; hardware amortization; monitoring and incident management; security and access reviews; accounting, legal and independent validation; software maintenance and vendor switching; support obligations; and operations. A platform supporting many markets may incur combinatorial interactions in testing and incident response even if CPU costs remain small. Add a market only after its incremental net utility covers its incremental integration, data and control burden.

Continuous operation requires a human service design. Nominal staffing arithmetic for a single continuously staffed seat is 168/40=4.2 full-time equivalents before leave, training, sickness, handovers, vacancies and skill separation. A 20% unavailability assumption changes that to 5.25 equivalents, so at least six whole people for that seat under these assumptions. Two concurrently staffed roles require separate arithmetic; counting the same person twice is invalid. Pager availability differs from being actively staffed. Google's documented two-person on-call rotation with a 25% on-call share yields an eight-engineer single-site example, not a universal trading staffing rule [ECON-S08]. A small project can choose bounded operating windows with automatic safe shutdown and named backup, but must not label a lone owner an indefinitely reliable 24/7 operations team.

Public vendor examples are anchors, not complete budgets. Current Kraken tiers changed in July 2026 and depend on activity or assets held; old remembered fee tables are unsafe [ECON-S04]. IBKR stock commissions have minimum-order and external-charge implications [ECON-S05]. CME distinguishes automated trading, internal analysis and distribution uses, with fees by relevant category/application/venue [ECON-S06, ECON-S07]. Nasdaq's public connectivity, ports, space and power prices demonstrate separate cost layers in low-latency access [ECON-S09]. GPU prices are per GPU-hour and instance size can impose minimum GPU counts [ECON-S10]. Cloud storage also charges for operations, retrieval and transfer, not only stored bytes [ECON-S11]. Reconfirm final terms, eligibility and tax treatment before committing to any service.

## 5. Valuable alternatives without demonstrated trading alpha

The system can plausibly create value as an evidence-backed investment research assistant, reproducible research workbench, mandate and exposure checker, corporate-action/ledger reconciliation tool, scenario and liquidity planner, research provenance service, or cost and implementation analyzer. These benefits are hypotheses with measurable non-return outcomes: verified analyst hours saved at equal or better error rate; fewer unresolved reconciliation differences; faster reproducibility; avoided duplicated subscriptions; better adherence to an explicit mandate; or reduced realized implementation shortfall under comparable risk and urgency.

Do not monetize hypothetical avoided disasters as certain revenue. Do not add a user's time saving and subscription willingness-to-pay for the same benefit as independent revenue streams. Internal utility, willingness to pay, actual recurring revenue and investment alpha are different evidence classes. A commercial product needs paid demand, retention, support and redistribution economics; a tool used by its owner may be justified by learning and decision quality even with no trading return claim. No revenue will be assumed in the scenario cost model.

## 6. Research portfolio and stop rules

Price research by its expected decision value and uncertainty, not by model size or dataset volume. Test the smallest useful baseline and cheapest data sufficient for the decision. A paid data source should earn renewal by prospective incremental utility over the current information set after its acquisition, cleaning, storage, licensing and validation costs. A multi-agent architecture should earn its coordination and inference cost against a simpler orchestration baseline.

Predeclare stage budget and elapsed-time limits, costs to observe, decision criteria, falsifiers, evidence boundaries and ownership. Suspend progression if economics works only by omitting labor, choosing inaccessible fee tiers, assuming all orders fill passively, extrapolating tiny trades to large capital, treating market beta as alpha, ignoring reserves, relying on unlicensed reuse, or using the same data to select and confirm a strategy. Do not use prior sunk effort as justification to continue.

Stop or narrow the funded-operation thesis when the independently estimated lower bound of net incremental value is inadequate; when required equity exceeds independently credible capacity; when solvency or operational continuity cannot be established; or when the owner's actual mandate/access cannot support the chosen structure. Stop or pivot the product thesis when bounded discovery produces no repeatable user utility or credible willingness to pay. Reopen deferred scopes only on new evidence addressing the specific rejected assumption.

## 7. Precommitted bounded experiment

Register and freeze a deterministic model before running it. It will cover research-only, decision support, lower-turnover paper/shadow, a distinct conditional lower-turnover operating scope, intraday/24x7, and HFT/capital-intensive alternatives. Outputs will include cost decomposition, resource runway, equity-specific gross-edge hurdles, hypothesized-edge capital frontiers, liquidity/exit and collateral constraints, nominal and leave-adjusted coverage arithmetic, non-alpha benefit hurdles, and sensitivity/negative regions. Budgets, liquidity and edge values are assumptions, not estimates of market returns.

Use a normal numerical implementation and a separately coded exact rational-arithmetic oracle. Check units, percent/basis-point conversion, single-side versus round-trip arithmetic, monotonicity of the fixed-cost hurdle, cost/capital boundary identities, and retained infeasible regions. Independent challenge will be requested after execution. No strategy backtest, artificial empirical returns, protected cohort or actual market operation is needed for this economic mechanism experiment.

## 8. Expected strategic ordering, before project reconciliation

The strongest unconditional economic recommendation is to build the measurement, accounting, licensing and resource-allocation discipline needed to learn whether any subsequent business is worth funding. Research and decision support permit substantial cognitive automation without requiring trading alpha or a continuous financial execution service. Lower turnover reduces one friction term but does not guarantee positive net value. Conditional intraday and HFT directions need a different evidence, capital, staffing and access package; access to an API or a fast backtest is insufficient.

The greatest defensible vision is a unified capital and investment-intelligence decision system that knows both its financial and operational constraints, records uncertainty, and allocates attention as carefully as money. The most practical initial choice remains conditional on the owner's actual objective and budget; it must not be inferred from this baseline's hypothetical dollar amounts. Existing TradingGYM capabilities and gaps remain **UNINSPECTED** until explicit release.
