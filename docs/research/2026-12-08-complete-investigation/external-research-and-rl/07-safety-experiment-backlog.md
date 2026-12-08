# G5 bounded safety experiment backlog

These are research/verification proposals, not executed results except E01. The main repository remains unchanged. No proposal implicitly authorizes deployment, real orders, credential access, external messages or reinstatement of declined recovery arrangements.

## E01 — Observation equivalence (completed)

- **Hypothesis:** locally fresh, matching receipts cannot identify current free quote under upstream caching or unseen intervening activity.
- **Baseline/comparators:** repeated matching reads; second-read freshness; ideal venue-version conditional atomic reservation; no-new-authority.
- **Data/method:** exact finite synthetic domain, two initial quanta, two request sizes, four time instants, 120 cases.
- **Metrics/result:** admission/over-admission/denial counts and paired indistinguishable histories; results and complete traces retained.
- **Acceptance:** explicit H1/H2 witnesses; H3 no counterexample only under its declared atomicity/version premises.
- **Failure/stop:** original count assertion failed and was corrected transparently; domain/hypotheses unchanged. Enumeration complete; no optional expansion.
- **Limit:** neither venue observation nor a production implementation test; no probability or monetary-loss claim.

## E02 — Same-byte release manifest

- **Hypothesis:** parsing, verifying and retaining one leased byte snapshot removes the conditional manifest replacement window.
- **Baseline:** current source sequence; comparator proposed single-byte snapshot design.
- **Method/data:** disposable Windows directory with synthetic binaries/keys; controlled replacement attempts between parse, signature verification and retained-manifest creation. No installed executor or real signing key.
- **Metrics:** accepted bundle hash versus signed snapshot hash versus retained snapshot hash; refusal and rollback outcomes.
- **Acceptance:** every accepted bundle matches one authenticated snapshot; concurrent replacement either fails or cannot change that identity. Service remains absent/stopped; no authority created.
- **Failure conditions:** any accepted divergent byte identity; trusted-input precondition differs from actual workflow and is not documented.
- **Stop:** one deterministic schedule covering each read boundary plus ordinary success/refusal cases. Stop after the mismatch risk is resolved; no broad Windows penetration exercise.
- **Status:** proposed only. Current source observation corroborates a prior-audit hypothesis; not a new demonstrated exploit.

## E03 — One model-to-runtime transition family

- **Hypothesis:** a mapped state/fault scenario exposes a gap not resolved by current test fixtures.
- **Baseline:** existing native/chaos/stateful/mutation tests; select one family after coverage inspection.
- **Method/data:** model durable intent, send boundary, uncertain acknowledgement and reconciliation using synthetic event traces. Map transitions to exact source effects; inject a crash or duplicate only at named points. Include a deliberately removed guard as a negative control.
- **Metrics:** invariant violations, minimized trace, guard mutation killed, path/assumption coverage rather than raw test count.
- **Acceptance:** conservation, identity consumption and frozen uncertainty hold for the chosen domain; implementation trace matches modeled transition meaning.
- **Failure conditions:** model assumes away the external failure; test-only helper is mistaken for the active path; mutation is survived without justified equivalence.
- **Stop:** at most one transition family initially; stop after a demonstrated gap closes. Do not add a theorem-proving toolchain without a new interleaving question.
- **Status:** proposed, 5–10 focused days estimate; no additional suite run required by this research.

## E04 — Accessibility evidence completeness

- **Hypothesis:** a required scanner can silently become not-run while browser smoke remains successful; artifact retention can be made explicit.
- **Baseline:** inspected optional axe loader and critical-only gate; current CI definitions.
- **Method/data:** synthetic CI invocation with missing scanner, valid scanner and deliberately failing accessible fixture; retain version/configuration/scanned-state inventory and report.
- **Metrics:** exit/status truth, artifact availability, critical/serious findings with ownership.
- **Acceptance:** required missing scanner is not pass; ordinary scan results remain reproducible; an explicit waiver is visible rather than silently treated as conformance.
- **Failure conditions:** new gate obscures which state was tested; unrelated features blocked by arbitrary severity policy with no owner.
- **Stop:** one negative-control fixture per evidence boundary; no general accessibility redesign unless a concrete issue appears.
- **Status:** proposed. No current serious violations are asserted.

## E05 — EN/FA financial comprehension

- **Hypothesis:** explicit evidence/authority meaning improves critical task accuracy over current and plain-table views.
- **Method/data:** saved counterbalanced formative protocol, synthetic tasks, 16–24 proposed participants, language/accessibility strata.
- **Metrics:** participant-level correctness, critical mistakes, exact-value access, recovery, time and confidence calibration.
- **Acceptance:** unresolved high-consequence errors block the relevant communication claim; richer design must outperform or justify itself against the plain baseline.
- **Failure/stop:** halt on privacy/real-effect deviation; stop expansion after two rounds without useful improvement; no population-wide claim from a small sample.
- **Status:** protocol only; no recruitment or user testing occurred.

## E06 — Owned degraded-mode tabletop

- **Hypothesis:** four small user-oriented indicators and clear ownership improve incident decisions more than process-up monitoring alone.
- **Baseline:** current feed/disk/backup health and incident runbook.
- **Method/data:** synthetic stale feed, disk floor, expired qualification and uncertain-order scenarios. A local tabletop records who acts, which action is permitted and what evidence closes the incident.
- **Metrics:** wrong action, missed escalation, duplicate alert, time to diagnosis and completeness of reconstructed facts.
- **Acceptance:** one actionable status per scenario; no automatic uncertain-effect retry; absent operator has a documented restricted mode.
- **Failure/stop:** alert does not reach an available owner or requires a privilege outside the scenario. Stop at a minimal four-class design; no new monitoring platform without need.
- **Status:** proposed. External notification tests require their own authorized scope.

## E07 — Uncertainty budget versus a single point result

- **Hypothesis:** one quantity/assumptions table changes research decisions more usefully than extra predictive complexity.
- **Baseline:** current point result and evidence labels; comparator simple table, then optional richer visualization.
- **Method/data:** one synthetic paper decision with fee, slippage, missingness and unit/time perturbations; distinguish sampling uncertainty from scenario ranges and categorical unknowns.
- **Metrics:** which assumption changes the decision, consistency of units/signs, task accuracy and explanation burden.
- **Acceptance:** user can identify unsupported claims; unknown source validity never becomes a small numeric penalty. Richer view earns its cost by better task performance.
- **Failure/stop:** a stress interval is mislabeled as confidence, correlated errors combined incorrectly, or unknown units tolerated. Stop after one report quantity; do not add Bayesian/RL infrastructure without measured benefit.
- **Status:** proposed, 3–6 days estimate; no financial return improvement claimed.

## E08 — Recovery claim reconciliation within accepted scope

- **Hypothesis:** separating local, synthetic-cross-runner and owner-host evidence removes misleading recovery claims.
- **Baseline:** current disaster-recovery exception, backup receipts and native lifecycle source documentation.
- **Method/data:** read-only evidence inventory and a local/synthetic scope table; any already-authorized isolated local drill uses synthetic data and a new target.
- **Metrics:** unsupported claims, relevant evidence identity, actual measured time where a permitted drill exists, documented unknowns.
- **Acceptance:** owner-declined off-machine scheduling and second-host restoration remain unchanged; synthetic pass cannot mark owner-host recovery complete.
- **Failure/stop:** any attempt to silently reinstate scheduling, contact a storage provider or overwrite an existing ledger. Stop at documentation consistency if no new exercise is authorized.
- **Status:** proposed. Remote/second-host work remains deferred and requires a separate owner scope decision; this research requests no approval for it.
