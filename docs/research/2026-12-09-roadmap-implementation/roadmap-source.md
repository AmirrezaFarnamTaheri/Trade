**Decision and implementation roadmap · 9 December 2026**
Evidence cutoff: uploaded investigation of 8 December 2026 and PR #114 remote snapshot observed in this session. This Page is a living coordination document, not a financial authorization, source-code change, or claim of profitable trading. All statuses must be updated from evidence, not inferred from a finished research report.

## Executive summary

The most important immediate action is to **repair and qualify PR #114 before merging**, then establish a clean, reproducible master baseline and implement one narrow, end-to-end financial-intelligence workflow. The investigation's broad target is a progressively autonomous research, portfolio and treasury platform with a small deterministic financial authority kernel and independent evaluation. Do not start a universal RL trading agent, rewrite the repository, multiply services, or broaden financial authority before the underlying evidence supports the decision.

The five-source research packet contains 133 recommendation records, 28 target capability gaps, 13 studies, 80 claim reviews, 349 source/evidence records (304 external, 45 local; 252 distinct normalized external URLs), 15 external technology rows, 14 innovations, 12 roadmap gates, 6 alternative futures and 16 rejected ideas. The 80 scoped reviews comprise 42 supported, 20 narrowed, 16 failed and 2 unresolved. Most experiments are synthetic; their conclusions apply only within their modeled scope. A separate prior ledger has 157 overlapping records (48 scoped closures, 109 conditional/open); not 157 distinct bugs. No real alpha, lawful account access, installed production readiness, or financial mandate is established. [1–5]

New observation changes the earlier publication status: PR #114 is now OPEN, mergeable, not merged, with three commits, 988 files, 923,386 additions and 1,284 deletions. Its remote Validate workflow FAILED. Do not confuse publication, mergeability, local receipts, independent acceptance, deployment or trading authority. [6–7]

## 1. Evidence policy and baseline reconciliation

| Label | Meaning | Required treatment |
|---|---|---|
| V-remote | Directly observed GitHub metadata, job outcome or log at exact head | Retain link, SHA, job ID and date; recheck after any head change |
| V-source | Verified in prior inspected source at a pinned commit, or directly in this source packet | Do not assume still true on head or installed host |
| V-mechanism | Reproduced arithmetic, finite simulation, counterexample or scoped source probe | No extrapolation to real markets, unrestricted safety or operating readiness |
| H | Hypothesis, inferred overlap, potential improvement or product opportunity | Define discriminating experiment and disconfirming outcome |
| R | Recommendation and proposed acceptance criterion | Not an implemented result |
| U | Unknown/unobserved/blocked | Assign evidence owner, next proof and decision blocked |

Source states: original master examined at `3459570ee606ccaf9a794bd7588503891012242f`; prior repair `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`; PR head `8f66cfeb0b6f6840718a6f274c2640f9177a9714` targeting master; installed host, actual venue capability and mandate **UNOBSERVED**. Prior accepted local default 3,098 pass / 29 skip / 35 subtests; native 3,116 pass / 11 Windows-only skips / 35 subtests; 55-case targeted post-commit rerun on each lane. These are historical receipts, not today's CI. No operational authority is expanded. Existing **8 February 2027 UTC** checkpoint and protected cohort protocol remain unchanged. [2–4,6]

## 2. P0: PR #114 integration gate — immediate execution queue

[PR #114](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114) · [Validate run 48171732937](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48171732937). Status observed: open, mergeable, not merged. Graphify gave confidence 5/5 but stopped early, inspected only 65/92 identified source files and did not review 895 non-source files; CodeRabbit skipped automatic review (manual trigger offered); Qodo paused due to inactive subscription. These are not completed independent reviews. [6]

| Task | Actual evidence and next action | Exit evidence | Initial status |
|---|---|---|---|
| INT-01 Security/publication | [Secret and dependency job](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48171732937/job/147851168726) failed Gitleaks history scan; generic-api-key findings include architecture file-disposition CSV; repeated PR-comment permission warnings. Classify each redacted finding and affected commit, review nested archives and rights; genuine secret: revoke/rotate and approved history remediation; documented false positive: narrowly scoped exception with rationale. | Complete reviewed redacted SARIF disposition, no real leaked credentials, fresh history scan PASS; no blanket path suppression | Blocked: security |
| INT-02 Tracked/ignored artifacts | [Python](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48171732937/job/147851169150) 3,097 pass, 1 fail, 29 skip, 35 subtests; [Rust kernel](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48171732937/job/147851169398) 3,104 pass, 1 fail, 14 skip, 35 subtests. Both fail test_no_tracked_file_is_also_ignored at agents/10-validation/working-copies/data/protocol.md. Enumerate all tracked-but-ignored files with git ls-files -ci --exclude-standard; move/rename preserved publication artifacts or use narrowly justified gitignore rule; do not weaken safety test. | No tracked ignored file, artifact manifests reconciled and original evidence retained; both lanes green | Blocked: CI |
| INT-03 Windows DPAPI / owner DACL | [Windows job](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48171732937/job/147851169124) 3 failed / 16 passed in test_secret_store.py: round trip, purpose-bound migration, single-user DACL/foreign owner refusal. Reproduce current token SID vs default owner SID, inspect created owner and protected DACL, correct fixture or production owner creation as appropriate. Do not bypass foreign-owner or ACL guards. | Three failing tests and complete Windows launcher/vault/worker/browser job pass; foreign-owner refusal and purpose binding remain verified | Blocked: CI |
| INT-04 Review code + evidence separately | Three commits include two repair/verification commits and a report-publication commit. Review remaining source changes by high-risk owner; separately review 895 skipped non-source artifacts for sensitive data, licensing, manifests, archive safety and repo growth. Prefer separate code/publication PRs only if genuinely needed; preserve original commits/manifest and get owner approval before history rewriting. | Reviewed diff at exact final SHA, critical findings closed or explicit approved rationale, no undocumented tests weakened | Not started |
| INT-05 Final CI and merge | Rust Linux/Windows, critical mutation cohort, SBOM, Linux encrypt and independent Windows decrypt jobs passed; disposable Windows SCM and extended weekly mutation skipped. Rerun failed jobs after fixes and full required workflow at final SHA; review merge diff, required branch protections, security and rights. | Required checks green on final head, reviewers approve, separate actual merge receipt and post-merge master CI; skipped gates recorded, never silently passed | Blocked by INT-01–04 |
| INT-06 Post-merge baseline | Freeze exact master SHA, build/dependency hashes, source map, evidence IDs, test receipts, redacted scan and risk dispositions; compare prior 157 records and 133 recommendations to actual merged diff. | Every claimed closure tied to code/tests and scope; any incomplete prior verification remains OPEN; source vs host separation | Blocked by INT-05 |

**Merge decision:** no merge or release authorization from this Page. No new research engine or funded operation is required to close these CI failures. Keep all existing tests and original failure receipts; do not broaden permissions. Treat GitHub Actions comments-permission issue separately from the security finding itself.

## 3. Roadmap priorities and gate rules

Proposed ordinal rating, not a measured project forecast: impact (I), feasibility (F), implementation/financial risk (R) each High/Medium/Low; maturity M0 hypothesis, M1 design/finite mechanisms, M2 source or tested scoped implementation, M3 prospective workflow evidence, M4 qualified installed/authorized scope. Maturity is the evidence level for the relevant work, not one project-wide score. P0 blocks acceptance/safety or another gate; P1 unlocks a high-value reversible vertical; P2 conditional challenger/integration; P3 deferred until external facts or evidence justify it. Sequence dependency-first, not by a fabricated additive score. Effort bands small/medium/large are planning estimates, no dates or staffing promised.

| ID | Priority / I-F-R / maturity | Deliverable | Dependencies / status |
|---|---|---|---|
| W01 | P0 H-H-H M2 | PR and publication gate; clean canonical master baseline | INT-01–06; blocked |
| W02 | P0 H-M-H M2 | Financial core ownership and contract consolidation | W01; reverify prior repairs |
| W03 | P0 H-M-H M1–2 | Evidence/data semantics and scientific evaluation isolation | W01; rights unknown |
| W04 | P0 H-H-M M0 | Owner problem, mandate/rights, cost and first vertical decision | Can run in parallel now; owner facts pending |
| W05 | P1 H-M-M M1 | Investment-thesis OR liability/liquidity read-only vertical | W03,W04; proposed |
| W06 | P1 H-M-H M1–2 | One full paper execution and accounting lifecycle | W02,W03,W05; proposed |
| W07 | P1 H-M-H M1–2 | Dated treasury, portfolio and cross-horizon arbitration | W02,W05,W06; proposed |
| W08 | P1 H-M-H M1–2 | Protected prospective evaluation, checkpoint contract and cost/capacity | W03,W05,W06; protected samples unavailable |
| W09 | P2 M-M-M M1 | Isolated adaptive/RL, bandit and forecast-control challengers | W03,W05; no funded coupling |
| W10 | P2 M-M-M M0–1 | External integrations, innovation and differentiated product experiments | W04,W05 and relevant conformance; conditional |
| W11 | P0 H-L-H U | Native host, venue, operator, security and continuity qualification | W01,W06,W08; external evidence blocked |
| W12 | P3 H-L-H U | Scope-specific bounded authority and expansion | W04,W07,W08,W11 + independent authorization; deferred |

Parallel start: W04 owner/workflow discovery and redacted evidence register reconciliation can proceed while W01 is fixed. W02/W03 characterization tests can be designed, but merge new changes only against the clean baseline. W09/W10 isolated research can be scoped after a named decision question, without consuming protected cohorts. W12 is a separate decision, not an inevitable milestone.

## 4. Architectural weaknesses and overlap register

The original architecture audit found an inward domain boundary, transactional journal and protected Rust custody split worth preserving. Six nontrivial Python import SCCs in the historical scan and dynamic dispatch caveats make ownership clarification preferable to a rewrite. Prior source findings included synthetic Desk projections without explicit provenance, capability catalogue drift, reverse facade dependency risk, Persian result localization, stale documentation navigation/provenance, and asynchronous venue comparisons. These were scoped to the prior source and may already have local repairs; recheck each on the merged SHA. [8]

| Prior overlap | Recommended canonical responsibility and migration | Acceptance / risk |
|---|---|---|
| OV-01 Python money/quanta vs Rust exec-core/kernel bridge | Keep independent exact Rust financial kernel and Python oracle where identities differ. Share versioned contracts/fixtures, not privileged runtime. | Independent rational oracle, rounding/fee/quantity parity, no Python dependency in protected native executor |
| OV-02 paper_ledger, portfolio_engine, reference_audit/v2, promoted_portfolio, forward helpers | WorkflowOMS/FinancialStore for new durable account effects; frozen SelfFinancingLedger stays historical reference. | Per-commodity conservation, versioned lineage and frozen artifact hashes unchanged |
| OV-03 PaperTicketLedger vs WorkflowOMS | Active canonical workflow is WorkflowOMS; legacy ticket library may have external users. | Inventory dynamic/CLI/external callers and historical replay; no deletion until proven safe; idempotency/late fills unchanged |
| OV-04 registry, strategy/controller APIs, MetaAllocator, Desk | Distinct responsibilities; derive capabilities from real enums/contracts and observed integration. | Every advertised mode instantiates; UNKNOWN for absent evidence; no giant strategy superinterface |
| OV-05 performance.py vs quant_v3_gates DSR | Quant-approved canonical statistics owner; deprecate only duplicate DSR after preserving past research IDs. | Independent DSR, across-trial variance, power, undefined and zero-Sharpe examples; preserve unrelated active v3 helpers |
| OV-06 Wallex/Nobitex collectors, public feeds and recorder | Share quality, clock, denomination and provenance leaf contracts; venue-specific parsing/reconnection remains separate. | Stale/out-of-order/no-size fixtures, quote age and per-venue parity |
| OV-07 atomic_text.py, snapshot_io.py, forward/io_utils.py | Canonical atomic-write primitive; serializer wrapper for JSON. | Unique staging, concurrent writes, replace failure preserves old bytes; version forward source identity |
| OV-08 reproducibility.py vs semantic_engine_digest | Common source-closure primitive; separate manifest schemas and frozen legacy versions. | Every influential source/config/lock changes ID or refuses; irrelevant UI changes need not |
| OV-09 research_actions ↔ action handlers ↔ CLI | Move stable helper functions to leaf common module; dispatcher owns dispatch; one catalog. | Directed imports, action allowlist, worker idempotency and characterization tests |
| OV-10 operator UI vs offline research dashboard | Separate products, common evidence truthfulness and metadata vocabulary. | EN/FA labels, observed vs modeled vs stale/unknown, snapshot IDs and browser accessibility |
| OV-11 legacy services, frozen shims | Mark compatibility/frozen vs active; verify external callers and retained reproducer before removal. | Import guard, deprecation/recovery tag, documented removal criterion, rollback |
| OV-12 Windows scripts/backups/native deployment | Privilege/platform isolation is deliberate; unify documentation and artifact manifests only. | Native SCM, credential and restore drills on disposable authorized host |

Additional debt hypotheses to verify, not declare as defects: parallel research-specific cost/quality implementations, duplicated UI/source status declarations, overly broad helper modules, historical artifact packaging and unbound runtime configuration. Build an inventory of code, docs, dynamic call sites, CLI entrypoints, plugin/API consumers, test fixtures and frozen research identities. Classification: canonical / intentional oracle / venue specialization / compatibility / historical / true duplicate / unknown. Never remove by age, line count or static non-discovery alone. [8–9]

## 5. Target design and workstream acceptance

Recommended architecture: modular monolith for transactional financial state and typed contracts; separate untrusted research processes and external adapters; independent evaluation and promotion identities. Evidence plane → immutable thesis/proposal → strategic/tactical arbitration → deterministic admission + reservation → exact execution permit → venue facts → journal/reconciliation → independent monitoring and review. Separate real owners/accounts/custodians; no invented cross-account transfer. Preserve all eight clocks (observation, lookback, forecast, decision, execution, holding, settlement, rebalance). Strategic controls set objectives; tactical overlays propose within the envelope; execution does not alter investment intent.

### W02 — Deterministic financial core and consolidation (P0)

Source mapping: CAP-01–03,08,13–15,18,21,24–26; ARCH-01–05,07,10; PORT-01–06,10; RISK-01,04–08,12; VAL-02,08; audit OV-01–12, R01–R28 as relevant. Deliver canonical contracts for ownership, mandate, legal claim, immutable economic events, proposal, reservation, scoped permit, order lifecycle and reconciliation. Preserve exact cash/commodity arithmetic, CAS leases, unknown-order holds, source lineage, protected native boundary. Re-evaluate repaired paths for CashBook refusal atomicity, exact caps, dimensional NAV, shared treasury resource budgeting, event identity, installed update binding and fencing clock. Establish ADRs and migration sequence with compatibility adapters; no service extraction without measured isolation/throughput need.

**Acceptance:** zero unhandled invariant failures on independent unit/property/state-machine tests: malformed nonfinite/negative/foreign/overlimit events rejected before ordinary mutation; actual external breach facts recorded and quarantined; no duplicate reserve/commit; idempotent retry; partial/late fills, cancel UNKNOWN holds, complete crash/restart replay of unresolved reservations and actual settlement. Reconcile balances, lots and attributable economic outcomes with a separate exact oracle; maintain old artifact hashes and historical replay. Check dependency graph, actual consumers, public contracts, performance and both Python/native CI. Stop or roll back if conservation, authority or scientific identity changes without explicit version and approval.

### W03 — Data semantics, evidence and independent evaluation (P0)

CAP-04,05,07,09,10,23; DATA-01–08; INV-01–03; MKT-08; VAL-01,03,04,06–07. Build on existing ResearchProtocol observations and TrialLedger; do not create a second source of truth. Implement time-valid entity/claim/venue IDs, reporting period/taxonomy/context, units/scale/currency, effective/publication/receipt/knowledge times, semantic restatement graph, revisions, conflict quarantine, missingness and rights per source/usage. Separate public-information reconstruction from what installation knew; record model pretraining/knowledge contamination. Build primary-source parsers, versioned evidence, provenance for every material number and source document. Preserve negative trial records and access separation for generator/evaluator/promotion; documents are evidence not commands.

**Acceptance:** preregister independent gold cases for late-arriving old facts vs newer eligible restatement, contradictory authoritative sources, future leakage, currency/units/context, delistings, partial bars, corporate actions and source/model rights. Material failures fail closed. Model/evaluator access tests prove no protected confirmation read/write or self-promotion; full family trial ledger and frozen artifact/config hashes. Obtain actual permission for the pilot, verify real source samples and record actual entitlements; no rights inferred from public availability.

### W04 — Problem discovery, product scope and economics (P0, parallel)

CAP-01,27,28; ECON-01–10; STRAT-08,09,12,14; Q-A–F; P-01. Prepare two comparable task cards: evidence-backed investment thesis monitoring vs liability/accessibility planning; consider research-evaluation workbench and execution diagnostics if real recurring tasks justify them. Define intended user, actual baseline workflow, observed error/time/cost, target objective and benchmark, budget cap, stop date, task materials, and data rights. Owner facts remain unknown; use scenarios only until supplied. Separate setup, operating runway, deployable equity, reserve, labor, data/compute and capacity. Identify legal entity/account/jurisdiction and compliance advice for any personalization or execution.

**Acceptance:** predeclared task quality/time/error and full-cost metrics; enough permitted actual tasks to compare baseline and challenger with uncertainty and independent review. Owner approves a concrete scope and budget; no fabricated market demand. Stop if utility doesn't justify maintenance and rights/cost, or select Q-A/B/F as valid endpoints without funded alpha. No calendar promotion.

### W05 — One read-only vertical: thesis or liquidity (P1)

CAP-02,04–08,11,12,19,20,26; INV-01–12; PORT-08,12; RISK-02–03,10–11; STRAT-01–03,09. Select one permitted asset/claim family and one user problem after W04. Thesis candidate: primary documents → timestamped facts → reconciled statements → holder-rights/valuation → scenarios/invalidation → portfolio consequence → human review. Keep ThesisForecast event/barrier model and ThesisLot attribution distinct from new document-backed InvestmentThesis. Separate market mark, account NAV and intrinsic estimate. Liquidity candidate: due-date, currency, location and access-aware cash/collateral/liability ladder vs static reserve baseline; stress constrained transfer/financing/redemption. Start with simple DCF or asset-specific cash-flow/curve models and transparent reserve plan. A watchlist, abstain or ask for evidence is valid.

**Acceptance:** one end-to-end reproducible paper/read-only case set, every material numeric and rights claim source-linked; independent cashflow/valuation oracle and dimensional checks; reject nonexistent calibration, string boolean, zero share base, wrong unit/currency, NaN, stale/conflicted/invalidated evidence, unsupported holder claims. No funded order or self-promotion; reviewers reproduce results and prospective task-quality/time improvements vs simple maintained workflow; record cost and disagreement. Never count issuer revenue as holder cash flow.

### W06 — Full paper lifecycle and execution realism (P1)

CAP-14–18,21,25; EXE-01–10; TIME-06,08–10; MKT-01–04,07; VAL-02; P-05. One explicit market/account simulator scope with intent→admission→reservation→order/fill→settlement→reconciliation→attribution. Instrument and venue contract includes fees/fee currency, funding, contract multiplier, rounding, rejects, partial and late fills, cancel/unknown delivery, market session and settlement. Model fill uncertainty from available information; public L2 cannot identify every queue fill. Compare no-action/static allocation, immediate/scheduled/TWAP and simple passive controls at same feasible completion/urgency. Use permitted real observational fill/cost/depth data where available; otherwise clearly synthetic or unsupported.

**Acceptance:** pinned conformance suite for exact units, balances, fees, unsupported states, lost/duplicate/reordered events, terminal cancel acknowledgement followed by delayed fill, unmatched legs, restart and reconciliation; independently measured or honest interval/bounds on costs and capacity; no invented exits, no automatic order retransmit from replay. Maintain ledger as truth, simulator as estimate, adapter as bounded interpreter. No live venue orders in this workstream.

### W07 — Portfolio, treasury, multi-horizon capital and risk (P1)

CAP-01,08,11–15,19–20,26–27; PORT-01–12; TIME-01–08; RISK-01–07,09–11; MKT-04,06–07; VAL-08,09; STRAT-03–05,13. Single economic journal per real authority domain, with attributed sleeves and non-transferable resources. Protect liability reserves and purposeful hedges. Add explicit held asset → maturity/receivable → settlement transitions; separate cash, NAV, gross debt, collateral and accessible liquidity; model currency and custody/dependency graph. Evaluate fixed sleeves, priority ranking, transparent risk budget/no-trade, LP/QP/MPC or robust scenarios at same forecasts and cost. Learned allocation only a later constrained challenger. Normalize eight clocks; cross-horizon netting only compatible owners/accounts/rights; preserve attribution.

**Acceptance:** adversarial dated-liability and stress scenarios, negative reservations, incompatible owners and protected hedge tests use actual input-dependent branches; gross/net exposure reconciles; held/receivable states and uncertain settlement produce correct dated cash. Require feasible constraints in all declared supported stress cases or typed shortfall/rejection; mark residual debt and no-exit state. Independently recompute factorial attribution, marginal decision utility and cost/capacity; compare on honest feasible baseline and no trade. No expanded leverage, credit or custody rights.

### W08 — Scientific evaluation, prospective evidence, checkpoint and full-cost feasibility (P1)

CAP-09,10,16,23,24,27; VAL-01–11; DATA-06–08; ECON-01–10; audit R01–R05,R08–R10,R14–R17,R20. Reconcile prior protected checkpoint protocol and six qualification dimensions: research, prospective, economics, operational, host, owner. Map every claim and gate to exact sample window, evidence owner, source/config versions, trial family, metric denominator, benchmark, uncertainty, costs and falsifier. Freeze independent evaluator access, protocols, no-retuning/holdout rules, chronological and causal splits; budget repeated looks and effective sample unit. Monitor false alarms, detection delays and switching costs. Measure real workflow benefit separately from net trading alpha; capital/capacity intersection with actual fees, financing, taxes, labor and stressed exits required for financial use.

**Acceptance:** no promotion on Instant diagnostics alone; two independently authorized reviewers reproduce decisions from fixed evidence; zero concealed trials or protected holdout reuse; predeclared uncertainty/sample criteria met or inconclusive; all negative outcomes and superseded cohorts retained. No changing thresholds retrospectively. 8 February 2027 UTC is a decision checkpoint, never automatic arming; if prerequisites remain unmet, preserve disarmed/blocked status and record rationale. Owner-specific costs and taxes remain unknown.

### W09 — Reinforcement learning and adaptive control (P2, isolated research only)

CAP-22,09,10; RL-01–13, EXE-09, PORT-09, VAL-05–07, STRAT-06,13. Strongest candidate: stateful execution/inventory with action-dependent future costs, partial fills, adverse selection and constraints. Next: frictional hedging against explicit liabilities; data/research scheduling bandits after real job value and cost measured; bounded forecast/ensemble adaptation and change detection for investigation/abstention first. Strategy selection bandit is lower priority until state dependence, switching and nonstationarity identified. Offline/model-based RL requires observed support, behavior policy/overlap, uncertainty and counterfactual identification; no unconstrained online exploration or learned permission/accounting.

**Required experimental ladder:** RL0 exact MDP/accounting invariants with DP oracle; RL1 learned policy vs estimated-model DP, MPC, threshold/no-trade and matched simple baselines on identical information/training budget; RL2 causal replay with action support and uncertainty, simulator mismatch and OOD; RL3 independent fresh seeds, walk-forward and protected shadow after W08, same cost/constraint semantics. Episode termination/truncation preserves debt, inventory, obligations and inaccessible exits; include market halt and truly binding reserves. Freeze action support, observation times, reward net of fees, financing, opportunity/turnover and tail risk, hard deterministic guard and fallback. Measure paired net utility, risk/violations, sample efficiency, runtime, false alarms, delay, turnover, forgetting, switching and sensitivity; confidence criteria preregistered. Stop if simpler control wins, benefits disappear with realistic cost, support inadequate, or guard/fallback fails.

**Verified negative:** RL-CONTROL-01 Q mean nominal 0.81206 vs same-data estimated-DP 0.82896; all 20 paired case×seed intervals favored DP. 573,440 core metric reconstructions and 1,536 exact DP states corroborated. Reserve provably slack (bound 877.4 vs floor 800); sales/terminal exits always available; invalid inputs and below-reserve risk-reducing-sale flaw outside fixture. This is a reason to require genuine sequential value and adversarial constraints, not evidence that all RL is inferior. Never use toy results as safety certification. [2–4]

### W10 — External innovations, overlooked capabilities and integration experiments (P2)

CAP-05,07–12,16,22,27–28; DATA-09–11; ARCH-06,09; PORT-12, STRAT-01–14; M-STRAT-01–14. The research lists integration hypotheses, not established scientific novelty. Prioritize (a) economic decision record linking evidence, mandate and consequences; (b) thesis invalidation ranked by portfolio impact; (c) accessible-liquidity and location-aware treasury; (d) dependency graph with legal claims, counterparty and contagion scenarios; (e) research scheduling by portfolio-sensitive value of information and complementarity; (f) counterfactual forecast/allocation/execution attribution; (g) structured abstention and goal-relative performance; (h) independent evaluation/conformance as a product; (i) transition planning around rolls, tax/settlement/liabilities and real-world asset wrapper rights. These are plausible missing or insufficiently qualified capabilities; validate through outside-in workflow and competing product analysis.

| Candidate (from workbook Technology tab) | Proposed use and baseline / adoption condition |
|---|---|
| LEAN / QuantConnect; NautilusTrader | Multi-asset or event-driven lifecycle comparator; one engine only; pinned conformance against current kernel and realistic fills; no custody replacement |
| Hummingbot; Freqtrade | Adapt venue-specific connector/controller or isolated candle research/dry-run benchmark; don't equate bars with queue state |
| QuantLib | Independent cashflow/curve/valuation comparator; reconcile simple closed forms and conventions before adoption |
| Cvxportfolio; Riskfolio-Lib; skfolio | Cost-aware portfolio control, risk estimators and chronological model selection; replace maintenance only if parity and usefulness measured |
| Qlib; OpenBB | Selected point-in-time research and provider facade; check semantic vintages, license, actual feed rights, provenance and adapters |
| Gymnasium; Stable-Baselines3 | Thin pinned research adapter/reference learner; explicit financial semantics and no execution rights |
| TorchRL; FinRL | Defer advanced replay/loss tooling unless task needs it; adapt examples rather than trust financial environment assumptions |
| OR-Tools | Conditional budgeted research scheduling; compare exact small optimum, greedy, cheap-first and no acquisition |

**Acceptance:** build-vs-buy memo per candidate with pinned version/license, upkeep, latency/memory, unit/lifecycle conformance, data and authority isolation, incremental utility vs current baseline, migration/rollback and no redundant financial truth. Revalidate upstream documentation when selected; this is source-based synthesis, not fresh installation/benchmarking. No blanket adoption. Defer HFT, cross-venue/DEX automation, complex derivatives, low-liquidity tokens, big service mesh and expensive alternative data until scoped rights, economics and operational gates justify them.

### W11 — Native host, operator and security qualification (P0 before operation)

CAP-03,17,18,21,23–25,28; RISK-06–08,12; EXE-02,04,07–08; ECON-04; P-09. PR CI is necessary but not installed-host evidence. Identify exact installed binary, configuration, policy epoch, service SID/SCM, credentials/custody and approved accounts. Run disposable native/Windows qualification and browser checks, encrypted backup+restore, failover/interrupt, crash/restart/reconcile, disconnect, uncertain delivery, delayed fill, bad external input, fence/lease and stale policy tests. Separate stop-new-risk, cancel, authorized reduction, observation/reconciliation and flat-and-settled; ongoing obligations survive stop. Confirm operator staffing, incident escalation and rights; inspect actual venue/product contracts and account-specific fees/depth under permitted observational methods.

**Acceptance:** independent exact-artifact/host/venue/operator receipts and recovery drill; no unsupported new risk; actual permission documented; skipped SCM or host checks remain open, not satisfied by generic CI. Credentials least privilege, source and logs redacted; no direct model secret/custody access. Fail-closed on missing evidence. No unapproved real-capital test.

### W12 — Bounded financial authority / market expansion (P3; externally blocked)

P-10–P-11, Q-E; all applicable CAP gates; MKT-01–08, EXE-07–10, STRAT-07–12, RISK-10–12. A separate authorized decision, only if W04,W07,W08,W11 jointly clear; exact owner/account/instrument/venue/artifact/cumulative budget/expiry/policy scope, independent approval and risk limits. Broader research universe ≠ supported simulation universe ≠ executable universe. Require complete contract rights/payoff/currency/settlement/exit/funding/collateral/lifecycle and capacity dossier for each instrument-market-horizon cell. Equity/ETF, bond/FX, native crypto, stablecoin/RWA, derivatives, DeFi and illiquid claims require specialized semantics. Stop expansion if simpler path or non-alpha product wins, required rights unavailable, cost/edge/capacity intersection empty, or continuity unavailable. Research can remain valuable without this gate. No authorization is granted here.

## 6. Mandatory research-to-test backlog: convert independent challenges to regression evidence

These are recorded prior research results, not necessarily main-source defects. Reproduce in a separate candidate, keep original failures and apply to real target interfaces only after tracing actual paths. [2–4]

| Study / verified scoped result | New required experiment or test / stopping rule |
|---|---|
| MKT-NAV-PROBE: USD100 at 0.8 USD/USDT = 125 USDT; original 80, repair 125 | Cross-currency independent dimensional oracle, inverse quotes and fee currencies; verify repaired merged path. MKT-MECHANISMS: finite liquidity/fixed costs break headline yield comparisons; test finite executable exits |
| PORT-EXP-01: joint LP 60.7010526 vs fixed 59.65 and rank 59.556; 5/5 stresses violate constraints | Explicit held asset/receivable transitions, ownership/hedge conflict enforcement, negative reservations, uncertain settlement; independently reproduce constraints and compare against robust/MPC/no-trade |
| ARCH-EXP-01: 4/6 naive oversubscription vs 0/6 guarded; malformed fill/replay counterexamples | Validate untrusted quantities/prices before mutation; actual breaches recorded separately; full unresolved-reservation recovery, state machine/interleavings, crash tests |
| TF-CAD-01: 5bps persistent signal minute −0.862692 vs 24-step +0.368168 vs hysteresis +0.443698 | Paired real-data permitted cadence and friction study; include wrong-sign, breaks, abstention; 5,040 cases on 120 path instances aren't independent observations |
| INV-EXP-01: wrong latest-now lookup differs 4/5; DCF 17.73–55.01 fictional range | Adversarial semantic vintages, rights, truthy-string, zero shares, currency and NaN checks; independent valuation and adjudicated real statements |
| RL-CONTROL-01: matched DP beats Q in 20/20 comparisons | W09 ladder, binding constraints, market halts, partial fills, adverse selection, supported offline actions; complexity must earn incremental utility |
| EXE-EXP-01: same public L2 admits 0 or 2 own fills; 101.101 synthetic USD encumbrance retained | Model fill intervals/unsupported state, late-fill retention, unmatched-leg and residual debt; independent venue-specific conformance |
| RISK-EXP01: positive NAV 67,900 yet at least 20,300 shortfall; prepositioning reduces to 8,300 | Real owner liabilities and access data if authorized; verify missed deadline isn't erased by later cure; accessible liquidity separate from marks |
| ROOT-EXP-01: lower RMSE can give worse net utility | Cost-aware policy/decision metrics; same forecast information, no-action baseline, threshold error, independent test |
| VAL-EXP-01: naive repeated null alarm 99.992% vs 4.744% finite-family / 4.912% spending | Preregister dependent sequential tests and detection/delay/turnover costs; iid mechanism not calibrated market detector |
| DATA-X1: complementary acquisition 1.60 vs greedy 0.65, cheap-first 1.29; leaked confirmation 45.275% vs independent 2.95% | Real decision tasks, dependency-aware budget and complete trials; permissions separate; no-acquisition alternative; don't presume joint probabilities |
| ECON-X01: hypothetical 29.21% vs 4.235% gross edge hurdle at $1m/$10m; assumed 5% feasible $7.84m–$15.63m | Real full-cost and stressed capacity with actual benchmark, financing/taxes/runway; intersection empty → no funded proposition; illustrative costs/edge not user budgets or returns |

All 13 study records are represented (MKT mechanisms and NAV counted separately). The original 80 reviews (42 supported, 20 narrowed, 16 failed, 2 unresolved) control interpretation. Do not discard failed claims to inflate completion. The prototype selector defect is NOT a finding against main ResearchProtocol; prior NAV defect is a pinned source comparison; neither is a live measurement.

## 7. Unresolved research questions and unknown register

Q01–Q30 have written research answers, not universally settled facts. Use this decision register and source IDs rather than claim they are all closed. Each proposed role is unassigned until coordinator confirms.

| Unknown / question group | Evidence required / next decision | Proposed role |
|---|---|---|
| U01 Q1–4,23: what contracts remain divergent after PR, what capabilities are actually implemented? | Pin merged SHA; map 28 CAP rows and 12 OV clusters; actual callers, regression evidence and installed identity | Architecture + integration |
| U02 Q5,7,17,18: intended owner, jurisdiction, legal entity, actual permitted markets/rights/accounts, data contracts and source/model licenses | Owner-approved scope and account/product/provider dossiers; qualified legal/tax review where needed | Owner + rights steward |
| U03 Q6,8–10: actual horizons, sleeves, liabilities, capital/risk budget, account/currency transfer rules | Dated obligations and portfolio intent, benchmark, risk capacity, real costs; arbitration comparator | Treasury + portfolio |
| U04 Q11–12,17,21: which evidence, thesis, monitoring or discovery task changes a decision? | Real permitted gold data, vintage truth, document and model knowledge lineage, task outcomes/cost vs simple baseline | Data + investment |
| U05 Q13–16,25–26: is learning superior with binding constraints and real sequential value? | Matched DP/MPC/no-action, offline support, OOD, calibrated uncertainty, evaluator separation; stop if no robust net value | RL + independent validation |
| U06 Q18–20,22,24,27: first user/product, demand, budget, total cost, benefit, accessible capacity and achievable edge | Measured task quality/time and willingness to pay if commercial; full-cost benchmark/net utility and stress frontier; no assumed capital | Product + economics |
| U07 Q25,28–29: real fees/fills/latency/queue/financing/stressed exits, installed native host, continuous operator coverage and recovery | Permitted venue observations and actual scoped host/incident drills; verify contracts, not only simulation | Execution + operator |
| U08 Q28–29: independent evaluator custody, protected prospective outcomes, coverage and hidden shared-model biases | Separate principals, escrow/access controls, registered cohort, external domain challenge; no premature holdout use | Evaluation steward |
| U09 Q29: overlooked local/frontier markets, insolvency/custody law, tax/after-tax, illiquid valuation, vendor revisions, adversarial research documents, operator incidents | Outside-in review by independent domain specialists; prioritize only actual intended scope | Critical reviewer + specialists |
| U10 Q30: ultimate scope, autonomy and stopping conditions | Explicit owner goal + measured incremental decision value and qualified scope; accept non-alpha endpoint | Owner + coordinator |

All U items start OPEN/UNOBSERVED unless a cited source establishes a narrow fact. The prior 8 February 2027 checkpoint is not a deadline to force financial operation.

## 8. Stage-gated delivery schedule and crosswalk

| Existing gate | This roadmap mapping | Exit condition |
|---|---|---|
| P-00 research publication | Source receipt research-complete with external gates; W01 remote publication verification | Preserve dissent, manifest, original evidence; PDF hash discrepancy below open; PR not merged |
| P-01 owner problem | W04 | Owner chooses problem and baseline, budget and stop criterion |
| P-02 source consolidation | W01/W02 | Clean merged baseline, no duplicated truth and verified repairs |
| P-03 semantic evidence | W03 | Real permitted semantic/gold data and independent evaluation contract |
| P-04 read-only vertical | W05 | Measured task benefit and cost vs baseline; no critical unsupported claims |
| P-05 paper engine | W06 | One pinned full economic lifecycle with conformance and reconciliation |
| P-06 cross-horizon coordination | W07 | Protected hedge/dated capital and measured incremental benefit |
| P-07 bounded higher-risk research | W09/W10 | Named unresolved decision; predeclared matched challenger test, isolated permissions |
| P-08 prospective shadow | W08 | New authorized protected cohort, sample/uncertainty criteria and independent custody |
| P-09 host/venue/operator | W11 | Exact installed evidence and recovery/coverage verified |
| P-10 bounded financial capability | W12 | Separate authorization, rights, economics, all scope gates |
| P-11 expansion | W10/W12 | Per-cell incremental value and full lifecycle/rights conformance |

Start with integration qualification; immediately parallelize owner/workflow discovery and preparation of source contracts. After clean merge, characterize W02–W03 before changing behavior. Advance W05 as a minimal end-to-end vertical. W06/W07 and W08 follow evidence; research challengers stay isolated and have budget caps. W11 and W12 cannot be time-boxed to a guaranteed passing date. [2–4,8–9]

## 9. Delegation plan — separate roles, not uncontrolled agent proliferation

For the immediate PR integration, delegate 4–6 focused work packages if agent tooling and access are available: (A) security/publication review; (B) artifact-ignore and repository hygiene; (C) Windows native/DPAPI and browser verification; (D) financial core/treasury exactness; (E) causal data/scientific evidence and CI regression; (F) independent integration reviewer/coordinator. Use disjoint file ownership, per-agent branches/worktrees or read-only review, and explicit contracts. No agent may independently merge, relax gates or grant authority. If fewer agents are available, sequentially execute the same packages.

For strategic R&D, use outside-in investigators with fresh baseline before exposure to previous conclusions: architecture/consolidation, market/financial semantics, data/investment intelligence, portfolio/treasury, execution/economics, independent critical validation. Add 1–2 dedicated RL specialists for stateful control and scientific challenge; do not equate role separation with genuine independent evidence. Coordinator maintains one issue/initiative index; reviewers challenge another workstream's evidence before accepting. Assign named humans or agents only when approved and available; no delegated execution actually launched by this roadmap.

## 10. Living progress tracker and recovery protocol

| ID | Owner | Current status | Next checkpoint | Closure evidence |
|---|---|---|---|---|
| INT-01 | Unassigned security reviewer | Blocked / CI failed | Redacted finding census + disposition | Clean scan, credential/rights response |
| INT-02 | Unassigned publication engineer | Blocked / CI failed | Complete tracked-ignored inventory | Both regression lanes green |
| INT-03 | Unassigned native engineer | Blocked / CI failed | Repro SID/owner/DACL matrix | Windows required checks green |
| INT-04 | Unassigned independent reviewer | Review incomplete | High-risk diff + non-source inventory | Reviewed final SHA and disposition |
| INT-05/06 | Unassigned integration owner | Blocked | Final CI, merge decision, master receipt | Source/ledger reconciliation |
| W02 | Unassigned | Proposed, prior work scoped | Canonical contract/OV map | ADRs, parity, migration receipts |
| W03 | Unassigned | Proposed; rights unknown | Gold fixtures, access model | Semantic/data/evaluator validation |
| W04 | Owner + unassigned product lead | Decision required | Two task cards, owner input | Scope and budget ratified |
| W05 | Unassigned | Blocked by W03/04 | Select read-only vertical | Prospective task evidence |
| W06 | Unassigned | Blocked | Pin one paper engine | Lifecycle conformance |
| W07 | Unassigned | Blocked | Dated liability/portfolio model | Independent portfolio stress and attribution |
| W08 | Unassigned evaluator | Protected evidence open | Freeze approved protocol | Independent shadow and checkpoint receipts |
| W09 | Unassigned RL lead + reviewer | Negative synthetic baseline; proposed challengers | Preregister one task | Paired comparison and hard constraints |
| W10 | Unassigned | Conditional | Build/buy/innovation shortlist | One bounded conformance/task experiment |
| W11 | Unassigned operator | Installed state UNOBSERVED | Host/venue dossier | Independent recovery/coverage receipt |
| W12 | Designated owner (not assigned) | External gate / no authority | Scope dossier only after prerequisites | Explicit independent grant or decline |

Do not derive percentage completion from rows. Track separate dimensions: research evidence, implementation, tests, independent review, merge, deployed host, prospective outcome, economics, owner authorization. Allowed status: NOT_STARTED, IN_PROGRESS, CHECKPOINTED, BLOCKED, FAILED, REVIEW_PENDING, ACCEPTED_SCOPED, SUPERSEDED, REJECTED, DEFERRED. Every transition needs date, actor, scope, source SHA, receipt/link and next action. Retain prior statuses append-only.

### Required incremental checkpoint procedure for every delegated investigation

1. Before work, create a durable folder or approved Page per work package: `rnd/<initiative>/<run-id>/`; avoid secret-bearing or ignored publication paths in Git. Write `00-mandate.md` (question, allowed scope, disallowed actions, dependencies, owner, acceptance, cost/timebox), `01-baseline.md` (fresh independent outside-in reasoning, pinned commit and inputs), `02-protocol.json` (hypotheses, tests, metrics, baseline, seeds, sample, stop rules) and `progress.md`. Freeze baseline/protocol hash before viewing protected evidence or running comparison.

2. Save incremental notes after each meaningful unit of work: source inspection, reproducer, test result, negative result, decision or blocker. At minimum save before context handoff, before destructive changes, before long tool calls and after each experiment. Use atomic writes, unique run/sequence IDs and immutable raw outputs; keep failing cases and stderr redacted. Do not wait until a final polished report.

3. Keep `findings.jsonl`, `sources.jsonl`, `commands.jsonl`, `results/`, `tests/`, `diff.patch` or commit references, and `checkpoint-N.json`. Every finding has ID, V/H/R/U classification, precise locator, exact SHA, observed/expected, consequence, confidence, counterexample, owner, next evidence. Every experiment stores config/input hashes, package versions, commands, seeds, raw metrics, limitations and reviewer.

4. Checkpoint record fields: initiative_id, run_id, sequence, timestamp_utc, actor, base_sha, head_sha, branch/worktree, last_completed_step, next_step, status, changed_files, artifact_paths, sha256, tests_run/pass/fail/skip, negative_results, unresolved_questions, access/rights, blockers, reviewer, rollback_reference. After save, read the record back and verify checksums; store canonical link in this Page's tracker. Use durable approved storage (Space child Page / repository branch / Library or Drive) plus a verified backup where available; local ephemeral files alone are insufficient. Do not expose keys or licensed data.

5. On interruption, coordinator marks CHECKPOINTED or BLOCKED, not DONE. Resumer reads mandate and latest valid checkpoint, verifies commit/artifact hashes and next_step, reconciles working tree/reviews, resumes idempotently; if discrepancy, create amendment/new run, never overwrite historical raw results. Avoid duplicated effort and conflicting file ownership. Update original tracker row with new checkpoint link. If no access to prior artifact, state UNKNOWN and recover only approved sources.

6. Handoff: `report.md`, `manifest.json`, `verification.json`, open questions and exact reproduction instructions, acceptance/falsification disposition and reviewer receipt. Coordinator compares to charter and records ACCEPTED_SCOPED only for passed scope. Any original experiment amended later retains both versions. Merge/release/promotion require separate approval.

## 11. Source and integrity register

This Page reconciles all five supplied sources and earlier audit/research requests. The prior requests emphasized a comprehensive positive/negative, outside-in review across domains, unification of overlapping code and documentation, overlooked capabilities and scope, and recoverable delegated work. This document turns them into assigned-by-role but unassigned-person work packages and gate criteria. The previous PR publication blocker is superseded by direct GitHub evidence; the remaining implementation and authority gates are not.

**[1] Workbook:** [TradingGYM-Investigation-Registers.xlsx](https://chatgpt.com/library?file_id=libfile_49e11989e4d081919181a74db5e95eea); all tabs read for schema/record counts, 133 IDs/titles, capability/roadmap/technology/innovation rows, study results and review verdict counts. Full fields remain in source workbook; recommendation families: MKT-01–08 (8), PORT-01–12 (12), ARCH-01–10 (10), TIME-01–10 (10), INV-01–12 (12), EXE-01–10 (10), RL-01–13 (13), RISK-01–12 (12), DATA-01–11 (11), VAL-01–11 (11), ECON-01–10 (10), STRAT-01–14 (14) = 133. Map each family to W02–W12 above; retain original records separately rather than deduplicate away authorship. Priority grouping is this roadmap's synthesis, not a count of bugs.

**[2] Final questions:** [30-final-questions.md](https://chatgpt.com/library?file_id=libfile_64b674f5683081918782dd5ea372e369), Q01–Q30; Q28/29 explicitly unanswered external facts/blind spots. **[3] Full report:** [TradingGYM-Autonomous-Financial-Intelligence-Report.md](https://chatgpt.com/library?file_id=libfile_0f749bab60d081918418c64e68a14b52), especially A/B, C–J, K gap analysis, L technology, M innovation, N independent amendments, O economics, P roadmap, Q/R alternatives/failures, S recovery/unknowns. **[4] Executive brief:** [TradingGYM-Executive-Decision-Brief.pdf](https://chatgpt.com/library?file_id=libfile_1770d072eb288191b20508631b05cad5), pp. 3–8. **[5] Receipts:** supplied 23-final-save-receipts.json, dated 8 Dec 2026; PASS_WITH_EXPLICIT_EXTERNAL_GATES; 187-page full and 8-page executive report, 855-file archive, 133 recommendations, 13 studies. Archive receipt reports CRC/hash verification; archive itself was not among five attached files and was not freshly opened here.

Local attachment SHA-256 verification against receipts: workbook `216d96c16751f903d11c7a8a8f0d12ed590734d56672944817579de0a51a2806` MATCH; full MD `f1aae8a97af263c4faafb46ef7308dfe96909498b0aec7a40beca572fef3e225` MATCH; final questions `4e2b46f312fc9384cd26a397bb57de3e3b76426378462ea5efb684dee2d26a3f` MATCH. Executive PDF attached bytes hash `b0624ebeb427d7b70639bda9bc734907ffc0e1e64a6fa440bfdc852869fc5c16` differs from receipt `ae14656063be37c0d4cc88f73105e46248e7174bf1e847473ae3b85e221dd8b6`; same reported file size 89,605 bytes and text agrees on major conclusions. **Integrity discrepancy OPEN**, not proof of tampering; reconcile original Library copy and receipt without replacing either. Use matching Markdown and corroborated workbook for material claims.

**[6] Live PR:** [metadata, discussion and reviews](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114), [Graphify truncated review](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114#pullrequestreview-6250349782), [CodeRabbit skipped](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114#issuecomment-7532629492), [Qodo subscription paused](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114#issuecomment-7532628296); head `8f66cfeb0b6f6840718a6f274c2640f9177a9714`. **[7] Live Actions:** [Validate run](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48171732937); four failing job logs linked in INT-01–03. **[8] Prior source audit:** [architecture audit](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/audit/02-architecture.md), [12 consolidation clusters](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/audit/02-architecture-consolidation.csv), [earlier R01–R28 roadmap](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/audit/07-roadmap.md); original audit is historical at pinned master, not a re-audit of every current file. **[9] Research source evidence:** [capability mapping](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/autonomous-finance/K-project-capability-gap-analysis.md), [independent review amendments](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/autonomous-finance/N-independent-review-amendments.md), [P-00–P-11 roadmap](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/autonomous-finance/P-prioritized-roadmap.md), [open questions](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/autonomous-finance/S-open-questions.json), [recommendations register](https://github.com/AmirrezaFarnamTaheri/Trade/blob/8f66cfeb0b6f6840718a6f274c2640f9177a9714/docs/research/2026-12-08-complete-investigation/autonomous-finance/S-recommendations.json).

Limitations: no new full repository audit, no execution of code/test suites or source changes here; CI logs inspected as receipts, not local reproduction. No real venue/financial access, installed host observation, current independent external literature revalidation, or actual agent delegation; external tool candidates are from the supplied investigation. Owner facts, resource availability and schedule unknown. Source statuses are explicit; the Page proposes dependencies, priorities, roles and acceptance criteria for user review.

## Next decision

Assign INT-01–04 to the integration reviewers, fix the actual CI failures without weakening the financial or security boundaries, rerun complete CI on the final head and decide merge. In parallel, obtain owner/workflow answers for W04. After merge, start W02/W03 against the exact canonical baseline and then implement one chosen read-only vertical. Do not repeat the broad audit until a changed source, unanswered decision or evidence failure specifically warrants it.
