# G5 — Safety, assurance, security, reliability and human factors

**Conclusion:** preserve TradingGYM’s conservative authority and accounting boundaries. Its most valuable next safety improvement is a clearer, testable connection between a claim, the evidence supporting that claim, the environment in which it was observed, and the action it actually permits. Additional checks help when they resolve a specific missing assumption. More green checks or a more sophisticated policy cannot make an unobserved venue fact known.

The strongest practical direction is a trustworthy research observatory with a small, separately governed execution boundary. Local venue knowledge, exact quantities, evidence histories and English/Persian presentation could differentiate that product. Funded autonomy is not a necessary consequence of those strengths.

This is selected independent research, not a certification, penetration test, exhaustive code audit or installed-host qualification. All proposed implementation and operational changes remain recommendations. No repository files, credentials, services, venue accounts or permissions were modified.

## 1. Independence and evidence boundary

The outside-in baseline was frozen before implementation, historical audits or another review were read:

- Baseline: `07-safety-independent-baseline.md`.
- SHA256: `662a9b119c4c503e1eed446968f1e1a4e6174910f11e9b243f575effd979ed09`.
- Repository pin: `3459570ee606ccaf9a794bd7588503891012242f`, checked locally.
- External retrieval date: 2026-12-08.
- After freezing, G2’s engineering report was read for handoff. Its framework inventory was not duplicated; safety conclusions were checked against relevant source/configuration.
- Executed work: one independent finite synthetic observation model. No TradingGYM suite or installed application was executed by G5.
- Complete structured assessment: nine recommendations, each with 17 assessment fields and 16 ordinal dimensions, in `07-safety-recommendations.json`.
- Source register: 15 external sources plus a pinned repository inspection record in `07-safety-sources.json`.

| Evidence class | Established here | Not established here |
|---|---|---|
| Source presence | Selected financial, authority, recovery, updater, UI and test code read | Every path is connected or correct |
| Configured checks | Actual `validate.yml`, relevant dependency/test definitions and browser gate read | Every gate passed at this commit |
| Executed result | 120 finite synthetic cases, complete traces and counterexamples retained | Rust implementation refinement or real venue behavior |
| Installed behavior | None independently observed | Current Windows identity, ACLs, service state, binaries or venue permissions |
| Human factors | Task protocol designed; existing source-level accessibility support identified | Actual participant comprehension or usability benefit |
| Financial authority | None granted | Profitability, production readiness, venue protection or permission to trade |

Repository facts below cite **SAF-090**, whose read-depth inventory is explicit. Paths are relative to the pinned repository. External source IDs resolve to the annotated references in section 12 and the JSON register. A selected excerpt or official abstract is not described as a full-paper replication.

## 2. What the outside-in review changed

The baseline prioritized authority, financial conservation, time and units, degraded states, independent risk, scientific claim limits, release trust, recovery, human understanding and maintainable scope. Inspection showed that many sensible first steps already exist. Recommending that TradingGYM simply “add risk gates,” “use exact money,” “add chaos tests,” or “support RTL” would miss those foundations.

The remaining question is often the boundary of an existing mechanism. A balance receipt can be durably recorded while its upstream snapshot age remains unknown. A STOP acknowledgement can establish that a local control was received without canceling a venue order. A successful synthetic restoration can establish fixture portability without establishing survival of the owner’s laptop. A signature can authenticate some bytes without proving they match bytes parsed earlier. An accessibility scan can check rendered rules without testing financial comprehension. The repository already acknowledges several of these distinctions; make that honesty systematic. [SAF-090]

### Capability map

| Baseline capability | Source/configuration observed | Assessment and remaining evidence |
|---|---|---|
| Separate authority | Native helpers, OS-derived identities, protected intent and DISARMED documentation | Preserve. Pure permission functions are not caller authentication; current installed qualification was not observed. |
| Exact financial meaning | `available.rs`, `balance_receipts.rs`, `native_risk.rs`, decimal-string UI formatting | Preserve conservative rounding, fees and own-fill accounting. Verify every adapter’s currency/unit epoch, metadata version and timestamp semantics. |
| Durable effect lifecycle | `native_effect.rs` records send transitions; uncertain first-byte outcome retains holds | Strong source design. Confirm actual durable/transport refinement through targeted fault traces before an installed guarantee. |
| Independent risk | Own-order matching, complete open-order sets, fees and depth-based liquidation marks | Preserve. Modeled liquidation value is not a guaranteed exit or maximum future drawdown. |
| Observation fencing | Credential/runtime/activity fences; two durable matching single-flight reads; restart clears pair | Handles important local races. Does not authenticate source age or exclude unseen outside activity. |
| Reconciliation | Unknown outcomes block/restrict admission; settlement needs terminal evidence and a later balance pair | Preserve. Complete venue truth and order-page semantics remain external premises. |
| Model testing | Hypothesis financial-store state machine, fake-venue chaos and mutation gates | Existing capabilities. Extend only to a demonstrated gap. |
| Release integrity | Fixed bundle, executable read leases, signatures after key pinning, stopped/disabled updates | Preserve. Inspect manifest same-byte binding; separate initial trust, replay and deliberate rollback. |
| Recovery | Authenticated encrypted archives, read-only chain inspection, no-overwrite target, cross-runner synthetic job | Preserve. Owner-host/off-machine survival remains a separate, owner-declined scope. |
| Operational health | Feed age, disk runway, backup age, incident runbook and escalation definitions | Add ownership and delivery/recovery evidence where needed; process uptime is insufficient. |
| EN/FA accessibility | `bdi` isolation, exact amounts, ISO datetime metadata, safe dialog focus, responsive/keyboard checks | Preserve. Human comprehension and assistive-technology task success remain unmeasured. |
| Claim maintenance | Dated source/installed distinctions spread across docs and views | Unify a small evidence register; invalidate relevant claims after environmental changes. |

All rows are source/configuration observations unless separately identified as the synthetic experiment. Older installed receipts described in project documentation were not re-examined. [SAF-090]

## 3. Safety reasoning: claims, assumptions and losses

### A small assurance case

Start with a limited claim: **“This identified research build does not issue funded effects through its research interface, and displayed financial conclusions identify relevant evidence limits.”** Decompose it into authority, financial meaning, provenance, recovery and presentation. Each claim needs an owner, observation, validity conditions and contrary evidence.

A future effect-capable build needs a distinct claim about named binaries/configuration, principals, account/venue, instruments and bounded operations. It cannot inherit permission through a mode label. NASA’s dynamic-assurance discussion motivates reconsidering arguments when operations change; the presentation itself is not evidence that this project is safe. [SAF-014]

An economical claim record contains the hazard, component/effect boundary, owner, assumptions, evidence identity and scenario, counterexamples, invalidation triggers and exact permitted action. A versioned table and JSON schema are sufficient. An assurance-management service or aerospace certification process is unnecessary.

STPA’s useful transfer is to consider hazardous interactions even when each component follows its local requirements. Its unsafe-control categories include missing, inappropriate, mistimed and incorrectly sustained actions. The table below is a reviewer-designed application, not a completed STPA workshop. [SAF-006]

| Loss or hazard | Example unsafe interaction | Required claim/evidence |
|---|---|---|
| Unintended financial exposure | Prepared intent is treated as permission, or old permission survives a runtime change | Effect boundary validates current identity, epoch, exact intent and time |
| Duplicate or unaccounted effect | Lost acknowledgement is retried while the first order may exist | Durable identity, uncertain-state retention and authenticated reconciliation |
| Incorrect financial interpretation | Toman/rial or unit epoch changes while a numeric amount remains unchanged | Instrument/unit identity and explicit migration |
| Unsupported research conclusion | Exact P&L appears certain despite missing fills, stale inputs or selected trials | Evidence and model assumptions accompany the quantity |
| Exposure persists during “stop” | Local submission halts while external orders or positions remain | Separate STOP receipt, local containment, venue cancellation and liquidation evidence |
| Lost irreproducible research | Local backup and laptop disappear together | Honest failure-domain coverage and accepted exception |
| Wrong operator decision | RTL reorders a sign/identifier or tooltip-only precision hides a loss | Task-level financial comprehension and accessible exact-value retrieval |

**Fail closed is not a universal financial safe state.** Blocking new actions protects admission but may leave exposure in place. Automatically selling can introduce slippage, fees, duplication or an unauthorized action. The Simplex/runtime-assurance analogy separates performance policy from monitor and fallback. Its guarantees depend on model and timing assumptions; an aircraft braking example does not supply a market safe set. Deterministic abstention or a restricted mode is often the suitable fallback. Protective exits need their own authority and venue evidence. [SAF-009; SAF-090]

### Noncompensable gates

Expected returns, feature count or priority scores cannot offset unknown authorization, unresolved external effects, ambiguous currency units, evidence leakage, exposed secrets or an unsupported recovery claim. Financial hard constraints do not have an SRE error budget. An RL reward penalty does not enforce a forbidden operation. A model may propose; the independent authority and accounting boundary still decides whether an effect is admissible.

## 4. Executed experiment: fresh local receipts can remain ambiguous

**Question:** can two matching, locally fresh and durably recorded balance observations identify current free quote cash when upstream caching and unseen external activity are permitted?

The independent model starts with two quanta, permits cash reductions at three later instants, allows two reads to return prior snapshots, and considers requests of one or two quanta. Distinct local request identities, durable matching journal copies and locally fresh receipt times are held true. It omits the rest of the Rust executor and real venue mechanics.

The frozen preregistration is `07-safety-model-preregistration.json`, SHA256 `61fc9c49119e5f4f2161e79d912ce2f97da7a493091835c30907883a088b32ad`. The first run failed its expected-count assertion: the preregistration counted 20 nonincreasing trajectories rather than 10. The domain, hypotheses and comparison policies did not change. The correction, prior code digest and failed assertion are retained in `07-safety-model-revision.json` and the execution log. The corrected enumeration has **120 cases**.

| Abstract policy | Admissions | Admissions with insufficient current cash | Denials despite sufficient current cash |
|---|---:|---:|---:|
| Two matching locally fresh receipts | 73 | 48 | 5 |
| Also require second snapshot current at its receipt | 14 | 7 | 23 |
| Complete venue version checked atomically with reservation | 14 | 0 | 16 |
| No new authority | 0 | 0 | 30 |

These are combinatorial counts within a deliberately adversarial finite domain. **They are not probabilities, market failure rates, measured financial losses or performance estimates.** The ideal version comparator assumes complete venue-issued versions and atomic reservation/effect semantics. A local sequence number does not create that capability.

The useful witness is simple. World A has free cash `2 → 1 → 1 → 1`; World B has `2 → 1 → 0 → 0`. Both return `(1, 1)` at the same local receipt times, by returning the earlier snapshot for the second read. A one-quantum proposal sees identical evidence, but only World A still has that cash. A second witness, `2 → 1 → 1 → 0`, shows that even a current second read can become obsolete before the effect. Polling faster alone does not close that boundary.

The result corroborates the limitation already stated in `native-order-lifecycle.md`: local receipt order cannot establish upstream snapshot age. It does not show that the venue caches responses, the actual account has outside activity, native admission passes, or an exchange permits overspending. It supports explicit observation assumptions and narrowly qualified claims. [SAF-090]

Runnable Python, frozen config, correction provenance, all JSONL traces and results are retained. No larger state space or parameter search was added. Finite exploration and implementation refinement remain different activities, as Lamport’s model-checking treatment makes clear. [SAF-015]

## 5. Concrete security and test findings

### Bind release authorization to one byte sequence

The updater preserves a fixed complete executable set, bounded manifest shape, leased executable streams, stopped/disabled preconditions, retained old code and an incomplete-update marker. Once an administrator pins a key, ECDSA verification is required. [SAF-090]

The inspected source parses the hash manifest into `$expected`, later reopens it inside `Test-ManifestSignature`, and later copies its path into retained `bundle.sha256`. No equivalent single manifest-byte snapshot is apparent. If an input path can change concurrently, the parsed, verified and retained strings may differ. This is a **conditional source-level TOCTOU hypothesis**, corroborating a concern independently raised in the parent’s prior audit after G5 made the source observation. G5 did not demonstrate a Windows exploit. The narrow remedy is to parse, verify and retain the same bounded, protected bytes.

The hash/name manifest has no release sequence or expiry. TUF separates authenticity, rollback/freeze resistance and key-compromise recovery; it does not install software or bootstrap initial trust. Borrow those distinctions now. Adopt a full client only if automatic or multi-host distribution justifies the operating burden. Preserve explicit intended rollback policy rather than making every old binary automatically unauthorized. [SAF-004]

### Standalone policy helpers are not installed protection

The inspected `fencing.rs` and `spot_lifecycle.rs` symbols had definitions/tests but no non-test caller found in the searched executor/research source. The fencing helper constructs SHA256 over a payload followed by a key under a field named `hmac_or_sig`; it is not standard HMAC or a public-key signature. It also lacks explicit future-signed-time refusal. Those observations justify labeling, isolating or retiring a demonstration guarantee and using a reviewed standard construction before integration. They do **not** establish an active custody vulnerability. [SAF-090]

### Preserve verification machinery and strengthen evidence retention

`validate.yml` installs Python research and verification groups, so optional Hypothesis/oracle imports should not casually be described as omitted from the main job. It defines critical/weekly mutation checks, Rust Linux/Windows jobs, native identity checks, restricted service integration, SBOM/audits, fake-venue chaos output and a synthetic archive produced on Linux then restored on Windows. The financial-store state machine exercises reserve/release and restart/retry conservation. These are existing assets. [SAF-090]

The browser smoke loader catches missing axe input and continues without it. When loaded, it scans nine routes in English/Persian and light/dark modes; critical violations fail, serious violations are logged. This does not show that serious violations currently exist. Linux CI explicitly installs axe; the Windows browser job does not. In the inspected workflow/upload paths, no explicit upload of the browser report/screenshots follows the smoke run. Broader artifact collection was not traced. Required jobs should distinguish “not run” from pass and retain their evidence. [SAF-090]

## 6. Recovery, reliability and responsibility

**Preserve the accepted scope.** `gym-core/docs/disaster-recovery.md` records an operational exception dated **2026-11-16**, tasks G007/O002: the owner canceled automated off-machine scheduling and second-machine restoration. It describes an unprotected loss window after the last manual copy and says not to silently enable remote schedules. `native-order-lifecycle.md` describes a local protected backup and explicitly does not require a second-host restore. This review changes neither decision. [SAF-090]

| Recovery evidence | Supports | Does not support |
|---|---|---|
| Local authenticated decrypt/chain check | Integrity of the tested snapshot/local procedure | Survival of the same host/disk failure |
| Synthetic Linux-to-Windows CI restore | Cross-runner portability of the fixture and tested implementation | Owner’s current data, key custody, independent retention or actual host permissions |
| Owner-host/off-machine rehearsal | Only the specific retained data, identities, locations and measured time | All future changes or all failure scenarios |

Current docs explain no-overwrite restoration, independent manifest trust, host-bound credentials and sampled versus full raw-segment verification. Preserve those distinctions. Reconcile status displays with the accepted exception, record owner/review triggers and avoid a broader disaster-recovery claim. Any future storage/host expansion needs its own scope decision; there is no reason to request approval for it during this research. [SAF-090]

NIST SP 800-61r3 treats incident preparation, detection, response and recovery within ongoing risk management. For this single-operator product, adapt a short incident table with a responsible person, permitted immediate action, evidence to preserve and recovery completion condition. A corporate response bureaucracy is unnecessary. [SAF-007]

Measure usable-data decision windows, unresolved order/hold age, stale qualification and supported recovery scope. SRE multiwindow alerting offers a way to reduce noisy or delayed notifications, but Google’s numerical burn-rate examples are not trading defaults. Never let a health remediation agent retry an uncertain order. [SAF-008]

## 7. Human factors and EN/FA financial meaning

The UI already uses exact decimal strings, BigInt display rounding, bidi-isolated identifiers/amounts, canonical ISO timestamps in `datetime`, and cancellation as the default dialog focus. Browser smoke covers keyboard, language, mobile geometry and stale-source recovery cases. Preserve these strengths. [SAF-090]

The unanswered question is whether a person makes the correct decision under uncertainty. WCAG 2.2 includes meaningful reading sequence, non-color information, input-error help, financial/data error prevention and programmatic status messages. The 2026 internationalization Group Note and 2025 Arabic/Persian Draft Note complement it with directionality guidance; they have different statuses from a W3C Recommendation. Neither substitutes for task observation. [SAF-010; SAF-011; SAF-012]

The proposed study in `07-safety-human-study-protocol.md` uses synthetic read-only tasks and a plain text/table comparator. Participants distinguish negative/positive amounts, tiny rounded losses, quote units and unit epochs, Tehran/UTC instants, marked/realized value, unknown/zero data, observed/spendable cash, prepared/submitted/uncertain orders, and source/synthetic/installed evidence.

Make exact amounts retrievable by keyboard and assistive technology rather than relying solely on hover text. Test whether mirroring visual layout changes the meaning of time, positive/negative direction or order-book sides. These are test questions, not asserted present defects. No participants were recruited, sessions occurred or outcomes measured. A formative sample identifies issues; it cannot certify population-wide safety. Preference alone is not the appropriate success measure.

## 8. Recommendations and disposition

The complete 17-field assessment and 16-axis ordinal scores are in `07-safety-recommendations.json`. Scores use low/medium/high judgments; costs and introduced risk have the opposite orientation from benefits. **There is no weighted total.** Each recommendation has a noncompensable gate. All operational/economic benefits are expected, except the finite-model findings measured above.

| ID | Recommendation | Disposition | First acceptance condition |
|---|---|---|---|
| R01 | Make assurance claims expire with their evidence | Preserve, unify, refine | High-consequence claims resolve to scoped evidence; relevant build/config changes invalidate installed status. |
| R02 | Specify observation/effect assumptions | Preserve, refine, experiment | Matching local reads never imply authenticated source age or atomic venue reservation. |
| R03 | Verify transitions and isolate demonstrations | Preserve, unify, refine, retire | Model invariant maps to an effect path; deliberate guard removal is caught by a behavioral test. |
| R04 | Bind release authorization to one manifest sequence | Refine, adapt; defer full framework | Concurrent replacement cannot separate parsed, verified and retained manifest bytes. |
| R05 | Preserve the accepted recovery ceiling | Preserve, refine; defer expansion | Local/synthetic/owner-host status agrees everywhere; declined backups are not reinstated. |
| R06 | Measure useful evidence with owned response | Refine, adapt | Actionable status has an owner and permitted response; uncertain effects are not retried. |
| R07 | Test EN/FA comprehension/accessibility | Preserve, refine, experiment | High-consequence interpretations are tested against plain text/table; critical errors block the relevant claim. |
| R08 | Tailor security to actual local actors/inputs | Preserve, refine, adopt | Each route/import has an actor/data classification; private material does not silently enter public routes. |
| R09 | Report uncertainty with financial meaning | Refine, adapt, experiment | Scenario ranges, statistical uncertainty and categorical unknowns remain distinct. |

R01 supplies ownership and claim vocabulary. R02 exposes an external assumption that local engineering cannot wish away. R03 connects models and implementation. R04 protects the release identity. R05/R06 handle lost or degraded conditions. R07 checks the human decision boundary. R08 preserves intended data/authority scope. R09 explains when exact arithmetic still rests on uncertain inputs.

The proposals preserve the small runtime and Python research/protected Rust separation. Unifying semantic definitions must not merge paper and funded authority or remove independent numerical checks. The best simpler comparator is often a reviewed table, a targeted fixture or an explicit unknown—not a new service.

## 9. Cross-disciplinary learning and alternative futures

| Discipline/resource | Transfer | Concrete project adaptation | Limit/stopping rule |
|---|---|---|---|
| System safety / STPA | Unsafe interactions, timing and missing feedback | One loss/control-action table per consequential workflow | Stop if paperwork adds no new hazard, assumption or test. |
| Runtime assurance / Simplex | Independent monitor and fallback | RL/human proposals share deterministic admission restrictions | A liquidation is not a physically guaranteed safe fallback. |
| Formal specification / TLA+ | State bounds, invariants, liveness, refinement | Small model for an interleaving existing tests cannot explain | Do not imply the Rust/OS/venue implements an unlinked model. |
| Measurement science / GUM | Quantity, model, input uncertainty and correlation | Compact uncertainty budget for one research conclusion | Unknown validity is not a Gaussian error term. |
| SRE / incident response | User-impacting measures, actionability, ownership | Data-window quality and unresolved-exposure age | Do not budget financial violations or install a large stack without need. |
| HCI / internationalization | Reading sequence and task performance | EN/FA meaning with accessible exact values | Translation completeness/no overflow does not establish comprehension. |
| TUF / update security | Origin, version freshness, key rotation, rollback | Same-byte manifests first; distribution controls when needed | No automatic platform without a real distribution requirement. |

GUM-1 emphasizes defining the quantity and input model before propagating uncertainty. The useful financial adaptation separates sampling error, execution sensitivity, data quality and unsupported premises. Correlated costs need joint treatment; a stress range is not automatically a confidence interval. This is a methodological transfer, not metrological certification of financial models. [SAF-013]

### Coherent futures

1. **Conservative research observatory — preferred now.** Preserve read-only data, reproducible paper evidence and clear EN/FA reporting. Compare against notebooks plus reviewed reports. Measure unsupported decisions and researcher effort.
2. **Assurance-oriented simulation laboratory.** Use exact semantics, event history and failure fixtures to compare policies under operational uncertainty. Differentiate through reproducible counterexamples. Stop fidelity expansion when observed data cannot validate it.
3. **Thin research interface over an external engine.** G2’s comparators can test whether adoption reduces maintenance without losing local unit/venue semantics. Require transition conformance and explicit permission boundaries.
4. **Narrow qualified execution service — conditional future.** One venue/account/instrument scope, owned operations, evidenced permission and recovery limits. A distinct business case and separate authority are prerequisites not supplied here.
5. **General autonomous platform — defer.** Multiple self-modifying agents, distributed control and automatic recovery multiply assumptions before existing evidence gaps close. No measured scale/unique task justified that direction in this track.

Useful learning should become a small reproducible artifact: a failure trace, claim record, sensitivity table or comprehension task. Reading more frameworks is not itself advancement.

## 10. Experiments and sequencing

The detailed backlog is in `07-safety-experiment-backlog.md`. Priorities are conditional, not a fixed funding plan.

| Horizon | Work | Acceptance/stopping rule |
|---|---|---|
| Immediate | R01 register, R04 same-byte design, R05 exception/status reconciliation | Close a concrete inconsistency; stop adding unused schema fields. |
| Short term | One R03 transition family; R06 tabletop; R07 formative tasks; R08 actor/import map | Preserve minimized failures; stop optional expansion after the named risk is resolved. |
| Medium term | R09 uncertainty prototype and read-only venue-semantic study if separately scoped | Beat a plain assumptions table on task accuracy; retain unknowns when evidence is unavailable. |
| Conditional future | Broader release framework, new recovery scope, effect-capable integration | Require an explicit use case, owner capacity and separate authorization. |

The highest-marginal safety data is operational truth: venue source/version meanings, complete authenticated order/fill/fee observations, exact instrument metadata, retained restore receipts and actual task errors. Another predictive feature has lower safety value while those facts remain unknown. This is an inference, not measured ROI.

Reject immediate whole-system formal verification, proprietary cryptographic constructions, probabilistic permission inference, autonomous uncertain-order retries and reward-only financial constraints. Defer distributed recovery agents, another monitoring platform and broad live-venue expansion. Reconsider them only with a specific unmet requirement and an economical comparator.

## 11. Residual questions and limitations

Consequential unknowns include:

- Which binary/configuration/principals are installed, and which dated receipts apply?
- Can the venue document source versions, complete order/fill pages and permission scope? Is the account exclusive, and what invalidates that assumption?
- Can an untrusted concurrent actor modify release inputs in the actual publication procedure? An isolated Windows test can resolve the conditional hypothesis.
- Which standalone policy helpers are intentional research contracts versus production candidates?
- Which independently retained manual backups exist under the accepted exception? Private backup/custody locations were not inspected.
- Who responds when the single operator is unavailable, and what restricted behavior is intended?
- Do Persian-speaking and assistive-technology users understand authority, units, time and uncertainty?
- Do release audits enumerate dependency groups/artifact formats actually included, including optional paths when used?

Potential omissions include uninspected code, Windows filesystem/identity behavior, actual endpoint caching/errors, economic opportunity costs, translation nuance and interactions outside the finite model. An assurance method can expose its assumptions but cannot guarantee the assumption list is complete.

The most ambitious defensible direction in this track is an evidence-producing laboratory for financial decisions under operational uncertainty, with a narrow independently governed action boundary. The best practical direction under limited resources is to make the existing research product easier to trust, explain, recover and maintain before widening authority.

## 12. Annotated primary references

Annotations are original and brief. Exact depth/status/limitations and browsing references are in the JSON register. No certification or legally applicable regulatory obligation is inferred.

- **[SAF-001] [NIST SSDF 1.1, SP 800-218](https://csrc.nist.gov/pubs/sp/800/218/final)** — Final, 2022. Selected role, release-integrity and vulnerability-root-cause practices inspected. A lifecycle vocabulary, not financial correctness evidence.
- **[SAF-002] [SSDF 1.2 draft](https://csrc.nist.gov/pubs/sp/800/218/r1/ipd)** — Initial Public Draft dated 2025-12-17 in the retrieved official index; not presented as final. Transition status checked.
- **[SAF-003] [OWASP ASVS](https://asvs.owasp.org/)** — Stable 5.0.0, 2025-05-30. Selected frontend/origin excerpts inspected; implementation should pin release text. Tailor web requirements to local HTTP/Windows custody.
- **[SAF-004] [TUF specification](https://theupdateframework.github.io/specification/latest/)** — 1.0.37, modified 2026-10-08. Scope, threat goals and selected metadata workflow read. Provides update trust mechanisms, not initial trust or installation orchestration.
- **[SAF-005] [FIX order-state changes, EP284](https://www.fixtrading.org/wp-content/uploads/download-manager-files/FIX-Latest-as-of-EP284-Order-State-Changes.pdf)** — November 2023 reference, not asserted newest FIX. Cancellation-race matrix inspected; local venue compliance is not assumed.
- **[SAF-006] [STPA Handbook](https://psas.mit.edu/get_file1.php?name=STPA_handbook.pdf)** — Leveson/Thomas, 2018. Introduction and unsafe-action categories inspected. No complete project workshop conducted.
- **[SAF-007] [NIST SP 800-61r3](https://csrc.nist.gov/pubs/sp/800/61/r3/final)** — Final April 2025, supersedes Rev. 2. Abstract/status read; used for lifecycle framing, not a complete control audit.
- **[SAF-008] [Google SRE, Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)** — Primary practitioner chapter. Multiple-window/burn-rate tradeoffs inspected; examples are not project defaults.
- **[SAF-009] [A Formal Verification Framework for Runtime Assurance](https://ntrs.nasa.gov/citations/20230017350)** — Slagel et al., NASA Formal Methods 2024. NTRS abstract/metadata read; full linked PDF retrieval failed. No theorem-level or market-performance claim.
- **[SAF-010] [WCAG 2.2](https://www.w3.org/TR/2024/REC-WCAG22-20241212/)** — W3C Recommendation, 2024-12-12. Selected semantics, input-error and status criteria read. Automated tests cannot establish whole-process conformance.
- **[SAF-011] [Internationalization Best Practices for Spec Developers](https://www.w3.org/TR/2026/NOTE-international-specs-20260807/)** — W3C Group Note, 2026-08-07. Language/direction/isolation guidance inspected; not a Recommendation.
- **[SAF-012] [Arabic & Persian Layout Requirements](https://www.w3.org/TR/alreq/)** — Group Draft Note, 2025-10-02. Scope/status read. Relevant language context, not a financial usability study.
- **[SAF-013] [JCGM GUM-1:2023](https://www.bipm.org/en/doi/10.59161/jcgmgum-1-2023)** — DOI 10.59161/JCGMGUM-1-2023. Selected uncertainty/model excerpts read. Finance requires explicit treatment of nonstationarity and unidentifiable premises.
- **[SAF-014] [Dynamic Assurance Cases](https://ntrs.nasa.gov/citations/20230007853)** — Denney/Menzies/Pai, 2023 presentation. Abstract/metadata only. Motivates change-sensitive assurance; no project efficacy evidence.
- **[SAF-015] [Specifying Systems](https://lamport.azurewebsites.net/tla/book-02-03-04.pdf)** and [author’s high-level TLA+ view](https://lamport.azurewebsites.net/tla/high-level-view.html) — Lamport. Finite-model/property/refinement excerpts inspected. G5 used Python enumeration, not TLC or a refinement proof.
- **[SAF-090] [Pinned TradingGYM source](https://github.com/AmirrezaFarnamTaheri/Trade/tree/3459570ee606ccaf9a794bd7588503891012242f)** — Selected full-file/excerpt inventory in the source JSON. Project documentation was not treated as installed observation.

## 13. Reproduction and handoff

Run `python 07-safety-observation-model.py` in the artifact directory with Python 3.10+ and no third-party packages. It reads frozen config and writes results/traces; it does not import the repository, contact a venue or change authority. The retained successful run used Python 3.12.16.

Deliverables: report; independent baseline/hash; source register; recommendation register; human-study protocol; experiment backlog; experiment config/hash/code/results/traces/revision/execution log. `07-safety-worklog.md` preserves incremental checkpoints. No long fetched source cache is required.

**Completion:** G5’s selected-source research, bounded experiment and recommendations are complete. Remaining installed/venue/human questions are explicit inputs to the final general and RL reviewers.
