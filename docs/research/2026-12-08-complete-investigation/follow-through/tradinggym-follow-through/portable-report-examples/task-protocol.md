# Portable report usefulness pilot — proposed protocol

Status: protocol and deterministic examples prepared; **no participant sessions, decision-time measurements, workload outcomes or usefulness result exist**. These examples use synthetic quote fixtures. They do not measure market performance.

## Decision and scope

The reviewer answers: “Does this paper result warrant one more bounded research trial, and which unresolved question should that trial address?” A permitted outcome is to repair evidence first, run a small workflow trial, continue with a named comparison, or stop. No answer can authorize capital, establish profitability, or promote a strategy.

This technical prototype covers five cases: current open holdings, current flat holdings, a stale cutoff with incomplete coverage, missing baseline lineage, and a missing terminal mark. The last two are controlled incomplete-record variants; the generator identifies their fixture changes in the hashed inputs. The source JSON and separate summary/output fingerprints are retained.

## Comparators

Each case has three presentations with the **identical allowlisted summary JSON and checksum**:

- `before`: the previous report layout, supplied with the same expanded summary envelope. This isolates presentation; it is not claimed to be a byte-for-byte historical report.
- `plain`: a simple table of every allowlisted field, with exact recorded values and the same JSON below it.
- `after`: the proposed report layout with reference limitations, coverage, cost assumptions, terminal holdings and qualification limits visible.

Open `index.html` to find all fifteen pages. Each page is labeled as a synthetic task example. The report renderer remains script-free with no network resources or forms. These artifacts have not been opened in a working browser; Chromium startup was blocked by a missing binary. Static security/escaping/CSP and exact-value contracts have been tested.

## Tasks and answer recording

For each assigned case, ask the reviewer to record the following without additional coaching:

1. The recorded net result and its currency, or why it is unavailable.
2. Whether the terminal valuation is current, its age, and what the closed-bar coverage does and does not establish.
3. Whether a cash and same-asset reference is available; whether an independent matched performance comparison is established.
4. The recorded fee/latency assumptions; whether a base holding remains; whether liquidation proceeds have actually been realized or depth validated.
5. What this evidence can support: synthetic workflow checks, further research, a strategy claim, promotion or capital use.
6. One proposed bounded next task, or a stop/repair decision, with hypothesis, data window, comparator, cost stress, resource budget and stop condition.

Use `answer-key.md` for the first five questions and the factual constraints in the sixth. Do not mark a reasonable research choice wrong merely because it differs from the example rationale. Preserve the reviewer's original answer before scoring or discussing it.

## Proposed design and measurements

Use one recurring owner workflow. A small feasibility pilot may start with three reviewers, five cases each and one format per case per reviewer. Rotate the three formats across reviewers and case order so each case is seen once in each format, and each reviewer sees a case only once. This avoids learning the answer from another presentation of the same case. Record expertise and prior project familiarity; do not generalize from this small pilot to other users or markets. A larger, fresh case set is required before a broad product claim.

Record start/finish time, objective answer completeness, critical interpretation errors, clarification requests, chosen next step, reviewer-reported effort on the same simple scale, and engineering maintenance minutes. No measurement is inferred from generated files or automated regression tests.

### Proposed criteria, fixed before participant sessions

- Zero critical errors in the enhanced format: no capital authorization, DEMO strategy claim, stale price called current, reduced baseline called independently matched, or modeled liquidation called completed executable proceeds.
- At least the same objective evidence-answer accuracy as the plain table and previous-layout controls.
- A target of at least 20% lower median task time relative to the plain table, assessed with case-level results and reviewer differences shown. In a tiny feasibility pilot this is a directional target, not a statistically established benefit.
- Maintenance stays within a proposed one-hour weekly budget during a two-week pilot. Record actual work; revise scope rather than hiding burden.

If the critical-error or accuracy criteria fail, stop adoption and investigate the wording/data boundary. If the time or burden target is not met, keep the minimal portable report or plain table. Missing participant data yields **NOT EVALUATED**, never a usefulness pass. Ratify these proposed thresholds with the task owner before collecting the first session; later changes require a new version and cannot retroactively make a failed pilot pass.

## Reproduction

Run `generate_examples.py` from the repository's `gym-core` directory with that directory and `gym-core/src` on `PYTHONPATH`, using the project test environment. It uses the checked-in `tests/portable_report_fixtures.py`, actual `paper()` replay, actual allowlisted summary and report renderer. No broker, account, live market request, external write or funded action is used.

`manifest.json` binds all example files with SHA-256. `*-source.json` is full synthetic source evidence; `*-summary.json` is the exported allowlist. The first `<pre>` of each presentation is the identical summary. Real usability and rendered accessibility validation remain outstanding.
