# Final staged review: DATA-X1 and ECON-X01

**Status:** independent review completed with limitations. Initial handoff artifacts remain unchanged under `handoff-snapshots/initial`. The review added no random draws, fitted candidates, protected confirmation use, financial actions or project changes.

Both studies' central finite calculations are supported. Their own reports already distinguish fixture correctness from real grounding and assumed economic viability from observed edge. The new review supplies separate-author calculations rather than treating an author's second implementation as independent review. The separate authors nevertheless share the same model family, tools and workspace; this is not institutional isolation or externally escrowed confirmation.

## Data: exact utility, confirmation and semantic scope

`review_data.py` reconstructs each sensor observation likelihood directly. A/B are one duplicated signal; C is conditionally independent given the state; F/G obey the declared XOR relation; E reveals the state. This expression does not import the author's runner, latent-state enumeration or mathematical oracle. Every exact gross utility, cost, net utility, feasible-subset flag and reachable action agrees across all **128 subsets**. The optimal feasible pair F/G yields **8/5 = 1.60** expected net utility units, while positive-marginal greedy stops at B and **13/20 = 0.65**. At the registered 5% payoff scale, no acquisition remains optimal. Treating duplicate A/B as independent gives **15/16 = 0.9375** gross utility instead of the true **3/4 = 0.75**. These are exact consequences of the supplied joint law. They do not measure real research value or show that an agent can discover the dependencies. [VAL-CR29]

All **320,000 existing policy utilities** were independently reconstructed on the **40,000 retained common latent draws**, with zero numeric discrepancy. The eight policies share those draws; they do not supply 320,000 independent samples. The 128 enumerated choices are alternatives, not additional observations. The five-standard-error checks are implementation consistency checks, not simultaneous statistical coverage. [VAL-CR29]

For confirmation, an independent exact binomial recurrence establishes the thresholds **40 of 64** for the single 5% test and **44 of 64** for the 20-candidate Bonferroni threshold. The reviewer reconstructs selections and every promotion flag from **4,000 retained repetitions**, each with 20 development counts and 20 confirmation counts. The counts agree:

| Rule | Retained false promotions | Observed rate | Exact rate under the declared null |
|---|---:|---:|---:|
| Select on development, test once on independent confirmation | 118 / 4,000 | 2.95% | 2.997059% |
| Select and test the best confirmation outcome, uncorrected | 1,811 / 4,000 | 45.275% | 45.587586% |
| Select best confirmation outcome, correct the fixed family | 146 / 4,000 | 3.65% | 3.625999% |

The single-test size is below 5% because the binomial distribution is discrete. Independence gives the uncorrected family probability (1-(1-p)^{20}). The corrected fixed-family example does not validate repeated adaptive reuse, correlated financial returns, optional changes to endpoints, independently controlled custody or an absence of pretraining knowledge. No real protected dataset was used. [VAL-CR30]

The strict selector agrees with all **19 frozen manual cases**. The reviewer additionally checks reversal plus exact duplication for every query. This supports the authored distinctions among publication versus receipt, newer revision versus late old ingestion, equal-revision conflict, missingness, unit conversion, context and rights labels. It does not authenticate any label. [VAL-CR27]

A separate post-inspection boundary witness appends an explicitly unverified record from an unregistered other source, gives it revision ordinal 99 and value 999, and leaves the original issuer's revision 2/value 80 intact. The selector returns the other source's 999. This is **outside the trusted single-source fixture contract**, so it is a scope limitation rather than an original-case failure. Source revision numbers must be compared within a verified source/semantic supersession chain; a larger number alone supplies no authority. The witness concerns the research selector, not main-repository behavior. [VAL-CR28]

The **11 finite gate cases** also agree. The inspected gate admits evidence or a constrained evaluation request; it exposes no financial action. Its output field `financial_promotion=False` is assigned by the runner, and no deployment actuator or principal authentication is tested. The field named `protocol_digest` equals the configuration-file digest; registration separately hashes protocol and implementation. These facts support the bounded contract example, not a general prompt-injection defense or institutional authorization system. [VAL-CR31]

The review records **425,182 arithmetic/conformance comparisons**, zero mismatches, and a separately labelled scope witness. This count describes software comparisons, not evidence sample size. Exact paths, hashes and procedures are in the ledger and `review-results/data.json`.

## Economics: dollar flows, cost floors and resource limits

`review_economics.py` imports neither author implementation. Its exact rational reconstruction starts from complete dollar flows: active equity earns comparator return plus the hypothesized gross edge; retained reserve earns comparator return minus the assumed reserve gap; execution, actual financing and fixed resource expenses are subtracted; the comparator return on total strategy equity is then removed. The comparator cancels algebraically. This independently checks the annual benchmark-relative accounting rather than calling the author's surplus formula. [VAL-CR32]

All **1,292 retained CSV rows** were checked, including the complete registered grid of **756 sensitivity frontiers**, 360 reserve comparisons, 27 collateral cases, 32 staffing cases, benefit hurdles and topology counts. The review found no discrepancy beyond float serialization: the largest relative difference, scaled by the maximum of one and reference magnitude, was **5.56 × 10⁻¹⁵**. The largest absolute difference was approximately **0.00000835 USD** on a much larger threshold. The **16,278 comparisons** are arithmetic/invariant checks, not empirical observations. [VAL-CR32–35]

The bookkeeping distinctions are coherent within the declared assumptions:

- Annual one-way turnover counts every executed side. Twelve one-way units at 20 bps equal six round trips at 40 bps, both 2.4% of active equity. Multiplying one-way turnover by the round-trip cost would double this expense. Gross-notional leverage is already reflected where defined; it must not be multiplied into the declared equity-normalized turnover again.
- Owner labor is included in full resource cost and excluded from cash expense. At the cash hurdle, full-resource excess is negative by the value of unpaid owner work. At the full-resource hurdle, cash surplus covers that work's opportunity cost; no actual owner wage payment is presumed.
- Strategy equity includes its financial reserve and explicitly excludes separate setup expenditure and operating runway. Runway funds future recurring expense; it is not another annual expense. Levelized setup is optional straight-line accounting over the assumed three-year life, not discounted valuation.
- Gross edge is an annual **benchmark-relative return on active equity**, before the listed strategy expenses. It is not absolute return, return on the owner's entire wealth, empirical alpha or an expected profit. Taxes are unmodeled, not zero. The external runway's own carry/opportunity cost, personal expenses and loss buffers are not comprehensively modeled.

[VAL-CR32]

Independent dollar-flow checks reproduce the cost/capacity intersection. For a positive unit surplus, the recurring full-cost floor must fit below both the annual-volume and stressed-exit notional caps. At the exact minimum, reconstructed excess dollars equal zero; immediately below it they are negative. A nonpositive variable surplus cannot be rescued by more capital. The full fixed grid retains **587 empty intervals** and **169 arithmetic intervals**: 108, 24 and 37 in E3, E4 and E5 respectively. Those fractions are properties of a chosen assumption grid, not success probabilities. [VAL-CR33]

The principal examples remain supported. E3's assumed 5% gross edge gives a roughly **$7.84m–$15.625m** interval. E4 at 20% has a roughly **$24.21m** cost floor above its **$14.29m** cap. E5 at 10% has a **$900m** floor above its **$105m** cap. A sharper boundary witness uses E5 at that $105m cap and an assumed 20% gross edge: base side cost leaves **$3.12m** annual excess over the declared benchmark and full recurring resources; doubling side cost changes that to **−$30,000**, eliminating the interval. These are hypothetical accounting outcomes, not proposed capital commitments. [VAL-CR33]

All three registered collateral failures agree independently. In E5, doubling the variation shock with no immediately accessible outside reserve leaves a shortfall of **12% of initial strategy equity**; tripling it leaves **30%** with no outside reserve and **10%** when half the outside reserve is accessible. Posted initial collateral, variation funding and the addon consume the declared resources once. Collateral principal is not charged again as recurring operating expense. [VAL-CR34]

That screen assumes the declared active-equity funding is liquid for those purposes and examines a specified deadline. It does not reconstruct actual asset locations, variation-margin feedback, legal netting, debt, settlement or broker terms. It is also separate from the cost/capacity interval. Neither a positive interval nor a passing prefunding screen proves dynamic solvency. This matches the economic author's expressed scope. [VAL-CR34]

The staffing calculations preserve the difference between pooled and separate qualified roles. At 20% unavailable time, one continuously staffed seat requires 5.25 weekly equivalents, rounded to six people; two interchangeable seats need eleven after pooled rounding, while two separately staffed roles need twelve. Annual arithmetic is slightly higher because 365 days exceed 52 weeks by one day. These are hours bounds, not a schedule, skill audit or proof of coverage. Benefit rows similarly calculate required saved hours or retained customers; they do not observe either. [VAL-CR35]

## Revised disposition and remaining unknowns

The earlier staged placeholder VAL-CR27 is replaced by a specific data-conformance record and linked records VAL-CR28–35. Its original content remains in the initial handoff ledger and the stage-four amendment receipt. The final ledger has **35 records: 21 supported, ten narrowed, four failed broad generalizations, and no studies awaiting delivery**. Every record still has `financial_readiness_established=false`.

No new failure invalidates the studies' original finite arithmetic. The new source-authority witness narrows generalized reuse. Actual authentic historical facts, learned research utility, arbitrary adaptive confirmation validity, empirical edge, executable capacity, owner resources, tax treatment, reliable staffing, institutional isolation and financial authority remain unestablished. They are open substantive questions, not pending review paperwork.
