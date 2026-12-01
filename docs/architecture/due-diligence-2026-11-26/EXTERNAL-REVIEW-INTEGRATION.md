# External reviewer integration and disposition

Date: 2026-11-26. Reconciled against `0a947c0a5c7666b77eaac361fcd596c4ce34d563` and the existing assessment. This supplement adopts useful mechanisms while preserving the distinction between external proposals, current source observations, and experimentally validated conclusions. It does not expand funded authority or change the owner's backup/checkpoint policies.

## Materials and coverage boundary

All four files in `External Reviewers/` were extracted and indexed, including HTML body content with scripts/styles excluded. Their complete texts remain available in the source folder; normalized copies are under `tmp/external-review-text/`. The extraction yielded 66 searchable chunks. The review covered their finding identifiers, architectural/operational themes, roadmaps, quantitative and ML/DL/RL proposals, and specific deeper allegations. The checks below re-examine selected material source claims. **This is not a claim that all 262 KB of reviewer prose or every suggested source branch received a fresh line-by-line semantic audit.** External assertions of “fully verified”, “proven edge”, or guaranteed improvements are not inherited as evidence.

| Source | Extracted characters / lines | Coverage and adopted role |
|---|---:|---|
| `review1_tradinggym_technical_due_diligence.txt` | 178,795 / 1,125 | Initial topology assessment; forensic addendum; STRIDE/FMEA and peer patterns; quantitative mathematics; ML/DL/RL architecture and staged roadmap |
| `review2_tradinggym_technical_due_diligence_part_1.html` | 47,752 / 490 | Seventeen F-* architecture/engineering/security/reliability/operations/product/governance findings and strategy priorities |
| `review2_tradinggym_technical_due_diligence_part_2.html` | 25,172 / 279 | Ten P2-* deeper runtime/GRU/SQLite/UI/PowerShell/governance allegations, repair dispositions and code-level blueprint |
| `review2_tradinggym_technical_due_diligence_part_3.txt` | 10,008 / 31 | Portfolio optimization, sequential inference, FX/regime/control, microstructure signals and risk-budgeted allocation proposals |

Source SHA-256 values respectively: `98f850e6b1d9ea5908e2d712af1b48906953d7ad2b1b3a4b319de1eef12e40ee`, `84c23abc5bb31f4cddbe076ed4fe8f6d07d996b0e39a8a3581363e9c1794e3b0`, `dbf4977583b1d6d1ebc416f098c0283498e72ca9f573b7b1248314be6463fa90`, `d33917cadd39b66c3b45d8ee44c0dde94360fff37989ebbce1bcd7d46b2d88b7`.

## What changes in the assessment

The external material reinforces the common evidence/accounting kernel, immutable model-and-engine cohorts, truthful monitoring, explicit release qualification, and contract-preserving decomposition. It adds useful work on executable model validation, native ledger lock timing, sanitized worker diagnostics, denomination types, model-risk governance, and pre-registered microstructure/risk experiments.

It does **not** justify declaring Nobitex alpha proven, treating kernel/lockfile separation as a demonstrated arithmetic divergence, inferring exploitability from an unsafe call or HTML interpolation alone, or replacing policy with a reviewer's preferred cloud/backup architecture. Several initial reviewer-one findings explicitly admit that only inventory/topology was available. Those are investigation leads, not confirmed vulnerabilities.

The main register remains 19 independently consolidated findings. The supplemental controls E01–E05 below are additional source-backed assessment items or qualification tasks, deliberately separate from that count. They should enter implementation planning before a release claims comprehensive model or runtime qualification.

## Reviewer-one disposition matrix

| Reviewer items | Disposition and integration |
|---|---|
| ARCH-01 separate Rust/kernel lockfiles | Adopt profile-specific audit, compatibility and SBOM checks. Separate PyO3 packaging is intentional and already audited in CI as a separate lockfile; separation alone does not prove semantic divergence. Do not force workspace unification without linker/build evidence. |
| ARCH-02 Windows coupling | Adopt platform interface boundaries and documented trusted computing base. Defer Linux/systemd/KMS port until deployment demand justifies a second security qualification surface. Portability is an opportunity, not a present malfunction. |
| ARCH-03 v1/v2 contracts | Adopt explicit compatibility/deprecation and canonical fixtures. Coexistence or equal fixture sizes do not prove downgrade ambiguity. Do not replace proven wire codecs with Protobuf merely to reduce file count. |
| ENG-01/ENG-02 monoliths/script sprawl | Adopt ownership map, entry-point profiles, pure reducers and shared study services. File size and script count are maintenance signals, not verified failures. F15/T01 and INVENTORY cover this. |
| ENG-03/ARCH-07 source test modules and fake/chaos code | Reject the inference that a file beneath `src` is necessarily active in release. `exec-svc/src/lib.rs:33`, `offline_recovery.rs:2602`, and `credential_vault.rs:1082` use `#[cfg(test)]`. Separately audit intended helper binaries and their installation allowlist; do not claim an active fake-order diversion without a reachable release path. |
| SEC-01 dual secret stores | Adopt credential-category/permission/custody map. Different advisory, legacy operator and protected service stores do not automatically cross authority. Trace actual consumers before deletion or migration. No secret values were inspected. |
| SEC-02 withdrawal-capable API specs | API documentation describing withdrawals does not implement or authorize withdrawals. Actual key scopes and venue permission attestations remain qualification tasks; retain fixed native origins and narrow request construction. |
| SEC-03 local API exposure | Current source review already confirms Host/token/CSP/default-deny private-route controls. The external “unverified authentication” label is superseded by bounded evidence, not by a claim of complete security. |
| SEC-04 supply chain/signing | Reject generic absence claims: SHA-pinned actions, audit jobs, SBOM generation and signed update verification exist. Adopt F11 complete-profile coverage, provenance and exact installed-build evidence. Remote branch protections and signature custody remain unknown. |
| REL-01 deterministic crash simulation | Adopt seeded fault scenarios and pure replay reducers as high-leverage work. A finite seeded campaign is testing evidence, not formal proof; “millions of seeds” and 10x reliability are targets requiring measured justification. |
| REL-02/FIN-03 sandbox/venue asymmetry | Adopt capability registry and fixture-versus-real qualification split. Never extrapolate testnet success to production fills or permission. A dormant adapter or downloaded spec is not a deployed supported venue. |
| REL-03 multi-store recovery | Adopt per-store ownership and coordinated snapshot/restore invariants. Multiple SQLite files reflect distinct authority/lifecycle; merging them can weaken isolation. Backup acceptance must respect the owner's canceled off-machine policy. |
| PERF-01 throughput | Adopt measured writer/loop/query limits and F09/F10. Reject an automatic distributed-database requirement; current workload ceiling was not established. |
| PERF-02 repository artifacts | Adopt immutable evidence index and storage lifecycle. Do not delete historical artifacts or shift them to external storage without reproducibility, rights and retention decisions. |
| OPS-01 native observability | Adopt reason-coded admission/hold/reconcile/STOP metrics and diagnostic receipts. Choose transport/export after identifying operator decisions; a Prometheus/Grafana stack is optional. |
| OPS-02 CI size/automation | Adopt per-profile gates, bounded diagnostics and task-to-output lineage. YAML size is not fragility evidence; avoid orchestration rewrites based only on script count. |
| UX-01 operator fragmentation | Adopt an evidence-oriented command/console map, clear authority labels and rehearsed stop/recovery workflows. Preserve privilege separation instead of exposing every helper through one convenience UI. |
| GOV-01 competing documentation | Adopt ADR status/owner/review date, generated capability/status views, and relative-link checks. Main report separates source state, policy and qualification. |
| GOV-02 promotion/overfitting | Adopt full family/attempt accounting, immutable cohorts, purged mature labels and independent holdouts. F01/F16 are stronger concrete current evidence than generic governance concern. |
| ARCH-04 spot execution vs margin/short research | Adopt a capability matrix per market, venue, account and order type. Margin research must include borrowing, liquidation and settlement; it cannot inherit spot/native qualification. |
| ARCH-05 duplicated venue parsing | Adopt shared semantic precision/identity specifications and differential fixtures. Retain native independent validation at the trust boundary; code generation cannot permanently eliminate semantic drift. |
| ARCH-06 migrations | Adopt explicit schema/event-version compatibility and old-journal replay tests. A missing migration folder does not establish missing migrations; inspect actual schema-version gates before classifying a defect. |
| SEC-05 unsafe FFI | Adopt a bounded unsafe-interface inventory, negative Win32 identity/handle tests and installed-host drills. Unsafe is necessary at these OS boundaries and is not itself a vulnerability. |
| SEC-06 operator continuity | Adopt documented custody recovery, operator rebinding and key-holder succession with independent review. No unilateral break-glass shortcut or weakening of principal separation. |
| SEC-07 fixture/policy ambiguities | Treat as a targeted codec/version differential test backlog, not established incompatibility based on filenames or byte counts. |
| FIN-01 rial/toman/FX | Adopt explicit currency/denomination types, quote-side FX, factor age and exact 10× conversion fixtures. Mature core contracts already provide a foundation; extend to every study and forward path. |
| FIN-02 model lifecycle | Adopt E01 executable model qualification and full feature/engine/model identity; training-serving parity and abstention are separate from hash matching. |
| ENG-04 quality asymmetry | Adopt F14 criticality-based coverage/mutation profiles and direct invariants. Separate mutation baseline qualification from broader assessment; retain survivors and timeouts. |
| REL-04 partitions/clock/file locks | Adopt adversarial clock/network/disk/process tests and uncertainty states. Do not conflate exchange event time, receipt time, monotonic deadlines and service incarnation identity. |
| GOV-03 commit velocity/self-attestation | Review independence and measured outcomes matter; commit bursts do not prove poor quality. The checkpoint date is a future policy deadline, not future-dated empirical evidence. |
| GOV-04 IP/legal/bus factor | Maintain a rights/owner/licensing register and continuity plan. No compliance conclusion follows from venue geography or missing root LICENSE alone; no license may be chosen without ownership review. |

## Reviewer-two part-one disposition matrix

| Finding | Current disposition |
|---|---|
| F-ARCH-01 Wallex native/Nobitex research mismatch | Adopt capability and execution-cost parity. Reject “Nobitex-proven alpha”; paper research cannot establish it. Venue expansion is conditional, not the immediate highest-ROI task while scoring/lineage remain defective. |
| F-ARCH-02 global engine digest | Adopt F01 semantic/transitive manifest rather than a whole-package hash alone. A broad digest creates false incompatibility on unrelated edits, while ignoring it creates real unenforced identity. |
| F-ARCH-03 shared kernel/reservation books | Adopt differential exact-money and state-transition tests; separate paper/native reservations are not automatically an invariant violation. Default Rust cutover requires parity evidence and workload benefit. |
| F-ARCH-04 phantom gateway/docs | Adopt documentation reconciliation. A `model-gateway/` directory exists locally, but existence alone does not establish tracked implementation or deployed inference. Report actual capability rather than assert a third runtime or a total absence from an old inventory. |
| F-ENG-01 fan-out/cycles | Adopt contract-preserving decomposition and import-boundary checks. Runtime-local imports and measured cycles need precise graph interpretation; fan-out itself is not a bug. |
| F-ENG-02 experiments exclusion | Adopt F14; current CI line 106 excludes operational modules as well as offline studies. |
| F-ENG-03 tool drift/scripts | Adopt exact profile/tool receipts. Current environment used Ruff 0.17.5 while current lock specifies 0.17.6; report that scope honestly. Script classification precedes consolidation. |
| F-SEC-01 DPAPI entropy/legacy store | Extra entropy can be defense-in-depth only if independently protected; it does not repair compromised same-process custody. No active service-key extraction bypass was shown. Inventory legacy consumers before removal. |
| F-SEC-02 TLS floor/revocation/pinning | Retain as installed-platform qualification tasks. Source uses fixed HTTPS origin and disables redirects; absence of explicit flags does not prove negotiated TLS downgrade under Windows defaults. Certificate failure/rotation tests are needed. SPKI pinning introduces availability/rotation risk and is not an automatic requirement. |
| F-SEC-03 floating tools/branch checks | Adopt tool provenance and remote branch-policy verification. Existing pinned actions/scans must not be described as absent. No remote policy was changed. |
| F-SEC-04 API Origin/rate limits | Defense-in-depth backlog; custom token and default-deny surface already constrain normal cross-origin access. Do not label a demonstrated CSRF bypass without a working origin/token path. |
| F-REL-01 no cancellation/protection | Confirmed declared capability ceiling. STOP blocks future effects but does not cancel an accepted order. Any eventual autonomous funded scope must explicitly close protective lifecycle needs; this is not a newly discovered hidden order path. |
| F-REL-02 single-host backup | Accepted exposure documented by owner, not an automatically reversible implementation omission. Independent recovery is a future decision. |
| F-PERF-01 manual one-shot cadence | Deliberate authority scope. Do not optimize away approval limits to accommodate a research strategy. |
| F-PERF-02 recorder/SQLite | Adopt bounded job receipts, persistence/retention and F09. Scheduled GitHub execution duration is not proof of continuous live collection. |
| F-OPS-01 stale feeds/cost drift | Adopt F03/F06 and timestamped cost calibration. External 26.81/15.68 bps spreads and stale ATOM observation are dated snapshots, not fresh market facts. |
| F-UX-01 power/checkpoint/config | Separate operational fidelity from inferential maturity in reporting, while preserving the existing checkpoint until owner revises it. A power shortfall may correctly produce NO-GO; sequential methods do not create observations. Split i18n/bootstrap only with browser parity. |
| F-GOV-01 maintainer/publication | Adopt owner/reviewer/signer responsibilities and reproducible release checklist. Contributor count and actual succession arrangements were not established here. |

## Part-two: deeper allegations and source-backed additions

### E01 — Executable GRU artifact validation is incomplete

**Evidence:** `gym-core/src/gym/services/experiments/gru_engine.py:216–223` reconstructs dimensions, normalization and parameter arrays directly. `:260–273` loads JSON and builds the ensemble without enforcing declared schema, model count, parameter names/shapes, finite values, positive normalization scales or expiry policy. A matching external model SHA establishes byte identity, not validity of those bytes. F05 diagnoses the separate watchdog false-green behavior.

**Impact/root cause:** serialization reconstruction is being used as model qualification. Malformed or incompatible artifacts can fail late or propagate invalid values, undermining reproducibility and safe abstention. No demonstrated native-order bypass or capital loss follows. The external Critical classification is not established.

**Classification:** High-Leverage Improvement; High research-integrity priority; high confidence in missing loader checks; effort M; ROI High.

**Recommendation:** define a versioned artifact schema with exact tensor shape/keys, finite bounded values, positive scales, supported task/feature schema, model-count consistency, provenance and explicit expiry compatibility. Validate input features and output scores. Return a structured unusable-model/abstain state rather than silently supplying predictions. Expiry is policy-bound; do not invent an arbitrary lifetime for every historical model.

**Validation:** negative matrix for corrupt JSON, empty ensemble, wrong schema/dimensions/keys, NaN/Inf, zero/negative scales, stale/incompatible artifact and NaN features. Assert deterministic failure/abstention before allocation and no misleading health OK. Initialization seeds are honored at `:241`; fit uses fixed per-model shuffle seeds at `:245`. The reviewer's claim that the constructor seeds are wholly ignored is too broad. Record both seed roles and test determinism.

### E02 — Service incarnation identity merits hardening, not the alleged zero bypass

`executor/exec-svc/src/main.rs:240–243` derives an epoch from wall-clock nanoseconds and falls back to zero. However `StopGate::new` rejects zero at `exec-svc/src/lib.rs:280–286`, and startup handles the error. Thus the external pre-1970 zero-epoch acceptance claim is refuted. Wall-clock uniqueness across rollback/restart is not guaranteed; adopt a durable incarnation counter or cryptographic random nonzero identity with explicit collision/rollback policy. **Medium, source-supported hardening; no approval replay exploit demonstrated.** Test repeated times, regressions, counter overflow, corruption and snapshot restoration while preserving startup-disarmed state. A durable counter alone also rolls back with a restored disk snapshot.

### E03 — Prefix-audit writer lock requires measured safety/latency qualification

`executor/exec-store/src/lib.rs:487–509` opens a read-write connection, starts an Immediate transaction, verifies the full prefix and rebuilds identity projections before commit. That blocks another writer for the audit duration. The external historical 19.4-second number is not a new measurement here. **Medium/High operational priority depending on qualified ledger size; high confidence in lock scope, impact magnitude unknown; effort M–L.** Measure concurrent append, recovery, durable disarm, in-memory gate revocation and independent STOP separately. Do not claim that database contention disables every STOP mechanism. A snapshot-read audit followed by a short conditional projection commit is a candidate, but must prove the audited tip and identity index remain valid under concurrent changes. Do not remove the transaction merely to improve latency.

### E04 — Preserve sanitized child-worker failure diagnostics

`gym-core/src/gym/services/research_process.py:165–169` sends stderr to DEVNULL. This confirms loss of process-level diagnostic context; generic browser errors can remain appropriate while local logs retain bounded redacted details. **Medium operability priority; high source confidence; S–M effort; high ROI.** Capture a bounded tail with exit code, task ID and source/runtime identity, redact secrets, and preserve timeout/cancel/OOM/import distinctions. Add typed error taxonomy rather than reporting all failure as ordinary no-result. The external pre-spawn COUNT latency allegation needs a representative query-plan/timing measurement before replacing exact bounds with stale statistics.

### E05 — Browser/signature defensive improvements have narrower evidence than alleged

The unescaped `note.decision_index` attribute sink exists at `ui/research.js:531`, but the normal annotation writer requires an exact bounded integer at `services/replay_annotations.py:20`. Therefore no normal API-to-XSS path was demonstrated. Use DOM property assignment or explicit numeric validation as low-cost defense-in-depth; test malformed persisted/imported records and preserve CSP. SessionStorage/tokenized local URL exposure is part of the local-session design and a concern if XSS exists, not proof of one. Cookie migration changes CSRF/session semantics and is not automatically safer without design/tests.

`ManifestSignature.ps1` lacks its own strict directives, but its elevated caller `Update-ReadOnlyExecutor.ps1:11–12` sets StrictMode and Stop, and line 89 rejects a false verification result. The helper validates sizes/reparse points, hex and curve and invokes .NET VerifyData. No current fail-open signature bypass was demonstrated. Make helper preconditions explicit and test malicious/missing inputs under permissive caller settings; do not classify omission of duplicated directives as High exploitability alone.

### Remaining P2 proposals

- **P2-RUST-03 PyO3 batching:** useful only after profiling. The extension's small primitive calls and GIL policy do not establish a 10× end-to-end improvement. Compare batch size, conversion overhead and exact integer-quanta parity; retain pure-Python baseline and avoid converting exact reductions to binary floating point.
- **P2-RUST-04 recovery decomposition:** adopt pure codecs/reducers with a single durable authority coordinator; run old-byte replay/corruption fixtures. Neither file-size reduction nor a two-sprint estimate proves safety.
- **P2-DATA-01 writer isolation:** already F09. Batch intervals/500-row thresholds are hypotheses, not defaults to copy without latency/durability budgets. Bounded queues cannot promise zero drops under unlimited overload; define explicit saturation behavior.
- **P2-OPS-01 scheduler supervisor:** adopt dependency and output-slot contracts before selecting a supervisor. Current read-only snapshot has 12 tasks, not the external report's 11. Interactive logon, sleep, restart and missing outputs need explicit policy. Do not install an external dead-man service without user approval.
- **P2-GOV-01 summary drift:** adopt generated links/status and date/identity provenance. Existing reports and current source already supersede old treasury, missing-mark, spread-quantile and passive-markout findings; keep their repair receipts rather than repeatedly presenting them as open.

## Quantitative and ML/DL/RL proposals: adopted research agenda

These are hypotheses and design alternatives, not proven profitable additions. Every experiment needs pre-registration, a new-information justification, complete selection count, independent evaluation, realistic costs/capacity, and a null result that remains visible.

| Proposal family from both reviewers | Useful adaptation | Required caveat and acceptance gate |
|---|---|---|
| Dual numéraire, exact multiplicative/log FX decomposition and local implied cross-rate dislocation | Separate crypto return, FX return, interaction and executable conversion cost; explicit TMN/rial/USDT types and side-specific conversion | Do not strip FX from every feature indiscriminately: FX may be a risk factor or explicit hypothesis. Receipt-time cross-market alignment, stale factors and spread/settlement constraints must remain visible. |
| Portfolio shrinkage, robust covariance, HRP, turnover/deadband penalties and CVaR | Compare simple constrained baselines to current optimizer under common cash/cost inputs | CVaR is a distributional estimate, not a guarantee against liquidation or tail loss. Validate conditioning, estimation error, path-dependent margin and stress scenarios; record feasibility/fallback behavior. |
| Fractional Kelly / drawdown / vol-of-vol and jump governors | Use conservative shrinkage and hard risk budgets; assess stability and turnover, not just final return | Kelly estimates are fragile; a volatility ratio is not a proven jump detector. Gap risk and venue liquidation must be modeled separately. |
| DSR, MinTRL, CPCV/embargo, SAVI/e-processes and sequential testing | Mature labels, lot-level folds, dependence-aware inference, explicit repeated-look and family accounting | Sequential validity does not manufacture power or solve years-long rare-event sample requirements. Predictability, null/return bounds and dependence assumptions must be specified. Empirical clipping changes the estimand and may invalidate a claimed financial null. |
| OFI/microprice/signed-volume toxicity and post-fill markouts | Start with observed trade/depth quality, causal windows and simple veto/size baselines | Signed-volume imbalance is not automatically VPIN. Aggressor classification, quote/trade overlap, latency, queue uncertainty and post-fill event time determine validity. |
| Cross-venue lead-lag and tokenized premium | Test as a paper adverse-selection/route filter with prefunded venue inventory | Small historical bps differences are not taker arbitrage. Native cancellation does not exist; cancel/reprice recommendations remain simulated until separately qualified. |
| Hawkes/ignition, BOCPD, regime hysteresis and no-trade zones | Compare with simple rolling intensity/regime baselines and explicit switching costs | Do not assume complex models add independent information. Freeze thresholds, avoid full-sample regime fitting and evaluate drift/false-alarm rates. |
| Borrow/pool APR, margin ratios, crowding and carry | Treat as candidate state/risk features with publication times and missingness | Correlation/orthogonality is unproven. Pool yield is not risk-free cash; counterparty, withdrawal delay, utilization, lockup and fee conditions matter. |
| Risk-budgeted sleeve allocator / contextual bandit | Separate signal proposal from constrained target-state allocation, fee-aware netting and residual orders | Sleeves called orthogonal must demonstrate incremental conditional value. Adaptive allocation is another policy/trial; do not pool it with a frozen 70/30 cohort or treat it as free diversification. |
| Implementation shortfall gate | Net expected edge versus executable spread/depth/fee/borrow/adverse-selection/delay cost, with abstention | Alpha and costs are uncertain. A fixed k≥1.5 is a proposed margin, not a validated threshold; test calibration, cost tails and opportunity loss on held-out data. |
| Meta-labeling, constrained tabular models, conformal sets | Begin with simple calibrated expected-net-value models and feature parity | Conformal guarantees require stated assumptions and can degrade under dependence/drift. A richer model or monotonicity constraint is not inherently more accurate. |
| TCN/PatchTST/pretraining/GRU and ONNX/Rust inference | Consider only when added data and measured latency/quality justify complexity; safe schema/provenance first | ONNX is an option, not a blanket prerequisite. JSON weights can be safe with validation; hash alone is insufficient. External data pretraining needs timestamp, market-domain, licensing and selection controls. |
| Offline RL/FQI/optimal stopping/residual execution | Well-defined state/action/reward/termination, cost-aware baseline, held-out lot paths and conservative support constraints | Logged data do not reveal counterfactual fills automatically. Fix F16 label leakage first. Offline RL with unsupported actions can exploit simulator errors; no direct funded deployment or automatic model-to-order authority. |

## Integrated priority and acceptance plan

1. **Now: truthful evidence and model contracts.** Keep F01–F19 priorities, add E01 loader/input/output validation, typed denomination/cash contracts and a claim-status field (`observed`, `simulated`, `estimated`, `verified`, `unavailable`). Correct unsubstantiated OOS/invariant wording before adding experiments.
2. **Next: operational diagnostic continuity.** F04–F10 plus E03/E04: crash-safe locks, snapshot reads, bounded writer/reader work, structured failure receipts and sanitized worker diagnostics. Tie task identity to output slot and source/environment identity.
3. **Then: common accounting and provenance.** One versioned event/ledger kernel, compatible internal-netting semantics, capital/venue budgets, immutable model-and-policy releases and paired forward/replay traces. Preserve original evidence and publish corrected results under new identities.
4. **Research tranche: small orthogonal hypotheses.** Cost/toxicity gating, risk-budget/turnover baselines, causal FX decomposition and mature-label sequential evaluation can be compared in tightly registered experiments. Do not start every advanced model simultaneously; preserve the existing active-trial budget.
5. **Conditional strategic work.** Seeded native crash simulation, batched Rust computation, platform portability, multi-venue execution and independent monitoring/recovery require measured benefit, scope ownership and separately approved authority/deployment decisions. Retain explicit NO-GO outcomes.

## Final synthesis

The external reviewers contribute a useful portfolio of mechanisms and questions, but several recommendations outrun their evidence or conflict with deliberate current scope. Their strongest contribution is to sharpen contract boundaries: data-time versus label-time, frozen model versus frozen policy, theoretical fee saving versus checked ledger conservation, operator status versus declared policy, local recovery versus independent disaster recovery, and source correctness versus installed authority. Those distinctions are now adopted into the assessment and roadmap. Quantitative opportunities remain research hypotheses; security allegations remain bounded by actual reachable paths; repair history and owner decisions remain intact.
