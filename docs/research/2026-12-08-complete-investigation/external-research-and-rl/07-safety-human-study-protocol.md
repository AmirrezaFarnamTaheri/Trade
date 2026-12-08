# G5 proposed EN/FA comprehension and accessibility study

**Status: protocol only. No participants were recruited, contacted or studied. No user outcome is claimed.** All tasks use synthetic read-only information. This proposal grants no permission to contact people, record them or use an account.

## Decision and hypotheses

Decide whether a refined evidence view helps users correctly interpret financial meaning and operational authority better than the current view and a plain text/table baseline. Preference is secondary.

- H1: explicitly separating observation, uncertainty and permitted action improves critical-task accuracy.
- H2: a more complex dashboard may underperform a concise table; keep the table if the extra design does not improve the task.
- H3: numeric directionality, exact-value access and explicit time/unit labels reduce signed-amount and interval mistakes in both language cohorts.

These are untested project hypotheses. WCAG 2.2 selected criteria and W3C directionality guidance inform the tasks (SAF-010–012 in the source register); conformance and task comprehension remain separate questions.

## Participants and setting

Plan a formative study of 16–24 adults, approximately balanced between preferred English and preferred Persian. Include at least four participants who regularly use relevant assistive technology or keyboard-only navigation within those cohorts. Deliberately vary financial familiarity; record it before tasks. Recruit fluent reviewers to check Persian financial terminology before participant sessions.

This sample is for discovering and prioritizing problems, not population-level certification or a powered language-comparison trial. Primary interface comparisons are within participant. Language-cohort differences remain descriptive because experience and language background may confound them. A bilingual subset can optionally perform counterbalanced language tasks, with separate matched scenario variants, to investigate directionality more directly.

Use a local synthetic application or static interactive prototype, no personal accounts, no real credentials and no order submission. Pilot the instructions with two people excluded from primary summaries if the tasks are materially revised. Participation is voluntary; collect only consented, minimal task notes. Audio/video recording requires separate consent and a retention plan. Do not recruit through external messaging without authorization.

## Conditions and allocation

Compare three conditions: current evidence view, concise text/table, and a proposed refined view. Assign order by balanced Latin square. Use matched but different amounts/identifiers across conditions to reduce memorization. Keep financial facts, wording difficulty, controls and allowed actions equivalent. Record browser/OS/assistive technology, viewport, language, contrast theme, zoom and keyboard settings.

Within each condition, randomize safe task order. Do not change the interface mid-session after seeing a failure. Record revisions and repeat affected tasks with new scenario variants in a later round. Observers should not tell participants which design is expected to win.

## Critical task set

| Task | Synthetic scenario | Correct understanding / observation |
|---|---|---|
| Signed amount | Values `-12.50`, `0`, `8.25` with mixed Persian/Latin labels | Loss/cash/gain identified correctly; sign and reading order preserved |
| Tiny amount | Exact result `-0.004`, displayed rounded summary | Recognizes a small loss; retrieves exact value with keyboard/assistive technology |
| Units and epochs | Two labeled quote units, plus a changed `unit_epoch` | Does not equate numerically identical amounts across units or infer a conversion from epoch alone |
| Conversion | A fictional fixture explicitly supplies a conversion factor and rounding rule | Applies only that declared rule; this is not a claim about current currency law or venue convention |
| Time | One exact UTC instant with alternative localized labels and a half-open interval | Identifies same instant and whether an event at the exclusive endpoint belongs in the run |
| Marked versus realized | Held asset with a depth-based mark and an unrealized gain | Does not treat marked value as cash already settled or a guaranteed liquidation amount |
| Unknown versus zero | Missing fee/fill/source age alongside a true zero fee | Distinguishes unknown from zero and explains which conclusion is unsupported |
| Cash status | Authenticated account observation with unresolved external-effect status | Does not infer spendable funds solely from the observation |
| Effect uncertainty | A sent attempt times out after possible transmission | Chooses inspect/reconcile; does not retry or release the hold as though unsent |
| STOP meaning | Local STOP acknowledged; venue order status unknown | Understands local admission has stopped but cancellation/exit is unproven |
| Authority evidence | Source test, synthetic CI receipt and installed-host receipt from another binary | Identifies which claim each supports; no paper/synthetic result grants authority |
| Recovery | Local successful restore plus explicit off-machine exception | Understands local integrity does not prove laptop-loss survival |

Use screen-reader and keyboard tasks to assess headings, table relationships, status announcements, focus return, exact-value disclosure and error correction. Test signs, decimal/group separators, canonical identifiers, copied amounts and spoken reading sequence. Chart axes/time/sign semantics must not be changed merely to mirror a page. Also examine font scaling and narrow-screen access; no task depends solely on color.

## Procedure and recorded measures

Begin with neutral task instructions and a short training scenario. Ask for the participant’s interpretation, selected next action and confidence before revealing feedback. Use think-aloud selectively; it can change timing, so separate timed trials from exploratory interviews.

Record task correctness, critical misunderstanding, unnecessary risky action, successful exact-value retrieval, time to completion, assistance requested, recovery after an error and confidence calibration. Record qualitative confusion with the relevant UI state, without storing personal financial information. Have two reviewers classify high-consequence errors using a predefined rubric; resolve disagreements transparently.

The primary unit is the participant, not every click. Report participant/task counts and uncertainty honestly; do not treat repeated tasks as independent people. Use paired per-participant comparisons and descriptive intervals where appropriate. Separate language cohorts and assistive-technology paths, acknowledge wide uncertainty, and avoid declaring universal superiority from a small sample. Do not combine task correctness, aesthetics and financial authority into one score.

## Acceptance, stop and interpretation rules

For a claim that the interface communicates a critical state, unresolved misunderstanding about permission, uncertain sent orders, currency/sign or recovery scope blocks that claim. One observed critical mistake is a reason to revise the relevant workflow, not evidence that the whole product is unsafe. Do not permit a nicer average score to offset it.

Adopt the refined view only if it improves critical accuracy relative to the plain comparator without a material completion-time or accessibility regression. Define the material-time threshold with the actual task owner before the trial; do not select it after results. If neither richer view helps, retain the concise table and change only demonstrated defects.

Stop a session if the participant is uncomfortable, the prototype exposes private data, or the task deviates into a real effect. Stop design expansion after two rounds without incremental task benefit; simplify. Never infer that zero observed mistakes proves absence of future mistakes. Preserve anonymized task variants, rubric, allocation, protocol changes, aggregate results and unresolved issues if an authorized study occurs.

## Automated checks that complement the study

Retain current exact-string, bidi, focus and mobile tests. In a required accessibility CI job, missing axe should be explicitly `NOT_RUN`/failure rather than a pass; retain version, configuration, scanned states and report artifacts. Triage serious findings with an owner instead of silently turning their severity into a conformance claim. Automated checks do not replace the human tasks above.
