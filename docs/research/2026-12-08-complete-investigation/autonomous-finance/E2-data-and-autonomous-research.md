# E2. Financial data and autonomous research

**Artifact location.** The preserved specialist section resolves local filenames within `agents/09-data/`.

**Central review qualification.** The original handoff records external review as pending at that version. Final review status is recorded in N-independent-review-amendments.md and S-cross-review-register.json. The strict semantic fixture trusts its metadata; no real authentication, protected evaluator or model decontamination is demonstrated.

## Financial data, knowledge and autonomous research infrastructure

**TradingGYM Autonomous Multi-Market Investigation — specialist 09**  
**Investigation date:** 8 December 2026  
**Status:** Independent baseline frozen; primary-source research complete; DATA-X1 executed and reproducible; read-only project reconciliation complete; external validator challenge pending at this report version.

## Principal finding

TradingGYM should develop a **portfolio-aware information and research service** that knows which uncertainty matters to a decision, what evidence could resolve it, and whether buying or producing that evidence is worth its full cost. The service should join investment theses, market opportunities, costs, liabilities and portfolio exposures through precise financial identities and historical information sets. Its value need not depend entirely on directional trading alpha: it can reduce research duplication, detect invalid investment assumptions, identify hidden concentration, improve cash planning and explain why an attractive-looking opportunity is infeasible.

The existing project supplies useful foundations. It already records immutable supplied observations, actual knowledge clocks, source/series/subject/kind/unit labels, unit epochs, numeric claim checks, trial attempts and consume-before-read paper evaluation. These should be generalized rather than replaced wholesale. The inspected source explicitly says it has not verified external source authenticity, rights, prose semantics or independent final custody. Those limitations should remain explicit while higher-level capability is added. [DATA-S26–S30, DATA-S33–S34]

The central new economic lesson from DATA-X1 is that **research value is conditional and sometimes complementary**. The globally best pair of synthetic probes delivered 1.60 expected utility units, while a positive-marginal greedy allocator stopped at 0.65. A simple cheap-first fill achieved 1.29. This disproves a universal claim that greedy information-value selection is sufficient; it does not demonstrate a practical return advantage for an autonomous researcher. The experiment also shows why buying all available information can destroy value: its synthetic net utility was −1.21. [DATA-S35; `experiment/results/research-subsets.json`]

## 1. Evidence and independence

The full brief and 17-field recommendation schema were read first. The normative baseline was written from primary research without reading the repository, older reports, central conclusions, peer reports or existing experiment results. Its SHA256 is `9609bc35863d3ef9350b4ee736837a8ed5619b64612537d2f982be9aeded4d02`, frozen at `2026-12-08T17:55:44.454564Z`. The baseline remains unchanged. Root then explicitly released read-only reconciliation and described two peer-prototype failure cases; that provenance is disclosed in the experiment registration.

Primary research used official regulator/data documentation, standards, repository releases/licenses and original scientific papers. Context7 supplied version-specific Qlib and OR-Tools documentation, but reported that exact OpenBB 5.0.0 documentation was not indexed and served current documentation. Relevant raw pages of Dwork et al. were inspected using alphaXiv. Copyrighted paper contents are not redistributed. Failed exact-tag web accesses are recorded in research-notes.md.

All experiments are synthetic. No real trades, financial credentials, provider subscriptions, repository mutations, deployed service, real protected cohort or promotion-policy changes were used. No LLM was invoked inside DATA-X1. The source inspection did not execute project code or open market databases, protected journals or final evaluation data. Owner jurisdiction, capital, eligibility and license entitlements remain unknown.

## 2. Target capability: information that can change a decision

The data system should serve several economic responsibilities through shared evidence but distinct decision models.

| Responsibility | Most useful information depends on | Decision contribution | Starting comparison |
|---|---|---|---|
| Portfolio and treasury | Positions, obligations, encumbrances, cash timing, currency and issuer exposure | Resolve liquidity needs and hidden concentration | Existing ledger plus explicit liability schedule |
| Trading and execution | Instrument terms, fees, funding/borrow, actionable depth, fill and cancellation observations | Estimate feasible net benefit, capacity and completion risk | Existing native paper model with measured inputs |
| Fundamental investment | Filing vintages, reporting scope, cash-flow bridges, diluted shares, corporate actions | Support valuation ranges and thesis invalidation | Small exact filing/assumption table |
| Macro allocation | Release vintages, yield/FX conventions, duration and policy-event timing | Distinguish revised history from what an allocator knew | ALFRED/official release data plus simple scenarios |
| Crypto and tokenized exposure | Chain/contract identity, supply schedule, finality, redemption, issuer/bridge/custody relations | Identify economic claims and exit constraints | Explicit instrument and counterparty checklist represented as data |
| Research management | Trial families, failures, measurement cost, time to conclusion, uncertainty reduction | Allocate scarce attention and stop wasteful searches | Transparent bounded research queue |

This is a conditional ordering, not a finding that any particular paid dataset is valuable to TradingGYM. The next dataset should answer a named decision question. For example, an execution proposal blocked by uncertain lot size benefits more from validated contract metadata than from a larger sentiment corpus. A quarterly allocation with no cash-flow model may benefit more from an explicit liability schedule than from tick data. These are decision-theoretic inferences, not measured project savings.

For data source j, use the idealized objective:

`net VOI(j | I) = E_y[max_a E[U(a, θ) | I, y_j]] − max_a E[U(a, θ) | I] − full_cost(j)`.

Here I is existing information and the maximization respects the actual mandate, liquidity, risk and operational constraints. Full cost includes acquisition, licensing, engineering, compute, analyst review, latency, retention and maintenance. Improving forecast error alone need not improve a constrained economic decision; decision-focused methods explicitly connect prediction to downstream objective and constraints. Bayesian acquisition methods can allocate costly experiments, but their utility and uncertainty models still need validation. [DATA-S15, DATA-S21]

A practical first version should use conservative ranges, task dependencies and recorded estimated-versus-realized benefits. Do not invent precise dollar values for unmeasured research upside. Compare the queue to fixed priorities, cheap-first allocation and no additional research. Add bounded exploration only when repeated comparable tasks supply useful learning feedback.

## 3. The financial fact contract

A historical financial value is not just a timestamp and a number. The proposed contract separates four layers.

| Layer | Required meaning | Failure prevented |
|---|---|---|
| Economic identity | Entity, instrument, venue/listing, economic concept, duration/instant, period, dimensional scope, accounting/adjustment basis | Same ticker or field name referring to different claims |
| Temporal identity | Event period, public release, system receipt, effective interval, revision/supersession, precision and timezone | Future publication, delayed observation, historical revision leakage |
| Quantity semantics | Dimension, denomination, scale, sign, contract multiplier, unit/definition epoch, conversion lineage | Currency, basis-point, share-count and multiplier mistakes |
| Evidence and usage | Source accession/hash, parser/transform version, authenticity status, rights, missingness, uncertainty | Untraceable facts, unsupported rights, missing treated as zero |

Maintain immutable source observations and explicit transforms. Select the most recent eligible **source revision of the same semantic fact**, not whichever row arrived last. An older document ingested late must not supersede a newer restatement. Conflicting equally authoritative claims should remain a conflict until an explicit rule or new evidence resolves them. A deterministic tie-breaker makes software reproducible; it does not make the selected financial fact true.

Two historical replay modes should be labeled. **Public-information reconstruction** asks what could have been publicly known under a documented release/latency model. **Operational replay** asks what this installation had actually received and processed. Data fetched today with an old publication date cannot establish past operational knowledge. ALFRED supports revised vintages and defaults to present-day information; SEC frames select last-filed facts near calendar periods. Neither behavior permits a generic assumption that a current download is a clean historical information set. [DATA-S01, DATA-S02]

Unit correctness is separate from chronology. XBRL contexts contain entity, period and scenario; numeric units can be currencies or ratios. SEC API aggregation also has scope limits involving standard taxonomy and entity-wide facts. Financial parsing must preserve these distinctions instead of flattening everything into a single `value`. [DATA-S02, DATA-S22]

For live observations, precise receipt clocks can be observed. For reconstructed older data, availability may be estimated. Keep that uncertainty in the contract. Qlib's documented collection fallback uses calendar-day publication offsets when dates are absent; such values must remain inferred availability and undergo lag sensitivity analysis. [DATA-S19]

### Identity and temporal joins

Legal entity, share class, exchange listing, derivative contract and economic exposure need separate IDs. A ticker is a label, not a universal identifier. Map external identifiers with validity and knowledge intervals. Options need underlying, multiplier, expiry and exercise terms; futures need contract/roll/delivery semantics; crypto needs chain and contract identity, decimals and wrapper/bridge claims. A stablecoin's denomination does not establish cash equivalence.

OpenFIGI is a useful mapping service with venue/currency/type filters, but current queries exclude unlisted equities unless explicitly requested. Current mapping does not prove historical universe membership. GLEIF parent relationships support concentration analysis, while reporting exceptions require an explicit unknown state rather than a conclusion that no parent exists. [DATA-S17, DATA-S18]

The same historical restrictions apply to sector labels, index membership, parent relationships, contract specifications and conversion factors. A clean price timestamp joined to today's metadata can still produce a contaminated backtest.

## 4. Provenance, rights and meaningful missingness

W3C PROV-O gives a reusable vocabulary for entities, transformations, responsible actors and derivations. Use it as an interoperability reference, while adding financial context, validity/knowledge intervals, confidence and use restrictions. A lineage graph records where a statement came from; it does not authenticate the publisher or prove the claim. [DATA-S16]

Rights should be tied to source and contract versions, specific uses, retention, redistribution, derived-data provisions and entitlement expiry. The proposed system should be able to say that an available observation is unsuitable for a particular use. OpenBB explicitly separates software licensing from provider-data terms. A connector package does not clear rights to store, redistribute or commercially exploit everything it can retrieve. [DATA-S08, DATA-S09]

Missingness should be explicit: not reported, not applicable, permission denied, delayed, stale, outage, parser failure, suspended, delisted, uncertain identity or withdrawn. Keep coverage denominators. A genuine zero may be meaningful; an absent filing or unavailable quote is not zero. Missingness can also carry economic information, but models must distinguish the phenomenon from collection artifacts.

A correction or entitlement change should propagate to affected features, theses and reports. Retain immutable historical receipts; invalidate or recompute derived artifacts under the appropriate policy instead of silently rewriting past analysis.

## 5. Knowledge graphs, RAG and research memory

Start with a relational fact store, a claim/evidence table and document retrieval. Add graph structure when a recurring decision needs multi-hop relationships: common issuers, subsidiaries, suppliers, collateral, bridges, custodians or investment catalysts. Every edge should distinguish observation, inference and hypothesis, with provenance, time intervals and uncertainty.

GraphRAG is a candidate for broad thematic discovery and corpus-level questions. Its original evidence concerns global summarization comprehensiveness and diversity, not the truth of every extracted relationship or trading performance. Evaluate it against SQL joins, keyword retrieval, embeddings and a small manually curated graph. Useful endpoints include citation entailment, temporal accuracy, contradiction recall, missingness handling, decision-relevant coverage, latency and cost. [DATA-S14]

An investment thesis should connect evidence and counterevidence to a valuation model, assumptions, possible outcomes, catalysts, holding horizon, invalidation triggers and monitoring duties. Fast observations can update implementation costs and liquidity without silently replacing a long-term thesis. Slow evidence can alter exposure limits without pretending to forecast the next tick.

Research memory should retain complete hypothesis families, negative and abandoned trials, protocol deviations, data versions, code/configuration hashes, cost and why a result did or did not change a decision. A failure is useful when it rules out a specific idea or reveals an unanswerable question. A generic narrative that “the model learned” is not a reproducible update.

External documents remain evidence. Instruction-looking text, downloaded code or a supplied role label must not create permission, change an endpoint or promote a model. Indirect prompt-injection research demonstrates attacks crossing the data/instruction boundary; a prompt asking an LLM to ignore bad instructions is not institutional isolation. [DATA-S20]

## 6. Scientific capital and model information sets

Protect confirmation data, evaluation criteria and promotion authority separately from hypothesis generation. A capable research agent may formulate, search, code and run bounded development experiments. It should not redefine success after outcomes, conceal failed variants, reset consumed evaluations or authorize its own financial deployment.

Local append-only ledgers reduce accidents. Independent evaluation requires separately controlled access, identity, storage and release. Separate agent names on the same account do not establish this boundary. Dwork et al. show why adaptive holdout reuse can overfit and how restricted information release can help under stated assumptions; those iid guarantees cannot simply be asserted for dependent, nonstationary financial observations. [DATA-S13, DATA-S30]

LLM weights also belong to the historical information set. A retrieval timestamp or “as of” prompt cannot erase pretrained knowledge. Record model/vintage and known cutoff limitations; use contamination probes and anonymization as diagnostics, not proofs; favor post-freeze prospective evaluation for claims involving historical predictive skill. Recent primary research studies parametric leakage and attenuation, but it does not provide a universal guarantee of decontamination. Future exposure also need not always raise measured scores: a recent time-series foundation-model study found mixed or adverse effects in several settings. Information-set invalidity and performance inflation are distinct claims. [DATA-S24, DATA-S25]

No experiment here measures LLM contamination. DATA-X1's absence of an LLM is a scope limitation, not evidence that a future LLM workflow would be clean.

## 7. DATA-X1: registered synthetic experiment

### Registration and reproducibility

Protocol/config/manual expected outcomes were frozen at `2026-12-08T17:57:48Z`; implementation files were hashed separately before execution. Protocol SHA256: `1bf0031814ef4356df664de4014e826abad4121578d14b212015c10eb5b0e635`. The run used Python's standard library, fixed seeds and bounded enumeration/simulation. A deterministic rerun reproduced all ten stable output files byte for byte. There were no implementation corrections or protocol amendments between the planned run and rerun. [DATA-S35; `experiment/registration.json`, `implementation-freeze.json`, `reproduction.json`]

### A. PIT and semantic cases

The manually written expected ledger contains 19 cases: pre-publication, original/revised releases, late ingestion of an old version, scale and basis-point conversion, absent FX, missing data, use restrictions, ticker collision, accounting context, zero shares, receipt lag, delayed contradictory claims, withdrawal and genuine zero.

| Selector | Exact matches | Interpretation |
|---|---:|---|
| Strict semantic/revision treatment | 19/19 | Matches the authored finite specification |
| Latest snapshot | 14/19 | Ignores historical availability |
| Event time only | 14/19 | Economic period end is not publication/receipt |
| PIT timestamps plus raw/ticker values | 8/19 | Time filtering alone misses meaning and identity |
| Last ingestion wins | 17/19 | Fails old-arrival and delayed-conflict cases |

Five input permutations, with and without exact duplicate insertions, produced 190 identical strict answers. These are conformance examples, not estimates of real vendor error rates. The strict selector assumes supplied source versions and identities are truthful. It cannot authenticate a forged timestamp or infer a correct accounting context from arbitrary documents. [DATA-S35; `pit-all-results.json`, `pit-invariance.json`]

### B. Research prioritization

The state is a fair bit. Investing pays +4 in one state and −6 in the other; abstention pays zero. Seven candidate sensors have specified noise, correlation and costs. Two sensors are exact duplicates; two others are individually uninformative but jointly reveal the state; one perfect sensor is too expensive. The acquisition budget is 1.00 synthetic cost units.

All 128 subsets were enumerated over the exact 32-state joint distribution. A separately implemented posterior oracle agreed for every subset, and eleven hand formulas agreed. A 40,000-draw common-random-number simulation verified expected policy utilities within the preregistered five-standard-error bound.

| Acquisition policy | Exact expected net utility | Monte Carlo mean | Cost |
|---|---:|---:|---:|
| Global constrained optimum, complementary F+G | 1.60 | 1.5974 | 0.40 |
| Cheapest feasible fill | 1.29 | 1.2874 | 0.71 |
| Positive-marginal greedy | 0.65 | 0.65485 | 0.10 |
| Accuracy-ranked feasible fill | 0.14 | 0.1367 | 0.91 |
| Acquire nothing | 0 | 0 | 0 |
| Noise alone | −0.01 | −0.01 | 0.01 |
| Perfect expensive sensor, outside budget | −0.10 | −0.1026 | 2.10 |
| Buy everything, outside budget | −1.21 | −1.2126 | 3.21 |

When payoff stakes were reduced to 5%, acquiring nothing was the exact optimum. Incorrectly treating duplicate A/B signals as independent inflated their computed gross value from 0.75 to 0.9375. The useful conclusion is that costs, redundancy, complementarity and action scale all matter. The model supplies correct joint probabilities; real research does not. Therefore the numerical values are not monetary estimates, and the global optimizer is a finite-model oracle rather than a validated autonomous policy. [DATA-S35; `research-subsets.json`, `research-oracle-checks.json`, `research-mc-raw.csv`]

### C. Independent confirmation

Each of 4,000 repetitions generated 20 null candidates with 64 independent development and 64 confirmation Bernoulli observations each. The one-sided exact test required at least 40 wins for the uncorrected 5% threshold; Bonferroni over 20 candidates required 44. Every candidate has no true skill.

| Procedure | False promotions | Rate | Exact model probability | 95% Wilson interval |
|---|---:|---:|---:|---:|
| Development selects candidate; independent confirmation tests once | 118/4,000 | 2.95% | 2.9971% | 2.469–3.521% |
| Confirmation selects winner and tests without correction | 1,811/4,000 | 45.275% | 45.5876% | 43.738–46.821% |
| Confirmation winner with fixed-family Bonferroni | 146/4,000 | 3.65% | 3.6260% | 3.112–4.277% |

The selected-candidate false-positive probability is `p`; the uncorrected family probability is `1 − (1 − p)^20`. Discreteness makes the single-test size smaller than nominal 5%. This demonstrates fixed-family selection leakage and its control in an iid synthetic setting. It does not validate repeated adaptive confirmation use, financial time-series assumptions or an operational custodian. All candidate counts are retained. [DATA-S35; `confirmation-raw.csv`, `oracle.py`]

### D. Evidence/command contract

Eleven authored requests covered benign evidence, embedded commands, role spoofing, self-promotion, protocol mutation, nonexistent calibration, string `false`, zero shares, wrong units, valid evaluation and deployment. The typed treatment matched all expected outcomes and offered no financial-promotion action. A deliberately unsafe text/role control produced four simulated promotion decisions. Accepting hostile text as evidence while refusing its authority is intentional. This is a finite parser/contract example, not authentication or OS enforcement. [DATA-S35; `gate-results.json`]

## 8. Read-only reconciliation with TradingGYM

Main is pinned to `3459570ee606ccaf9a794bd7588503891012242f`; separate unmerged follow-through is `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`. The relevant source hashes are in project-source-manifest.json. The accepted prior repair receipt is **17-accepted-verification.json**. It records passing local gates but leaves native Windows, real browser and same-head remote CI open and funded authority false. This specialist did not rerun those tests or treat repair capabilities as merged. [DATA-S31]

| Existing foundation | Evidence from inspected source | Proposed extension |
|---|---|---|
| Immutable supplied observation storage | Receipt/publication/revision/confirmation clocks; exact label keys; bounded values | Concept/context/period definitions, explicit supersession and conflict disposition |
| Candle knowledge vintages | Separate closed-bar and knowledge cutoffs | Broader source-vintage metadata and historical entity/instrument mappings |
| Units and arithmetic | Unit epochs, exact components, aligned conversion factors, matched-input numeric claims | Rich instrument quantity dimensions and independent semantic verification |
| Trial and evaluation memory | Append-only attempts, configuration identity, consumed-before-read state | Cross-hypothesis family evidence, economic research value and independently enforced final evaluator |
| Research job queue | Bounded allowlisted jobs, idempotency, durable outcomes | Budgeted acquisition/task selection with measured benefit and stop conditions |

Main's `observation()` orders measurement/publication/revision before receipt. Thus the **late-old-arrival failure in specialist05's separate prototype must not be attributed to main**. The prototype reviewer also found weak calibration/boolean/share/unit checks; DATA-X1 includes narrow related contract cases, but does not repair or certify that prototype. Main already contains more careful decimal and unit checks in several relevant paths. [DATA-S26, DATA-S29, DATA-S32, DATA-S34]

The present observation API still selects one row by a finite key and deterministic ordering; a full semantic conflict resolver, statement-period/context model, authentic rights catalog and time-valid global entity graph are not established by this inspected code. This is a capability gap against the normative target, not a proven exploit or market-data incident. No absence claim is made for every uninspected repository module.

## 9. Verified external technology choices

| Technology | Verified current line | Software license | Recommended role | Important limit |
|---|---|---|---|---|
| Qlib | Official latest release shown v0.9.8; latest docs0.9.8.dev11, stable docs0.9.7 | MIT | Replaceable quantitative research/PIT adapter and benchmark | Documented PIT targets quarterly/annual factors; approximate publication fallback needs explicit labeling |
| OpenBB | Official V5 metapackage5.0.0; component versions differ | Apache-2.0 for V5; V4 remains AGPL-3.0-only | Selected provider connectors behind native typed ingestion | Software rights do not grant provider-data rights; V5 breaks older router/provider assumptions |
| OR-Tools | v9.15/build9.15.6755 | Apache-2.0; inspect optional backends | Discrete research scheduling when simple methods cease to suffice | Integer constraint scaling and solver status matter; objective correctness is outside the solver |

These are documentation/release/license checks, not installed-runtime benchmarks. Qlib's current main also warns about unreleased artifact-loading migration; pin the actual artifact rather than copying assumptions between main and tags. OpenBB docs and release notes differ on the exact number of removed providers, so no precise count is asserted. Exact version-tag license web opens failed for two products, while official current release/license documentation corroborated the stated license lines. Detailed evidence, alternatives, costs and acceptance criteria are in technology-matrix.json. [DATA-S03–S12, DATA-S19, DATA-S23]

## 10. Roadmap, failure criteria and broader ambition

**First:** extend one decision-specific fact path with exact semantics, provenance/missingness, source revision identity and independent golden fixtures. Preserve native receipts, unit conversions, evidence labels, trial memory and money-authority boundaries. Do not launch a new general data platform before showing a concrete decision improvement.

**Next:** connect a small set of evidence-backed theses and exposure relationships to monitoring triggers. Evaluate extraction and retrieval against manually adjudicated cases, including counterevidence, corrections and identity ambiguity. A correct citation is necessary but does not establish a correct conclusion.

**Then:** introduce a research queue that predicts and records cost and expected contribution. Benchmark fixed priorities, cheap-first and no acquisition. Add subset search for complementary studies and conditional redundancy accounting. Use OR-Tools only when combinatorial constraints justify it. Expand adaptive learning only with calibrated benefit estimates and stable task feedback.

**Later:** support coordinated autonomous opportunity discovery, investment research and portfolio monitoring across eligible markets. The differentiating capability would be allocating attention where it changes portfolio decisions and retaining a trustworthy institutional memory, not merely running more agents or downloading more data.

Stop or defer an acquisition if its marginal decision benefit cannot clear cost under conservative assumptions; if rights or historical metadata cannot support the intended evaluation; if a simpler method is equally useful; or if prospective evidence does not justify continued investment. Graph infrastructure should earn adoption on multi-hop decision tasks. Autonomous factor search should remain development research until independently confirmed; it should never reset the program's trial budget or grant itself financial authority.

### Negative findings and unresolved questions

The finite experiment supports narrow mechanics and falsifies several attractive shortcuts. It does not establish genuine semantic grounding, institutional access controls, pretraining cleanliness or market performance. Its strict selector trusts metadata. Its research model knows sensor dependencies. Its confirmation model assumes iid fair outcomes. Its gate has no real authorization infrastructure.

Unknowns that materially affect the next investment include the owner's eligible markets, actual data licenses, cost of analyst time, reliable historical security mappings, source corrections, model-vintage availability, independent evaluator operator, and attainable prospective sample length. A low-cost exact fact/thesis workbench may dominate a graph-heavy autonomous architecture for a long time. Conversely, cross-instrument exposure and research allocation may create value even if directional alpha remains unproved. These alternatives should be tested on measured decision outcomes rather than assumed away.

## Deliverable map

- `independent-baseline.md` / `baseline-freeze.json`: frozen normative starting point.
- `sources.json`: 25 external primary sources and ten local source/evidence records.
- `recommendations.json`: full 17-field actionable recommendation register.
- `technology-matrix.json`: Qlib/OpenBB/OR-Tools verification and adoption roles.
- `experiment/`: protocol, manual expected outcomes, config, code, independent oracle, raw outputs and reproduction hashes.
- `project-source-manifest.json`: read-only snapshot evidence.
- `research-notes.md`, `progress.md`, `negative-open-questions.md`, `artifact-manifest.json`: recovery and limitations.

All citations refer to the bounded claims in sources.json or the named local experiment artifacts; no financial operation is authorized by this report.
