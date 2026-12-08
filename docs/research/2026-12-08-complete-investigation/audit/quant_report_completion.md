
## Checkpoint 6 — final quantitative synthesis and recoverable handoff

### Q11 — deferred multi-period challenger evaluates costs after choosing a cost-blind trajectory

**Confirmed defect, P3, verified; explicitly deferred and currently export/test reach.** `gym-core/src/gym/domain/portfolio/multiperiod_challenger.py:27-80` describes solving a multi-period trajectory, but chooses each target from expected return divided by diagonal variance and then glides toward it. Linear and impact costs are computed afterward and cannot affect the chosen weights. There is no joint optimization across the horizon. The existing test (`tests/test_specialists_and_treasury.py:360-371`) checks only shape and horizon.

The saved `quant_multiperiod_probe.py` runs the real helper. With a one-basis-point per-step return forecast, variance .0004, three steps and an illustrative 16 bps trading cost, it returns weights 0.0416667, 0.0833333, 0.125 and utility **−0.000184722**, while holding cash is feasible with utility **0**. Changing the fee to zero leaves every weight identical. An additional large-cost sentinel demonstrates the same independence. These are counterexamples to an optimality claim, not assertions about actual venue fee tiers or traded portfolios.

Either rename this an evaluated glide heuristic and compare it with cash, or implement an independently verified constrained multi-period net objective. The cheaper strategic choice is to defer it until a measured limitation of the certified single-period optimizer justifies horizon complexity. Acceptance requires cost-sensitive decisions, no advertised optimum dominated by a feasible cash control, and independent small-problem objective/feasibility checks. The canonical certified target planner is a separate implementation and is not implicated.

### Additional specialist model assessment — implemented ideas versus demonstrated economics

The specialist sources are substantive prototypes, but their names and parameter fields should not be read as empirical calibration certificates. The following observations are **improvement opportunities or unverified scientific claims**, not new demonstrated funded-execution failures:

- **Maker:** `domain/strategies/maker_quoting.py:56-61` calls its formula a GLFT optimal half-spread, while using a scaled inverse-k term and quadratic volatility adjustment with no arrival-intensity A parameter. Guéant, Lehalle and Fernandez-Tapia's actual asymptotic formula includes logarithmic and square-root terms with A (primary paper, section 4, page 11: https://arxiv.org/pdf/1105.3115). Accordingly, this implementation should be labeled a GLFT-inspired heuristic unless derivation, units and calibration are supplied. The scheduled builder uses fixed volatility, and the AS reservation skew receives a fixed volatility fraction. These constants need registered empirical provenance, not simply more model variants.
- **Maker reach and containment:** The maker controller has an actual `committed_maker_replanner` caller (`services/trading/market_workflows.py:378-436`), which resolves a usable simulated capital lease and pinned L2 windows. The lower maker planner validates leases, scope, lifetime and finite costs. Its full scoring implementation was not semantically read in this subreview; that limitation remains in the coverage manifest. A controller heuristic does not establish that these downstream protections are bypassed.
- **Relative-value arbitrage:** The proposal controller includes depth, timestamp skew, fees and a supplied failure/replenishment estimate. The downstream route planner explicitly checks rule/leg identity, asset-scale consistency and stale/future observations (`domain/execution/arbitrage_route_planner.py:108-145`). This is stronger than treating a two-venue price difference as riskless profit. Independent synchronized fill/failed-leg/replenishment and inventory-capacity evidence is still required; no net live edge was established.
- **Majors swing:** The controller aligns available signals before its diversification multiplier and makes negative spot forecasts flat; short proposals default to no authority (`majors_swing.py:160-224,236-250`). However, expected return uses a fixed .08 coefficient and volatility-scaled intervals, not a demonstrated net-return calibration. The conditioned correlation/FDM construction is a heuristic with caps and sample thresholds; covariance quality and signal scaling must be bound to training-only evidence.
- **Rare alts:** The source has explicit corrupt/out-of-bounds refusal and separate represented-tail/unknown-regime haircuts, probability and expected-net-payoff checks (`rare_conviction_alts.py:102-120,157-210`). Calling a sigmoid output “calibrated” depends on external Platt parameters and a real calibration receipt; the default parameters and a receipt identifier alone do not prove calibration. The eventual sample should distinguish probability calibration, decision utility and net portfolio benefit.
- **Defensive macro:** `defensive_macro.py:45-78` honestly describes single-factor-at-a-time projections. Summing those coefficients is not equivalent to a jointly estimated multivariate factor model when factors correlate. Its default 18% “99.9th percentile” four-hour shock is a supplied stress scenario unless backed by a frozen empirical estimation record. The result explicitly forbids funded authority (`:29-42,132-158`), a positive constraint.
- **Conformal terminology and episode labels:** `forward_signals.py:134-157` calls percentile ranking of recent scores optional conformal scaling. Without an explicit nonconformity score, exchangeability/dependence assumptions and calibrated coverage target, this supports a percentile sizing rule, not a conformal coverage guarantee. Its `simulate_episode_path_pnl` clips returns to [−6%, +14%] (`:160-194`), so callers must distinguish a bounded training target from an unmodified economic return. This review did not infer that every caller misuses those labels.

### Cross-review reconciliation

The outside-in reviewer independently owns **SG03** and **SG07**. Its persisted `05-instant-gate-probe-results.json` was read during final reconciliation. A stale ten-day G1 fixture passes; Candidate B accepts a holdout DSR of .01 and placebo p=.99 when full-sample DSR=.99 and holdout Sharpe is positive. Candidate A applies a newly selected holding to the previous open-to-open interval: entry only after a 100→200 gap produces reported +99.55% while a correctly timed same-cost path is about −0.299775%; closed trades lose the fees. These should be incorporated under the original SG IDs, not counted again as Q findings. They reinforce that helper gate labels are less reliable than the stronger canonical prospective contracts.

Architecture owns **ARCH-06**, the asynchronous/stale cross-venue spread display. The Q08 semantic dependency manifest omission was independently identified by architecture and then reproduced in an isolated source copy by this review. Merge that shared root cause once in the project register.

### Historical finding disposition

Own initial Q01–Q04 conclusions were saved before prior audit conclusions were read. Subsequent comparison with `docs/review-disposition.md` and the Nov26 research review did not treat the old review as a source of ground truth.

| Historical subject | Current disposition within this review | Why |
| --- | --- | --- |
| Fee applied to requested rather than booked notional; last-event pre-fee NAV | Resolved in inspected current scoring path; do not reopen | The current scorer uses filled notional and current event fee effects. Q06 is a different integration default. |
| Stale terminal portfolio valuation | Canonical path improved; do not generalize Q07 to every valuation path | Canonical portfolio marks propagate PROVISIONAL/unavailable status; Q07 concerns the separate Champion fallback. |
| Shared-cash turnover and booked quote postings | Retain resolved status in reviewed performance contract | Modern summaries use actual quote postings/filled notional; no new contrary fixture found. |
| Truncated Lo adjustment | Resolved in inspected implementation | Bartlett taper/finite-horizon distinction exists. |
| Hourly child quality lost in 2h aggregation | Resolved at that layer | Q09 is the earlier minute→hour layer manufacturing a complete parent. |
| Local holdout reuse ledger | Local accidental-reuse protection exists; independent custody still open | A local ledger is useful but cannot certify unseen researchers/trials or independently held final data. |
| Historical venue rules, fee vintages and queue calibration | Still incomplete evidence | Execution report acknowledges missing historical rules and very few fresh matched parent cohorts. |
| Current sustainable net edge | Not established; keep paper/shadow constraints | No complete immutable independent filled cohort in committed evidence; exploratory positives and candid negatives coexist. |

### Canonical ownership and consolidation decisions

| Concern | Preserve as canonical owner | Consolidate or retire | Acceptance condition |
| --- | --- | --- | --- |
| Money, reserves and account equity | Exact double-entry, FinancialStore, scoped valuation and capital leases | Independent Treasury balance/mark arithmetic; float paper state as authority | One verified account/economic transaction receipt; exact source budgets and fee assets; explicit unavailable valuation. |
| Research qualification | Trial multiplicity, prospective inference/release and immutable evidence contracts | Caller-asserted R01–R18 flags and duplicated instantaneous gate decisions | Complete frozen common-clock evidence and no false qualified label on malformed/dominated inputs. |
| Sharpe/DSR/returns | Canonical performance/statistical functions | v3 approximate DSR and independent report formulas | Published formula oracle; explicit units/dependence/trial census; one source of derived metrics. |
| Portfolio allocation | Certified normalized target planner and exact meta-combiner where applicable | Rounded independent weights; optional legacy ADMM callers silently ignoring diagnostics | Feasible certified target or explicit hold/reduce fallback; exact cash conservation. |
| Forward marks/configuration | Bitemporal market vintages plus fully pinned release/config/fee manifest | Mutable historical fallback and partial semantic identity | Immutable event score under later backfill/revision and all behavior-changing parameter mutations. |
| ML and specialist forecasts | Registered training data, calibrators, parameters and frozen evaluation | Unsupported model-name claims and arbitrary priors rendered as measured probabilities/quantiles | Train-only fit, calibrated uncertainty, simple-baseline comparison and positive paired net incremental utility. |
| Replay realism | Pinned L2/queue sensitivity and explicit candle-model labels | Treating synthetic bid=ask/capacity or hindsight maxima as observed fills/alpha | Fresh aligned executable inputs, frozen fee/rules/latencies, exact ledger reconciliation and measured model error. |

No consolidation requires deleting historical evidence or rewriting old trial outputs. Freeze original artifacts; any corrected reanalysis should have a distinct version and explain the original error.

### Readiness judgments for this quantitative scope

These judgments are separate gates, not an average of code scores. PASS refers only to the explicitly bounded intended purpose. Complete project security/executor/host decisions belong to the parent audit.

| Capability | Observed stage | Quantitative gate | Scope and remaining evidence |
| --- | --- | --- | --- |
| Market observation | Source plus committed operational receipts | UNVERIFIED for current external freshness | Canonical readers validate clocks; no live collector was queried or qualified here. |
| Data infrastructure | Implemented and test contracts reviewed | PASS for inspected vintage/L2 contracts; BLOCKED for complete historical regeneration | Missing large raw inputs and limited fresh venue overlap remain. |
| Historical research | Implemented with reports and internal parity receipts | PASS for labeled exploratory use | Raw-source authentication, independent reproduction and all venue economics are not established. |
| Quantitative experimentation | Implemented with numerical oracles | PASS for bounded offline studies | Gradient, optimizer and risk algebra checks are meaningful; they confer no alpha authority. |
| Paper trading | Canonical financial kernel plus separate Champion path | FAIL for Champion net evidence until Q06–Q09 close | Exact kernel can support continued controlled experiments; a filled independent cohort is still needed. |
| Prospective validation | Strong contracts in source; mixed historical forward receipts | BLOCKED | Full frozen configuration, immutable event marks, costs, power and independent custody incomplete. |
| Operator decision support | Implemented projections/helpers | BLOCKED for qualification/treasury decisions using current helper output | Q01/Q03/Q10 and cross-review label/freshness findings must close. |
| Portfolio simulation | Exact ledger and certified target planning | PASS within declared model | Supplied covariance/returns/stresses and candle liquidity remain model assumptions. |
| Margin simulation | Offline controllers and stress interfaces inspected | UNVERIFIED as a complete margin engine | Borrow/rate/rollover/liquidation mechanics not comprehensively reviewed by this subreview. |
| Protected execution infrastructure | Parent-owned security/executor scope | UNVERIFIED here | No host, credentials, arm or send operations performed. |
| Funded execution | Deliberately disarmed in reviewed evidence | BLOCKED | Not authorized or qualified by this audit; intentional constraint is not a missing feature. |
| Autonomous trading | No supported scientific/funded authority | BLOCKED | Cannot be inferred from backtests, zero-loss paper receipts, model names or passing code tests. |

### Strategy decisions and research budget

`03-quant-strategy-scorecards.csv` contains all 18 catalog strategies and 15 additional portfolio/model/execution lineages. The catalog remains PAPER_ONLY. The reported historical DSR numbers are transcribed from the committed Nov26 report and are not represented as a fresh independent calculation. EMA, Donchian and Slow S1 can serve as transparent shadow baselines, with DSRs .6682, .6475 and .6096 below the declared .95 threshold. Seven zero-signal families need appropriate multi-asset/intraday inputs before they can be economically evaluated; zero signals are not proof that their underlying hypothesis fails. The other reported families have no evidence warranting advancement.

The slow S1/S5 reference is the best candidate for a controlled baseline because it is simpler and already carries candid cost sensitivity and fewer trades. This is a research prioritization judgment, not a recommendation to fund it. Compare at most one economically motivated challenger on one new frozen paired cohort after the forward evidence repairs. Separate exposure reduction from alpha by including exposure-matched controls. Require any new feature/model family to justify its trial budget with a distinct economic hypothesis and a prespecified incremental effect.

Volatility GRU forecast accuracy did not establish improved portfolio economics; execution GRU AUC .4831 and the reported cost comparison do not support its current advantage claim. Bellman stopping/entry revival, bear-buy deferral and acceleration variants have preserved negative or negligible incremental results. Their current retired/parked status is sensible. Keep their evidence, remove them from ongoing selection unless the economic hypothesis and new independent data are materially different. A hindsight DP ceiling can be useful for diagnosing whether an opportunity could even exist under a specified execution model; it remains a retrospective upper bound.

### Sequenced repair and validation plan

1. **Repair decision truth first.** Close Q01/Q02 and reconcile SG03/SG07 before any qualification report is trusted. Owner: scientific governance. Exit criteria: adversarial evidence fails closed, published-statistic oracle agrees, returns earn only the interval actually held, and the final displayed verdict is derived from the canonical receipt.
2. **Make prospective economics immutable.** Close Q06–Q09 as one coherent registered fee/mark/config/data-quality contract, preserving old scores as labeled historical artifacts. Owner: data and forward evaluation. Exit criteria: a realistic filled fixture reconciles net fees/cash/NAV, later historical revisions cannot change it, and every behavior-changing mutation creates a new cohort/refusal.
3. **Bind helper capital/risk to the financial kernel.** Close Q03/Q04/Q10; keep the exact financial store, lease and risk-envelope strengths. Owner: financial domain. Exit criteria: source budgets cannot be reused, unknown valuations never become spare exposure, and exact allocations conserve cash across arbitrary engine counts.
4. **Freeze the narrowest justified experiment.** Publish an immutable trial/configuration/economic-hypothesis artifact before collecting the new period. Include cash/simple reference/exposure-matched controls, terminal stopping and power rules, fee/capacity sensitivity and all abandoned attempts. Owner: research. Exit criteria: a complete causal paired net series and independent final custody, not a calendar deadline or desired Sharpe.
5. **Add model complexity only after the control works.** Correct Q11 labeling, model/quantile/calibration terminology and unsupported UI claims; evaluate a specialist only when data quality and an adequate incremental effect justify it. Owner: research and product. Exit criteria: simple-baseline net benefit survives the predeclared multiplicity and robustness checks.

Do not set a fabricated number of days for the final evidence phase: required observations depend on the preregistered economic effect, variance/dependence, opportunity frequency and stopping rule. Repair tasks can be parallelized; an independent prospective period cannot be reconstructed by rescoring already seen history.

### Final artifact inventory, evidence limits and resume state

- `03-quant-findings.json` and `.csv`: **11 unique items — ten demonstrated defects and one missing-evidence finding**, with all requested fields, commit-pinned source locations, active reach, alternative resolutions and acceptance criteria. Severity: 2 P1, 7 P2, 2 P3. Seven positive findings are separately recorded.
- `03-quant-module-scorecards.json` and `.csv`: 18 bounded modules, all 15 requested dimensions (270 rows). Scores use N/A or UNVERIFIED when direct evidence is insufficient; no aggregate authorizes money.
- `03-quant-strategy-scorecards.json` and `.csv`: 33 catalog/research-lineage rows with explicit disposition and reported-versus-recomputed evidence status.
- `03-quant-coverage.csv`: 116 paths — 80 semantic full reads, 11 partial reads, 23 mechanical validations and two search-only entries. These counts apply to this reviewer, not the repository as a whole; parent coverage reconciliation must deduplicate reviewers.
- Five offline probe scripts and result sets: `quant_probes.py`, `quant_evidence_probes.py`, `quant_governance_probes.py`, `quant_treasury_identity_probes.py`, `quant_multiperiod_probe.py`. Each is restartable using the locked audit virtual environment. Fixtures are in `quant-fixtures/` and never modify the tracked checkout.
- `quant_finalize_artifacts.py` regenerates the structured register/scorecards from saved findings. `03-quant-primary-sources.json` records the external primary-paper locators used for formula checking.

**Unresolved evidence:** original large market archives; complete external/current operational state; fee-tier and historical rule authenticity; independent holdout custody; a completed fresh immutable filled forward trial; representative execution/queue/capacity calibration; comprehensive margin/host/security/performance qualification. No broad suite was duplicated by this reviewer; parent owns suite outcomes and independently reruns saved probes.

**Resume checkpoint:** Assigned quantitative review is complete for the disclosed scope. Parent can consume the structured artifacts and rerun any fixture without relying on this conversation. No tracked source was modified, no credentials inspected, and no funded/venue action performed. Further work should respond to a concrete failed acceptance condition or newly supplied evidence, preserving original receipts and this completed baseline.
