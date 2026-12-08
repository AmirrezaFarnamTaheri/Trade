# Independent review of roadmap implementation

Date: 9 December 2026. Reviewed baseline: `0bae8915672cb0c879d1bd4af493da574371758e`.

## Scope and independence

Review financial safety, canonical posting, untranslated observation quarantine, dated liquidity, evidence and thesis consumers, task value and workbench CLI boundaries. This worker previously implemented the investigation checkpoint and trial census repairs; those are explicitly excluded from this independent review. This review does not grant trading authority, installed-host qualification or prospective investment efficacy.

## IR-01 — Browser accessibility library lost on reload (verified)

GitHub Validate run `48182292672`, Python job `147888342493`, head `6271daa0`, passed its tests and coverage gate before failing in the Chrome browser smoke. The decisive error at `2026-12-08T23:06:26.546Z` was `ReferenceError: axe is not defined` at `tests/browser_smoke.cjs:817`, while auditing the populated Desk.

The harness injects the accessibility library into the original document, then executes `Page.reload` before the populated Desk check. That replaces the JavaScript global containing `axe`. The failure is a harness lifecycle defect, not an observed accessibility violation. The original job remains failed; subsequent local runs are separate evidence.

The repair injects axe again after the new document passes the persisted-input readiness check. It also treats an unreadable explicit `AXE_PATH` as a failure, because CI requested that audit; implicit absence remains optional on the existing Windows smoke path. All existing accessibility assertions remain active.

`node --check gym-core/tests/browser_smoke.cjs` and `git diff --check` pass. Local browser execution is **BLOCKED**: `/usr/bin/chromium` is a wrapper pointing to an absent binary, and the attempted Playwright headless-shell download returned HTTP 403/400. No local browser pass is claimed. Remote Chrome/axe CI on the repaired head is required. The repair is commit `6488bfea0bf00ef88cbacc297d4efd9aa66215c5`; the original failed receipt remains `original-chrome-failure.txt`.

## IR-02 — Equal documentary corroboration falsely treated as supersession (verified and repaired)

The observation selector retains all unsuperseded, materially agreeing observations, with a deterministic hash-selected representative. A later copy can have a different document locator and a lower hash while making the same claim under the same reporting context, unit, rights and expiry. `resolve_observation` previously compared only that representative's ID to the ID selected at the earlier cutoff. This incorrectly returned `SUPERSEDED_AT_CONSUMPTION` even though no observation had superseded or withdrawn the original.

Two counterexamples failed before repair, including numerically equal strings `100` and `100.000`; the complete decisive output is retained in `evidence-before.txt`. The repair checks whether the selected historical ID remains among the current **unsuperseded corroborating IDs**. It does not relax material agreement, source scope, reporting context, rights or expiry checks. Explicit restatements still invalidate the original even when the new value is equal. Withdrawal, conflicting branches, foreign-source revision, stale evidence and expiry continue to abstain through their existing checks.

The four new cases pass with the existing evidence and consumer suite. The combined independent contract suite passes **175 tests** after repair. Commit: `8edb4587`.

## Independent financial and workflow checks

The review read the canonical fill-posting path, immutable untranslated-fill quarantine, liquidity contracts and projection, documentary thesis model, task-value accounting, and workbench input/clock boundaries. It exercised the existing adversarial suites against this worker's isolated source tree. No further accounting or authority defect was demonstrated within this scope.

The liquidity review adds a separate synthetic arithmetic checker, `check_cash_conservation.py`, with **288 deterministic input cases and 864 scenarios**. It varies account cash, receivables, obligations, access status, transfer-right expiry and settlement-window completeness. For each scenario it independently reconciles opening cash plus received cash against closing cash, liability payments and actual scenario transfer fees; checks liability and reserve conservation; preserves missed deadlines after a late payment; and checks input permutation invariance. These are enumerated mechanism cases, not independent market samples or evidence of prospective financial performance.

The checker was rerun after the interruption. Both the script digest and aggregate result digest exactly match the preserved `cash-conservation-receipt.json`. It imports the public projection API but computes its conservation expectations directly from input/output quantities. It does not call internal event-loop or payment helpers, create financial journal entries, or use credentials or network data.

Other scoped checks cover:

- Strict integer quanta and boolean settlement flags; canonical per-commodity postings; durable, idempotent unsupported-fill evidence; admission freezing; cancel-acknowledgement followed by an invalid late fill; and unchanged reserved balances after refusal/restart.
- Owner, currency and asset-scale separation; dated shortfalls; unavailable settlement; access/rights expiry; exclusion of collateral and reservations from spendable cash; and visible unscheduled debt.
- Evidence use rights at consumption, normalized scales, source-scoped revisions, conflict quarantine and installation receipt time. The review does not authenticate source documents or validate actual entitlements.
- Independent fraction-based thesis valuation, dimensional and claim-domain refusal, explicit uncalibrated assumptions, abstention and invalidation. The report remains a scenario rather than a verified investment valuation.
- Paired task costs with unknown inputs retained as unknown, quality floors, duplicate-task refusal, and distinct task versus declared independent-unit counts. No causal utility or adoption claim is inferred from synthetic inputs.
- The pre-RL workbench CLI at this baseline: strict JSON inputs, isolated synthetic fixture clock, real-time evidence consumption, and no inferred funded authority. The coordinator's later RL CLI addition is outside this review's source baseline.

## Commands and results

- Created the isolated review worktree from the exact baseline; clean at start.
- Retrieved the original failed GitHub job log through the GitHub connector. A narrow, redacted failure receipt will be retained. No session tokens or unrestricted raw browser diagnostics are published.
- Initial independent contract pass: 135 tests, before the new corroboration counterexamples.
- Counterexamples before repair: 2 failed, 2 passed, 22 deselected. A subsequent mistyped test-file selection ran no tests and is retained in the checkpoint as a failed command rather than counted as validation.
- After repair: 175 tests passed in 2.38 seconds across financial, liquidity, evidence, thesis, task-value, workbench, ResearchProtocol, series and diagnostics suites. This is one overlapping combined suite; its count must not be added to earlier overlapping counts.
- Independent cash-grid rerun: 288 cases / 864 scenarios, exact digest match to the prior receipt.
- Python lint, the complexity ratchet (0 functions above 20 / 0 problems), Node syntax and `git diff --check` passed.

`verification.json` records the tested scope, command, counts and limitations. `checkpoint.json` retains the interrupted and resumed sequence.

## Integration and remaining limits

The coordinator must integrate the evidence fix and this report, run combined validation on the resulting source, and observe remote Chrome/axe CI on the repaired head. A local syntax pass cannot close that browser gate. This is a bounded cross-worker code review with a separately implemented cash checker; it is not an all-files audit, externally authorized human review, installed-host qualification, actual legal/data-rights verification, or financial authorization. The recovery and trial-census implementations remain excluded from this role's independent-review claim because its predecessor authored them. All historical failed observations and registered research results remain intact.
