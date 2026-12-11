# Using the implementation workbench

Run the examples from the repository's `gym-core` directory. They use the existing locked project environment:

```bash
uv sync --locked --group dev --group research --group verification
uv run --no-sync gymctl workbench --help
```

The commands accept strict JSON, reject duplicate keys and nonfinite numbers, and bound JSON input files to 1 MiB. The optional financial-statement XML file has its own 2,000,000-byte limit. Actual reads are bounded as well as file metadata. Scenario calculations produce JSON. They do not submit orders or grant financial authority. `evidence-import`, model-provenance registrations and the checkpoint commands write their explicitly selected local research stores; valuation, liquidity, task-value, statement, claim-exposure and RL calculations do not mutate a financial account.

## Decision clocks and scoped capability proposals

```bash
uv run --no-sync gymctl workbench decision-context ../docs/research/2026-12-09-roadmap-implementation/examples/decision-context-synthetic.json
uv run --no-sync gymctl workbench capability-scope ../docs/research/2026-12-09-roadmap-implementation/examples/capability-scope-synthetic.json
```

Decision context separates observation, lookback, forecast, decision, execution, holding, settlement and rebalance clocks. Every clock has an explicit interval, event, not-applicable explanation or unknown status. Owner, mandate, purpose, venue/account/instrument, snapshot, financial-journal sequence/hash and evidence references are part of the context identity. Legacy proposals without this metadata remain explicitly unresolved. Typed consumers check source availability, instrument identity and chronological order before stateful strategy mutation. Elapsed times use UTC instants, including daylight-saving transitions; a valid interval does not establish a qualified market calendar.

The capability proposal evaluator keeps the original twelve dimensions and nine levels descriptive. It matches principal, capability, explicit verb, scope, cost currency/scale, capital asset/scale, model, guard and epoch exactly. Expired, revoked, overlapping or over-budget grants are refused. Reinstatement needs a new explicit proposal. Declared counters are not an atomic spending ledger, and declarations do not authenticate an issuer. Every result retains `effect_permission: false`, `funded_authority: false` and `order_submitted: false`. Existing native effect guards and independent qualification remain necessary for any actual action.

## Financial-statement extraction and reconciliation

```bash
uv run --no-sync gymctl workbench statements ../docs/research/2026-12-09-roadmap-implementation/workers/financial-statements/example-request.json --document ../docs/research/2026-12-09-roadmap-implementation/workers/financial-statements/example.xml
```

Only the explicit `--document` argument reads a separate file; JSON cannot name files to open. Inline `xml` is also supported within the JSON size limit, but combining it with `--document` is rejected. The supplied document hash must match the exact UTF-8 bytes. DTDs, entities, processing instructions, network resolution and unsupported encoding are rejected. Parsing uses a bounded standalone XBRL numeric subset, not a full DTS, Inline-XBRL, footnote or PDF accounting interpretation.

Requests select exact entity, concept, unit, period and dimensions. Missing, nil, unsupported or conflicting facts stay unavailable. Reported facts retain their source locators. Balance-sheet, equity/noncontrolling-interest and restricted-cash rollforward checks use exact amounts and explicit context compatibility. Adjustments retain event identity, evidence facts, proposer/reviewer declarations, decision and rationale; disputed/proposed adjustments remain unresolved and do not silently change reported values. The example intentionally returns `UNRESOLVED_ADJUSTMENTS` for its disputed stock-compensation addback while its reported identities reconcile exactly.

The worker's real SEC example and separately identified excerpt retain distinct original/excerpt hashes and source locators. A zero residual is arithmetic evidence, not proof of completeness, source authenticity, data rights, accounting approval or distributable owner cash flow. All such qualification flags remain false. Evidence export produces candidates only; importing them requires a separate explicit evidence command and the existing journal's own validation.

## Claim and dependency exposure

```bash
uv run --no-sync gymctl workbench claim-exposure ../docs/research/2026-12-09-roadmap-implementation/workers/claim-dependencies/fixture.json
```

This fictional fixture exercises versioned products, claims, issuer/custodian nodes, dated dependencies, unknown legal terms, exact values and correlated-failure scenarios. Repeated paths to the same economic holding count that holding once in a combined scenario. Different currencies remain separate; missing valuations stay unknown. Caller-supplied holdings are explicitly unverified. Claim input is limited to 64 nested JSON containers and 1024-bit nonnegative integer operands; finite exact arithmetic preserves large valid values without allowing unbounded result serialization.

To assess existing local journals, use explicit paths:

```text
gymctl workbench claim-journals REQUEST.json --financial-journal FINANCIAL.sqlite3 --evidence-journal research_protocol.sqlite3 --bindings BINDINGS.json --store live
```

`REQUEST.json` uses the same strict claim schema but has an empty `holdings` array. `BINDINGS.json` is exactly `{"bindings": [...]}`; each record contains `quantity_scale`, `claim`, `valuation` and `ownership_evidence_id`. The binding must cover every positive scoped journal asset. The projection includes available, reserved, in-transit and unsettled assets without counting reservations twice; it rejects unresolved suspense and preserves reconciliation failures. Neither command initializes a missing financial or evidence journal. Each journal is read in its own consistent snapshot; the result does not claim a cross-database atomic snapshot.

An evidence-backed result can say `DOCUMENTED_INPUTS_ONLY`; it cannot adjudicate legal enforceability, real beneficial ownership or permissions. `legal_approval` and `ownership_adjudication` remain null, and `new_exposure_blocked` remains true. Do not copy fictional legal declarations into a real investigation. See the worker report for strict schemas, date/expiry rules and remaining professional review.

## Model provenance and contamination probes

```text
gymctl workbench model-provenance ROOT REQUEST.json --store demo
```

For a first synthetic registration, `REQUEST.json` can be `workers/model-provenance/example-register-model.json`. The adapter uses the existing experiment registry. Actions include model/update registration, protocol freeze, attempt registration, forecasts, outcomes, evaluation, abort and census. Native receipts come from the actual clock. Save each exact request before sending it; replay the same `request_id` after an uncertain interruption to obtain its existing receipt. Changed content under the same operation identity is refused.

Freeze model/provider/checkpoint identity, retrieval policy, paired units, input variants and attempt budget before forecasting. Complete the paired baseline/candidate matrix before accepting any outcome. Incomplete and aborted attempts stay in the census; evaluation does not select a winner. Unknown training information and provider changes block clean historical eligibility; consistent declarations still do not prove clean model knowledge. Prospective eligibility requires native freezes before future decisions and outcomes. Anonymization/counterfactual sensitivity reports exact paired losses and leaves contamination undetermined.

The worker's executable example preserves a complete native journal, requests, receipts, failed/incomplete attempt and final census. It invokes no model and opens no protected cohort. Actual model artifacts, provider provenance, independent outcome custody and prospective performance are unresolved. See `workers/model-provenance/report.md` for complete action fields and the interruption recovery procedure.

## Read-only thesis and dated liquidity

```bash
uv run --no-sync gymctl workbench thesis-fixture ../docs/research/2026-12-09-roadmap-implementation/workers/evidence-vertical/synthetic-thesis-case.json
uv run --no-sync gymctl workbench liquidity ../docs/research/2026-12-09-roadmap-implementation/workers/financial-contracts/liquidity-example.json
```

`thesis-fixture` creates an isolated temporary demo journal. Historical fixture clocks are accepted only for an explicitly synthetic demo; the supplied `expected` field cannot alter the calculation. The result is a hypothetical review with evidence references and scenario assumptions. It is not a forecast calibrated to observed investment returns.

For a real permitted evidence journal, use `evidence-import ROOT INPUT [--store demo|live]`, then `thesis ROOT INPUT [--store demo|live]`. These commands use the actual current clock. A thesis requires an existing evidence journal. Rights, expiry, withdrawals, restatements, source conflicts, units and scale are evaluated when the evidence is consumed. The word `live` selects an existing research evidence namespace; it does not create execution rights or validate a source's legal entitlement.

The thesis input schema is demonstrated in the synthetic case's `observations` and `request` fields. The ingestion input is `{"observations": [...]}`; the thesis input is the synthetic case's `request` object. Passing the observations list without its wrapper is rejected. Do not copy fictional facts or fixture rights into a real investigation. Document URI/hash/locator records establish traceability; external document authenticity and entitlement still require evidence. This implementation accepts structured facts and does not claim an adjudicated general-purpose financial-PDF parser.

The liquidity example includes exact integer quanta, accounts, dated obligations and explicit conditional receipts/transfers. Cash, NAV, inaccessible balances and debt remain distinct. Unsupported ownership/currency pooling is refused; a later cure does not delete a missed deadline. Journal-backed projections use `accounts_from_journal` in `services/treasury/liquidity_io.py`, which verifies the journal's state and reports unresolved reconciliation breaks.

## Versioned thesis lifecycle and bounded review queue

```text
gymctl workbench thesis-lifecycle ROOT REQUEST.json --store demo
gymctl workbench thesis-lifecycle ROOT EVALUATE.json --store demo --evidence-root EXISTING_EVIDENCE_ROOT
```

The lifecycle uses the existing experiment registry and records immutable policy, version, evaluation, review and retirement events. Start with `workers/thesis-lifecycle/example-policy.json`; use the returned policy event ID in `example-version.json` instead of its all-zero placeholder. Every mutating request has schema `tradinggym-thesis-lifecycle/1`, an action and a unique `request_id`. Save exact request bytes before execution and retry the same operation identity after an uncertain interruption; changed content or a changed explicit evidence path is refused.

Actions are `register_policy`, `register_version`, `evaluate`, `review`, `retire` and `queue`. Only `evaluate` accepts `--evidence-root`; paths inside request JSON are rejected. Evaluation uses the actual consumption clock and existing evidence journal. Missing, stale, withdrawn or unusable evidence produces retained abstention or invalidation. It never initializes a missing evidence journal. A version embeds a thesis request with `as_of: null`; it cannot replace the native evaluation clock with a historical claim.

Review policy bounds active theses, pending reviews, review capacity per time window, review interval and evaluation age. Unknown capacity is not unlimited. Denied versions remain recorded, and supersession or retirement preserves already-due review obligations. A declared materiality priority does not establish actual portfolio impact. `ACCEPT_FOR_RESEARCH`, `ACKNOWLEDGE` and `REJECT` record documentary dispositions; reviewer identity remains unauthenticated. A fresh evaluation of the current review basis is required for research-reference eligibility, which never grants financial authority.

A read-only queue request is exactly `{"schema":"tradinggym-thesis-lifecycle/1","action":"queue","policy_id":"RETURNED_POLICY_EVENT_SHA256","through":null,"as_of":null}`. Save the returned sequence bound and time for a repeatable historical snapshot. Queue reads validate the existing journal and never initialize an absent one. A queue response cannot claim fresh monitoring or reference eligibility; process liveness stays unknown. The native-clock example and independent review under `workers/thesis-lifecycle/` demonstrate source revision, exact retry, terminal backlog retention, capacity denial and interrupted transaction recovery. Actual owner mandates, independent custody, source authenticity, reviewer authentication and prospective monitoring benefit remain unresolved.

## Paired task quality and complete declared costs

```bash
uv run --no-sync gymctl workbench task-value ../docs/research/2026-12-09-roadmap-implementation/examples/task-value-synthetic.json
```

This example has one synthetic paired task. Its independently calculable cost is 10 baseline versus 7 candidate, including labor, compute and review. It does not estimate a real user's savings. Costs must share a declared period/currency and include labor, data, compute, operations, review, incidents, migration and capital. `null` remains unknown and produces `INCOMPLETE_INPUTS`; an explicit zero is a claim requiring justification. A candidate that misses the declared quality floor or permitted quality loss fails the quality gate even if it is faster. Reused independent-unit identifiers do not become new independent observations.

The selected workflow in `task-cards.json` is autonomous trading with multi-asset portfolio and treasury management. The owner also authorized ordinary libraries/providers and adapting local data using the retained Wallex/Nobitex studies. Actual dataset bytes, account scope, liabilities, capital/risk budget and empirical acceptance thresholds remain explicit inputs. The earlier thesis and dated-liquidity cards remain useful components of that selected workflow.

## Source-bound PAPER decisions

```text
gymctl workbench paper-workflow RUN_ROOT REQUEST.json --evidence-root EXISTING_EVIDENCE_ROOT --store demo
```

This command composes existing native evidence, portfolio planning, independent risk, capital leases, `FinancialStore`, `WorkflowOMS`, lot accounting, reconciliation and attribution. Requests use `tradinggym-paper-decision-workflow/1`, an explicit `paper` environment, a unique request ID, a declared mandate and source-backed target proposals. The strict schema and a fresh-clock synthetic request generator are in `services/decision_workflow_example.py`; complete behavior and validation are documented in [the paper workflow report](workers/paper-decision-workflow/report.md).

The mandate declares owner/account scope, allowed purposes, minimum/maximum holding horizon, cash, gross risk, order/notional limits and evidence/quote ages. Actual native receipt time is required. Missing, stale, unauthorized-for-use or receipt-unknown evidence abstains. Targets and priorities remain declarations; resolving a fact does not itself infer a profitable trade. This adapter supports isolated unleveraged BTC/ETH–USDT scenarios. The broader autonomous portfolio coordinator is tracked separately.

Choose `FULL_FILL_AT_SUPPLIED_BOOK` or `UNKNOWN_DELIVERY_LATE_FILL`. The latter retains native holds through delivery uncertainty, cancellation acknowledgment, a partial fill and an unmatched terminal report; a later fill permits verified settlement. The report includes all intermediate quantities, held cash and financial heads. These schedules are synthetic scenarios, not measured exchange fill probabilities.

Registration freezes request, evidence and source/runtime identity before private calculation. An exact retry returns the saved result and verified financial snapshot; changed content under the same ID is refused. An interrupted unfinished private scenario is recomputed from its frozen inputs. This is isolated replay recovery, not continuation of a shared running financial account. The optional `live` store name selects an evidence namespace only; execution remains PAPER.

## Continuous local thesis monitoring

```text
gymctl workbench thesis-monitor-watch ROOT WATCH.json --evidence-root EXISTING_EVIDENCE_ROOT --delivery-root REPORT_DIRECTORY --store demo
```

The request is exactly `{"schema":"tradinggym-thesis-monitor-watch/1","policy_id":"EXISTING_POLICY_EVENT_SHA256","max_evaluations":8,"interval_seconds":60,"max_cycles":10}`. The policy must already exist. Set `max_cycles` to `null` only for an explicitly continuous invocation. The process uses existing ownership and heartbeat mechanisms, runs ticks serially, recovers already committed report deliveries before producing more work, and writes immutable local reports identified by evaluation events.

Report-delivery failure never discards the committed evaluation. Restart with the same policy and destination to recover missing files; conflicting content is refused. Completion exits 0, interruption 130, tick failure 2, delivery failure 3 and exhausted lifecycle capacity 4. Local process liveness is observed only while this invocation runs. Installing a service, sending a human notification and ranking actual portfolio consequences remain separate work. See [the watcher guide](workers/coordinator/thesis-monitor-watch.md) for the actual-clock two-cycle receipt and fault behavior.

## Pinned local data and autonomous portfolio/treasury research

```text
gymctl workbench adapt-local-data ADAPTATION.json --output-root BUNDLE_DIRECTORY
gymctl workbench autonomous-paper RUN_ROOT AUTONOMOUS.json --adapted-manifest BUNDLE.json --adapted-manifest-sha256 EXACT_SHA256 --store demo
gymctl workbench autonomous-paper RUN_ROOT AUTONOMOUS.json --market-root EXISTING_MARKET_DIRECTORY --store demo
```

Choose exactly one source for `autonomous-paper`: a native market directory containing `market.db`, or the exact adaptation bundle and its external SHA-256 pin. All input paths must be explicit, absolute or relative to the invocation directory, without parent traversal. The adaptation request and its complete field contract are in [the local-data guide](workers/local-data-adaptation/report.md). It accepts bounded pinned OHLCV CSV files or an offline native candle-vintages snapshot. Original files remain unchanged. Actual source receipts remain distinct from assumed period-end availability; missing source clocks do not become observed quotes.

The retained Wallex/Nobitex studies supply dated spread/depth evidence, sample counts and calibration knowledge times. The request supplies fees, instrument precision/minimums, stress multipliers, order caps and participation assumptions explicitly. The older report's assumed 30% Nobitex fee discount is excluded. No current fee tier, historical order-book ladder or private account data is inferred. Explicit IRR/RLS-to-TMN conversion also scales quote-denominated volume; base-denominated volume is preserved. The adapter creates bars and clearly marked synthetic quote scenarios. It refuses to call those scenarios real exchange observations.

The original study databases referenced `D:/Github/Trade/data/live/` on the owner's machine. Those bytes are not available in this checkout. To use them, export a bounded frozen CSV or self-contained SQLite snapshot, compute its SHA-256, and set its exact path, units, columns and clock policy in `ADAPTATION.json`. The adapter verifies the pin before publication. A real user's dataset is not included in the repository examples. Public provider contracts and retained study limits are recorded in [the provider readback](workers/completion/provider-contract-readback.md) and [the venue review](workers/completion/iranian-venue-calibration-review.md).

The original autonomous schema `tradinggym-autonomous-paper-research/1` uses an explicit `paper` environment, a unique request ID, a bounded historical window, a native strategy, a declared mandate and separately scoped accounts. Each account declares its venue, quote currency/scale, opening cash, empty opening holdings, liabilities, minimum cash buffer, access status/expiry, symbols, policy and execution cost assumptions. All fields are required where the strict schema expects them; missing account facts are not guessed. The [autonomous worker report](workers/autonomous-paper/report.md) documents the contract and executable example.

The coordinator protects dated liabilities and the cash buffer before assigning investable cash. It then generates targets through the existing causal native strategy and portfolio replay. Account, venue and currency scopes stay separate. Frozen, expired, underfunded or stale-data scenarios produce retained no-trade outcomes; a later cash surplus does not erase a missed obligation. A verified causal adaptation can feed this replay, while retrospective calibration and mismatched fees are refused. Registration retains the complete frozen source and request before calculation. Exact retries return the saved result, even if the original source later changes or disappears.

The execution engine is `NATIVE_PORTFOLIO_BOOKED_NOTIONAL_V1`. Its balances use native Decimal booked notionals and may retain fractions smaller than financial-journal quanta. Under schema `/1`, accounts replay independently and may reuse the same displayed tape capacity. Explicit schema `/2` adds declared opening portfolios and shared modeled receipt capacity; it retains native booked-notional accounting. Canonical persistent PAPER accounts use the separate commands below. Cross-venue transfers remain unsupported, and none of these commands grants funded authority.

The hourly synthetic data example intentionally has no fresh quote at its decision boundary under the native 120-second quote-age limit. Its no-trade result is retained. The separate one-minute autonomous example exercises automatic decisions and simulated fills without relaxing that limit or inventing observations between bars. Both examples are software evidence, not estimates of investment returns or live fill probability.

## Opening portfolios, shared capacity and prepared execution

The explicit schema `tradinggym-autonomous-paper-research/2` retains the bounded autonomous request and adds a capacity declaration, for example `capacity={"mode":"SHARED_BEST_LEVEL_V1","max_participation":"0.5","allocation":"ACCOUNT_SCOPE_PRIORITY_V1"}`. It accepts explicit opening inventory with quantity, entry price, acquisition/knowledge clocks and evidence reference. A fresh strictly prior quote values the opening portfolio without inventing an opening trade. Shared execution uses one gross receipt budget per venue/symbol/side and deterministic account priority. See the [complete contract and example](../2026-12-10-continuation/workers/portfolio-capacity/report.md); `/1` historical records retain their original semantics.

```text
gymctl workbench autonomous-prepare RUN_ROOT RESEARCH.json --market-root MARKET_ROOT --store demo
gymctl workbench autonomous-runner RUN_ROOT PLAN.json --delivery-root REPORT_DIRECTORY --store demo
```

Preparation can instead use the same adapted-manifest path and exact pin accepted by `autonomous-paper`. It freezes the registration before replay. A `tradinggym-autonomous-runner/1` plan includes 1–16 distinct prepared registrations, their exact request/source hashes, `not_before` times and explicit job/wall/worker budgets. The runner verifies all pins, uses an isolated native worker, recovers existing committed results first and publishes immutable local reports. Paused, stopped, uncertain and delivery-failed outcomes remain distinct. It runs finite frozen research jobs and does not roll canonical capital between them or install a recurring controller. [Runner specification](../2026-12-10-continuation/workers/runner/report.md).

## Persistent canonical PAPER accounts and treasury

```text
gymctl workbench paper-account-init ACCOUNT_ROOT OPENING.json --store demo
gymctl workbench paper-account ACCOUNT_ROOT ACCOUNT_ID --store demo
gymctl workbench paper-account-decision ACCOUNT_ROOT DECISION.json --evidence-root EVIDENCE_ROOT --store demo
gymctl workbench paper-account-bridge ACCOUNT_ROOT BRIDGE.json --autonomous-root RUN_ROOT --evidence-root EVIDENCE_ROOT --store demo
gymctl workbench paper-treasury-reassess ACCOUNT_ROOT ASSESSMENT.json --store demo
```

Initialization binds the declared owner, mandate, account, USDT cash and supported BTC/ETH positions/basis exactly once. Optional `treasury` declares minimum buffer and dated liabilities; the native named reservation protects their entire amount. Later decisions require the expected revision and current causal evidence/books. They consume the verified predecessor account through native risk, capital leases, OMS and accounting. Exact retries return the original result without resetting capital or reverting the latest revision. Missing/abstained proposals retain existing holdings. [Persistent account contract](../2026-12-10-continuation/workers/persistent-accounts/report.md).

The bridge request uses `tradinggym-autonomous-paper-account-bridge/1`, exact source registration/result/report/target identities and an explicit source-venue-to-`paper` mapping. `POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS` makes a selected historical READY allocation a new rebalance proposal using fresh evidence and books. Source balances, fills, fees and strategy-entry orders are not copied. The canonical account and independent native risk remain authoritative. The source and account must share the declared mandate and complete immutable treasury contract. [Bridge fields and executable synthetic demonstration](../2026-12-10-continuation/workers/persistent-accounts/treasury-and-allocation-bridge.md).

The reassessment schema is `tradinggym-paper-treasury-reassessment/1`. It binds expected account revision, owner/mandate/account, cutoff, expiry and fresh declared facts containing the complete liability/buffer and access snapshot. The existing journal and native liquidity ladder produce separate physical-backing, reserve-increase, access and available-cash deadline findings. Noncash holdings are excluded from cash backing; protected cash remains unavailable to the no-release ladder. The command appends an immutable observational receipt without changing canonical financial state. Exact historical receipts remain retrievable after later account revisions. It performs no payment, reserve change or automatic trading intervention. [Full reassessment contract](../2026-12-10-continuation/workers/treasury-reassessment/report.md).

These commands have strict bounded JSON inputs. Historical example clocks are retained evidence; new decisions and assessments need genuinely new facts and current observation/receipt clocks. `store=live` names a separate research namespace and does not change the required PAPER financial environment. The [continuation guide](../2026-12-10-continuation/README.md) distinguishes software acceptance from broader recurring operation, account authenticity and installed-host qualification.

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
