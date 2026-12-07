# TradingGYM consolidation and profitability plan

**Planning baseline** — December 5, 2026, checkout `19af4ed`. Verify the revision again when implementation starts.

**Status** — Final implementation handoff. The register below fixes the intended ownership boundaries for known overlaps. A1 must verify callers and add any paths discovered during implementation. A deletion requires evidence for the specific path being retired.

## What this plan delivers

Make Astra daily spot the reference strategy and give historical replay and forward paper trading one decision, order and accounting path. Remove redundant implementations as their callers migrate. Then test whether a learned forecast or better execution policy earns more after costs on fresh evidence.

Astra combines several volatility-scaled EMA trend signals with defensive gold and a constrained allocation rule. The standalone `ema-trend` strategy is a simpler comparator. Champion V2 adds a faster GRU forecast and blends its weights after solving the slow portfolio. The previous Windows check found both Champion journal tasks disabled. The historical Astra replay used daily opening prices even when it capped quantity using first-hour volume. In the 512-day, 40-basis-point scenario, the capped replay returned +6.72% at 1,000 USDT, +4.25% at 10,000 USDT, and −7.09% at 100,000 USDT. One basis point is 0.01 percentage points. These results establish test cases for cost and capacity, with executable profitability still open. [Astra evidence](astra-review/market-extension/CAPITAL_EXECUTION_REVIEW.md) · [Earlier review and implementation history](2026-12-02-comprehensive-review.md)

The three supplied notes cover two overlapping topics, core-engine design and profitability. This document turns them and the consolidation request into one task sequence. The earlier comprehensive review remains the record of findings and work already attempted. Inspect its acceptance criteria when a task below touches the same code.

## Instructions for the implementing agent

1. Pick the first unfinished task whose dependencies are satisfied. Read its named files, callers, and tests. Confirm ownership using actual imports, dispatch tables, and configuration before editing.
2. Record the starting revision and worktree changes. Use existing interfaces and tests where they cover the requirement. Add a focused regression when the current tests cannot distinguish broken behavior from correct behavior.
3. Keep each change to one boundary. First capture the current behavior, then change the callers, compare outputs, and remove code made redundant by that migration. For an intentional defect correction, record the old output, the corrected output, and a fixture proving the new rule.
4. Report each task by ID with status, files changed, exact commands, result counts, and remaining dependencies. Use `done`, `partial`, or `blocked` with the specific reason. Mark an already-complete item done only after verifying its ordinary entry point.
5. Keep research protocols and results separate. Freeze the protocol before evaluating the reserved data. Store measured evidence and explicit gaps alongside each result. Fixture success, historical replay, forward paper results, and protected executor verification are separate outcomes.

**Dependency order** — A1 → A2 → B1 → B2 → B3 → C1 → C2 → C3 → D1 → D2. R1 can start after A1 and must close before a fresh comparison qualifies under D1. O1 can start after A1. O2 needs A1 and a verified inventory of evidence readers. D3 needs an executable comparison from C3. D4 needs D1 and a reliable shared-budget path. D5 needs D3 and suitable recorded order outcomes. V1 needs C1 for the common financial contract and is required before a funded qualification claim. E1 reviews all applicable outcomes. Do the safe preparatory work for a blocked task, then pick the next eligible task.

## Repository-wide consolidation register
**Execution record.** A1 and A2 are recorded in [consolidation-a1-a2-inventory.md](consolidation-a1-a2-inventory.md): owners per entry point, the duplicated paths found with the check that would confirm each, the observed scheduler state, and the pinned reference cases with their parity evidence. Later tasks append their status there rather than starting a second document.

These are migration decisions for known paths. A1 must confirm live callers, include compatibility readers and offline tools, and add discovered overlaps to this register. Compare the implementation behind each name. A similar name or a shared helper provides weak evidence of duplicate ownership.

| Area and competing paths | Surviving owner or deliberate separation | Work and retirement check |
|---|---|---|
| Generic CLI replay, shared portfolio replay, `astra-paper`, promoted reference arms | Astra owns the daily spot reference policy. Generic replay and research controls remain providers or adapters where their semantics differ. | A1, B2, C2–C3. Verify registered strategy IDs and legacy command aliases, then remove independent copies of migrated decision logic. |
| Champion V1, V2, score scripts, twin schedules | Share forecast-to-order and paper scoring contracts. Keep journal versions readable and the V1/V2 policies separately identified as long as they remain useful comparators. | B2–B3, C1–C3. Trace installed task actions and configuration. Replay an old journal and verify new slots go through one writer. |
| Standalone EMA, slow Astra sleeves, GRU, specialist proposals and meta gateway | One forecast/proposal contract with named providers, cadence, units, admissibility and artifact identity. Keep provider-specific training and inference. | B2, D2, D4. Verify inputs and scores against old paths, then remove duplicated conversion, gating or publication code only where semantics match. |
| Candle reader, DataPortal, forward feature loaders, reconstructed research panels | Shared decision-time observation and eligibility rules. Each source retains an adapter and records its coverage. | B1. Test the same late, stale, revised, duplicate and zero-volume observations through every migrated caller. |
| Reference allocation, convex solve, Champion slow/fast blend, research allocation controls | One active final allocation and order-verification path for paper spot. Alternative solvers stay isolated as research controls or independent numerical verifiers. | B3, C3. Prove simultaneous reallocation and final combined order constraints before deleting an old active path. |
| Allocator budgets, treasury projections, venue constraints, existing order reservations | Ledger and reservations supply spendable state. Treasury supplies transfer and funding proposals. The order admission path applies hard venue and account limits to proposed orders. | B3, C1, V1. Test competing proposals and conflicting snapshots. Retire callers that bypass the authoritative reservation check. |
| Historical fills, forward fills, paper pilot fills, protected venue updates | Shared order lifecycle and ledger posting rules. Separate adapters for simulated fills, recorded quotes, and authenticated venue outcomes. | C1–C3, V1. Verify equivalent economic inputs reconcile identically and each adapter declares its evidence type. |
| Simulator cash book, paper financial store, statement reconstruction, desk estimates | Use the financial store as owner for the migrated paper account and derive statements from its posted events. Preserve the simulator where a distinct research contract needs it. | C1–C3. Compare statement components and remove alternate paper balance mutations after read-only projections migrate. |
| Multi-venue transfers, reservations, treasury, ownership records | One transfer identity from source reservation through settlement. Retain the distinct venue account scopes and custody boundaries. | C1, V1. Test duplicates, delayed credit, currencies, aborted transfer, fees once, and attempted spend before settlement. |
| Pilot JobResults, forward journal head, direct CLI writes, desk publication | One durable decision and job result per intended slot. Desk reads a published generation and ledger receipt. | C2–C3. Simulate restart after decision and effect commits. Verify an old caller cannot write a second result. |
| Research protocol, prospective comparisons, experiment registry and trial ledger | Shared registration identity, evidence-use and recovery rules. The registry owns study configuration. The trial ledger owns the counted attempts. | R1. Inject failure around both stores and migrate old readers before pruning transaction orchestration. |
| Replay manifest, checkpoint script, research scores, qualification evaluator | One provenance and eligibility contract feeding separately labeled engineering, independence and readiness outcomes. | R1, D1, V1. Retain historical reports. Require repeated pinned outputs before claiming replay parity and independent data before qualifying performance. |
| CLI, API and desk views of results, filters and trading readiness | One read projection for shared facts. Each presentation can format them for its audience and locale. | C2–C3. Compare the same published generation across surfaces, including stale data, missing costs and authority state. |
| Collector ingestion, passive checkpoints, manual compaction, raw recovery | Collector owns normal writes and publication. Isolated maintenance owns explicit truncation. Raw recovery shares verified segment and quarantine rules. | O1. Check lock ownership and crash recovery and measure fresh writes after a real restart. |
| Market raw segments, SQLite indexes, run JSON, old campaign and qualification copies | Keep raw and indexed projections while their readers require both. One active run-store format and one retention rule per artifact class. | O2. Measure physical footprint and trace replay or evidence dependencies before pruning. |
| Python paper authority, Rust submit/cancel/STOP, broker settlement and credentials | Paper hands off at the existing executor contract. The protected executor and authenticated venue evidence own real order state. Keep emergency STOP independent of the model and desk. | V1. Trace the installed process and verify actual protected behavior under the applicable protocol. |
| Paper pilot result envelope, `latest.json` publisher, receipt producer | One writer for `slots/<slot>/result.json` and `latest.json`. The receipt producer supplies the input only. | C2. A slot produced by `scripts/build_pilot_receipt.py --run` stores a bare payload and publishes nothing, while the CLI stores `{slot: payload}` and publishes `latest.json`; prove one envelope with a slot visible on both surfaces. |
| Leader journal append, Champion V1 append, Champion V2 append | `commit_journal_record` is the surviving append contract. | C2. V2 already uses it; V1 uses `append_jsonl_locked` and the leader writer appends through `append_mix_journal_v2` with no lock. Retire the unlocked path only after a restart-after-append test. **Closed 2026-12-06:** V1 commits through `commit_journal_record`, `append_leader_entry` holds the journal lock, `append_jsonl_locked` is deleted with zero references, `scripts/record_mix_journal_v2.py` locks its append and counts only real writes, and `tests/test_journal_writer_contract.py` is the restart-after-append proof. |

### Decisions when two components disagree

1. **Market input** — choose the recorded revision observable at the decision cutoff. A later correction belongs in a later decision or an explicitly versioned research rerun. Missing eligibility, stale quotes and unresolved clock conflicts follow the recorded gap policy.
2. **Trade intent and spendability** — a forecast or proposed weight carries no spending authority. Use the committed ledger and reservations to determine available cash or inventory. Recheck final rounded orders against all hard limits. If the combined proposal is infeasible, emit the deterministic resize or refusal with its reason.
3. **Order outcome** — an adapter proposes a fill under its declared evidence rules. The ledger posts each verified effect once by identity. An unresolved real submit or cancel requires reconciliation before further dispatch according to the executor contract. The desk displays committed state and explicitly labels pending facts.
4. **Research outcome** — a score can describe its run. Qualification uses the registered version, approved evidence use, benchmark and eligibility checks. A job that ran, a report that rendered, and a hypothesis that passed its evidence gate are separate outcomes.

### Required closure record for every retirement

Record the path and symbols, last known callers, successor, migration commit, the exact parity query or test and its result, historical artifact versions exercised, and removed files or registrations. Search dynamic registries, scheduled scripts and settings, CLI/API routes, tests, and evidence readers. Check the installed task definitions when applicable. Run the normal successor entry point and verify that it cannot invoke the retired writer. If an intentional compatibility path remains, name its owner and what still uses it. No path may be omitted from the register because it is disabled or historical.

### Local verification commands

Run from `gym-core` using the checkout's existing virtual environment. Select the affected test files for each change. These commands illustrate the minimum check for the shared path and the phase-exit Python suite.

```powershell
rtk proxy ./.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --tb=short tests/test_decision_time_inputs_and_journal_commit.py tests/test_causality_and_journal_invariants.py tests/test_paper_pilot_completion.py tests/test_scheduled_gate_and_live_projection.py
rtk proxy ./.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --tb=short tests
```

For optimizer, collector and evidence changes, also select the local tests for those components and the relevant G57 benchmark. From the repository root, run `rtk proxy git diff --check`. Record the host, workload, concurrent collector activity and available disk space for performance runs. Trace the actual normal entry point for each migrated path. A passing helper test establishes the helper's behavior.

## A. Inventory and freeze the reference

### A1. Map callers and assign one owner per responsibility

**Start here** — `gym-core/src/gym/cli.py`, `commands/research.py`, `commands/paper_pilot.py`, `scripts/windows/Install-ChampionJournals.ps1`, `scripts/windows/Install-PaperPilot.ps1`, and the desk API and UI under `gym-core/src/gym`.

1. Trace `astra-paper` through the reference portfolio command to the target provider and simulated fills. Trace each Champion script through its journal writer and scorer. Trace the paper pilot from receipt admission through its terminal outcome and statement. Trace where the desk reads each result.
2. Inventory paths that choose eligible assets, read market inputs, score forecasts, allocate capital, form orders, simulate fills, post financial effects, publish receipts, or write desk projections. Check imports, script arguments, dynamic dispatch, API routes, and historical receipt readers.
3. For each implementation record its caller, input and output, state it owns, and disposition. Use active shared implementation, active adapter, research comparator, compatibility reader, or deletion candidate. Name the replacement and removal check for every deletion candidate. Record scheduler configuration and observed activity separately.

**Done when** every active entry point reaches a named owner for each responsibility and every proposed removal has a caller check. If a historically important path has no active caller, retain its existing evidence and decide whether a readable compatibility path is still needed.

### A2. Capture small, repeatable reference cases

**Depends on A1.** Start with `promoted_portfolio.py`, `champion_forward_scorer.py`, existing paper pilot tests, and `services/trading/reproducibility.py`.

1. Pin a small window with usable data and one with gaps. Record market, decision times, input revision identifiers, fees, balances, execution assumptions, and starting holdings. Use isolated scratch stores and the existing run/evidence format.
2. Run Astra through its CLI. Exercise the normal forward writer and scorer on isolated inputs. Include a shared fixture where both receive the same decision snapshot and fill policy. Save ordered decision, order, fill, fee, cash, holdings and valuation records and their digests.
3. Label pre-existing divergences. Include at least the opening-price scenario, a bid/ask scenario, and a no-fill slot. Rerun each pinned case twice and compare economic records with an ordered field diff. Separate runtime timestamps from decision and accounting values.

**Done when** another implementer can reproduce the baseline from the recorded command and inputs, and any unstable output has a recorded cause or blocks parity for that field.

## B. Build one forecast-to-order path

### B1. Unify the decision-time market snapshot

**Depends on A2.** Start with `services/data_portal.py`, `adapters/candle_reader.py`, `domain/forecasts/decision_frame.py` and `model_manifest.py`.

1. Reuse an existing snapshot type. Carry slot identity, cutoff, venue and instrument, selected market revision and its receipt time, quote age, feature availability, historical eligibility, and gap reason.
2. Make replay and forward adapters resolve these fields with the same rules. Accept bars and quotes only when observable at the decision cutoff. Preserve the difference between unknown activity and observed zero volume. Apply one declared policy for late, stale, and incomplete inputs.
3. Test a late first receipt, a correction visible only to later decisions, an old bar competing in a current rank, a missing quote, and an observed zero-volume bar. Compare snapshot digests for identical inputs.

**Done when** both callers produce the same snapshot or abstention under the same captured inputs. Missing historical listing or availability evidence must appear in the report.

### B2. Give forecast providers one contract

**Depends on B1.** Start with `domain/strategy_sleeves.py`, `domain/portfolio_policy.py`, `domain/forecasts/proposals.py`, `model_manifest.py`, and `services/forward/champion_v2_journal.py`.

1. Reuse the existing forecast and provenance records. Carry instrument, horizon, score units, cutoff, model version, and an explicit abstention. Convert scores to expected returns at one named boundary. Preserve the reference mapping and the defensive gold policy initially.
2. Route Astra through the contract first. Keep standalone EMA and the existing GRU callable as comparators where needed. Verify that a disabled or absent model produces a visible result and that inference uses exactly the artifact bytes identified in its receipt.
3. Verify identical forecast inputs and outputs for replay and forward adapters. Cover expired or mismatched artifacts, incomplete feature coverage, warmup, and a real eligible forecast.

**Done when** adding a forecast provider requires no copy of allocation, order verification, or accounting.

### B3. Allocate and verify final orders once

**Depends on B2.** Start with `domain/portfolio_policy.py`, `domain/covariance_models.py`, `domain/convex_optimizer.py`, and the post-solve blend in `champion_v2_journal.py`.

1. Route the daily reference through its existing allocation rules. Pass current holdings, available cash, reserved amounts, expected trading costs and venue limits into the common path. First reproduce the reference output on an ordinary case.
2. At the final order boundary, validate the combined slow and fast quantities after rounding and venue minimum sizes. Check shared cash, cash reserve, exposure, per-asset and related-asset concentration, and trade or liquidity bounds. Define a deterministic resize or abstention when combined orders exceed a limit. Release or reuse reservations only according to recorded financial state.
3. On small cases compare the chosen objective against an independent enumeration or numerical reference. Include a full-budget reallocation requiring one asset to sell while another buys, simultaneous claims on cash, and a slow/fast blend whose individual parts fit yet whose combined orders exceed a limit. If a solver misses the reference, record the reproduction and fix or replace that solver path before adopting it.

**Done when** both callers emit the same ordered intents for the same forecast, holdings and constraints, and no rejected quantity reaches the ledger.

## C. Unify paper execution, publication and pruning

### C1. Use one order lifecycle and financial store

**Depends on B3.** Start with `services/trading/paper_pilot.py`, `services/trading/portfolio_statement.py`, `adapters/persistence/financial_store.py`, and `services/forward/champion_forward_scorer.py`.

1. Reuse the paper order and ledger contracts for stable intent and fill identities, admission, reservation, partial fill, expiry, cancellation and settlement. Give each comparison arm its own account. Within each account every strategy shares cash and inventory.
2. Keep fill adapters for historical next-open, executable bid/ask with displayed size, and deterministic fixture fills. In the executable adapter, buys use asks and sells use bids. Enforce quote age, available quantity and order deadline. Use later prices and volume only for fill simulation or valuation. Record missing coverage, unfilled quantities, and the scenario used.
3. Post fills and fees once and derive statements from the shared ledger. Preserve positions through missed slots and mark stale valuations explicitly. For multi-venue compatibility, exercise unsettled transfers, fee recognition and destination spendability. Scope the first pilot to one spot venue.
4. Interrupt after the decision write, after the first of two fills, and after settlement before acknowledgment. Retry the ordinary entry point and verify exactly one economic effect per fill. Test partial fill, no fill, timeout, price rounding, fee calculation, and reconciliation with zero unexplained residual on the fixture.

**Done when** identical fill events give identical cash, holdings, fees and valuation in replay and forward paper. A fill-policy difference is visible in the run inputs and digest.

### C2. Publish one durable slot result and migrate callers

**Depends on C1.** Start with `commands/paper_pilot.py`, `services/scheduled_job_gate.py`, `services/forward/champion_v2_journal.py`, and `services/trading/desk_projections.py`.

1. Connect the CLI replay, journal command, and scheduled paper path to the common pipeline. Keep existing user-facing commands and historical receipt readers during migration. The existing historical receipt builder exercises accounting. Wire the real forecast, configuration identity and cutoff into the ordinary paper job.
2. Bind one decision to a slot and journal predecessor. An identical retry reads the committed result. A conflicting decision is rejected. A late or absent receipt yields a durable missed slot. Publish decisions, fills and valuation from the same committed result so the desk cannot mix generations.
3. Verify the actual installed scheduler invocation when authorized and its input producer is ready. Test before-cutoff arrival, late input, restart, duplicate invocation and a stale rule revision. Validate desk output with eligible and missed slots, fill and abstention reasons, provisional marks, and returns. Where the view is translated, exercise both EN and FA on desktop and a narrow viewport.

**Done when** all three entry points use the common code on a controlled fixture and the real scheduled run is either independently verified or explicitly pending with its prerequisite.

### C3. Remove replaced implementations and close parity

**Depends on C2.** Update the A1 inventory as callers migrate. Remove redundant writers, allocation or execution copies, obsolete wrappers, and duplicate receipt builders in the change that retires them. Search for dynamic registries, scripts and fixture readers before deleting. Keep research comparators as providers or pinned evidence where they still have a role. Preserve decoding of retained artifacts.

Run the A2 parity cases through each migrated caller. Compare decisions, quantities, fills, fees, cash, holdings and valuation. Document intentional corrections one field at a time. Exercise normal CLI, scheduler and desk contracts. Run the affected tests at every migration and the full release checks at phase exit. Check the installed native executor path separately if protected qualification is pursued.

**Done when** each retired implementation has zero remaining required callers, parity differences are explained, and the active paths have one writer per economic record.

### Keep the repository tidy as part of every migration

When a replacement passes its normal entry-point and parity checks, remove unused code, tests that only exercise the retired path, obsolete commands and settings, and stale examples in the same change. Move still-relevant tests to the surviving implementation. Check dynamic registries, scheduled scripts, evidence readers, and historical compatibility before deleting a path. Avoid leaving disabled forks, commented-out implementations, or unused compatibility shims.

Keep one maintained document for each topic. When documentation overlaps, merge the unique current instructions or evidence into the maintained document, update inbound links and commands, and delete the superseded copies. Delete obsolete plans, generated reports and stale examples once their remaining references and evidence obligations are resolved. Existing Git history provides history for tracked material. Do not create a new archive or an obsolete-docs folder. If a document still serves a specific evidence or operational purpose, name its owner and reader in the consolidation register.

## O. Restore reliable data collection and keep storage bounded

### O1. Repair and measure the collector recovery path

**Can start after A1.** Start with `services/collector_streams.py`, `adapters/segments.py` and the market database maintenance command.

1. Record feed status, row timestamps, pending segment seals, write-log size, and SQLite query plans. Separate server disconnects, startup recovery, write contention and throughput misses. Reproduce the segment quarantine scan in an isolated store.
2. Batch lookups of references to owned pending segments so recovery can scan each affected market table once per batch. Preserve exclusive writer ownership, verified raw prefixes, quarantine behavior, and crash recovery. Compare kept and quarantined rows to the old implementation for multiple segments, malformed references, a broken tail, and an interrupted batch.
3. Measure restart to first fresh quote and trade and sustained ingestion under comparable contention. Retain the existing G57 target of 2,000 frames per second and record skipped or failed conditions. Confirm normal service via advancing database timestamps and health receipts.
4. Measure write-log allocation and checkpoint progress. For storage trimming, measure allocated bytes, check evidence references before deleting run reports, and remove only verified rebuildable or obsolete artifacts. Preserve raw replay coverage and the no-archive preference. Report what remains if deletion is blocked.

**Done when** the recovery regression cases agree, a real restart is observed through fresh writes, and the throughput and disk checks have measured outcomes.

### O2. Consolidate run storage and retire disposable copies

**Depends on A1.** Start with `adapters/run_store.py`, research and desk readers, and the qualified artifact references found in R1.

1. List artifact classes and writers, including run reports, decision sidecars, registries, legacy reports, replay manifests, qualification fixtures and runtimes. Measure allocated disk bytes separately from logical size. Use the existing NTFS-compressed reports as the baseline for any format change.
2. Inventory referenced run IDs from registrations, published evidence, decisions, desk lookups, and historical replay plans. Preserve referenced payloads, original IDs and digests, and readable legacy records. If repeated listing is a measured problem, keep a rebuildable summary view under the run store and test add, replace, delete and recovery. Preserve the authoritative payload behind it.
3. Before pruning, produce a dry-run inventory with path, allocation, reference-check result, and disposition. Delete only verified obsolete or rebuildable items through authorized maintenance. Retain the raw data needed for registered replay, including first availability and corrections. Check pinned replay and desk lookups afterward.

4. Work through the highest-reclaim candidates first. Check rebuildable caches, temporary downloads and interrupted-job outputs, superseded campaign snapshots, old runtime copies, and unreferenced experiment runs. Use the retained manifests and dependency checks to decide whether each item still serves a replay, evidence, recovery, or active operational purpose. Age and filename alone are insufficient.
5. Delete confirmed-unused files in place. Do not move them to an archive or keep a second copy as part of cleanup. For SQLite, use supported checkpoint or compaction commands and verify the database remains readable. Never remove the write log as if it were a cache. Where raw retention is proposed, first verify the coverage of the remaining data against registered replays and required recovery windows.
6. Measure free space and allocated bytes before and after each batch, and keep a brief cleanup receipt with paths or file classes, counts, reclaimed bytes, and reference checks. Run the same review at each phase exit so interim work does not quietly accumulate. Carry forward only specific blocked items and their reason.

**Done when** each retained class has an owner and a use, confirmed-unused items have been removed, measured space savings are recorded, and retained references still resolve. Record any tooling restrictions on deletion as a blocker.

## R. Consolidate evidence custody and qualification

### R1. Connect registration, accounting, replay and qualification

**Depends on A1.** Start with `research_protocol.py`, `prospective_comparisons.py`, `research_receipts.py`, `research_ledger.py`, `trial_governance.py`, `evidence_protocol.py`, and `services/governance/qualification.py`.

1. Tabulate each registration path's identity, order of writes, attempt counting, evidence window and failure outcome. Reuse the existing receipt and lock conventions for single runs and matched comparisons. Link one registration to its configuration, permitted evidence use and exact counted attempts. Reconcile only the targeted record in a normal consume path.
2. Cover both commit orders and legacy receipts. Inject interruption before registry commit, after registry commit, after ledger commit, and before publication. Verify that retry after restart neither creates a second attempt nor evaluates without its required counted attempts. A registered matched group can share a window. An independent reuse must be rejected or explicitly downgraded before qualification.
3. Reuse pinned manifests for data, code, configuration, orders, fills, fees and valuations. Verify two actual invocations with identical inputs. Keep each sensitivity as a separate identified run. Preserve readers and immutable evidence while moving the mutable orchestration.
4. Require the registered benchmark, holdout class, matching cost assumptions, valid metrics, sufficient support and applicable receipts in the qualification path. Missing or invalid inputs produce a recorded reason. A seen window remains engineering evidence. The Instant checkpoint should reference verified receipts for claims it can substantiate.

**Done when** production-shaped single and matched flows recover once, independent evidence cannot be counted twice, and the qualification caller exercises positive, insufficient and invalid cases. Retire duplicated registration and scoring glue only after those caller checks.

## D. Test profitability in the consolidated engine

### D1. Freeze the experiment before training

**Depends on C3.** Define one spot venue, one daily decision schedule, a dated investable universe, account sizes, identical starting state, benchmark and cost policy. Use Astra as the primary control for forecast replacement and add a simple exposure-matched benchmark to check whether gains come from holding more market risk.

1. Define the primary outcome as improvement in net return on the same calendar. Record trade turnover, maximum drawdown (largest peak-to-trough loss), missed slots, partial and unfilled orders, total fees, exposure, and returns at different account sizes. Include operating costs in the final business decision.
2. Set minimum worthwhile improvement, drawdown and capacity limits, uncertainty method, and minimum evidence before opening the reserved data. Treat coincident market episodes and overlapping return windows as dependent observations. Count all attempted variants. Register matched arms together, using the existing evidence and trial records. Check recovery across registry and trial accounting commits, including matched comparisons.
3. Separate chronological training, tuning, and final evaluation. Fit transforms on training observations only and leave a gap where labels overlap evaluation periods. Keep already inspected stress data for engineering and stress checks. Freeze model inputs, dates, fees, code and artifact digests before the final test. Use a prospective cohort when untouched historical evidence is unavailable.

**Done when** the immutable registration can reconstruct the comparison and an underpowered, incomplete, or reused cohort yields a visible insufficient-evidence outcome.

### D2. Replace the daily forecast in a controlled trial

**Depends on D1.** Train a regularized linear model first. Use decision-time inputs such as EMA gaps, volatility, breadth and liquidity, with a forward return over the declared forecast horizon as the target. Preserve cost deduction in the optimizer so training and allocation do not deduct the same cost twice. Start with a small feature set and one predeclared fitting procedure.

1. Compare Astra and the linear challenger through the same allocator, marks, fees and fill assumptions. Check point-in-time eligibility and all intermediate timestamps. Store the frozen artifact, input schema, coefficients, fit cutoff, and prediction receipts.
2. Add a small boosted-tree challenger only under a declared trial budget and comparison rule. Keep market data, allocation and fills fixed when the forecast changes. Report whether any improvement persists after costs, under different liquidity and exposure assumptions, and across independent periods.
3. Exercise the pinned run twice and compare decisions, fills and valuation digests. Score the frozen candidate and control on the same fresh paper slots, including misses. Report absolute returns and the difference, uncertainty, costs, and estimated profit at the supported account size. Wait for the declared evidence threshold before choosing a winner.

**Done when** the forecast has a reproducible result and an explicit adopt, retain-baseline, or insufficient-evidence decision.

### D3. Reduce execution drag as a separate experiment

**Depends on C3, with protocol discipline from D1.** Freeze forecasts. Compare current trading with a minimum expected gain, a no-trade band for minor changes, and fixed splitting schedules. One basis-point saving is meaningful only on the amount actually traded. Measure price paid versus the decision-time quote, fees, completion fraction, and the opportunity cost of quantities left unfilled.

Use the existing execution cost and quote-outcome model entry points under `domain/execution_costs.py` and `domain/quote_hazard.py`. Fit a simple model first using observed order outcomes or explicitly labeled simulation outcomes, with coverage by size and venue. Compare against a simple spread/depth baseline. Track uncertainty for rarely observed order sizes. Test comparable accounts under the same market path and constraints, including 1,000, 10,000 and 100,000 USDT where coverage allows. Carry partial fills forward. Measure total portfolio results, including the return effects of waiting.

**Done when** one execution policy improves net results on fresh evidence at a usable size or the baseline is retained with the measured reason.

### D4. Test the existing GRU before deeper models

**Depends on D1 and B3.** Use the frozen slow-only strategy, the same strategy with a simple fast signal, and the same strategy with the existing GRU. Keep the capital available to each fast signal, cadence, costs and execution identical. Compare capacity, turnover, matched exposure, and net incremental return. Check model expiry and feature gaps, and verify that the final combined book passes the shared checks.

**Done when** there is a measured incremental benefit over the simple fast control or the GRU stays a research comparator. Train another deep model only to address a specific observed shortfall and register it as a new trial.

### D5. Evaluate narrow reinforcement learning only if the data supports it

**Depends on D3 and suitable order-outcome coverage.** Scope actions to timing or fraction of the next slice of an already approved order. Use the same order quantity, deadline, and cash limits for all policies. Compare against fixed spacing and the best simple execution policy, including timeouts and unfilled orders. Start with offline evaluation using recorded state, action and outcome data. Record which actions are supported by observations and where the simulator would have to invent a counterfactual.

**Done when** either a supported evaluation shows a measured improvement after costs on reserved data or the experiment is deferred for a named missing input. The deterministic order checks and ledger remain authoritative regardless of the model.

## V. Verify venue ownership and protected execution

### V1. Close the design and installed-host checks outside the spot pilot

**Depends on C1 for the common financial contract.** Start with `services/trading/venue_ownership.py`, `services/treasury/treasury_service.py`, the executor contract, and `executor/exec-core/src/spot_lifecycle.rs`.

1. Trace treasury planning and post-trade reconciliation with more than one venue and currency. Verify that accounts with similar names stay distinct, one transfer consumes source headroom once, funds in transit cannot be reused, and venue fees and scale conversions reconcile to the statement. Decide which copies can be removed using the register.
2. Trace the installed submit, cancel, settlement, restart, and emergency STOP paths. Verify that an uncertain outcome enters reconciliation, a confirmed terminal outcome avoids duplicate dispatch, and STOP blocks further dispatch through the installed entry point. Keep restricted credentials and venue-specific transports with their existing owners.
3. Record the pinned native build, toolchain, host and fixture results. Verify the installed path only under its existing owner-supervised protocol. If permission, installation or linker is missing, record the exact blocked subcheck. Do not equate paper tests, native unit tests, or an executor service status with an installed-host pass.

**Done when** multi-venue invariants are exercised through the owning production-shaped paths and protected checks have a valid installed-host receipt or an explicit blocked status. An explicit block keeps qualification open.

## E. Decide whether to proceed

### E1. Publish one outcome with explicit evidence levels

1. Report what was consolidated and removed, current active callers, parity results, suite failures, and which deployment checks were actually performed. A working collector and a reconciled paper order establish operational and accounting capabilities.
2. Report historical evidence, fresh paper evidence, and installed-host qualification separately. If a fresh cohort never reaches the declared minimum, say so. If the result wins only with optimistic fills, excess exposure, or one exceptional period, retain the baseline and record the reason.
3. Continue investment only if incremental net profit at usable size justifies operating and development costs. Otherwise limit work to preserving the recorder, replay and accounting tools and fixing demonstrated defects. Any funded qualification uses the existing checkpoint and owner decision path.

The first executable ticket is **A1 and its reference case inventory**. The first migration is **B1 through B3 for the Astra daily forecast-to-order path**, followed by paper accounting and deletion of the replaced code. The first model experiment is **D2**.

## Crosswalk to the earlier comprehensive review

The IDs in the first column are from the [December 2 comprehensive review](2026-12-02-comprehensive-review.md). Record the evidence for each older acceptance criterion against its new owner. A phase can start on fixtures while a release or independent-evidence gate remains open.

| Earlier item | Work in this plan |
|---|---|
| A1 implementation base, A2 output provenance | A1–A2 and C2 |
| A3 evidence validation, A4 specialist input admission, A5 treasury headroom | R1, B1–B2, and B3 with V1 respectively |
| B1 decision snapshot, B2 model coverage, B3 decision-slot journal | B1, B2, and C2 respectively |
| B4 spot admission and settlement, B5 statement, B6 two-venue ownership | C1 for spot and statements, V1 for multi-venue ownership |
| C1 recoverable registration, C2 preregistered matched comparison, C3 pinned replay | R1, D1, and A2 plus R1 and D2 respectively |
| C4 scheduler and collection, C5 desk projections | C2 plus O1 for scheduler and collection, C2–C3 for desk |
| D1 joint allocation, D2 maker/routing calibration, D3 model revisions, D4 next caller | B3 plus D1 and D3 for allocation, D3 and V1 for execution and venue behavior, D2 and D4–D5 for model revisions, C3 for caller migration |
| E1 G57, E2 native execution, E3 release and checkpoint | O1, V1, and C3 plus R1 and E1 respectively |
| Storage and incident follow-up | O1–O2 |

### Final closure checklist

- Every phase removes the obsolete code, documents, and temporary artifacts it supersedes once their callers and evidence dependencies are resolved. Updated links resolve, retained material has a named use, and storage cleanup reports actual reclaimed bytes.

- Every earlier review finding has a linked current task, a verified completion record, or a documented reason to retain or defer it.
- Every discovered overlap has a named surviving owner and a disposition. Removed writers and routes have individual retirement records. Intentional compatibility and comparator paths have named consumers.
- The reference replay and forward paper entry points share the forecast-to-order and accounting contracts and have repeatable parity evidence.
- The current checkout has fresh test, scheduler and collector measurements appropriate to the change. Performance misses and platform limits have concrete evidence.
- Historical, prospective paper, and installed-host results have separate verdicts. The economic case states usable account size, net benefit, costs and uncertainty. Any unresolved funded gate stays open.
