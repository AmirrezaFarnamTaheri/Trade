# O. Economics, capital, capacity and operating feasibility

![Illustrative lower-turnover scope. The gross-edge line is an assumption, not a forecast; the arithmetic interval requires all stated cost and capacity assumptions.](figures/economic-frontier.png)

**Artifact location.** The preserved specialist section resolves local filenames within `agents/11-economics/`.

**Central review qualification.** All budgets, capital and liquidity values are hypothetical scenarios. Required edge is not estimated attainable edge. Frozen arithmetic and independent review cannot establish owner eligibility, real execution capacity or market benefit. Annual strategy-equity accounting is separate from dated liquidity and whole-owner/business NPV. Final review status is recorded in chapter N and the claim register.

## Economics, capital, capacity and strategic alternatives

**TradingGYM Autonomous Multi-Market Investigation — Specialist 11**  
**As-of:** 8 December 2026. **Status:** complete specialist report; exact arithmetic independently challenged within the registered scope.  
**Evidence:** primary literature and official prices/terms; read-only project source; frozen deterministic hypothetical scenario experiment. **No empirical alpha, actual owner capital, real capacity, customer demand, funded readiness or financial authority is established.**

## 1. Principal conclusion

TradingGYM can have a defensible economic purpose before it has a defensible trading business. Investment intelligence, reproducible research, portfolio reconciliation, cost measurement and mandate-aware decision support can be evaluated through verified user utility. A progressively autonomous trading operation requires an additional conjunction: independently supported net advantage, sufficient available capital, executable capacity, lawful access, operational continuity and a feasible response to adverse events. The system should measure and enforce that conjunction rather than treating a profitable-looking backtest as its business model.

The independent baseline favors a shared economic control plane that compares the incremental value of a trade, strategy, market, dataset, model and unit of research effort. It does not presume that every responsibility needs a separate AI agent or a separate live trading process. The economic case for high-frequency trading remains conditional and unestablished. It requires its own access, data, execution, capital and staffing business case; a faster API loop is not sufficient. These are reasoned design conclusions consistent with the cost, scale and continuity evidence below [ECON-S01–S11].

The registered mechanism experiment exposes a common failure in simplistic projections: more capital can dilute fixed cost while exceeding capacity. In the lower-turnover illustrative scenario, a hypothetical annual gross benchmark-relative edge of 5% yields an arithmetic equity interval of approximately **$7.84m–$15.63m**. The intraday scenario has **no interval at a hypothesized 20% gross edge**: its cost minimum is approximately $24.21m, above the $14.29m assumed stressed-exit cap. The HFT scenario has no interval at 10%; its cost minimum is $900m against a $105m assumed volume cap. All of these budgets, liquidity bounds and edge values are assumptions chosen for sensitivity. They are **not capital recommendations or forecasts for the owner** [ECON-X01, `results/base_frontiers.csv`].

The most useful near-term economic deliverable is therefore a trustworthy capability-and-cost ledger plus a bounded research/intelligence product. Conditional trading research should follow instrument-specific evidence and an explicit resource budget. The maximum long-term vision remains broad: a system that allocates attention, capital and operational resources under one coherent mandate, while recognizing that some apparently attractive activities are uneconomic or infeasible.

## 2. Independence, sources and recovery

The complete brief and recommendation schema were read before investigation. `independent-baseline.md` was frozen at 17:59:23 UTC with SHA256 `2bdb7e13b7c3b39fd61556368296de559129c1abf5accb0279db47f15f8dc10c`. It used external primary evidence only. No repository, earlier report, peer finding or experiment output was consulted before freezing. The root then explicitly released read-only reconciliation. The original baseline has not been edited.

`ECON-X01` was separately registered and its assumptions, production code, exact oracle and protocol hashed before first execution. All first-run logs and results are retained. The model consumes no returns, protected evaluation data or financial account information. The ordinary numerical implementation and a separately coded exact rational oracle agree across 9,863 checks. The same specialist wrote both implementations; they are independent code paths, not an independent institution or author. The separate validation specialist subsequently reconstructed all 1,292 retained CSV rows, verified the full 756-cell frontier census and made 16,278 arithmetic/invariant comparisons without importing the author code. It found no discrepancies beyond floating rounding (maximum scaled relative difference approximately5.6×10⁻¹⁵). A second separate specialist independently reconstructed five headline cases. All587 negative frontier cells,169 arithmetic intervals and3 collateral failures agree. These are separate-author challenges within the same investigation/model family, not outside institutional audit or empirical finance validation [ECON-S28,S29].

Sources `ECON-S01`–`ECON-S12` are primary research, official vendor/exchange documentation or explicitly retained source-quality limitations. `ECON-S13`–`ECON-S27` are current project and investigation evidence, read after release and hashed. `ECON-S28`–`ECON-S29` record the independent arithmetic challenges; immutable snapshots are in `cross-review/`. The main and separate unmerged repair commits are recorded in `project-evidence-manifest.json`. Full source URLs, dates, scopes and retrieval limitations are in `sources.json`.

## 3. What “economic value” means

### Benchmarks and objectives

Market returns and value added are different. A strategy earning a positive return during a strong market may still destroy value relative to its feasible comparator. Conversely, a risk-control or liquidity service may meet its mandate without beating a fully invested risky index. Sharpe's arithmetic explains why costs and an appropriate comparator matter at the aggregate level; it does not prove that every active manager fails [ECON-S01].

The comparator should be specified before evaluation: a feasible cash alternative, asset-appropriate passive portfolio, static allocation, simple trend strategy, current execution method, existing research workflow or maintained external tool. Match risk, information, liquidity, tax treatment and service obligations as far as the question requires. A portfolio with mandatory emergency reserves should usually be compared with a similarly constrained portfolio. Charging its required reserves an unconstrained equity-market opportunity cost can misstate the user's objective.

A useful economic decision record separates four propositions:

1. The proposed activity is arithmetically capable of covering its costs under stated assumptions.
2. Evidence supports the hypothesized investment edge or non-investment utility.
3. The activity can be delivered at its assumed scale, access and quality.
4. It has the owner's actual authority and resources.

Only the first is addressed by the scenario arithmetic. A positive computed interval does not establish the other three.

### Exact conventions used here

Let total strategy equity be E, excluding a separate operating runway and setup expenditure. Let active equity A=dE and retained reserve R=(1−d)E. Gross linear-instrument notional is X=L A. For derivatives, A is equity supporting the book, not the sum of contract notionals.

Annual one-way turnover T is all executed absolute notional, including every leg, divided by average A. A full-size entry and exit use two units. Side cost c is dollars per executed dollar. Thus annual execution cost is A T c. Alternatively, a complete round-trip cost can multiply a round-trip count. Multiplying one-way turnover by a round-trip fee double counts.

Let g be annual **gross benchmark-relative edge on active equity**, before the listed strategy expenses. For clarity, one consistent interpretation is active gross return minus the feasible comparator return net of the comparator's own expenses. The benchmark definition must be stored with g. Let f be actual incremental financing/borrow/funding expense per A, and k the comparator return less the reserve return. k is a scenario differential, not a quoted current yield. The simplified pre-tax excess-dollar accounting is:

\[
\Delta=A(g-Tc-f)-Rk-F.
\]

With full annual resource cost F, the required gross edge is:

\[
g^*=Tc+f+\frac{1-d}{d}k+\frac{F}{dE}.
\]

The model does not forecast g. It asks how large g would have to be. If returns are leveraged, benchmark risk and financing must also be consistent; leverage cannot be treated as free alpha. Absolute wealth, drawdown and utility require return paths and dated cash flows that this annual mechanism study does not supply.

### Avoid double counting

A complete cost ledger needs commissions; exchange, clearing and regulatory charges; spread crossing; impact; timing; adverse selection; incomplete execution; financing and securities borrow; derivative funding; custody, transfers and settlement; research/data; infrastructure; labor and professional services. Costs charged per share, contract or order need their own conversion. Options premium, delta and underlying notional are not interchangeable denominators.

Implementation shortfall can already include spread and impact. Deduct its components or a complete shortfall measure consistently. The existing project's execution-cost code already explicitly avoids adding the observed half-spread twice [ECON-S15]. Expected inventory-risk penalties can be part of an objective but are not automatically cash expenses. Passive rebates do not show that adverse selection and remaining inventory have been paid for.

Cash opportunity cost belongs in the chosen benchmark/reserve comparison. A second generic risk-free capital charge would double count it. Actual interest on incremental borrowing is a separate expense. Posted collateral is an encumbered asset, not a recurrent expense equal to principal. Borrowed principal and collateral top-ups remain financial obligations even if a trading process stops [ECON-S27].

The experiment compares the strategy-equity perimeter E and charges the declared recurring resources to it. A whole-owner or whole-business valuation must also specify the alternative use and yield of external operating runway. If that runway W earns less than its feasible alternative by k_W, an additional W×k_W annual differential belongs in that larger comparison, once; it is not automatically a lost risky-market return. Borrowed operating working capital has its own actual interest cash flow. These outside-runway differentials are not estimated here. A full multi-year NPV would use dated setup and cash flows rather than deducting both upfront setup and its annualized amount.

Taxes remain **unmodeled**, not zero. The relevant comparison can depend on investor/entity status, instruments, lots, realization timing, loss relief, withholding and local treatment. Business sales/VAT/payroll treatment also needs actual facts. Loaded staffing and other cost inputs here are planning envelopes, not tax invoices or quotations. No jurisdiction or access conclusion follows from the user's name, timezone or venue names in source code.

## 4. Six alternative operating scopes and assumed budgets

Every amount in this section is a **hypothetical planning assumption**, expressed in nominal USD. They are not vendor quotes or claims about a necessary industry minimum. Actual choices could be smaller, larger or inappropriate. The purpose is to make the tradeoffs inspectable.

| Scenario | Scope and authority | Annual cash cost | Annual full resource cost | Setup cash | Setup plus cash runway |
|---|---|---:|---:|---:|---:|
| E0 | Research-only; local analysis | $6,000 | $42,000 | $2,000 | $8,000 for 12 months |
| E1 | Investment intelligence / decision support | $24,000 | $84,000 | $6,000 | $30,000 for 12 months |
| E2 | Lower-turnover paper and shadow research | $36,000 | $126,000 | $12,000 | $66,000 for 18 months |
| E3 | Conditional lower-turnover operation, bounded service scope | $162,000 | $222,000 | $60,000 | $303,000 for 18 months |
| E4 | Conditional intraday / 24×7 operating organization | $1,380,000 | $1,380,000 | $300,000 | $2,370,000 for 18 months |
| E5 | Conditional HFT / capital-intensive institutional organization | $3,600,000 | $3,600,000 | $1,000,000 | $8,200,000 for 24 months |

Full resource cost includes unpaid owner work: respectively 600 hours at $60, 800 at $75, 1,200 at $75 and 600 at $100 in E0–E3. E3 additionally assumes 0.75 paid FTE at a $120,000 loaded annual rate. E4 assumes eight paid FTE at $150,000; E5 twelve at $200,000. These rates are assumptions, not salary survey findings. Already-paid staff are not charged again as owner labor [ECON-X01, `assumptions.json`, `results/budgets.csv`].

| Annual nonlabor category | E0 | E1 | E2 | E3 | E4 | E5 |
|---|---:|---:|---:|---:|---:|---:|
| Data and rights | $1,200 | $7,200 | $9,600 | $12,000 | $48,000 | $240,000 |
| CPU/services | $1,200 | $2,400 | $4,800 | $6,000 | $24,000 | $120,000 |
| Storage/backup/egress | $600 | $1,200 | $2,400 | $2,400 | $12,000 | $60,000 |
| Inference/GPU | $1,200 | $2,400 | $3,600 | $3,600 | $12,000 | $60,000 |
| Monitoring/security tools | $600 | $2,400 | $3,600 | $6,000 | $18,000 | $120,000 |
| Professional services/independent validation | $1,200 | $8,400 | $12,000 | $30,000 | $42,000 | $180,000 |
| Connectivity/hardware allowance | $0 | $0 | $0 | $12,000 | $24,000 | $420,000 |
| **Total nonlabor** | **$6,000** | **$24,000** | **$36,000** | **$72,000** | **$180,000** | **$1,200,000** |

The cash runway is a separate planning reserve for recurrent cash expenses, not strategy equity and not a prediction that trading will fund operations. At $10m of strategy equity, E3's illustrative total cash resource requirement is $10.303m; equity itself is capital at risk, not an expense. Personal living expenses, actual loss buffers and taxes may add requirements and are not established here.

Setup labor is also retained. The optional levelized comparison spreads setup cash plus setup labor over an assumed three-year useful life. It is an accounting convenience, not a discounted NPV or a promised operating lifetime. The recurrent hurdle excludes setup; the levelized hurdle includes it once. Runway funds the recurrent expenses and must not be added as another annual expense. Sunk historical development is not charged to an incremental continue/stop decision, while avoidable future maintenance is.

E2 and E3 are deliberately separate. A research system that can be paused has different service obligations from a system with live orders, collateral or client reliance. A shadow study should not quietly inherit a funded operating mandate because its expense fits a spreadsheet.

## 5. What current official price anchors actually establish

The sources were checked on 8 December 2026. Final account contracts, eligibility, region, taxes and negotiated terms remain unverified. These examples are not inserted into the scenario budgets as if they were complete purchase quotes.

| Official source | Selected observed price/term | Economic implication |
|---|---|---|
| Kraken | The October 2026 support page describes July 2026 tier changes; its Tier 1 table shows spot maker 0.40%, taker 0.80%. Qualification can depend on volume or assets held. | A remembered older retail fee is unsafe. Model the account, product and time-dependent tier. At a hypothetical unchanged 0.80% each side, six equal full-capital round trips cost 9.6% before spread/impact; actual turnover may change the tier. [ECON-S04] |
| Interactive Brokers | US Pro tiered begins at $0.0035/share with $0.35 minimum; fixed $0.005/share with $1 minimum, subject to stated caps and external charges. | Tiny orders can face a high effective basis-point cost. A generic commission-free claim is not a full execution-cost or account-eligibility model. [ECON-S05] |
| CME | Effective June 2026 CME/CBOT/NYMEX/COMEX A1 basic non-display is $609/month per exchange; Category C basic is $363/month. | If both categories apply across all four exchanges, these two items alone total $46,656/year before other fees. Actual licensing classification must be confirmed. [ECON-S06,S07] |
| Nasdaq | The listed 10Gb exchange handoff is $11,000/month plus $1,100 installation. | $132,000/year for that selected connection alone does not include all data, ports, space, power, hardware, redundancy or staff. It is not a universal minimum for every access route. [ECON-S09] |
| Lambda | A selected H100 PCIe row lists $3.79/GPU-hour before applicable tax. Rates vary by instance/GPU configuration. | Multiply by GPU count, active hours and repetitions, and establish availability. A small benchmark runtime is not an operating budget. [ECON-S10] |
| AWS S3 | Pricing distinguishes stored data, requests, retrieval and transfer. | Storage capacity alone omits operational and movement costs; region, copies, retention and restore requirements matter. No exact regional price is asserted here. [ECON-S11] |

CME's licensing policy distinguishes automated trading, other internal non-display uses and distribution, and relevant categories can apply simultaneously. More agent processes need not automatically mean more licensable applications, but neither an API subscription nor displaying output proves unrestricted algorithmic, derived-data or redistribution rights. Determine classification from actual use and contract [ECON-S07].

A negative sourcing result matters: the directly opened Databento pricing page returned only JavaScript instructions, while a search extract contained an obsolete transition reference. No current numerical plan quote from it is used. Direct opens for two older author/research pages also failed; only their available primary abstracts/reprints support the limited theoretical claims made here [ECON-S01,S02,S12].

## 6. The bounded capital, turnover and capacity experiment

### Base assumptions

The three trading scenarios use linear-instrument equity/notional reporting. They do not model an options book. Different market/frequency combinations are not assumed to share the same achievable cost.

| Input | E3 lower turnover | E4 intraday/24×7 | E5 institutional HFT |
|---|---:|---:|---:|
| Active fraction d | 80% | 70% | 60% |
| Annual one-way turnover T | 12 | 500 | 10,000 |
| All-in side cost c | 8 bps | 2 bps | 0.05 bps |
| Annual execution drag on active equity T×c | 0.96% | 10.00% | 5.00% |
| Financing equivalent per active equity | 0% | 1% | 3% |
| Reserve/comparator return gap k | 2% | 2% | 2% |
| Gross notional / active equity | 1× | 2× | 5× |
| Full annual recurring resources | $222,000 | $1,380,000 | $3,600,000 |

The E5 side cost is an especially favorable hypothesis, not a demonstrated obtainable rate. At its high turnover, even a small change is material. The E3 cost is not a claim that small retail crypto orders can trade for eight basis points. Fees, spread and impact are separately visible in `assumptions.json`.

Capacity has two independent screening bounds:

\[
E_{\mathrm{volume}}=\frac{p\,ADV\,D}{dT},\qquad
E_{\mathrm{exit}}=\frac{p_{\mathrm{exit}}\,ADV_{\mathrm{stress}}\,H}{dL}.
\]

ADV is assumed eligible daily notional, D active days per year, H the stress exit window in days, and p the assumed permitted participation. Neither p nor ADV is empirical here. The bounds are dimensional constraints, **not an execution model**. Queue position, changing liquidity, nonlinear impact, signal decay, lot sizes, margin, concentration, counterparty and venue access could reduce actual capacity substantially. Research on execution costs and decreasing returns motivates these distinctions but does not estimate the coefficients for TradingGYM [ECON-S02,S03].

For a gross-edge hypothesis g, positive net variable contribution per total equity is

\[
s=d(g-Tc-f)-(1-d)k.
\]

If s≤0, no finite increase in equity can pay fixed cost. If s>0, the cost floor is E_min=F/s; it must not exceed the tighter capacity cap. Real cost functions can be size-dependent and discontinuous, requiring numerical optimization rather than this closed form.

### Required edge is not expected edge

| Scenario | At $1m equity | At $10m equity | At $100m equity | Assumed maximum equity |
|---|---:|---:|---:|---:|
| E3 | 29.21% | 4.235% | 1.7375% — exceeds capacity | $15.625m, exit bound |
| E4 | 209.00% | 31.5714% | 13.8286% — exceeds capacity | $14.2857m, exit bound |
| E5 | 609.3333% | 69.3333% | 15.3333% | $105m, volume bound |

These are annual **gross benchmark-relative returns on active equity required to cover full recurrent resources**, not total returns, estimated alpha, or required returns on the owner's entire wealth. The model preserves implausibly high hurdles as negative evidence about the assumptions; it does not invent a high-return strategy to satisfy them [ECON-X01, `results/capital_hurdles.csv`].

| Scenario / hypothetical g | Cost minimum | Capacity maximum | Result under assumptions |
|---|---:|---:|---|
| E3, 2% | $51.389m | $15.625m | Empty interval |
| E3, 5% | $7.839m | $15.625m | Arithmetic interval only |
| E4, 10% | No finite minimum | $14.286m | Variable drag already exceeds hypothesis |
| E4, 20% | $24.211m | $14.286m | Empty interval |
| E4, 30% | $10.866m | $14.286m | Arithmetic interval only |
| E5, 10% | $900m | $105m | Empty interval |
| E5, 20% | $56.25m | $105m | Arithmetic interval only |

The E5 20% case becomes infeasible when its side cost merely doubles from 0.05 to 0.10 bps: the cost minimum rises above its $105m assumed cap. An attractive-looking capital dilution story is thus sensitive even before adding impact feedback or uncertainty about g. High gross edge hypotheses are not endorsements of their plausibility.

Across the fixed sensitivity grid there are 756 frontiers: 587 have no arithmetic interval and 169 have one. These counts describe the selected grid; they are **not success probabilities** or a statistical estimate of the project's prospects. All cases remain in the CSV. There are also 360 reserve comparisons and 27 linear collateral stresses. No favorable-only selection or financial-return simulation was used.

### Reserve, collateral and cash accessibility

E5 assumes 5× gross notional per active equity. Base initial collateral, variation-margin stress and a liquidity addon use 90% of active equity. Doubling the assumed variation shock while external reserve is unavailable at the deadline creates a cash shortfall equal to 12% of total strategy equity. Tripling it fails even when half the outside reserve is immediately accessible. These are funding-liquidity failures in a linear assumed book, not estimated default probabilities or automatic proof of balance-sheet insolvency.

Three of the 27 collateral cases fail. A positive capital/edge interval therefore cannot be promoted into solvency. Dated and located liquidity matters: a reserve on another venue or in an asset that cannot be redeemed in time may be useless for a current margin call. The treasury specialist's independently qualified synthetic results reinforce this distinction, without supplying a universal reserve percentage [ECON-S27].

## 7. Staffing and continuity are part of the strategy

A single continuously staffed seat needs 168/40=4.2 nominal weekly FTE before leave, sickness, training, handovers or vacancies. Under the assumed 20% unavailable time, it needs 5.25 equivalents, rounded to six people. Annual arithmetic is slightly different because 365 days exceed 52 weeks by one day: 8,760/(2,080×0.8)=5.2644 equivalents, still six.

Two concurrent seats with an interchangeable qualified pool require 10.5 weekly equivalents, rounded to eleven. If the roles need separate qualified pools, each rounds independently: six plus six, or twelve. These are hours bounds, not a scheduling certificate. Simultaneous absences, local labor rules, skill depth and crisis workload can require more. A two-person primary/secondary pager rota is different: Google's documented eight-person example follows a 25% on-call share, not eight people continuously doing two full-time shifts [ECON-S08; ECON-X01, `results/staffing.csv`].

| Stage | Suggested responsibility pattern | Continuity condition |
|---|---|---|
| Research/intelligence | Owner researcher/developer; separate evidence reviewer; rights/accounting expertise when needed | Work can pause; no implied continuous financial service |
| Paper/shadow | Research owner, data/engineering maintainer, independent evaluator | Named responsibility for data gaps and study failures; no capital authority |
| Conditional low turnover | Named operator and trained backup, separate review/risk veto, accounting/reconciliation owner | Bounded service hours and outstanding obligations explicitly supported; E3's fractional staffing is not 24×7 coverage |
| Intraday/24×7 | In the E4 assumption, approximately six front-line qualified operators plus two engineering/research/control roles and scoped external validation | One staffed seat only; independent escalation, handover and actual leave schedule must be proven |
| HFT/institutional | Specialist execution/feed engineering, quant research, operations, risk, finance and access/licensing ownership | Session-specific staffed operation plus off-hours obligations; twelve hypothetical staff is not a certified sufficient organization |

A small project can reduce its operating envelope: fewer markets, slower decisions, fewer order types, defined monitored windows, limited exposure and an explicit safe-state plan. It cannot assume that stopping its process cancels remote orders, liquidates inventory or repays debt. Monitoring and reconciliation for existing obligations must survive a research or strategy shutdown [ECON-S25,S27].

## 8. Data, compute, complexity and research opportunity cost

The full recurring budget should be decomposed by data and rights, storage/retention, transformations and quality checks, compute, deployment, monitoring, validation and human maintenance. Public data accessibility is not unrestricted redistribution or accurate point-in-time history. News and document analysis can add review and licensing cost even if inference is inexpensive. Fixed obligations should be allocated once across sleeves; incremental order costs should remain marginal. Charging all annual overhead to every order is as misleading as omitting it from the business case.

Illustrative workload arithmetic, separate from the frozen scenario outputs, makes the scaling transparent. At an **assumed** $4/GPU-hour, 100 trials taking four GPU-hours each cost $1,600; 1,000 trials taking twelve cost $48,000; eight GPUs kept active for 8,760 hours cost $280,320. These are not quotes or recommended training programs. At an **assumed** 10,000 events/second and 200 bytes/event over 365 days, raw volume is 63.072 decimal TB before indexing, derived features, replicas or backups. Compression, active market hours and schema can radically change it. Measure the actual pipeline rather than multiplying a toy CPU timing into a commercial claim.

The current adaptive specialist explicitly limits its few-second synthetic runtimes; those timings exclude realistic environment construction, data rights, validation and service maintenance [ECON-S26]. Training cost can be smaller than establishing whether the model's decisions are meaningful.

The registered complexity arithmetic counts 560 possible cells for ten markets, seven horizons and eight strategy families. Sixteen unrestricted cooperating roles create 120 undirected pair relationships, compared with fifteen links in a tree. These are potential combinations, not actual test counts or a measured complexity law. They motivate a common contract/ledger with selective specialized modules and a bounded interaction graph, rather than automatically instantiating every combination as an autonomous trading agent [ECON-X01, `results/complexity_cells.csv`, `results/complexity_links.csv`].

Research priority should depend on the probability that a study changes an important decision, the value of that change and the cost of obtaining trustworthy evidence. Start with cheap falsifiers: exact accounting, economic cost floors, data availability, simple comparators and prospective user tasks. A dataset should renew only after a predeclared marginal contribution over the existing information set. A sophisticated learner should justify extra data, inference, retraining and review against a matched simpler controller. Negative results reduce future wasted expenditure and are useful outputs.

## 9. Valuable products without persistent trading alpha

The following are plausible directions, not established businesses. Each requires direct utility evidence.

| Product direction | Measurable non-alpha value | Strong simple comparison | Conditions that could invalidate it |
|---|---|---|---|
| Investment thesis/evidence workbench | Verified analyst time saved at equal or lower error; faster source and assumption review | Existing analyst workflow and document/spreadsheet tools | Hallucinated support, stale facts, low repeat use, rights/support cost greater than benefit |
| Portfolio/treasury decision support | Reconciled exposures, dated cash shortfall visibility, mandate adherence | Current broker reports and simple liability calendar | Incomplete accounts, unavailable liabilities, unsupported valuations or custody semantics |
| Reproducible research and validation service | Faster reruns, fewer invalid trials, preserved negative findings | Maintained backtesting platform plus explicit experiment registry | Users do not value the discipline enough to adopt or pay; integration cost dominates |
| Execution/cost diagnostics | Lower measured shortfall for comparable orders, urgency and risk; clearer unresolved obligations | Current broker/algo and simple scheduled execution | Public proxies cannot establish own execution; data/access cost exceeds benefit |
| Internal capital/research allocator | Better use of cash and scarce research budget under explicit constraints | Static budgets, no action and simple ranking | Optimizer precision hides uncertain values, duplicated cost allocation or inaccessible liquidity |

In E1, full annual resources of $84,000 require **840 verified equivalent-quality hours saved at an assumed $100/hour**. Its $24,000 cash bill requires 240 such hours. A hypothetical $100/month subscription with an assumed 20% variable delivery cost would require 88 retained paying users for full recurring cost, or 25 for cash cost, before acquisition expense, taxes and other excluded requirements. These are hurdle calculations, not observed time savings, willingness to pay, customers or revenue [ECON-X01, `results/non_alpha_benefit_hurdles.csv`].

For an owner-only tool, leisure, learning and decision confidence may have subjective value. Record that objective honestly rather than forcing it into a trading-alpha claim. For a commercial product, paid demand, retention, support burden and data redistribution terms must be tested. Do not add a user's time saving and the revenue paid for that same saving as two independent benefits. Likewise, a hypothetical avoided catastrophe is not certain revenue.

## 10. Reconciliation with TradingGYM

The main source already provides useful economic foundations. It would be inaccurate to say there are no cost controls. The inspected cost gate rejects declared round-trip opportunities that do not clear declared fees/costs. Capital arbitration ranks expected net wealth per locked capital-hour within priority. Cost profiles are dated, public-impact estimates retain explicit limitations, and capacity code refuses several unsupported states. Dual-numeraire snapshots and maker planning already accept incremental operating-cost inputs [ECON-S13–S20].

The gap is a complete, provenance-aware economic case around those pieces: annual cash/full resources, fee and financing terms by actual account and date, explicit benchmark/denominator, setup/runway, dated reserves, independently supportable capacity, uncertainty and continuity. Per-round-trip edge, per-notional edge and capital-hour scores must not be silently relabeled annual benchmark-relative returns. Capital-time ratios are useful baselines but do not encode all dated liabilities, unrepeatable opportunities or hedging utility [ECON-S23].

A proposed `EconomicCase` should reference the canonical ledger, risk envelope and authority service. It should contain owner/mandate, benchmark, return and turnover conventions, cost schedule version, forecast evidence, scoped cash/full budgets, setup/runway, reserve/collateral requirements, capacity and exit evidence, horizon and stop criteria. It proposes an economic assessment; it must not become another source of balances or permission.

The separate accepted repair receipt belongs to unmerged commit `3ffad5a...`, not main `3459570...`. It reports local verification and explicitly no funded authority, with native Windows, real browser and same-head remote CI gates unresolved. This specialist did not rerun those tests. New research prototypes are also qualified by the central independent review; arithmetic successes and tiny runtimes do not establish production safety or commercial feasibility [ECON-S21,S22]. The full source-by-source mapping is in `project-reconciliation.md`.

## 11. Roadmap, decision gates and stopping rules

### Immediate research and product steps

First specify the owner's actual objective, scope, lawful accounts, available resources, loss/liquidity limits, time commitment and tax perimeter. These facts are prerequisites to selecting a real scenario, not reasons to halt the present investigation. Preserve the existing financial boundaries while producing a small cost/benchmark registry and one reproducible non-alpha workflow.

Select a concrete user task and measure quality and time against the current workflow. In parallel, retain one narrow lower-turnover paper/shadow research question with documented fee, data and capacity uncertainty. Reserve expensive market data, multi-venue operation, broad agent teams and high-frequency infrastructure for evidence-driven expansion. Existing broker/tool services are valid alternatives to internal rebuilding.

### Explicit gates

| Gate | Acceptance evidence | Falsification or stop condition |
|---|---|---|
| Research stage | Registered question, owner-chosen time/cash budget, complete trials and reproducibility | Budget/time limit reached without decision-relevant information; leakage or unverifiable data |
| New dataset/market | Documented rights and prospective marginal value after full integration cost | No repeatable incremental utility, inaccessible account, undefined exit or rights gap |
| Intelligence product | Repeated equivalent-quality time saving or better decision outcomes; observed adoption/payment if commercial | Errors negate savings; support/licensing/acquisition costs exceed credible contribution |
| Strategy promotion | Independently supported benchmark-relative net benefit with realistic fills, costs, uncertainty and dated liquidity | Benefit disappears under plausible friction; confidence inadequate; capacity below cost minimum |
| Continuous operation | Actual named and trained coverage, independent risk/reconciliation, incident/recovery exercises | Single-person dependency, unstaffed obligation, unreconciled state or untested safe-state procedure |
| HFT frontier | Venue-specific access, latency/queue evidence, defensible fee economics, capital and independent controls | Edge depends on perfect passive fills, fee tiers not qualified, data/connection/staff burden exceeds capacity |

These proposed gates do not change existing promotion policies or authorize trades. They specify evidence that a future authorized implementation should be able to inspect. Shutdown must account for residual orders, inventory, funding, collateral and debt; “stop research” and “flat and settled” are different outcomes.

A stopping policy should avoid two errors: repeatedly abandoning valid work after noisy underperformance, and continuing indefinitely because of sunk effort. Predeclare review cadence, materiality, statistical treatment and action consequences. Research generators should not alter their own budget, evaluation data or financial authority to make a failing result appear viable.

## 12. Negative results, limits and open questions

The experiment establishes an empty capital/capacity intersection for several seemingly attractive assumed edges, high fixed-cost hurdles at small equity, and collateral shortfalls despite outside reserves. It also exposes a substantial gap between cash cost and full resources when owner labor is unpaid. These are useful mechanism results. They do not identify a real profitable or unprofitable strategy.

Material limitations are preserved: fixed costs do not rise endogenously with capital; side costs are flat within each scenario; external operating-runway yield differentials and whole-business NPV are not estimated; liquidity bounds are synthetic; future return/alpha distributions and business demand are absent; no dynamic broker-margin, convex derivative or cross-default model exists; taxes are unmodeled; staffing arithmetic is not proof of available qualified people. The oracle verifies arithmetic, not these assumptions. The scripts are offline calculators for the frozen inputs, not an adversarially hardened input-validation or financial-admission service. Sensitivity counts have no probabilistic interpretation.

Unknown owner facts include deployable capital versus living/operating reserves; legal entity and jurisdiction; permitted accounts, leverage and instruments; collateral and transfer terms; risk/wealth goals; experience and staffing; tax status; and whether the desired product serves only the owner or customers. Unknown market facts include independently supported net edge, actual executable size/latency, stressed exits and marginal data value. Unknown business facts include retention, willingness to pay, acquisition/support expense and commercial data rights.

The most ambitious realistic target is a progressively qualified financial intelligence and capital-management platform whose scope expands only when evidence and resources justify it. Its ability to stop, defer, reuse a simpler service, preserve liquidity and reject a weak opportunity is economically as valuable to the architecture as its ability to generate another strategy.

## Artifact guide

- `independent-baseline.md`, `baseline-freeze.json`: immutable independent reasoning and binding hash.
- `sources.json`, `research-notes.md`, `progress.md`, `mandate.md`: evidence, intermediate findings and recovery.
- `experiment-registration.md`, `experiment-freeze.json`, `assumptions.json`: frozen question, inputs and hashes.
- `economic_model.py`, `exact_oracle.py`, `results/`: reproducible model, exact checking, all raw tables and first-run logs.
- `project-reconciliation.md`, `project-evidence-manifest.json`: released read-only project mapping and source hashes.
- `recommendations.json`: complete 17-field recommendations with ECON identifiers.
- `negative-findings.json`, `open-questions.json`, `role-and-stage-plan.json`: machine-readable strategic constraints and next evidence.
- `cross-review/`: retained independent arithmetic receipts and their hashes.
- `illustrative-workload-arithmetic.json`: explicitly separate workload illustrations, not added financial scenarios.
- `artifact-manifest.json`: artifact hashes, sizes and status.

Source URLs and applicability are in `sources.json`; report bracket identifiers resolve there. All financial numbers derived from the scenario model resolve to the frozen inputs and output rows rather than external market-return data.
