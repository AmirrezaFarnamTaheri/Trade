# Using the implementation workbench

Run the examples from the repository's `gym-core` directory. They use the existing locked project environment:

```bash
uv sync --locked --group dev --group research --group verification
uv run --no-sync gymctl workbench --help
```

The commands accept strict JSON, reject duplicate keys and nonfinite numbers, and bound input files to 1 MiB. Scenario calculations produce JSON. They do not submit orders or grant financial authority. `evidence-import` and the checkpoint commands write their explicitly selected local research stores; valuation, liquidity, task-value and RL calculations do not mutate a financial account.

## Read-only thesis and dated liquidity

```bash
uv run --no-sync gymctl workbench thesis-fixture ../docs/research/2026-12-09-roadmap-implementation/workers/evidence-vertical/synthetic-thesis-case.json
uv run --no-sync gymctl workbench liquidity ../docs/research/2026-12-09-roadmap-implementation/workers/financial-contracts/liquidity-example.json
```

`thesis-fixture` creates an isolated temporary demo journal. Historical fixture clocks are accepted only for an explicitly synthetic demo; the supplied `expected` field cannot alter the calculation. The result is a hypothetical review with evidence references and scenario assumptions. It is not a forecast calibrated to observed investment returns.

For a real permitted evidence journal, use `evidence-import ROOT INPUT [--store demo|live]`, then `thesis ROOT INPUT [--store demo|live]`. These commands use the actual current clock. A thesis requires an existing evidence journal. Rights, expiry, withdrawals, restatements, source conflicts, units and scale are evaluated when the evidence is consumed. The word `live` selects an existing research evidence namespace; it does not create execution rights or validate a source's legal entitlement.

The thesis input schema is demonstrated in the synthetic case's `observations` and `request` fields. The ingestion input is `{"observations": [...]}`; the thesis input is the synthetic case's `request` object. Passing the observations list without its wrapper is rejected. Do not copy fictional facts or fixture rights into a real investigation. Document URI/hash/locator records establish traceability; external document authenticity and entitlement still require evidence. This implementation accepts structured facts and does not claim an adjudicated general-purpose financial-PDF parser.

The liquidity example includes exact integer quanta, accounts, dated obligations and explicit conditional receipts/transfers. Cash, NAV, inaccessible balances and debt remain distinct. Unsupported ownership/currency pooling is refused; a later cure does not delete a missed deadline. Journal-backed projections use `accounts_from_journal` in `services/treasury/liquidity_io.py`, which verifies the journal's state and reports unresolved reconciliation breaks.

## Paired task quality and complete declared costs

```bash
uv run --no-sync gymctl workbench task-value ../docs/research/2026-12-09-roadmap-implementation/examples/task-value-synthetic.json
```

This example has one synthetic paired task. Its independently calculable cost is 10 baseline versus 7 candidate, including labor, compute and review. It does not estimate a real user's savings. Costs must share a declared period/currency and include labor, data, compute, operations, review, incidents, migration and capital. `null` remains unknown and produces `INCOMPLETE_INPUTS`; an explicit zero is a claim requiring justification. A candidate that misses the declared quality floor or permitted quality loss fails the quality gate even if it is faster. Reused independent-unit identifiers do not become new independent observations.

The two owner task cards in `task-cards.json` remain unselected. Actual recurring tasks, owner, sources, budget and acceptance thresholds must be supplied before either vertical can be qualified for useful real work.

## Isolated RL smoke and retained research evidence

```bash
uv run --no-sync gymctl workbench rl-study ../docs/research/2026-12-09-roadmap-implementation/examples/rl-smoke.json
```

The small example is explicitly a non-default smoke profile: three fitted controllers, forty distinct case/path units and 320 policy/path records. It exercises the interface, not the registered study's decision rule. No network, financial store or execution adapter is involved.

The registered study is already preserved in `workers/rl-challenger/`: frozen protocol and source identities, request, all training observations, all fitted policies, final paths, episode results, summaries, original readback failure and append-only amendments. The compressed result is ordinary gzip JSON. The registered comparison did not show a consistent advantage for Q over simpler controls. Keep the negative/mixed result; do not rerun or tune it simply to seek a positive answer. Any justified new study needs a new attempt identity, protocol and output path, and must preserve the older result.

Terminal inventory marks are not sale proceeds. The model retains gross debt and actual pre-repayment cash. Its `remaining_debt`/`cash_after_debt` fields are hypothetical repayment/shortfall diagnostics, explicitly labeled with `debt_settlement_performed: false`. The label amendment does not rewrite the frozen study bytes.

## External conformance study

The fifteen-candidate source/license inventory and measured comparison are in `workers/external-innovation/`. The narrow comparison uses the already pinned verification environment; it does not adopt an external execution or financial engine.

If a new registered replication is needed, choose a fresh output path:

```bash
uv run --no-sync python scripts/external_conformance.py --protocol ../docs/research/2026-12-09-roadmap-implementation/workers/external-innovation/conformance-protocol.json --output /absolute/new-location/conformance.json
```

The script refuses to overwrite an existing output. Exit 1 means at least one frozen acceptance check failed; the saved result remains valid research evidence. The retained run passed fifteen of seventeen checks and failed two weight-tolerance gates. Do not change the tolerance to convert that result into an adoption pass. Source-code licenses, provider/data rights, maintainability and runtime suitability are separate questions.

## Recoverable delegated investigations

The checkpoint service records a frozen charter, exact baseline, immutable protocol, expected prior head, command attempts, artifact bytes and six separate qualification dimensions. It stores snapshots and records in one SQLite transaction. Hash verification detects corruption; an independently retained external head is required to detect rollback to an otherwise valid earlier prefix.

The normal command sequence is:

```text
gymctl workbench checkpoint-start ROOT CHARTER.json
gymctl workbench checkpoint ROOT REQUEST.json --artifact-root ARTIFACT_DIRECTORY
gymctl workbench checkpoint-resume ROOT --expected-baseline-sha BASELINE --expected-head-sha256 HEAD
gymctl workbench checkpoint-export ROOT NEW_DESTINATION --expected-head-sha256 HEAD
gymctl workbench checkpoint-restore ROOT ARTIFACT_SHA256 NEW_FILE
```

`CHARTER.json` contains exactly `initiative_id`, `run_id`, `actor`, `baseline_sha`, `branch`, `purpose`, `protocol` and `acceptance_criteria`. `REQUEST.json` contains exactly `request_id`, `expected_previous_sha256`, `actor`, `head_sha`, `status`, `last_completed`, `next_action`, `dimensions`, `artifacts`, `commands`, `open_questions` and `blockers`. The committed recovery drill contains runnable examples and a separate standard-library verifier; tests also exercise actual process interruption at three commit boundaries.

For every delegated investigation:

1. Freeze a decision question, allowed files, source baseline, comparison protocol, expected evidence and stop rule. Record unknowns before assigning work. Use an isolated worktree and a disjoint write scope.
2. Register a command as `STARTED` before executing it. Retain its exact command, attempt ID and source head. After execution append `PASSED`, `FAILED` or `ABORTED` with the observed exit code and result. Never infer success from a missing process or a quiet terminal.
3. Snapshot decisive outputs by relative path and SHA-256, with bytes included in the checkpoint transaction. Save negative and inconclusive results as carefully as passing results. Update the exact next action and blockers after each meaningful result or handoff.
4. Export to a new destination, commit the export/receipts, publish the commit and read it back from the remote. Preserve the checkpoint head separately from the exported database. `durable_upload_verified: false` is intentional until actual external readback establishes that fact.
5. On resumption, inspect Git status and both local and remote heads. Verify charter, chain, snapshots, expected baseline and external anchor before continuing. Unfinished attempts remain unfinished; determine whether the process still exists before starting a replacement. A valid local chain alone does not establish process liveness or independent custody.
6. Preserve separate implementation, tests, review, CI, host and authority statuses. `ACCEPTED_SCOPED` requires implementation/tests/review passed, an evidence snapshot and no unfinished attempts. This local status is self-reported and cannot grant financial authority or replace authorized human review.

Protected trial/holdout protocols still govern scientific evaluation. The checkpoint database supplements their recoverability; it does not change holdout dates, thresholds, trial budgets or promotion permissions. The 8 February 2027 checkpoint remains a decision checkpoint, never automatic arming.
