# G6 full recommendation assessments

Eight records, each with all 17 assessment fields and 16 ordinal axes. Financial/economic value is unverified throughout. No weighted aggregate. Hard gates apply before any comparison.

## STR-P01 — Validate one repeated decision with the existing portable report

**Disposition:** Preserve / Refine / Experiment

1. **Problem/opportunity:** The observatory fallback is not yet a demonstrated user-value proposition; an artifact can be rigorous and unused.

2. **Sources/evidence:** STR90: PRODUCT identifies one researcher and disclaims customer/live-result claims; existing portable_report.py. STR03 discovery practice; STR02 task/perceived-quality distinction.

3. **Foundations:** Task-based product discovery and causal comparison of workflow outcomes, not feature count.

4. **Current capabilities/limits:** Portable paper HTML, limitations, exact values and fingerprints already exist; task frequency, time saving and external demand were not measured.

5. **Proposed approach:** Choose one owner decision, record baseline task/time/errors, and extend the current report only with information needed to resolve that task.

6. **Alternatives:** Keep existing report; spreadsheet/manual checklist; use an external tool; cease expansion.

7. **Expected benefits:** Anticipated clearer decisions and less review time; no measured effect or willingness to pay.

8. **Failure modes:** Author-designed tasks can favor the artifact; repeated tasks create learning effects; clean prose can increase misplaced confidence.

9. **Scientific/economic justification:** User benefit must exceed maintenance and review cost; educational value may be valid but must be stated separately.

10. **Data/compute:** Representative redacted/synthetic tasks; owner logs or consented users; ordinary laptop; no model training.

11. **Integration:** gym-core/src/gym/services/portable_report.py, services/reports.py, PRODUCT.md workflow definition; no authority endpoint changes.

12. **Effort/maintenance:** Planning estimate 12–32 familiar-maintainer hours for artifact and task protocol, plus actual user time; recurring upkeep measured.

13. **Prerequisites:** Choose task, comparator, minimum useful effect, critical-error definition and evidence expiry before evaluation.

14. **Compatibility/security/licensing:** Preserve script-free allowlisting and exact values; use authorized/redacted inputs; English/Persian evaluation appropriate to actual users.

15. **Verification/acceptance:** H-STR1: counterbalanced tasks; no observed critical unit/authority/unsupported-size misclassification plus predefined usefulness improvement; small study cannot certify safety.

16. **Confidence/evidence quality:** High confidence that usefulness is unestablished; medium confidence in this workflow test; local user benefit unverified.

17. **Timing:** Now as a bounded validation option; generalize only after repeated successful use.

**Noncompensable gate:** No claim of external product-market fit, scientific validity or funded authority from attractive reports or a small usability test.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 4 |
| financial economic value | UNVERIFIED |
| scientific value | 3 |
| architectural value | 2 |
| practical usefulness | 4 |
| evidence strength | 3 |
| confidence | 3 |
| implementation feasibility | 4 |
| required effort | 1 |
| data readiness | 2 |
| maintenance burden | 1 |
| operational risk | 1 |
| security implications | 1 |
| strategic importance | 4 |
| differentiation potential | 2 |
| opportunity cost | 1 |

## STR-P02 — Test a portable venue-conformance corpus as a product wedge

**Disposition:** Extend / Adapt / Benchmark

1. **Problem/opportunity:** Engine and connector users may repeatedly lose time diagnosing financial-semantic disagreement, but this demand is a hypothesis.

2. **Sources/evidence:** STR04 FIX Orchestra; STR05 FINOS CDM; STR90 existing wire contracts; G2 external-engine contract review.

3. **Foundations:** Behavioral conformance, independent reference semantics and differential testing; standards establish prior art.

4. **Current capabilities/limits:** Local exact-money, temporal and authority infrastructure exists; no reusable external-user corpus or measured integration benefit established by G6.

5. **Proposed approach:** Extract one finite synthetic spot trace family with denomination, fee-asset, partial-fill, timing and terminal-obligation cases; provide readable expected outcomes.

6. **Alternatives:** Use upstream framework tests/FIX tools directly; internal-only fixtures; no standalone conformance product.

7. **Expected benefits:** Anticipated faster discrepancy localization and reusable local semantics; empirical demand and reduction in defects unknown.

8. **Failure modes:** Passing fixtures can be mistaken for venue truth; corpus overfits one engine; unsupported rules or redistribution rights can block real traces.

9. **Scientific/economic justification:** Product value rests on repeated avoided integration work, not backtest returns; start with one maintainer task.

10. **Data/compute:** Rights-cleared synthetic traces first; later authentic local receipts only within verified use; CPU-only two-engine experiment.

11. **Integration:** contracts/v1, independent paper/accounting oracles, services/experiment_registry.py; adapt G2 manifest/trace proposal without adding custody.

12. **Effort/maintenance:** Planning estimate 40–100 hours for one narrow corpus/adapter comparison; refresh owner required when venue or engine semantics change.

13. **Prerequisites:** One target integrator, exact mandatory semantics and clean comparator; independent expected outcomes; declared unsupported cases.

14. **Compatibility/security/licensing:** Pin licenses and dependencies; synthetic fixtures reduce but do not erase rights/security obligations; never export credentials/account identities.

15. **Verification/acceptance:** H-STR2: mandatory trace outcomes agree or explainable gaps fail visibly; independent user diagnoses one real issue and returns for a second task before product expansion.

16. **Confidence/evidence quality:** High confidence in prior art/feasibility concepts; medium in local fit; low in commercial differentiation until users test.

17. **Timing:** One bounded pilot after P01 task selection; defer productization.

**Noncompensable gate:** Conformance to stated fixtures is not exchange fidelity, economic edge, installed qualification, data permission or execution authority.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 4 |
| financial economic value | UNVERIFIED |
| scientific value | 4 |
| architectural value | 4 |
| practical usefulness | 3 |
| evidence strength | 3 |
| confidence | 2 |
| implementation feasibility | 3 |
| required effort | 2 |
| data readiness | 3 |
| maintenance burden | 2 |
| operational risk | 1 |
| security implications | 1 |
| strategic importance | 4 |
| differentiation potential | 3 |
| opportunity cost | 2 |

## STR-P03 — Rank data by decision value, expiry and explicit complementarity

**Disposition:** Adopt / Adapt / Experiment

1. **Problem/opportunity:** More information may not change a decision; one-step selection may miss complementary studies and late evidence may arrive after usefulness ends.

2. **Sources/evidence:** STR91 exact preregistered counterexamples with root reproduction; STR08 adaptive-submodularity conditions; STR09 information/meaning distinction; ROOT02/07/08 scoped evidence.

3. **Foundations:** Expected decision loss reduction, net study value, finite useful horizon and robustness to model assumptions.

4. **Current capabilities/limits:** Existing raw observations, trial identities and FIFO jobs; actual acquisition costs, decision utility and data complements remain unmeasured.

5. **Proposed approach:** Use a visible worksheet with actions, loss ranges, evidence costs, decision expiry and at most a few justified bundles; score actual candidate data against deletion/ablation baselines.

6. **Alternatives:** Expert fixed queue, cheapest validity repair, no purchase, simple round-robin acquisition.

7. **Expected benefits:** Potentially less wasted data acquisition; reveals when evidence is useful only jointly; no actual ROI estimate.

8. **Failure modes:** Invented priors produce authoritative-looking rankings; nominal VOI can ignore misspecification, rare failures or wider research value; bundle search can explode.

9. **Scientific/economic justification:** Only buy evidence when expected or robustly defensible incremental benefit exceeds all acquisition/maintenance costs; separate scientific utility.

10. **Data/compute:** Small audit of existing decisions and feed costs; actual time/retention logs; CPU enumeration before probabilistic/learned machinery.

11. **Integration:** Research proposal metadata and trial_governance.py; no changes to collection/authority permissions; retain raw-versus-as-known identity.

12. **Effort/maintenance:** Planning estimate 8–24 hours for worksheet and retrospective audit, then 2–6 weeks of passive outcome observation; no paid feed assumed.

13. **Prerequisites:** Named decision and horizon; available next-best action; constraints and data rights; freeze priors/ranges and evaluation role.

14. **Compatibility/security/licensing:** No external data purchase or credentials without authorization; acquisition scores cannot change accepted scopes.

15. **Verification/acceptance:** H-STR3: predeclared data/bundle ablation changes useful held-out decisions or reduces defensible uncertainty enough to exceed observed cost; stop if ranking is prior-sensitive or no action changes.

16. **Confidence/evidence quality:** Exact examples are high-confidence existence results; empirical benefit and local complementarity low-confidence/unmeasured.

17. **Timing:** Now as a transparent research-selection aid; automated allocator later only if measured scarcity warrants it.

**Noncompensable gate:** Do not infer data ROI, scheduler superiority or actual complementary streams from synthetic exact examples; no invented probabilities presented as observations.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 3 |
| financial economic value | UNVERIFIED |
| scientific value | 4 |
| architectural value | 2 |
| practical usefulness | 3 |
| evidence strength | 4 |
| confidence | 3 |
| implementation feasibility | 3 |
| required effort | 1 |
| data readiness | 1 |
| maintenance burden | 1 |
| operational risk | 1 |
| security implications | 1 |
| strategic importance | 4 |
| differentiation potential | 2 |
| opportunity cost | 1 |

## STR-P04 — Treat research branches as bounded options and retire losing ownership

**Disposition:** Unify / Refine / Retire

1. **Problem/opportunity:** Concurrent-trial limits control quantity but do not price owner attention, recurrent maintenance or opportunity cost across product futures.

2. **Sources/evidence:** STR90 two-trial governance and separate capacity 16 FIFO; STR01 termination/focused-pivot experiment; STR91 complement/expiry limits.

3. **Foundations:** Resource-constrained project portfolios, sequential evidence decisions and explicit alternative use of hours.

4. **Current capabilities/limits:** Registered trials, retained negative outcomes and roadmap stop rules already exist. Branch maintenance and user-value criteria are not measured here.

5. **Proposed approach:** Attach a budget cap, decision owner, expiry, next-best alternative and continue/stop criteria to each branch; unify with existing records; retire active reachability after documented parity and preserve artifacts.

6. **Alternatives:** Keep current trial limits unchanged; manual monthly review; archive all new work without a scheduler.

7. **Expected benefits:** Anticipated lower scope drift and clearer scientific/educational versus commercial objectives.

8. **Failure modes:** Rigid caps can prematurely stop high-value slow research; automated scores can game trial definitions; retirement can break historical reproducibility.

9. **Scientific/economic justification:** A negative result is useful only if it changes allocation or improves knowledge; sunk costs do not justify continuation.

10. **Data/compute:** Maintainer time logs, dependency/reachability inventory, current trial identities; no extra compute.

11. **Integration:** PRODUCT checkpoint, roadmap, services/trial_governance.py and experiment_registry.py; keep worker scheduling distinct.

12. **Effort/maintenance:** Planning estimate 8–20 hours for first branch inventory; recurring review bounded by owner budget, not a new process team.

13. **Prerequisites:** Existing owner constraints stay intact; classify active/frozen/reference/archive and necessary recovery dependencies.

14. **Compatibility/security/licensing:** Preserve security controls and historical artifacts; no governance/safeguard change authorized by this recommendation.

15. **Verification/acceptance:** H-STR4: compare forecast versus actual hours and decision outcomes over one option window; each continuation supplies new decisive evidence; stop branches breaching cap without justified evidence.

16. **Confidence/evidence quality:** High confidence in need to separate quantities and objectives; medium in incremental process value; financial saving unverified.

17. **Timing:** Now as lightweight metadata/review; retire only demonstrably unused/nonessential runtime paths after dependency checks.

**Noncompensable gate:** Trial bookkeeping cannot alter multiplicity, consume holdouts repeatedly, relax authority or delete the evidence needed to reproduce a result.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 3 |
| financial economic value | UNVERIFIED |
| scientific value | 3 |
| architectural value | 3 |
| practical usefulness | 3 |
| evidence strength | 3 |
| confidence | 3 |
| implementation feasibility | 4 |
| required effort | 1 |
| data readiness | 2 |
| maintenance burden | 1 |
| operational risk | 1 |
| security implications | 1 |
| strategic importance | 4 |
| differentiation potential | 1 |
| opportunity cost | 1 |

## STR-P05 — Explore a robust decision laboratory after task validation

**Disposition:** Experiment / Extend

1. **Problem/opportunity:** Point estimates and nominal model rankings can hide fragile decisions under uncertain cost, liquidity, data availability and model structure.

2. **Sources/evidence:** STR06/07 robust decision methodology; ROOT01 decision-focused learning mixed results; G1/G3/G4/RL1 conditional comparator results; STR90 local semantics.

3. **Foundations:** Scenario-based vulnerability analysis, regret/satisficing and explicit model/parameter sensitivity.

4. **Current capabilities/limits:** Cost/risk, paper replay, portfolio and evidence components exist; no comprehensive decision-robustness workflow or user value validated.

5. **Proposed approach:** For one declared decision, compare baseline and alternatives across plausible cost/availability/impact scenarios; return failure regions and minimum evidence that could reverse a conclusion.

6. **Alternatives:** Simple worst-case bounds; deterministic sensitivity table; ordinary forecast-then-optimize; external modeling tools.

7. **Expected benefits:** Potential scientific differentiation through interpretable failure boundaries rather than a universal winning policy.

8. **Failure modes:** Chosen scenarios omit the real failure; overconservatism forces constant abstention; attractive maps imply false probabilities; computation consumes more than decision value.

9. **Scientific/economic justification:** Useful if it avoids material model-sensitive choices or identifies cost-effective evidence; no profitability inferred.

10. **Data/compute:** Rights-cleared trace, defensible parameter ranges, simple baseline and independent validation set; laptop CPU until measured load requires more.

11. **Integration:** Existing experiment scorecards and portable reports plus optional scenario driver; exact financial constraints remain independent.

12. **Effort/maintenance:** Planning estimate 60–160 hours for a narrow pilot after core semantics and user task are fixed; continuing scenario maintenance may dominate.

13. **Prerequisites:** One workflow, interpretable loss/constraints, scenarios justified by evidence, untouched evaluation and owner budget.

14. **Compatibility/security/licensing:** No automatic action or model-to-authority promotion; imported models/artifacts treated as untrusted inputs; preserve local data boundaries.

15. **Verification/acceptance:** H-STR5: improve predeclared held-out decision loss/robustness versus simple bounds after review/compute cost; reject if gains depend on chosen scenario weights or no user can interpret failure regions.

16. **Confidence/evidence quality:** Strong methodological basis; medium feasibility for narrow scope; low confidence of incremental local advantage.

17. **Timing:** Medium-term research option only after P01/P03 evidence; not the default near-term product.

**Noncompensable gate:** No robust-over-scenarios result is a calibrated probability, proof of exhaustive uncertainty coverage, economic edge or execution permission.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 4 |
| financial economic value | UNVERIFIED |
| scientific value | 4 |
| architectural value | 3 |
| practical usefulness | 3 |
| evidence strength | 2 |
| confidence | 2 |
| implementation feasibility | 2 |
| required effort | 3 |
| data readiness | 1 |
| maintenance burden | 3 |
| operational risk | 1 |
| security implications | 1 |
| strategic importance | 4 |
| differentiation potential | 3 |
| opportunity cost | 3 |

## STR-P06 — Test decision comprehension and selective friction

**Disposition:** Refine / Adapt / Benchmark

1. **Problem/opportunity:** Readable explanations and capability badges can still produce confident mistakes; more warnings can add cost without improving decisions.

2. **Sources/evidence:** STR02 primary HCI tables and limitations; STR90 EN/FA and exact monetary UI contracts; G5 task-comprehension proposal.

3. **Foundations:** Human-AI complementarity, counterbalanced task experiments and separation of preference from correctness.

4. **Current capabilities/limits:** Capability labels, paper limits and bilingual/accessibility commitments already exist; actual operator comprehension not measured in this track.

5. **Proposed approach:** Test current report versus a concise comparator/unknowns view and a selective before-advice judgment prompt on seeded unsupported conclusions.

6. **Alternatives:** Current interface, plain checklist, unaided baseline, or removing unnecessary model advice.

7. **Expected benefits:** Anticipated better recognition of invalid or unsupported claims without excessive routine effort.

8. **Failure modes:** Prompt fatigue, slower work, unequal benefits across expertise/language, selective task construction and automation bias.

9. **Scientific/economic justification:** A correct choice matters more than reported trust; small tests diagnose problems but cannot estimate rare operational incident rates.

10. **Data/compute:** Consent-based intended-user tasks, matched difficulty/order, response confidence and completion time; no personal financial data needed.

11. **Integration:** Existing portable report and research views; preserve correct EN/FA monetary rendering and authority boundary.

12. **Effort/maintenance:** Planning estimate 16–40 hours design/analysis plus actual user sessions; local owner N-of-1 acceptable only for local decisions.

13. **Prerequisites:** Define critical misconceptions and correct answers independently before observing responses; separate diagnostic pilot and confirmatory evaluation.

14. **Compatibility/security/licensing:** No hidden live actions, deceptive monetary outcomes or credential collection; synthetic mistakes labeled in research protocol and debriefed.

15. **Verification/acceptance:** H-STR6: reduce prespecified critical misclassification without unacceptable time/burden increase; no blanket adoption if subjective appeal rises but accuracy falls.

16. **Confidence/evidence quality:** Moderate external evidence with domain limitations; project-specific benefit unverified.

17. **Timing:** Short-term test on minimum artifact; apply only helpful intervention, not universal extra approvals.

**Noncompensable gate:** No small usability study certifies safety; do not remove independent controls or assume comprehension from accessibility tests.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 3 |
| financial economic value | UNVERIFIED |
| scientific value | 3 |
| architectural value | 2 |
| practical usefulness | 4 |
| evidence strength | 3 |
| confidence | 2 |
| implementation feasibility | 3 |
| required effort | 2 |
| data readiness | 2 |
| maintenance burden | 1 |
| operational risk | 1 |
| security implications | 1 |
| strategic importance | 3 |
| differentiation potential | 2 |
| opportunity cost | 1 |

## STR-P07 — Let a thin external-tool workflow replace nonessential custom ownership

**Disposition:** Benchmark / Integrate / Replace (conditional)

1. **Problem/opportunity:** A broad intelligence or research build may duplicate mature commodity capabilities and incur ongoing provider/framework maintenance.

2. **Sources/evidence:** STR16 pinned OpenBB Apache2.0 LICENSE/README and provider-URL repair commit; G2 pinned engine/optimizer matrix; STR90 local financial semantics.

3. **Foundations:** Comparative lifecycle cost with mandatory semantic conformance, reversible migration and portability.

4. **Current capabilities/limits:** Small runtime and useful custom semantics already exist; no measured workload speed or external integration cost established.

5. **Proposed approach:** Run one representative read-only workflow using current system and existing tools, with local semantics/evidence exported; measure setup, defects, steps, refresh and exit effort; permit true component retirement.

6. **Alternatives:** Stay native; spreadsheet/notebook; one-way data export; no platform build.

7. **Expected benefits:** Potentially lower ownership cost and quicker access to commodity data/modeling features; no measured speed or ROI claim.

8. **Failure modes:** Glue code becomes a second platform; upstream changes or data rights dominate; losing as-known semantics invalidates comparison.

9. **Scientific/economic justification:** Adoption wins only with equal necessary correctness and lower full workflow burden; license permissiveness alone is insufficient.

10. **Data/compute:** Representative fixed dataset/trace and task; ordinary isolated environment; no paid account needed for initial comparison.

11. **Integration:** Optional adapter at research edge; portable_report/manifest and independent oracle interfaces; never custody or funded ledger.

12. **Effort/maintenance:** Planning estimate 24–80 hours for one comparator and maintenance simulation; cap migration study before expanding.

13. **Prerequisites:** Pin exact component/version; define must-preserve semantics; include rollback/export and operator learning cost.

14. **Compatibility/security/licensing:** OpenBB pin 97d575ea360144bafb71e986040f27f9df5d6cef declares Apache2.0; stale FAQ AGPL wording not applied to that pin. Transitive licenses and data rights still require actual-use check.

15. **Verification/acceptance:** H-STR7: exact required outcomes and no hidden network/cost/authority behavior; owner-time benefit clears chosen minimum after migration; stop on invasive fork or unexplained semantic mismatch.

16. **Confidence/evidence quality:** High confidence in license/source observation; medium in comparator rationale; external tool performance and compatibility unmeasured.

17. **Timing:** One bounded comparison now if a concrete task exists; replacement only after evidence, not from framework popularity.

**Noncompensable gate:** No savings, license or framework capability can compensate monetary/temporal mismatch, data-rights failure or authority expansion.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 3 |
| financial economic value | UNVERIFIED |
| scientific value | 2 |
| architectural value | 4 |
| practical usefulness | 3 |
| evidence strength | 3 |
| confidence | 2 |
| implementation feasibility | 3 |
| required effort | 2 |
| data readiness | 2 |
| maintenance burden | 2 |
| operational risk | 2 |
| security implications | 2 |
| strategic importance | 4 |
| differentiation potential | 1 |
| opportunity cost | 2 |

## STR-P08 — Make execution, broad intelligence and no-build separate branch decisions

**Disposition:** Defer / Reject (unjustified breadth) / Preserve (local option)

1. **Problem/opportunity:** The autonomous-agent goal can pull a small research project into incompatible operational, data and product obligations; a failed trading case does not prove a fallback market.

2. **Sources/evidence:** STR90 documented source/installed/qualified/armed distinctions and no customer claims; STR03 discovery; STR01 evidence-based termination; G3/RL/G5 limits.

3. **Foundations:** Strategic alternatives, noncompensable prerequisites, opportunity-cost comparison and explicit option value.

4. **Current capabilities/limits:** Current system is observation/paper with disarmed funded boundary; a dated checkpoint and scope freeze already exist.

5. **Proposed approach:** Keep distinct business/science cases for F1–F7. Continue only the branch with measured recurring value or explicitly funded scientific purpose; preserve no-build and external adoption as legitimate outcomes.

6. **Alternatives:** Narrow personal tool; standalone conformance pack; existing data platform; archived research and manual workflow.

7. **Expected benefits:** Potential avoidance of costly unsupported scope, plus clearer long-term vision tied to evidence.

8. **Failure modes:** Prematurely stopping may lose useful learning; overly broad ambition can hide missing users; merging branch criteria creates false permission.

9. **Scientific/economic justification:** Execution needs observed workload and economic feasibility; broad intelligence needs repeated unresolved questions; neither follows from code completeness.

10. **Data/compute:** Owner objectives/budget, actual user task evidence, scope-specific rights and operations prerequisites; no additional compute until branch selected.

11. **Integration:** PRODUCT/roadmap decision records and separate research registry; no implementation or authority mutation during this investigation.

12. **Effort/maintenance:** Planning estimate 4–12 hours to record branch choices and reopening conditions; substantive futures require separate costed programs.

13. **Prerequisites:** Respect current user instructions, checkpoint and zero funded-loss authority; research recommendations do not change them.

14. **Compatibility/security/licensing:** No funded probe, deployment, external messages, user recruitment or new data contract authorized by the review itself.

15. **Verification/acceptance:** H-STR8: at a predeclared review, select continue/stop using actual task benefit, full cost and prerequisites; absent evidence choose local minimal maintenance or no further build, not endless pivoting.

16. **Confidence/evidence quality:** High confidence that current demand/ROI/operational authority are unestablished; ranking of future value remains uncertain.

17. **Timing:** Now for strategic framing; defer execution/broad expansion; reject universal autonomous-finance build without separate evidence and resources.

**Noncompensable gate:** Market edge, user value, scientific value and operational authority are separate tests; no weighted score or optimistic future substitutes for a failed hard prerequisite.

| Axis | Ordinal assessment |
|---|---|
| expected impact | 4 |
| financial economic value | UNVERIFIED |
| scientific value | 2 |
| architectural value | 3 |
| practical usefulness | 3 |
| evidence strength | 3 |
| confidence | 3 |
| implementation feasibility | 4 |
| required effort | 1 |
| data readiness | 2 |
| maintenance burden | 1 |
| operational risk | 1 |
| security implications | 1 |
| strategic importance | 4 |
| differentiation potential | 1 |
| opportunity cost | 1 |

