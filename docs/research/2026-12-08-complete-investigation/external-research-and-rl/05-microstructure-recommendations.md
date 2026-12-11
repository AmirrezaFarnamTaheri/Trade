# G3 recommendation register

All 16 dimensions use qualitative judgments. High impact/value/evidence/feasibility/readiness is favorable; High effort/maintenance/operational risk/security implications/opportunity cost denotes greater burden or concern. Unknown means unsupported. No weighted aggregate or numerical ranking is implied. Hard prerequisites are gates, never traded away for upside.

All recommendations are research proposals. None authorizes operational changes, funded experiments, trading, credentials or deployment. The parent synthesis may merge overlapping recommendations from other reviewers.

## G3-R1 — Make economic units and fee evidence executable contracts

**Disposition:** REFINE; UNIFY. **Timing:** NOW. **Suggested owner:** Financial-kernel and venue-adapter maintainers.

### Hard prerequisites

- Preserve the pinned exact-arithmetic and dated instrument-reality contracts.
- Confirm the semantic convention of USD-per-USDT before changing callers; document all affected research results.
- Use current official generic rules only as generic rules; account-specific rates require separate evidence.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | Off-peg conversion can reverse economic direction; stale fee constants can appear freshly observed. Both can contaminate a premium comparison before any predictor is evaluated. |
| 2 | Sources and evidence | M04/M15; independent read-only helper probes; venue_contracts.py, adapters/nobitex.py and their tests. Root later identified the FX finding as corroboration of existing Q12, not a new independent risk count. |
| 3 | Theoretical and practical foundation | Dimensional analysis: USD/token divided by USD/USDT gives USDT/token, then multiplied by TMN/USDT gives TMN/token. Effective time, observation time and construction time answer different questions. |
| 4 | Current capabilities and limitations | CurrencyUnit, AssetScaleSpec, InstrumentRealityBundle, received-asset fees and IRR/TMN conversion already exist. NavReference uses multiplication under its opposite documented convention; a unit test repeats it. Nobitex generic fiat maker constant differs from the current official row. |
| 5 | Proposed approach | Consolidate conversions through direction-bearing quantities, with off-peg and reciprocal fixtures. Version fee/rule snapshots with source, effective interval, observed time, account scope and explicit fallback state; construction must not manufacture source freshness. |
| 6 | Alternatives considered | Retain current types with stronger contracts and minimal adapters, or introduce a small conversion value object. Reject a broad rewrite or untyped reciprocal flags scattered among consumers. |
| 7 | Expected benefits | More reliable quote valuation, premium thresholds, execution costs and historical reproducibility. Benefits are error prevention; no return improvement is estimated. |
| 8 | Disadvantages and failure modes | A field convention may differ across callers. A mechanical multiply-to-divide edit can break data producers unless traced. Official generic fees can differ from actual account terms. |
| 9 | Scientific and economic justification | Large synthetic depegs expose errors hidden near parity. A five-basis-point fee mismatch can change a marginal research decision, but historical applicability and actual economic loss are unproven. |
| 10 | Data and compute requirements | Exact decimal/integer fixtures, saved permitted rule snapshots and a caller inventory. No new ML, GPU or broad data purchase. |
| 11 | Integration points | gym-core/src/gym/domain/venue_contracts.py::NavReference; adapters/nobitex.py; domain/instruments/reality.py; domain/execution/feasibility.py; abantether and quoting_policy research consumers. |
| 12 | Effort and maintenance | Small-to-medium bounded refactor plus periodic rule review. Prioritize a dated rule registry over continual patching of duplicate constants. |
| 13 | Dependencies and hard prerequisites | Hard prerequisites above. Historical replay must continue selecting knowledge available at its cutoff. Source absence produces unknown/stale status rather than an invented current rate. |
| 14 | Compatibility, security and licensing | Keep exact arithmetic and fail-closed admission. Public API documentation is not a data redistribution license; no credentials or account queries are needed for the proposed fixtures. |
| 15 | Verification and acceptance criteria | USD-per-USDT 0.9/1/1.1 and IRR/TMN reciprocal roundtrips obey dimensions. Received-asset fees reconcile gross/net quantities. A simulated fee revision uses the correct historical version; unknown account tier cannot claim a discount. |
| 16 | Confidence and evidence status | High confidence in scoped helper/provenance findings; high confidence in dimensional contract; unknown live reachability and user-specific commercial terms. Probes record actual pinned behavior. |
| 17 | Timing and disposition | NOW: refine and unify. Preserve valid scale/fee infrastructure; do not promote source-level correctness to operational authorization. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | High — affects valuation and costs before models |
| Financial/economic value | High — prevents incorrect economic comparisons; no alpha estimate |
| Scientific value | Medium — improves measurement validity |
| Architectural value | High — removes duplicated conventions |
| Practical usefulness | High — small fixtures cover consequential boundaries |
| Evidence strength | High — exact probes and official fee table |
| Confidence | High — scoped defect and contract are clear |
| Implementation feasibility | High — existing types provide integration points |
| Required effort | Medium — caller tracing and vintage migration |
| Data readiness | Medium — generic official rules available; account terms unknown |
| Maintenance burden | Medium — venue changes require review |
| Operational risk | Low — research-only, reversible changes |
| Security implications | Low — no new secrets; preserve authority boundaries |
| Strategic importance | High — prerequisite to all cross-currency research |
| Differentiation | Medium — provenance quality can differentiate laboratory |
| Opportunity cost | Low — bounded foundational work displaces little optional research |

## G3-R2 — Measure parent obligations and capacity jointly with execution cost

**Disposition:** EXTEND. **Timing:** NOW. **Suggested owner:** Execution research and accounting maintainers.

### Hard prerequisites

- Declare whether parent objective is a gross fill, net inventory target, liquidation or discretionary admission.
- Keep resource/depth/lifecycle invariants as hard constraints independent of the score.
- Choose real qualification thresholds only from an explicit use case and evidence; synthetic defaults are not venue requirements.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | Filled-order profit or cost can conceal incomplete target inventory, pending orders and debt. A scalar largest-positive-NAV result does not identify a capacity frontier. |
| 2 | Sources and evidence | Isolated frozen experiment and all scenario results; domain/execution/capacity_curve.py direct read. M01 motivates a terminal obligation but does not set project thresholds. |
| 3 | Theoretical and practical foundation | Implementation shortfall decomposes executed signed cost, explicit charges, and separately marked residual opportunity. Economic completion and observed terminal depth must remain distinct. |
| 4 | Current capabilities and limitations | Existing capacity code already replays scaled lots under three queue assumptions, includes fees and assumed impact, and has a minimum-fill gate. Its score sums child quantities and assumed gross edge; it does not itself specify a full parent completion/unwind ledger. |
| 5 | Proposed approach | Add parent IDs, target semantics, deadline, cumulative gross/net fills, reserved/inflight quantity, residual inventory/debt and uncertainty. Publish cost/completion distributions and side-specific largest tested qualifying size with all assumptions. |
| 6 | Alternatives considered | Retain simple cost reports for execution quality when parent completion is guaranteed; use Pareto tables when no defensible residual penalty exists. Reject ranking unfinished orders by filled cost alone. |
| 7 | Expected benefits | Reveals whether a policy can complete its intended task and what remains at risk. Makes sizing and policy comparison interpretable even when no strategy has positive alpha. |
| 8 | Disadvantages and failure modes | Residual shadow prices are subjective; deadlines can be inappropriate for discretionary strategies. Aggregation across parents can hide failures. A synthetic pass fraction is not live confidence. |
| 9 | Scientific and economic justification | Thin-flat BUY25 produces 31.89% immediate completion at 7.91bp filled cost per parent notional, versus TWAP 81.44% at 19.92bp; both fail the declared completion gate. This is a measurement mechanism, not venue capacity. |
| 10 | Data and compute requirements | Reuse replay output and exact accounting. Persist per-parent and per-scenario rows; blocked resampling can later quantify empirical uncertainty. Small CPU/memory burden. |
| 11 | Integration points | domain/execution/capacity_curve.py; depth_replay.py; queue_replay.py; accounting ledger; experiment/report artifact schema and policy evaluation consumers. |
| 12 | Effort and maintenance | Medium schema and reporting work; low recurring maintenance once parent semantics are shared. |
| 13 | Dependencies and hard prerequisites | Require dated rules, causal events, inventory/cash feasibility and a defined completion contract. Missing tail depth must produce unresolved quantity, not an extrapolated fill. |
| 14 | Compatibility, security and licensing | Compatible with present no-funded-authority boundary. Reports must distinguish hypothetical fills, mark-to-market residuals and executed settlement; preserve data-license scopes in exported traces. |
| 15 | Verification and acceptance criteria | Zero-trade cannot qualify after a committed parent objective; a canceled partial order keeps fills and residual. No reuse of liquidity or reservations. Report exact denominators. A policy ranking must show cost and completion separately under queue/depth sensitivities. |
| 16 | Confidence and evidence status | High confidence in experiment mechanism and current function scope; actual venue completion probabilities and capacity remain unmeasured. Root independently reproduced outputs byte-for-byte. |
| 17 | Timing and disposition | NOW: extend existing capacity/replay reports. Preserve the current simulator rather than replace it. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | High — closes objective/reporting mismatch |
| Financial/economic value | High — prevents false capacity and incomplete-order comparisons |
| Scientific value | High — makes policy tests falsifiable |
| Architectural value | High — aligns replay, accounting and evaluation |
| Practical usefulness | High — useful without a profitable strategy |
| Evidence strength | High — code inspection plus reproducible experiment |
| Confidence | High — mechanism proven; empirical magnitude unknown |
| Implementation feasibility | High — existing replay output is reusable |
| Required effort | Medium — parent schema and reports |
| Data readiness | Medium — synthetic ready; empirical parent traces incomplete |
| Maintenance burden | Low — stable accounting concepts |
| Operational risk | Low — analysis only with explicit uncertainty |
| Security implications | Low — no new transport or credentials |
| Strategic importance | High — prerequisite for sequential policy evaluation |
| Differentiation | High — obligation-aware evidence is useful product value |
| Opportunity cost | Low — stronger evaluation benefits all later methods |

## G3-R3 — Consolidate lifecycle semantics and expose queue uncertainty

**Disposition:** PRESERVE; UNIFY; BENCHMARK. **Timing:** NOW. **Suggested owner:** Replay and execution-qualification maintainers.

### Hard prerequisites

- Keep conservative, central and optimistic queue outcomes distinct.
- Do not assume matching priority or aggressor labels without a dated venue contract.
- Use only licensed/publicly permitted test fixtures; avoid authenticated order submission.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | Different passive/order helpers can encode different partial-fill, cancellation and queue semantics. L2 snapshots cannot identify true order priority by themselves. |
| 2 | Sources and evidence | M04/M13; direct depth_replay.py and queue_replay.py inspection; separate exact cancel-race and queue-ambiguity fixtures. |
| 3 | Theoretical and practical foundation | Orders act at arrival and cancellation becomes effective at acknowledgement/exchange time. Cumulative reports must be idempotent. A market-by-price queue model is an uncertainty model. |
| 4 | Current capabilities and limitations | Shared queue replay already handles latency, partial fills, self-trade prevention, replacement after cancel acknowledgement and explicit queue assumptions. Passive_execution and execution_qualification provide additional paths; preservation and differential contracts are preferable to blind deletion. |
| 5 | Proposed approach | Define one lifecycle/settlement contract and cross-run minimal fixtures through relevant helpers. Keep versioned semantic adapters where purposes differ. Publish interval/sensitivity outcomes, including negative fill-conditioned markouts. |
| 6 | Alternatives considered | Use current local kernel as authority; HftBacktest can be a pinned semantic reference for selected events. Reject wholesale replacement or trusting its documented unbounded-taking default. |
| 7 | Expected benefits | Reduces research results that disagree because of lifecycle mechanics. Makes uncertainty legible and protects cancellation/reservation conservation. |
| 8 | Disadvantages and failure modes | External libraries can share the same wrong assumption. Conservative replay may understate replenishment; optimistic replay can overstate fills. Uncertain snapshot ordering cannot be repaired by arbitrary timestamp sorting. |
| 9 | Scientific and economic justification | Identical aggregate cancel/trade totals in the fixture permit zero, two or five filled units. The distinction is identification uncertainty, not random noise resolved by a larger neural network. |
| 10 | Data and compute requirements | Small deterministic fixtures; later permitted L2/trade streams and read-only private execution reports only if independently authorized. Source comparison does not require installing a simulator. |
| 11 | Integration points | domain/execution/queue_replay.py; depth_replay.py; domain/passive_execution.py; execution_qualification.py; postfill reports. HftBacktest commit recorded in M13. |
| 12 | Effort and maintenance | Medium consolidation; retain targeted regression fixtures. External differential harness is optional and should remain narrow. |
| 13 | Dependencies and hard prerequisites | Hard prerequisites above; ordering ties and stale data need declared behavior. Cancellation request alone must retain cash/inventory reservations. |
| 14 | Compatibility, security and licensing | MIT metadata supports potential HftBacktest code integration subject to license review; its example/market data have separate rights. No websocket credential or live order path is added. |
| 15 | Verification and acceptance criteria | Duplicate/reordered cumulative reports post once; fills arriving after cancel request persist; replacements cannot overlap reserved quantity; no double counting trade-induced depth reduction; all queue assumptions reconcile cash and inventory. |
| 16 | Confidence and evidence status | High confidence in existing strengths and ambiguity mechanism; venue queue calibration/priority remains unknown. HftBacktest was inspected, not independently benchmarked. |
| 17 | Timing and disposition | NOW: preserve and unify semantics. BENCHMARK a small pinned external subset only if it resolves a concrete discrepancy. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | High — inconsistent fills affect every result |
| Financial/economic value | High — protects reservations and realistic costs |
| Scientific value | High — separates observability from inference |
| Architectural value | High — shared semantics reduce divergence |
| Practical usefulness | High — targeted fixtures are reusable |
| Evidence strength | High — official docs, code and exact fixtures |
| Confidence | High — mechanism; medium venue calibration |
| Implementation feasibility | High — local code already implements most pieces |
| Required effort | Medium — cross-module contract work |
| Data readiness | Medium — public streams lack true queue rank |
| Maintenance burden | Medium — venue changes and adapter differences |
| Operational risk | Low — offline semantic checks |
| Security implications | Medium — preserve idempotency and resource isolation |
| Strategic importance | High — required before adaptive execution |
| Differentiation | Medium — transparent uncertainty improves trust |
| Opportunity cost | Low — avoid expensive replacement project |

## G3-R4 — Calibrate liquidity and impact by side, scale and regime

**Disposition:** ADAPT; EXPERIMENT. **Timing:** SHORT_TERM_AFTER_PREREQUISITES. **Suggested owner:** Market-data and execution research maintainers.

### Hard prerequisites

- Dated complete-enough depth/trade windows with gap and clock quality flags.
- Separate observed depth walk from modeled subsequent market response.
- R1–R3 measurement and lifecycle contracts; no claimed impact estimate from unobserved hypothetical interventions.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | Institutional impact/resilience parameters do not transfer automatically to thin segmented venues. Size, side, replenishment and latency can change policy rankings. |
| 2 | Sources and evidence | M01/M02/M10/M13; execution_costs.py and depth_replay.py; paired synthetic impact/latency sensitivity with all negative outcomes retained. |
| 3 | Theoretical and practical foundation | Displayed depth supplies immediate mechanical cost; replenishment and transient/permanent response are separate hypotheses. A square-root law or linear OFI relation is a candidate model within a declared support region. |
| 4 | Current capabilities and limitations | Project already fits a constrained spread/square-root proxy with chronological holdout and rejects insufficient/nonidentifiable data. Depletion persists at a price until it disappears, conservatively avoiding volume reuse; genuine replenishment may therefore be understated. |
| 5 | Proposed approach | Build side/size/regime calibration cards: spread/depth walk, empirical replenishment envelope, conditional future markouts and an impact-sensitivity interval. Compare simple constant-bps, depth-only and OFI/depth baselines before complex impact functions. |
| 6 | Alternatives considered | Conservative no-replenishment bounds require least data; stochastic resilience models add flexibility. A responsive agent-based simulator is deferred unless a specific counterfactual cannot be answered with bounded sensitivity. |
| 7 | Expected benefits | Shows where a cost model is supported and when conclusions depend on assumptions. Supports credible incremental capacity rather than extrapolating a small-order fit. |
| 8 | Disadvantages and failure modes | Public prints are selected trades, not interventions by this strategy. Hidden liquidity, self-selection and endogenous order flow impede causal attribution. Model complexity can create false precision. |
| 9 | Scientific and economic justification | Experiment shows robust ranking reversals for some impact/latency changes and none for others. A later one-basis-point materiality diagnostic is explicitly post hoc; no coefficient is an empirical venue estimate. |
| 10 | Data and compute requirements | Permitted synchronized depth and trades; local CPU estimation, blocked holdouts, stratified coverage reports. Quantity/volatility units and model-known-at time must be saved. |
| 11 | Integration points | domain/execution_costs.py::fit_square_root_impact; modeled_execution_cost; execution/depth_replay.py; execution/capacity_curve.py; microstructure features and collection QA. |
| 12 | Effort and maintenance | Medium research effort and ongoing recalibration; stop before building a large simulator when sparse data cannot identify even simple models. |
| 13 | Dependencies and hard prerequisites | Hard prerequisites above; distinguish adverse price movement, spread, fees and impact to avoid double counting. Keep a conservative unknown/unsupported mode. |
| 14 | Compatibility, security and licensing | No transfer of NYSE calibrations or proprietary exchange data without rights. A fitted public-print proxy must retain its opt-in label and cannot authorize larger orders. |
| 15 | Verification and acceptance criteria | Predeclare supported participation/size bands and holdout comparison; calibration residuals and interval coverage are reported per side/regime. Reject improvement that vanishes under conservative depth or depends on out-of-support extrapolation. |
| 16 | Confidence and evidence status | High evidence for model limitations and sensitivity mechanism; medium confidence in added reporting value; empirical improvement is plausible but untested. |
| 17 | Timing and disposition | SHORT TERM: adapt and experiment. Defer neural/interactive simulators until a decision-relevant gap and sufficient data are established. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | High — capacity depends on these assumptions |
| Financial/economic value | Medium — potential better estimates, no measured savings |
| Scientific value | High — tests transfer and identification |
| Architectural value | Medium — extends existing cost interfaces |
| Practical usefulness | High — uncertainty cards guide interpretation |
| Evidence strength | Medium — theory strong; venue calibration absent |
| Confidence | Medium — approach useful, payoff uncertain |
| Implementation feasibility | Medium — requires reliable local observations |
| Required effort | Medium — bounded calibration study |
| Data readiness | Low — complete intervention/queue data absent |
| Maintenance burden | High — nonstationary market conditions |
| Operational risk | Low — offline calibration; misuse risk must be labeled |
| Security implications | Low — no new operational permissions |
| Strategic importance | High — determines meaningful size limits |
| Differentiation | High — venue-specific evidence could differentiate |
| Opportunity cost | Medium — do not outrun basic data quality |

## G3-R5 — Validate microstructure features and inventory quoting against simple baselines

**Disposition:** REFINE; BENCHMARK; REJECT_UNSUPPORTED_CLAIMS. **Timing:** SHORT_TERM_AFTER_PREREQUISITES. **Suggested owner:** Feature and passive-strategy researchers.

### Hard prerequisites

- Causal feature cutoffs and dated trade-side semantics.
- R2/R3 completion and queue-aware fill evaluation.
- Feature names distinguish a calculation from an empirically validated predictive interpretation.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | Weighted mid, contemporaneous OFI, VPIN-like imbalance and inventory control can be useful but are easily assigned stronger predictive meanings than evidence supports. |
| 2 | Sources and evidence | M03/M10/M11/M12; domain/microstructure.py; passive/markout paths. Contrary VPIN evidence is relevant to claims, not proof this implementation fails. |
| 3 | Theoretical and practical foundation | Prediction targets future out-of-sample price/markout; explanatory same-window regressions answer a different question. Passive fill quality depends on adverse selection and inventory costs. |
| 4 | Current capabilities and limitations | stoikov_microprice is the standard volume-weighted mid formula, not the fitted conditional estimator of M11. OFI has causal availability handling; VPIN-like buckets use observed aggressors, which differs from some criticized bulk classifications. |
| 5 | Proposed approach | Keep weighted mid as a baseline with precise naming. Compare mid, weighted mid, lagged OFI/depth and inventory-skew quoting; measure calibration and fill-conditioned adverse markouts by horizon, not just prediction accuracy. |
| 6 | Alternatives considered | Simple inventory skew and no-predictor TWAP are meaningful controls. Fit Stoikov-style conditional transitions only if coverage supports them. Reject labeling bucket imbalance as calibrated informed-trading probability. |
| 7 | Expected benefits | Prevents feature-theory confusion and reveals whether passive spread capture survives selection, fees and closeout. |
| 8 | Disadvantages and failure modes | Autocorrelation, overlapping targets and trade-side errors can inflate results. Sparse fills produce unstable tail markouts. Extra features add multiple-testing burden. |
| 9 | Scientific and economic justification | Classical inventory control is a useful reference but its mid-valued terminal inventory and stylized arrivals are not a full execution model. Feature usefulness must be demonstrated on actual target venues. |
| 10 | Data and compute requirements | Existing permitted event data with clock quality and consistent trade labels; simple CPU models and blocked evaluation. No deep network needed initially. |
| 11 | Integration points | domain/microstructure.py::stoikov_microprice/compute_ofi_step; domain/passive_execution.py; queue_replay.py; services/postfill.py and feature documentation. |
| 12 | Effort and maintenance | Small naming/documentation task plus medium bounded benchmarking. Maintain only features with an explicit use and evidence card. |
| 13 | Dependencies and hard prerequisites | Hard prerequisites above; inventory/feasibility constraints are independent of signal thresholds. Missing aggressors or incomplete books must be flagged. |
| 14 | Compatibility, security and licensing | Paper formulas can be reimplemented with citations. Author repository listing does not establish a data/code redistribution license where no explicit license was observed. |
| 15 | Verification and acceptance criteria | Compare against mid/weighted-mid and no-signal policy on untouched time blocks; report net markouts, completion and uncertainty. Stop if effect changes sign under realistic costs, queue assumptions or label/volume-bucket sensitivity. |
| 16 | Confidence and evidence status | High confidence in naming distinction and causal-evaluation need; unknown forecast/strategy value on project venues. No primary empirical paper replicated here. |
| 17 | Timing and disposition | SHORT TERM: refine and benchmark; reject unearned predictive/probabilistic claims, not the arithmetic feature itself. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | Medium — improves feature interpretation |
| Financial/economic value | Medium — may reduce false strategy positives |
| Scientific value | High — clear targets and contrary evidence |
| Architectural value | Medium — cleaner feature contracts |
| Practical usefulness | High — cheap baseline comparisons |
| Evidence strength | Medium — primary results with transfer limits |
| Confidence | Medium — local predictive value unknown |
| Implementation feasibility | High — simple models and existing data paths |
| Required effort | Medium — evaluation more work than naming |
| Data readiness | Medium — side/clock quality varies |
| Maintenance burden | Medium — maintain only justified features |
| Operational risk | Low — research-only; threshold misuse is risk |
| Security implications | Low — no new privilege |
| Strategic importance | Medium — follows measurement prerequisites |
| Differentiation | Medium — disciplined evidence over feature count |
| Opportunity cost | Medium — avoid broad indicator expansion |

## G3-R6 — Extend treasury stress to issuer, venue, FX and settlement dependencies

**Disposition:** PRESERVE; EXTEND. **Timing:** NOW_FOR_CONTRACTS_LATER_FOR_CALIBRATION. **Suggested owner:** Treasury, instrument and risk maintainers.

### Hard prerequisites

- Distinguish instrument exposure from issuer claim, custody location, network and venue account.
- Mark unavailable or unknown redemption/transfer routes unavailable; public documentation does not prove user eligibility.
- Use actual rule/cashflow evidence before assigning empirical loss probabilities.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | An international reference price does not supply local executable liquidity, redemption access or safe treasury conversion. USDT, XAUT and PAXG have different issuer/service and venue risks. |
| 2 | Sources and evidence | M06–M09/M16/M18; treasury_service.py, instrument master, prefunded arbitrage_route_planner.py, token_and_margin_audit.py and spot_risk.py. |
| 3 | Theoretical and practical foundation | Decompose underlying USD value, USD-per-USDT basis, local FX and residual token/venue basis. Separate available, reserved, unsettled and in-transit assets; prefunding reduces transfer dependency but consumes scarce capital. |
| 4 | Current capabilities and limitations | Shared treasury already caps gross issuer exposure across balance states and tracks venue restrictions. Routes already require scoped prefunding and include settlement/replenishment parameters. Token audit already rejects proxy price as local liquidity evidence. |
| 5 | Proposed approach | Add dated claim/access attributes and joint stress scenarios to existing contracts: issuer impairment plus local venue freeze, depeg plus thin exit depth, settlement delay plus funding charge, and correlated reserve concentration. |
| 6 | Alternatives considered | Keep reference-only exposure dashboards when route rights are unknown. Use separate issuer and venue caps; do not infer independence from different token symbols. Reject automatic redemption arbitrage or universal gold-token safe-haven logic. |
| 7 | Expected benefits | More honest NAV and accessible-liquidity views; useful treasury intelligence even without alpha. Reveals concentration and wrong-way risk hidden by token names. |
| 8 | Disadvantages and failure modes | Terms can change and disclosure does not prove recoverability. Joint probabilities are unknown. Fixed stress haircuts are scenario assumptions, not statistical guarantees. |
| 9 | Scientific and economic justification | Historical crypto segmentation research supports testing constraints; it does not estimate today's local premium. Issuer redemption is a gated service, so an unavailable edge cannot close a modeled arbitrage loop. |
| 10 | Data and compute requirements | Dated official documents and rule snapshots, custody/issuer mapping, permitted balance-state fixtures, scenario prices/depth. No personal account data or actual eligibility determination is required here. |
| 11 | Integration points | services/treasury/treasury_service.py; domain/venue_contracts.py; domain/instruments/reality.py; execution/arbitrage_route_planner.py; spot_risk.py; defensive_macro.py. |
| 12 | Effort and maintenance | Medium schema/scenario work; regular document review and mapping maintenance. Start with explicit stress assumptions, not unsupported probability estimation. |
| 13 | Dependencies and hard prerequisites | Hard prerequisites above. Separate cash-and-carry futures basis, perpetual funding, TMN loan extension, rollover and collateral opportunity cost. Model each only when its contract exists. |
| 14 | Compatibility, security and licensing | No holding recommendation or personalized legal advice. Documented jurisdiction exclusions are general terms, never inferred user residency from timezone. Public data access does not confer redistribution rights. |
| 15 | Verification and acceptance criteria | Blocked withdrawal preserves restricted wealth and removes spendability; redemption minimum/eligibility failure disables only that edge. Issuer and venue shocks can coexist. Depeg tests obey FX dimensions and cap aggregation across all balance states. |
| 16 | Confidence and evidence status | High confidence in documented distinctions and existing contracts; medium in scenario utility; actual eligibility, recovery amounts, transfer latency and joint probabilities unverified. |
| 17 | Timing and disposition | NOW: preserve/extend evidence and stresses. LATER: calibrate with authorized data. Defer any execution premise requiring unverified access. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | High — affects accessible wealth and convergence assumptions |
| Financial/economic value | High — prevents false treasury/arbitrage economics |
| Scientific value | High — separates return components and constraints |
| Architectural value | High — uses existing scoped ledger and issuer caps |
| Practical usefulness | High — analytical value without trading |
| Evidence strength | High — official terms and inspected code |
| Confidence | High — distinctions; low quantitative risk calibration |
| Implementation feasibility | High — scenario extension fits current design |
| Required effort | Medium — mapping and dated documents |
| Data readiness | Medium — terms public; account access unknown |
| Maintenance burden | High — issuer and venue rules change |
| Operational risk | Low — analytical scope; interpretation risk remains |
| Security implications | Medium — preserve restricted balances and access controls |
| Strategic importance | High — central to segmented local markets |
| Differentiation | High — access-aware treasury research is useful |
| Opportunity cost | Low — extends present controls before optional models |

## G3-R7 — Consolidate paper carry closeout with explicit liabilities and finite depth

**Disposition:** UNIFY; REFINE; DEFER_FUNDED_MARGIN. **Timing:** NOW_FOR_RESEARCH_CORRECTION. **Suggested owner:** Margin research and financial-kernel maintainers.

### Hard prerequisites

- Preserve SpotOnlyAdmissionGate and zero funded margin authority.
- Specify contract recourse, fee timing and collateral rules as known/unknown; do not assume negative-balance protection.
- Reuse a shared partial-fill/settlement contract before labeling a position closed.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | The TMN carry research helper extrapolates unsold inventory at the last displayed bid and clamps equity at zero without exposing debt. This can make comparative carry research economically incomplete. |
| 2 | Sources and evidence | Exact pinned helper probes and direct tmn_carry.py read; margin.py and ADR0009; M18 only for distinguishing cashflows. Root reported corroboration of existing same-pin Q13 after independent discovery. |
| 3 | Theoretical and practical foundation | Liquidation is an execution and repayment process, not merely a mark-price trigger. Residual collateral, base inventory, debt and fees remain state variables until resolved or explicitly written off by contract. |
| 4 | Current capabilities and limitations | Python margin replay already tracks debt_base/debt_quote, received-asset charges, CLOSE_PENDING and CLOSED_WITH_DEBT, with optional finite-depth marking. Shared Rust liability support is intentionally deferred. The separate carry helper has weaker closeout semantics. |
| 5 | Proposed approach | Route paper carry entry/exit through common depth/settlement logic or label an analytical mark-only result. Return partial-close quantity, debt, accrued fees, trigger time, attempted fills and unresolved status; compare leveraged and spot paths over aligned horizons. |
| 6 | Alternatives considered | Retire the weaker helper in favor of a narrow adapter to existing margin/replay code; alternatively retain it solely as a clearly labeled algebraic scenario. Reject last-price residual execution and implicit debt forgiveness. |
| 7 | Expected benefits | Prevents understated losses, invented liquidity and misleading leverage-vs-spot comparisons. Consolidation reduces duplicate economics. |
| 8 | Disadvantages and failure modes | Actual venue liquidation and recourse rules may be unavailable; an exact synthetic ledger still cannot establish them. Accrual and renewals can have discontinuities. |
| 9 | Scientific and economic justification | Probe: 20 base with 1,000 TMN debt and only one bid unit at 10 can sell one unit, leaving 19 base and 990 debt if proceeds repay. The helper reports liquidation at zero equity; this is a scoped accounting/feasibility counterexample. |
| 10 | Data and compute requirements | Small exact fixtures and public documented loan/fee rules where available. No funded experiments, account borrowing or broad model fitting. |
| 11 | Integration points | domain/tmn_carry.py::_walk_bid_exit/simulate_tmn_borrow_carry; margin.py; accounting ledger; execution depth kernel; defensive_macro carry research adapter. |
| 12 | Effort and maintenance | Medium consolidation; lower long-term maintenance than parallel fee/debt implementations. |
| 13 | Dependencies and hard prerequisites | Hard prerequisites above plus dated funding/extension and renewal rules. A tail quantile or stress return bound alone cannot prove liquidation feasibility in a missing book. |
| 14 | Compatibility, security and licensing | Maintain research-only boundary and current authorization controls. No operational margin enablement, credentials or account transaction. Contract uncertainty is explicit. |
| 15 | Verification and acceptance criteria | The two probe cases return residual exposure/debt rather than unconditional closed status. A full-depth insolvent close preserves 800 TMN debt in the example unless an evidenced rule writes it off. Fees continue accruing on unresolved debt per the declared contract. |
| 16 | Confidence and evidence status | High confidence in helper semantics and stronger existing alternatives. User debt recourse and venue liquidation implementation are unverified; no claim of realized loss or live reachability. |
| 17 | Timing and disposition | NOW: unify/refine research semantics. DEFER funded margin; preserve the spot-only gate and require separate authorization outside this study. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | High — leverage comparisons depend on liabilities |
| Financial/economic value | High — avoids hidden insolvency and invented closeout |
| Scientific value | High — conserves economic state |
| Architectural value | High — consolidates duplicate research paths |
| Practical usefulness | High — exact bounded correction |
| Evidence strength | High — reproduced helper counterexamples |
| Confidence | High — scoped semantics; contracts unknown |
| Implementation feasibility | High — stronger project primitives exist |
| Required effort | Medium — adapter and outcome schema migration |
| Data readiness | Medium — fixture ready; current venue terms incomplete |
| Maintenance burden | Medium — fee/renewal contract changes |
| Operational risk | Low — offline; preserve disabled funded scope |
| Security implications | Medium — liability and authorization separation |
| Strategic importance | High — financial validity prerequisite |
| Differentiation | Medium — correct liabilities over cosmetic PnL |
| Opportunity cost | Low — important consolidation before new margin research |

## G3-R8 — Compare constrained execution controllers only after simulator qualification

**Disposition:** EXPERIMENT; DEFER_COMPLEXITY. **Timing:** LATER_AFTER_R1_TO_R4. **Suggested owner:** Execution researcher with dedicated RL reviewers.

### Hard prerequisites

- R1–R4 contracts and empirical coverage for the intended venue/size band.
- Parent deadline/completion, costs and independent inventory limits remain hard constraints.
- No funded exploration; no reward objective may relax risk or authority.

### Required 17-field assessment

| # | Field | Assessment |
|---|---|---|
| 1 | Problem or opportunity | A learned or optimized policy can win by exploiting simulator defects, arbitrary terminal penalties or favorable calibration. The useful question is incremental execution value under fixed constraints. |
| 2 | Sources and evidence | M01–M03/M13/M14; frozen synthetic experiment including negative results; existing replay/capacity primitives. Dedicated RL reviewers own algorithm-specific assessment. |
| 3 | Theoretical and practical foundation | Use a transparent control ladder: depth-bounded immediate execution, TWAP, a correctly named displayed-depth cap, completion-aware model-predictive control, then bounded RL if warranted. |
| 4 | Current capabilities and limitations | Project already has detailed execution primitives; current synthetic results do not establish any globally superior schedule. TWAP/catch-up are often tied, and 60 of 128 scenario groups have no qualifying admissible policy. |
| 5 | Proposed approach | Predeclare a small paired study at fixed parent objectives and size bands. Compare a simple recalculating controller against static baselines before adding RL. Keep an untouched block and adverse scenario suite. |
| 6 | Alternatives considered | Do nothing when no parent is admitted; conditional on admission compare transparent schedules. Analytical classical schedules are baselines under their assumptions. Defer a general-purpose neural market simulator or unconstrained profit agent. |
| 7 | Expected benefits | Potentially reduces execution cost for a fixed completion/risk service level; provides a falsifiable learning task even if the answer is no improvement. |
| 8 | Disadvantages and failure modes | Simulator exploitation, policy/model co-adaptation, multiple testing and reward misspecification can overwhelm small gains. Controller tuning may add maintenance without stable savings. |
| 9 | Scientific and economic justification | Splitting trades trades off liquidity replenishment, adverse drift and inventory exposure. The theoretical optimum depends on assumptions; it is not evidence that an algorithm is universally optimal. |
| 10 | Data and compute requirements | Small CPU baseline study first. Any RL compute budget follows a predeclared hypothesis and stopping rule, not available hardware; reuse seeds, events and cost models fairly. |
| 11 | Integration points | Existing depth/queue/capacity evaluation adapters; parent-obligation schema; prospective bounded execution-policy interface. Coordinate with RL1/RL2 rather than duplicate infrastructure. |
| 12 | Effort and maintenance | Medium classical-control experiment; high optional RL effort. Prefer the least complex policy that meets the same service level. |
| 13 | Dependencies and hard prerequisites | Hard prerequisites above. Policies see the same causal observations and cannot inspect future replenishment, terminal prices or report time unavailable at decision. |
| 14 | Compatibility, security and licensing | Use only permitted data and isolated simulated orders. Retain deterministic action feasibility and no-live-authority boundary regardless of algorithm reward. |
| 15 | Verification and acceptance criteria | Predeclare economically material cost improvement subject to equal completion/tail-risk constraints; assess paired uncertainty and conservative queue/impact sensitivity. Stop if gains vanish under realistic fees, depend on violations, or fail untouched blocks. |
| 16 | Confidence and evidence status | Theoretically justified research direction; practical upside untested. The synthetic study verifies mechanisms only, not RL efficacy, financial alpha or readiness. |
| 17 | Timing and disposition | LATER: bounded experiment after prerequisites. Defer complexity unless simpler controllers leave a measured decision-relevant gap. |

### Required 16 qualitative scores

| Dimension | Judgment and reason |
|---|---|
| Expected impact | Medium — potential incremental execution improvement |
| Financial/economic value | Unknown — no demonstrated savings or alpha |
| Scientific value | High — controlled sequential-decision question |
| Architectural value | Medium — reuses primitives if scope remains narrow |
| Practical usefulness | Medium — useful only after calibration |
| Evidence strength | Medium — theory and mechanism; no venue outcome |
| Confidence | Low — policy upside untested |
| Implementation feasibility | Medium — classical baseline easy; RL more demanding |
| Required effort | High — fair learning/evaluation adds complexity |
| Data readiness | Low — current empirical qualification incomplete |
| Maintenance burden | High — policies and environments drift |
| Operational risk | Low — isolated research; high if mispromoted |
| Security implications | Medium — action constraints must remain external |
| Strategic importance | Medium — optional after financial foundations |
| Differentiation | Medium — evidence may differentiate, algorithm name will not |
| Opportunity cost | High — premature RL displaces critical measurement work |

