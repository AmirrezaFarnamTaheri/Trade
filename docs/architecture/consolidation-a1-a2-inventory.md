# Consolidation A1–O2: one owner per responsibility, one slot result, and a measured storage dry run

Companion record for [tradinggym-consolidation-and-profitability-plan.md](tradinggym-consolidation-and-profitability-plan.md).
Covers **A1** (map callers, assign one owner per responsibility), **A2** (pinned, repeatable reference cases),
**B1** (unify the decision-time market snapshot), **B2** (one forecast-to-expected-return contract) and **B3** (one
verification for the combined book). Later tasks append their status here.

**Status reconciled against the code on 2026-12-06.** The per-task status lines below describe the tree as it now
stands, not the tree at capture; the current met / partial / blocked shape is in
[Remaining dependencies](#remaining-dependencies). Bookkeeping that a later task superseded is kept and labelled
as superseded rather than deleted, so every measurement and every recorded defect still stands in the record.

**Starting revision** `19af4ed` on branch `fix/due-diligence-2026-11-26`. The working tree at capture time contained only this plan as an untracked file.


**Evidence grades used below.** `VERIFIED` — read or executed directly in this checkout during A1/A2.
`LEAD` — produced by an assisted trace and *not* independently confirmed; treat as a hypothesis with a named
place to look. Two candidate defects from the assisted traces were disproved on inspection and are recorded in
[Disproved leads](#disproved-leads) so they are not repeated.

## A1 outcome

Every active entry point below reaches a named owner. Three of the four traced flows are **PARTIAL**: the owner
for forecast→order is named but the reference replay, the Champion journals and the paper pilot each reach a
*different* order/fill implementation, and the paper pilot has no forecast at all. That is the expected input to
B2–B3 and C1–C2, not a defect of A1.

### Entry points and owners

| Entry point | Owner by responsibility | State owned | Evidence |
|---|---|---|---|
| `gymctl reference-portfolio` / `astra-paper` ([cli.py:125](../../gym-core/src/gym/cli.py:125), dispatch [cli.py:526](../../gym-core/src/gym/cli.py:526)) → `reference_portfolio_cmd` ([research.py:647](../../gym-core/src/gym/commands/research.py:647)) | eligibility/candles `load_keyed_candles`; targets `build_frozen_slow_targets`; allocation `solve_s1_s5_admm_weights`; orders `_capped_fill_targets` + `ledger.rebalance_to_targets`; fills `HistoricalPortfolioLedger`; valuation `paper_ledger.mark_nav` | **none** — read-only `market.db`, output is stdout JSON | VERIFIED |
| Champion V1 writer (`scripts/record_champion_journal.py`) | [champion_forward_journal.py:401](../../gym-core/src/gym/services/forward/champion_forward_journal.py:401); append via `append_jsonl_locked` at [`:527`](../../gym-core/src/gym/services/forward/champion_forward_journal.py:527) | `allocation/champion-ensemble-journal.jsonl`, `evidence/forward/champion-v1-*` | VERIFIED at A1 (liner + append call). **Superseded:** V1 now commits via `commit_journal_record` (`:528`) and `append_jsonl_locked` has been deleted — see [C2/C3 journal-writer consolidation](#c2c3-journal-writer-consolidation) |
| Champion V2 writer (`scripts/record_champion_v2_journal.py`) | [champion_v2_journal.py:223](../../gym-core/src/gym/services/forward/champion_v2_journal.py:223); append via `commit_journal_record` at [`:403`](../../gym-core/src/gym/services/forward/champion_v2_journal.py:403) | `allocation/champion-v2-journal.jsonl`, `evidence/forward/champion-v2-*` | VERIFIED (liner + append call) |
| S1+S5 leader writer (`scripts/record_leader_journal.py`) | [leader_forward_journal.py:93](../../gym-core/src/gym/services/forward/leader_forward_journal.py:93); append via `append_mix_journal_v2` at [`:191`](../../gym-core/src/gym/services/forward/leader_forward_journal.py:191) | `allocation/s1-s5-leader-journal.jsonl`, `evidence/forward/s1-s5-leader-registration.json` | VERIFIED |
| Paper pilot (`python -m gym.commands.paper_pilot`, installed by `Install-PaperPilot.ps1`) | gate `await_required_input` ([scheduled_job_gate.py:63](../../gym-core/src/gym/services/scheduled_job_gate.py:63)); lifecycle `PaperPilot.admit_spot` + `WorkflowOMS`; store `FinancialStore`; statement `build_statement` ([portfolio_statement.py:157](../../gym-core/src/gym/services/trading/portfolio_statement.py:157)) | `data/paper-pilot/{inputs,slots/<slot>,latest.json}` + per-slot `ledger.sqlite3` | VERIFIED |
| Receipt producer (`scripts/build_pilot_receipt.py`) | writes `data/paper-pilot/inputs/<slot>.json` at [`build_pilot_receipt.py:198`](../../gym-core/scripts/build_pilot_receipt.py:198) | the inbound receipt only | VERIFIED |
| Desk (`GET /api/desk/operations`) | `_paper_operations` ([desk.py:22](../../gym-core/src/gym/api/desk.py:22)) reads `<data>/paper-pilot/latest.json`; projections in [desk_projections.py:315](../../gym-core/src/gym/services/trading/desk_projections.py:315) | nothing | VERIFIED |

### Ownership conclusions for the consolidation register

1. **The reference replay persists nothing.** `astra-paper` opens `market.db` read-only and prints JSON; the only
   durable artifacts from that flow are stdout. Parity for it therefore has to be a *payload* comparison, which is
   what A2 built (see below). `--ledger-audit` and `--venue-quanta-audit` create throwaway `FinancialStore`s.
2. **The plan's opening-price/volume claim is confirmed.** In the daily path the fill price is the daily bar open
   and the quantity is clipped to one tenth of that day's 00:00–01:00 reported volume, in the same call:
   `_capped_fill_targets` at [promoted_portfolio.py:263](../../gym-core/src/gym/services/trading/promoted_portfolio.py:263)
   then `ledger.rebalance_to_targets` at
   [`:265`](../../gym-core/src/gym/services/trading/promoted_portfolio.py:265); the cap is `qty / 10` in
   [`_load_opening_capacity` :328](../../gym-core/src/gym/services/trading/promoted_portfolio.py:328). The run labels
   itself `"fill_model": "FIRST_HOUR_10PCT_REPORTED_VOLUME"` (observed in both A2 payloads). Because the cap hour
   closes before `as_of`, the capacity is ex-post, not decision-time — this is a B1/B3 input, not a defect to fix
   inside A1.
3. **The three journal writers do not share one idempotency contract.** V1 uses `append_jsonl_locked`, V2 uses
   `commit_journal_record` (which returns `APPENDED`/`IDENTICAL_REPLAY`/`CONFLICT_DIFFERENT_PAYLOAD`/
   `STALE_PREDECESSOR`/`LOCK_TIMEOUT`), and the leader writer appends through `append_mix_journal_v2`, which takes
   **no `journal_lock`** ([mix_journal_store.py:30](../../gym-core/src/gym/adapters/mix_journal_store.py:30) imports no
   lock). Owner for C2: `commit_journal_record`; the leader path is the migration candidate.

   **Superseded by the C2/C3 journal-writer consolidation below.** As of 2026-12-06 the three writers do share one
   append contract: V1 and V2 commit through `commit_journal_record`, the leader appends through
   `append_leader_entry` under the journal lock, and `append_jsonl_locked` has been deleted. The paragraph is kept
   because it is what C2 measured.
4. **The paper pilot's owner for "decision" is outside this repository.** `main` never computes weights: it admits
   the order list frozen in the receipt ([commands/paper_pilot.py:144](../../gym-core/src/gym/commands/paper_pilot.py:144)),
   and the receipt producer's own docstring states the decision "is deliberately trivial and is *not* a strategy
   claim". This is the concrete C2 item "wire the real forecast, configuration identity and cutoff into the
   ordinary paper job".
5. **Verified defect — the two pilot entry points disagree on the on-disk result envelope, and only one publishes.**
   - `main` stores results through `JobResults.deliver`, whose envelope is `{<slot>: payload}`
     ([scheduled_job_gate.py:139](../../gym-core/src/gym/services/scheduled_job_gate.py:139)), then publishes
     `cohort/latest.json` ([commands/paper_pilot.py:227](../../gym-core/src/gym/commands/paper_pilot.py:227)).
   - `scripts/build_pilot_receipt.py --run` writes a **bare** payload to `slots/<slot>/result.json` at
     [`build_pilot_receipt.py:213`](../../gym-core/scripts/build_pilot_receipt.py:213) and never writes `latest.json`.
   - Observed on disk: `data/paper-pilot/slots/2026-12-04/result.json` has top-level keys
     `[frame_id, generation, orders, slot, statement, status]` — the bare shape — and
     `data/paper-pilot/latest.json` does not exist. The desk therefore reports the paper block as unpublished
     even though a reconciled statement (`nav_marked 9990.329392`, `reconciliation_state RECONCILED`) exists for
     that slot.
   - Consequence to fix under C2/C3: one writer for `result.json` and `latest.json`, so a slot produced by any
     entry point is visible to the desk and resumable by the CLI.
6. **Scheduler state recorded separately from activity.** Installed tasks observed on this host:

   | Task | State | Last run |
   |---|---|---|
   | `TradingGYM Champion Forward Journal` | **Disabled** | 11/28/2026 |
   | `TradingGYM Champion V2 Forward Journal` | **Disabled** | 11/28/2026 |
   | `TradingGYM-AstraSlowV1-Shadow` | **Disabled** | 11/28/2026 |
   | `TradingGYM S1-S5 Leader Journal` | Ready | 12/04/2026 |
   | `TradingGYM Hourly Candle Refresh` | Ready | 12/05/2026 |
   | `TradingGYM-ReferencePortfolio-Shadow` | Ready | 12/04/2026 |
   | `TradingGYM Collector`, `TradingGYM Multi-Venue Recorder` | Running | 12/05/2026 |

   This confirms the plan's statement that both Champion journal tasks are disabled. No `TradingGYM Paper Pilot`
   task is registered on this host, so C2's "verify the actual installed scheduler invocation" has nothing to
   verify yet.
7. **`astra-paper` has no `--as-of`.** `as_of` exists on `run_promoted_reference_portfolio` but is not exposed by
   the CLI, so a pinned historical cutoff can only be reached through the research action
   (`workflow_handlers.py`) or a programmatic call. Recorded as a gap for A2 reproducibility: today's pinned case
   is reproducible only because "latest decision" is stable while the collector's 1d coverage does not advance
   past the last closed daily bar.

### Duplication dispositions (VERIFIED during C3 — every candidate kept)

Assisted traces proposed the following as competing owners of allocation, fill simulation or balance mutation. C3
ran the caller check on every one of them, with `Get-ChildItem src,tests,scripts -Recurse | Select-String` over the
symbol and the module path. **All nine have a required caller, so nothing was retired** — the A1 table called them
"candidates"; two of those leads were simply wrong.

| Candidate | Verified callers | Disposition |
|---|---|---|
| `domain/paper_ledger.py` `SelfFinancingLedger` | `forward_helpers` (research arm), `portfolio_engine.HistoricalPortfolioLedger` (subclass — the live `astra-paper` owner), `shadow_portfolio_journal`, and ten test modules | **Live owner.** Not a copy |
| `services/trading/portfolio_engine.py` `HistoricalPortfolioLedger` | the default `ledger_factory` on the reference path | **Live owner** for `astra-paper` |
| `services/forward/forward_helpers.py` `_run_self_financing_arm` | `research_dashboard.py:84,85` (leader and buy-hold panels) | **Live.** A research comparator with a named consumer |
| `services/trading/shadow_portfolio_journal.py` `settle`/`_settle_slot` | `workflow_handlers.py` research action | **Live adapter.** Keep per register row 1 |
| `services/portfolio_replay/*` | `gymctl paper` / `compare` / `portfolio` | **Separate semantics.** Keep |
| `domain/sim.py` `CashBook`/`market_order` | `services/paper.py`, `scripts/compare_spot_capital.py` | **Research control.** Keep |
| `services/trading/paper_ticket_ledger.py` `PaperTicketLedger` | `tests/test_single_engine_parity.py:223,252,424` and `test_import_boundaries.py:11` | **A1's lead was wrong.** It is the *independent parity oracle* for the paper account, not dead code |
| `domain/accounting/templates.py` `spot_fill_postings`/`order_reservation_postings`/`residual_hold_release_postings` | `tests/verification_oracles/test_accounting_templates.py:103,116,126` | **A1's lead was wrong.** These are the independent reconstruction of the postings `WorkflowOMS` writes inline — deleting them would delete the only check that the OMS posts correctly |
| `domain/execution_schedule.py` `_slot_fills` | `execution_schedule.py:298` → `promoted_portfolio` when `hourly is not None`, i.e. `astra-paper --compare-retries`, pinned by `test_promoted_strategies.py:171` | **Live behind a declared flag.** Keep |

Two further facts found while checking, both worth carrying forward:

- **`domain/paper_ledger.py` is frozen by hash.** `tests/test_architecture.py:23` asserts its SHA-256 equals a
  constant, so any future edit to it is an intentional act with an expected hash update, not a refactor.
- **`services/legacy/__init__.py`** is a quarantine namespace that re-exports the five legacy modules and states that
  new code must never import it. It has a documented continuity obligation, so it is retained as a declaration
  rather than deleted as an unused package.

## A2 outcome

**Status: DONE for the reference replay; PARTIAL for the paper pilot.** Everything in this section is the
**2026-12-05 capture** and is kept as the A2 record; its `C1` figures are no longer what the pinned command
returns, because B3 re-pinned that baseline (see *Re-pinned baseline* below and [B3 outcome](#b3-outcome)).

### Pinned cases

Run from `gym-core` with the checkout virtual environment. Data root `D:\GitHub\Trade\data` (live). Machine time
of capture: 2026-12-05.

| Case | Command | Result | Use |
|---|---|---|---|
| `C1` reference replay, 120-day window | `python -m gym.cli --data D:\GitHub\Trade\data astra-paper --lookback-days 120 --paper-cash 1000` | `status OK`, `mode PAPER_ONLY`, `executor_state DISARMED`, window `2026-08-07`..`2026-12-05`, `REFERENCE_SPOT_V1` ending NAV `953.62`, `ret_pct -4.64`, `fills 64`, `fees_usdt 4.35`, 121 days | primary parity case |
| `C2` reference replay, thin window | same with `--lookback-days 5` | window `2026-11-30`..`2026-12-05`, `ret_pct 0.0`, `fills 0`, 6 days | **no-fill / warmup** case: proves the output is stable with zero trades |
| `C3` paper pilot, real receipt | `scripts/build_pilot_receipt.py --db ... --slot 2026-12-04 --run` (already executed on this host) | `status RECONCILED`, one `SETTLED` BUY, 2 fills, `posted_fees_quote 9.508608`, `nav_marked 9990.329392`, `reconciliation_state RECONCILED`, `liquidation_state PARTIAL` | **bid/ask** case: buys cross at the ask, sells at the bid |

**Re-pinned baseline (supersedes this table's `C1` row; the `C2` and `C3` rows stand as captured).** B3's added
verification step moved the pinned 120-day replay from `ending_nav 953.62` / `ret_pct -4.64` / `fills 64` /
`fees_usdt 4.35` to **`953.15` / `-4.69` / `71` / `4.40`**, and the comparator arms moved with it
(unrestricted control `-3.43`/`82`/`5.18` → `-3.73`/`77`/`5.11`). The field-by-field cause is in
[B3 outcome](#b3-outcome); the re-pinned case was re-verified deterministic, not assumed (next section).

`C1`'s comparator arms from the same payload (all `EXPLORATORY_UNQUALIFIED`):

| Arm | `ret_pct` | fills | fees |
|---|---|---|---|
| `REFERENCE_SPOT_V1` | -4.64 | 64 | 4.35 |
| `REFERENCE_SPOT_V1` unrestricted control | -3.43 | 82 | 5.18 |
| `PROMOTED_SLOW_S1_S5_COST_AWARE` | -4.46 | 49 | 3.10 |
| `SLOW_S1_S5_IMMEDIATE_CONTROL` | -2.70 | 156 | 3.74 |
| `SLOW_40PCT_PLUS_CASH_CONTROL` | -1.02 | 18 | 0.88 |
| `CASH_100PCT_CONTROL` | 0.00 | 0 | 0.00 |
| `PROMOTED_SLOW_S1_S5_V3_GATED` | -3.60 | 46 | 3.02 |

Gap coverage for `C1` is recorded by the run itself: `opening_hour_archive` reports
`missing_symbol_hours 20`, `zero_volume_symbol_hours 588`, `positive_volume_symbol_hours 965`. The distinction the
plan asks B1 to preserve — unknown activity versus observed zero volume — is already materialised in that triple.

### Determinism evidence

`C1` was executed three times and compared with
[scripts/compare_replay_parity.py](../../gym-core/scripts/compare_replay_parity.py), which walks the payload in
output order and excludes declared runtime metadata (`generated_at_utc`) only.

```
python -m scripts.compare_replay_parity run1.json run2.json run3.json
```

| Quantity | Value |
|---|---|
| leaf fields compared | 256 |
| non-runtime differences | **0** |
| `economic_sha256` (all three runs) | `53dce6ed5a8c4e6a08617d56acb0138224cdb66dfca5da9fb4b478c8cd3b465d` |
| whole-file SHA-256 | three distinct values (`442db8ab…`, `fb629311…`, `1530769381…`) — differs only by `generated_at_utc` |
| process exit code | 0 |

Negative control: comparing `C2`'s payload against `C1`'s reports differences and exits 1, starting at
`paper_engine.ending_nav`. So the checker distinguishes broken behaviour from correct behaviour rather than
always reporting parity.

**The re-pinned case was re-verified afterwards, and it is deterministic.** The three runs above are the original
`53dce6ed…` capture. After B3 moved the baseline, the pinned command was run twice more on the current tree
(session scratch, `a2_r1.json` / `a2_r2.json`, 35 s apart, not committed) and read field by field the way the
checker reads them: **256 leaf fields in each payload, 0 non-runtime differences** — only `generated_at_utc`
differs — and both carry `ending_nav 953.15`, `ret_pct -4.69`, `fills 71`, `fees_usdt 4.40`. So the re-pin is a
new stable baseline, not a one-off observation.

Regression coverage for the checker: `tests/test_compare_replay_parity.py` (8 tests) — runtime-only change is not
a difference, a changed economic field is reported by name, list order is significant and indexed, a field absent
from one payload is reported, a nested runtime key is ignored, UTF-16 input is readable, fewer than two payloads
and non-object JSON exit 2, and parity exits 0 with a digest per file.

### Runtime cost, recorded because it blocks wider use

`--lookback-days 5` took 258 s and `--lookback-days 120` took 261 s. The cost is dominated by
`_load_opening_capacity`, which loads the **entire** 1h opening-volume history for all 13 base symbols before the
window is applied (the `as_of` filter is `None` unless `--venue-quanta-audit` is set). A wider parity suite is
therefore cheap in simulation terms and expensive in fixed I/O; recorded as an A2 limitation rather than fixed
here, because narrowing that load changes the ex-post capacity inputs B1/B3 own.

### Persisted baseline artifacts

The three payloads and the parity report are kept outside the repository, in the session scratch directory, and are
not committed: they are 17 KB each and reproducible from the commands above. Reproducing them requires only the
pinned command, the `19af4ed` checkout and a `market.db` whose 1d coverage does not advance past `2026-12-05`.
If the window is meant to be frozen permanently, the correct next step is a pinned dataset under
`data/live/`-independent storage — that is O2's job, not A2's.

## B1 outcome

**Status: DONE.** Replay and forward now resolve the decision-time snapshot through one module, and both callers return identical observations for identical captured inputs.

### What the duplication actually was

Two adapters answered the same question with two rules:

| Rule | `adapters/candle_reader.py` (replay) | `services/data_portal.py` (forward) |
|---|---|---|
| Revision cutoff | `fetched_at <= decision_cut` | `fetched_at < as_of` |
| Null volume | preserved as `None` | `dec(None)`, which **raised `decimal.InvalidOperation`** |
| Clocks carried | bar close, first receipt, revision receipt | revision receipt only |
| Quote | not modelled | `latest_published_top` |

The volume row is the sharpest one: `DataPortal.venue_candles` could not represent "activity never observed" at all, so a NULL volume was a crash rather than an unknown. `dec(None)` was reproduced directly and raises `decimal.InvalidOperation`. The two cutoff rules were each pinned by a passing test (`tests/test_decision_time_inputs_and_journal_commit.py:79` required inclusive; `tests/test_candle_vintages.py:27` required exclusive), so this was a genuine disagreement rather than one helper with a typo.

### The owner

One rule, split across two layers because `tests/test_architecture.py` forbids `domain` from importing `sqlite3` (that check caught my first attempt, which put the queries in `domain`):

| Module | Owns |
|---|---|
| `domain/forecasts/market_snapshot.py` | the records and the rules: `InputPolicy`, `CandleObservation` (promoted out of the adapter), `QuoteSnapshot`, `DecisionSnapshot`, `feature_availability`, `describe_gaps` |
| `adapters/decision_snapshot.py` | the only place that turns those rules into SQL: `resolve_bars`, `resolve_quote`, `resolve_decision_snapshot` |

Both adapters call the same reader:

- `candle_reader.load_candle_observations` delegates to `resolve_bars` and re-exports `CandleObservation`.
- `DataPortal.venue_candles` delegates to `resolve_bars` and returns the same dict shape as before.

The declared policy for late, stale and incomplete inputs, and the six rules, live in the domain module's docstring rather than being restated at each call site. Qualification reuses `gym.domain.bars.qualified`. Unknown volume and observed zero volume stay distinct (`None` versus `Decimal(0)`), and a snapshot that cannot support a decision names the blocking gap through `abstention()` instead of borrowing a neighbour.

### Intentional correction, recorded

`DataPortal.venue_candles` changed from an exclusive to an inclusive revision cutoff, because the plan's decision rule is "choose the recorded revision observable at the decision cutoff" and the replay side, `observable_at()`, and `load_keyed_candles` were already inclusive.

| Situation | Old | New |
|---|---|---|
| `read(revision_time)`, one revision archived at that instant | `[]` | the bar |
| `read(revision_time)`, a correction archived at that instant | the older close | the correction |

Fixture proving the new rule: `tests/test_candle_vintages.py::test_corrections_are_retained_and_inclusive_cutoffs_select_the_recorded_knowledge`, which also pins the negative side (`read(first - 1µs) == []`).

### Required B1 cases

`tests/test_decision_snapshot_parity.py` (9 tests) covers, on captured inputs:

| Case | Assertion |
|---|---|
| late first receipt | invisible before its receipt, then usable and labelled `LATE_FIRST_RECEIPT` without blocking |
| later correction | the earlier cut keeps `101`, the later cut sees `111`, and `REVISED_AFTER_CUTOFF` appears only on the later one |
| bar not yet observable | a bar fetched while still forming is excluded and reported as `BAR_NOT_CLOSED` |
| missing quote | `MISSING_QUOTE`, `historical_eligible is False`, `abstention()` names it |
| observed zero volume | `volume == Decimal(0)`, `volume_known is True`, no `UNKNOWN_VOLUME` gap |
| unknown volume | `volume is None`, `UNKNOWN_VOLUME` gap, volume feature unavailable; blocking only under `require_volume_known` |
| unverified instrument | `gap_reasons == ("INSTRUMENT_UNKNOWN",)`, nothing invented |
| stale quote | reported but blocking, `abstention() == "STALE_QUOTE"` |
| digest parity | both adapters return the same tuples at two cutoffs, and `digest(replay) == digest(forward)` |

Repeat identity is asserted on `snapshot_id`: the same cutoff resolves to the same digest, and a later cutoff resolves to a different one.

### Residual divergence, recorded not hidden

`services/feed_crosscheck.py` still applies its own `fetched_at < as_of` filter on top of the now-inclusive adapter, and its `k["v"] > 0` test needed a guard (`k["v"] is not None`) once unknown volume became representable. That filter is the caller's own stricter choice, not a second resolution rule; it is left in place and carried into C3 rather than changed inside B1.

`MarketDB.upsert_candles` stringifies every field, so it cannot archive an unknown volume: `str(None)` becomes the text `"None"`. The B1 fixtures therefore insert SQL NULL directly. That is a collector-write concern, outside B1's boundary, and is recorded for the O1 owner.

## B2 outcome

**Status: MET, with one recorded residual.** The score-to-expected-return boundary is single-sourced and verified,
**and** the provider seam B2's "done when" asks for now exists: `domain/forecasts/provider.py` declares
`ForecastProvider` (one method wide: a provider supplies numbers and must not allocate, verify orders or post
accounting) and `ProviderRegistry` (register / get / sorted `ids()`, duplicate and empty ids refused, an unknown id
raising `UnknownProviderError` rather than falling back). `ReferenceSleeveProvider` is the existing
`expected_return` boundary expressed as one registered provider, so a second provider is an addition next to it,
not a copy of the pipeline. Evidence: `tests/test_forecast_provider_seam.py` (11 test functions, one parametrised
over four sleeve/volatility combinations) — a provider the test itself defines conforms, registers, is retrievable
and calls nothing downstream; the reference adapter reproduces the boundary exactly.
**Residual, stated rather than hidden:** no production caller fetches from the registry — `domain/forecasts/provider.py`
is the only module under `src` that names it, so the seam is exercised by tests, not by a live caller. Wiring one is
a separate, later act and was not invented here.

### What was already there

`domain/forecasts/model_manifest.py` already implements the admission half of B2 and says so in its own docstring: `ModelManifest`, `AdmissionReason`, `GapPolicy`, `admit_model_inputs` and `admissible_phase`. `domain/forecasts/proposals.py` already carries `SignalProvenance` (engine, strategy, model version, config digest, frame id, feature-snapshot digest, qualification receipt) and `DirectionalForecast` (instrument, horizon, `mu_net_bps`, sigma, confidence interval, `abstain_reason`). Neither needed inventing, so B2's first instruction — reuse the existing records — was already satisfied.

### What was actually duplicated

The conversion from a sleeve score to an expected return was copied four times in library code, each restating the score scale (`* 20.0`), the information-coefficient prior (`ic_prior=0.08`) and the bps-to-decimal step (`/ 10000.0`):

| Site | Was |
|---|---|
| `domain/covariance_models.s1_s5_gross_return` | the reference mapping |
| `services/forward/champion_v2_journal` (slow allocation) | the same formula, hand-inlined |
| `services/forward/forward_helpers` (self-financing arm) | the same, `mu_bps / 10000.0` |
| `scripts/instant_gate_check`, `scripts/record_mix_journal_v2` | the same with an explicit regime multiplier |

Editing `ic_prior` or the scale in one place would have left the reference replay, the V2 forward journal and the research arm computing three different expected returns from one forecast.

### The owner

`domain/forecasts/expected_return.py` declares `IC_PRIOR`, `SCORE_SCALE` and `BPS_PER_UNIT_RETURN` once, and exposes `sleeve_score`, `expected_return_bps`, `score_to_gross_return`, `gross_horizon_return` and `horizon_vol_bps`. The numeric core is still `convex_optimizer.forecast_to_expected_return_bps`, so exactly one function clamps a score and scales it by volatility.

The three library sites now delegate. `champion_v2_journal` keeps only its own policy decision — blending acceleration into S1 before converting — and the reference mapping and defensive-gold treatment are unchanged.

### One flaw the tests caught

`IC_PRIOR` was first written as a default argument (`ic_prior: float = IC_PRIOR`), which Python evaluates once at import. Patching the module constant therefore did *not* move the callers, so the declaration was single-written but not single-sourced. Both functions now take `ic_prior: float | None = None` and resolve the module constant at call time; the test that caught it is `test_the_information_coefficient_prior_is_declared_once`.

### Evidence

`tests/test_expected_return_boundary.py` (13 tests):

| Claim | Assertion |
|---|---|
| reference mapping preserved exactly | five parameterisations compare the boundary against the pre-B2 expression, including float operation order |
| warmup excluded, not flattened | `None` sleeves are dropped from the mean; both `None` gives `0.0` |
| the reference helper delegates | `s1_s5_gross_return` equals the recorded old expression, for a live and a warmup signal |
| the V2 blend uses the boundary | blend-then-convert equals the recorded old inline expression |
| scale and prior declared once | doubling `SCORE_SCALE` doubles the routed result; doubling `IC_PRIOR` doubles the bps |
| the clamp is shared | ±50 scores clamp to ±1 sleeve before the score scale |
| one score converts like the reference mean | `score_to_gross_return(0.4)` equals the mean of `(0.4, 0.4)` |
| horizon vol is a square root | 1 day and 4 days scale by 1× and 2× |

Regression: `72 passed` across `test_expected_return_boundary`, `test_financial_engine`, `test_single_engine_parity`, `test_promoted_strategies`, `test_champion_v2`, `test_reference_ledger_audit` and `test_decision_snapshot_parity` — the champion V2 journal and single-engine parity tests are the strongest available evidence that the numbers did not move.

### What was not done at the time, and how it was closed

**Superseded.** The paragraph below is the honest state of B2 before the seam existed; it is kept because it says
why the seam was not invented on the spot. It has since been built as `domain/forecasts/provider.py` with
`tests/test_forecast_provider_seam.py`, and the residual that remains is the one the status line names (no
production caller), not the absence of the contract.

B2's "done when" is that adding a forecast provider requires no copy of allocation, order verification or accounting. The conversion boundary is the measurable part of that and it is done. The provider seam itself is not: proving it needs a second provider routed through the same contract, and inventing an unused protocol to satisfy a checklist would add the kind of abstraction the plan tells me to avoid. Recorded as the remaining B2 work rather than claimed.

### Research tooling left alone deliberately

`scripts/instant_gate_check.py` and `scripts/record_mix_journal_v2.py` pass their own `ic_prior` and a regime multiplier into `forecast_to_expected_return_bps`. They are offline research tools with a genuinely different parameterisation, not copies of the reference mapping. They keep their explicit arguments and are recorded here so a later pass can decide whether to route them.

## B3 outcome

**Status: MET.** Both callers now terminate at one verification, so B3's "done when" holds: the same forecast,
holdings and constraints give the same ordered intents, and no rejected quantity reaches the ledger. The V2 journal
routes its slow/fast blend through `verify_combined_book`; the reference path reaches the same verifier through
`reference_allocation` (`domain/portfolio_policy.py:389`), which applies its cost-aware band and then
`verify_combined_book(banded, limits or book_limits(policy))` (`:396`) and returns `{}` when the book is not
accepted. `book_limits(policy)` (`:540`) translates the policy's *declared* limits into the verifier's contract.
Evidence: `tests/test_reference_journal_intent_parity.py` (6 tests) — identical ordered intents where the band
cannot fire, identical per-asset capping and dust removal where it can. The status that stood here — that the
"both callers emit the same ordered intents" half was "not demonstrated for the reference replay path" — was true
when written; what it recorded is kept in *What was not done, and how it closed* below.

### What already existed, and what it missed

`convex_optimizer.verify_post_solve_orders` already owned the per-order boundary: no price, zero delta, displayed exit depth, minimum lot and minimum notional, and a running cash budget. That half of B3 was real and did not need replacing.

What it could not see was the **combined** book. The solver applies per-asset, gross and related-asset caps to the *slow* book only; the slow/fast blend then happened in `champion_v2_journal` as a bare `min(0.40, …)` plus a single global `0.95 / gross` rescale, with no related-asset check and no stated reason for any resize.

### A correction to the plan's own framing

The plan asks for "a slow/fast blend whose individual parts fit yet whose combined orders exceed a limit". Working that case showed it is **not reachable by a convex blend**: the journal blends `slow_weight=0.70` with `ignition_weight=0.30`, and `0.70·x + 0.30·y ≤ cap` whenever `x, y ≤ cap`, for any cap. Two conforming halves cannot breach a shared limit.

The real breach comes from where the fast sleeve is built: `ign_w` is sized by the trigger model (`select_leverage_and_collateral`), never by the solver, so its slot weight is not cap-constrained. With `slow_w = {A: 0.40}`, an ignition slot of `1.00` on the same asset gives `0.70·0.40 + 0.30·1.00 = 0.58`, well over the 0.40 per-asset cap. That is the fixture the test pins, and it is the defect the verifier removes.

### The owner

`domain/portfolio_policy.py` gains `BookLimits`, `CombinedBook` and `verify_combined_book`. The sequence preserves the historical arithmetic exactly — per-asset cap, dust removal, fixed-decimal rounding, one gross rescale — and then adds the related-asset caps the solver applied internally but the blend did not. Every resize is reported by name (`PER_ASSET_CAP`, `GROSS_CAP`, `GROUP_CAP:<name>`), an invalid weight abstains as `INVALID_WEIGHT` instead of sizing an order from a `NaN`, and the journal records the reasons as `combined_book_resize_reasons`.

### Evidence

`tests/test_combined_book_verification.py` (14 tests):

| Claim | Assertion |
|---|---|
| reproduction on an ordinary case | the verifier's output equals the historical inline blend element for element, including the gross rescale |
| per-asset breach | capped to the limit and named |
| simultaneous cash claims | four assets each inside the per-asset cap are rescaled once; gross and the cash buffer survive; no false `PER_ASSET_CAP` |
| uncapped fast sleeve | the slow book is legal, the blend asks 0.58, the verifier returns ≤ 0.40 and says why |
| related-asset cap | only the group's members are rescaled; assets outside it are untouched |
| determinism | reordering the input dict yields an identical book, and the weights come back sorted |
| abstention | a `NaN` weight abstains with no book instead of an order |
| no rejected quantity escapes | over three over-demanding inputs, every returned book satisfies every declared limit |
| full-budget reallocation | selling A to buy B produces one SELL and one BUY, the shortfall funded from cash |
| solver vs enumeration | on a 2-asset case the solved objective is not beaten by any of the 81 feasible grid points |

Targeted regression: `88 passed` across the B3 file plus `test_champion_v2`, `test_promoted_strategies`, `test_single_engine_parity`, `test_financial_engine`, `test_expected_return_boundary`, `test_decision_snapshot_parity` and `test_strategy_research`. The V2 journal still produces its expected weights, which is the "reproduce the reference output on an ordinary case" requirement.

### What was not done, and how it closed

**Closed this pass.** The reference path now terminates at the same verifier as the journal: `reference_allocation`
applies its cost-aware band first and then `verify_combined_book`, and returns `{}` when the book is not accepted, so a
rejected quantity cannot become an order. `book_limits(policy)` translates the policy's *declared* limits into the
verifier's contract — the per-asset ceiling defaults to the gross limit rather than inventing a 0.40 cap the reference
policy never declared — and keeps 6-decimal precision, which is what the band already produced.

`tests/test_reference_journal_intent_parity.py` (6 passed) drives one forecast through both callers: identical ordered
intents where the band cannot fire, identical per-asset capping and dust removal where it can, and an explicit
assertion that the only remaining divergence is the reference path's declared cost-aware band, which rescales before
verification rather than after it.

**The A2 baseline moved, and that is the correction.** The pinned 120-day replay, before and after the change:

| field | before | after |
|---|---|---|
| `ending_nav` | 953.62 | **953.15** |
| `ret_pct` | -4.64 | **-4.69** |
| `fills` | 64 | **71** |
| `fees_usdt` | 4.35 | **4.40** |

The cause is the added verification step — dust removal at 0.0005 plus a final 6-decimal round — which changes the
targets the replay compares against its holdings and therefore which small trades it makes. Seven more fills and a
slightly lower NAV. Recorded field by field rather than re-pinned silently.

The two recorded payloads behind that table (`a2_before.json` and `a2_after.json`, captured five minutes apart in
the session scratch directory, not committed) carry the **same** window, `2026-08-08`..`2026-12-06`, so the movement
is the code and not the data: **37 of 256 leaf fields differ**, including the four above and the unrestricted
control arm (`ending_nav` 965.66 → 962.65, `fills` 82 → 77, `ret_pct` -3.43 → -3.73). The re-pinned case was then
run twice and is deterministic — 256 leaf fields, 0 differences other than `generated_at_utc` (see A2's
*Determinism evidence*).

Residual, still open: the two callers agree only where the band cannot fire. Removing or unifying that band would
change the reference strategy itself, which is D3's subject, not B3's, and no attempt was made to hide it here.

## C1 outcome

**Status: MET** (2026-12-06). C1's "done when" now holds on the fixture: identical fill events give identical cash,
holdings, fees and valuation in replay and forward paper, and the fill-policy difference is visible in the run
inputs and its digest. The last gap — the fee denomination — is closed: the pilot derives its fee mode from the
venue contract (`venue_fee_mode`, `domain/venue_contracts.py:216`) and charges a Wallex BUY in the asset the fill
receives, so `tests/test_replay_forward_fill_parity.py` now asserts cash, holdings, fee and valuation **MATCH**.
Two residuals are recorded and **not** claimed as done, because they are lifecycle coverage C1's own instructions
ask for: cancellation is still unreachable, and the comparison arms do not each own an account.

### What was already sound

A1 traced this path and the infrastructure is real: `WorkflowOMS` gives stable intent (`<frame>:<index>`), fill (`<order>:<part>`) and settlement identities; `FinancialStore` enforces an `idempotency_key` per `(environment, venue, account)`; the statement is derived from the posted ledger, not recomputed; and `run_receipt` already refused to publish unless posted fees and balances reconciled with zero unexplained residual. Nothing there needed replacing.

### What was actually missing

Three things, all of which made two runs under different assumptions indistinguishable:

1. **No declared fill policy.** The pilot crossed at the far side of the top of book and split every quantity into two halves — and said none of that in its output or its digest.
2. **No quote age and no deadline.** A market snapshot an hour old filled exactly like a fresh one.
3. **No unfilled quantity.** A depth-capped order reported `filled_quanta` and silently dropped the rest.

### What changed

`domain/execution/fill_policy.py` declares the scenario (`DETERMINISTIC_FIXTURE`, `EXECUTABLE_BID_ASK_DISPLAYED_SIZE`, `HISTORICAL_NEXT_OPEN`), the quote-age budget and the partial-fill rule, with a `policy_id` digest. `run_receipt` takes one, records it in `generation["fill_policy"]` and `generation["fill_policy_sha256"]`, echoes `fill_policy_sha256` and `quote_age_seconds` at the top level, and reports `requested_quanta` / `unfilled_quanta` per order.

The scenarios are deliberately asymmetric, and that is the point: the fixture scenario ignores the market *by declaration*, while the executable scenario expires every order whose snapshot was older than its budget when the decision was received — named `QUOTE_AGE_EXCEEDED`, with no fill, no fee and no reservation left behind.

### Evidence

`tests/test_paper_fill_policy.py` (10 tests in the run recorded here; the file now holds 13 test functions, the
three extra being the review regressions recorded below):

| Claim | Assertion |
|---|---|
| the policy is in the run inputs | `generation["fill_policy"]` equals the declared record and its digest |
| a policy difference is visible | split vs single produce different `fill_policy_sha256` |
| economics are unchanged by fill splitting | both variants reach the same cash, fees and marked NAV; only `fills` differs (2 vs 1) |
| a stale quote expires | every order `EXPIRED` / `QUOTE_AGE_EXCEEDED`, `quote_age_seconds` 3600, cash still 1000, no `EXPENSE_FEE` posting, `RECONCILED` |
| a fresh quote fills | the same payload at a 30 s age settles both orders |
| the fixture scenario ignores the market | fills at a 5-hour age, as declared |
| unfilled quantity recorded | 3 asked, 2 filled by the displayed size, 1 unfilled, and the parts add up |
| each fee posted once | the ledger's `EXPENSE_FEE` total equals the sum of the order fees |
| one economic effect per repeat | a second `run_receipt` on the same ledger returns an identical result and an unchanged ledger digest |
| bad policy refused | unknown scenario, unknown rule and a negative age budget all raise |

Regression: `68 passed` across this file plus `test_paper_pilot_completion`, `test_paper_pilot_statement_and_venue_ownership`, `test_scheduled_gate_and_live_projection`, `test_combined_book_verification`, `test_expected_return_boundary` and `test_decision_snapshot_parity`. `test_paper_pilot_completion` was unchanged at that point and then still asserted `cash 909.69 / nav 1019.69 / fees 0.31`; it has since been re-pinned to the corrected denomination — `cash_quote 909.89`, `nav_marked 1019.67`, `posted_fees_quote 0.11` (`tests/test_paper_pilot_completion.py:45-50,77`) — which is the same "identical fill events give identical accounting" requirement on the Wallex-correct fee asset. **Full suite after C1: `2714 passed, 14 skipped, 0 failed in 513.54s`** — the first completely green run of this effort, and the run in which the G57 budget also passed.

### What is not done

- **Cancellation is still unreachable.** `OrderEventKind` has `BEGIN_CANCEL`, `CANCEL_ACK`, `VOID_UNSENT` and `REJECTED`, but the pilot emits none of them; an order is either settled or (now) expired at admission. The plan asks for partial fill, no fill, timeout, price rounding, fee calculation and reconciliation — of those, "no fill" is now the expiry path, but a mid-life cancellation is not implemented.
- **Comparison arms do not each own an account.** The pilot uses one scope per slot; "within each account every strategy shares cash and inventory" is untested because there is only one strategy on this path.
- **Multi-venue unsettled transfers, fee recognition and destination spendability** belong to V1's venue-ownership surface, not this pilot.
- The replay side (`HistoricalPortfolioLedger`) still fills at the daily open with a first-hour volume cap rather than through this policy, so the two sides are driven by *different rules that this change did not unify*; what is now demonstrated is that the same fill event produces the same cash, holdings, fees and valuation on both (see the parity table below).

### Two defects an external review found in this pass, and the fixes

An independent review reproduced two failures in the paper command I had just changed. Both were real, and both are now fixed with a regression test each.

**1. The operational default skipped the quote-age check.** `FillPolicy`'s default is `DETERMINISTIC_FIXTURE`, which ignores the market *by declaration* — right for tests, wrong for the job that actually runs. The ordinary CLI took that default, so a five-minute-old quote settled; the same receipt expired only when the executable scenario was requested explicitly. A policy whose safe behaviour is opt-in is not a guard.

Fixed: `paper_pilot` and the receipt builder now expose `--fill-policy` and `--max-quote-age-s`, and the default is chosen by path — `EXECUTABLE_BID_ASK` for the real job, `DETERMINISTIC_FIXTURE` only under `--demo`. The published generation carries the scenario, so the difference is visible in the record.

**2. Two orders could consume the same displayed quantity.** Each order rebuilt `FeasibilityBook` from the same receipt snapshot, so two 2-BTC buys against 2 BTC displayed filled 4 BTC between them. C1 asks to "enforce quote age, available quantity and order deadline"; available quantity was not enforced across orders.

Fixed: `run_receipt` keeps one `remaining_depth` map for the receipt and `_order` decrements it by the admitted quantity, keyed by `(side, price)`. At zero the order returns a named refusal (`NO_DISPLAYED_DEPTH` / `DISPLAYED_SIZE_EXHAUSTED`) instead of being sized against a book that no longer exists.

Regressions: `test_the_ordinary_job_defaults_to_the_executable_policy` drives `main` with a real receipt and asserts both orders `EXPIRED` under the default; `test_the_demo_path_declares_the_fixture_scenario` pins the synthetic path; `test_two_orders_cannot_consume_the_same_displayed_quantity` requires two 2-unit buys against 2 displayed to fill at most 2, with the second order at zero.

A third bug was mine and caught by these tests rather than by the review: I first named the new map `depth`, which shadowed the existing `depth` holding the mark's bid depth in `run_receipt` and broke `portfolio_statement` with `TypeError: '<' not supported between 'dict' and 'decimal.Decimal'`. Renamed to `remaining_depth`.

### Cross-path fill parity, now measured

`tests/test_replay_forward_fill_parity.py` drives one fixture through both sides — the replay arm (`_simulate_reference_arm` → `HistoricalPortfolioLedger`) and the forward pilot (`run_receipt`) — and compares every economic field:

| Field | Verdict | Cause when it differs |
|---|---|---|
| filled quantity | MATCH (2 units each) | two different caps, deliberately aligned in the fixture |
| fill price | MATCH (100 each) | daily open vs crossed ask, aligned in the fixture |
| fee amount | MATCH (0.2 USDT each) | taken in base (replay) vs posted in quote |
| cash movement | DIFFERS by exactly the fee (0.2) | replay taxes the received asset |
| ending holdings | DIFFERS by exactly the fee (0.002 BTC) | the same single cause |
| ending valuation | MATCH (999.8 each) | the two differences cancel at one mark |

**This table is the measurement that found the defect, and its two `DIFFERS` rows have since been closed.** The
forward side was changed to agree with the venue contract — the replay arm was not changed to agree with the forward
side — and the same fixture now asserts `MATCH` on all four economic quantities. The verdicts above are kept as the
historical capture, not as the current state (see *Denomination closed* below).

The cause is declared, not accidental: `_simulate_reference_arm` builds `HistoricalPortfolioLedger(..., fee_in_received_asset=True)`, so the fee comes out of the **base** asset and the buy receives `qty - fee`, while the forward OMS posts the fee as an `EXPENSE_FEE` in quote and credits the whole base quantity. The fee *amount* agrees; only the asset it is taken from does not. With the fee rate at zero all six fields agree, which is what proves the residual is that routing and not a second, undeclared difference.

So C1's "identical fill events give identical cash, holdings, fees and valuation" is answered precisely: **all six fields agree in amount, and two differ by exactly the fee because the paths take it from different assets.** That is measured and pinned by a test — but it is *not* a settled option, and the correction below shows which side is wrong.

**Correction recorded at the time, since actioned (see *Denomination closed* below): that difference is not a
declared policy choice, and the replay arm is the one that
agrees with the venue.** `domain/venue_contracts.py:27` documents `fee_in_received_asset` as *"True on Wallex spot
(base debited on BUY, quote debited on SELL)"*, and both Wallex `FeeSchedule` constructors set it to `True`
(lines 169 and 205). The replay arm honours that contract. `commands/paper_pilot.py:177-179` instead hardcodes
`fee_mode="quote"` on `VenueInstrumentRules`, and line 120 builds `SpotFill(..., QUOTE, fee)` with the fee computed
as a quote amount (line 119: `ceil_fraction(notional * taker_fee_rate)`). So on a BUY at Wallex the pilot posts its
fee in the wrong asset relative to the venue contract; the table's "cash movement DIFFERS by exactly the fee" is the
pilot's deviation, not an option anyone chose.

Consequence, stated so the decision is informed: correcting it moves paper BUY economics. Fees would leave the base
asset, `posted_fees_quote` (`commands/paper_pilot.py:197-198` sums only QUOTE `EXPENSE_FEE`) would need a valuation
for base-asset fees, the statement's liquidation arithmetic would see a different holding, and the pinned pilot
receipt in the A2 table (`posted_fees_quote 9.508608`, `nav_marked 9990.329392`) would be re-pinned. That is why it
is recorded here rather than changed unilaterally: it moves reported paper P&L, and the plan asks for such
corrections to be documented one field at a time.

Recommended fix, if the owner accepts it: derive the fee asset from the venue's `FeeSchedule.fee_in_received_asset`
instead of the hardcoded `"quote"`, compute the fee in that asset's quanta, then re-run the C1 parity fixture and the
A2/C3 baselines.

### Denomination closed (2026-12-06)

The recommended fix was applied; the field-by-field before/after is in
[consolidation-c1-fee-denomination.md](consolidation-c1-fee-denomination.md).

| Change | Where |
|---|---|
| the fee mode is read from the venue's declared schedule instead of hardcoded | `venue_fee_mode(venue, *, quote_asset)` at `domain/venue_contracts.py:216`, over `_DECLARED_FEE_SCHEDULES = {"wallex": wallex_l1_fee_schedule}` (`:213`). A venue with no declared schedule returns `"quote"`, and its docstring says that is a default, not a claim |
| the pilot charges a Wallex BUY in the asset the fill receives | `run_receipt` derives `fee_mode = venue_fee_mode(venue, quote_asset=QUOTE.asset)` (`commands/paper_pilot.py`) and passes it into `VenueInstrumentRules`; `_order` charges `fee_mode == "received"` in base per fill |
| reconciliation is per asset, so the two sides cannot agree by construction | `_posted_fees(snapshot, scale)` is consulted once for QUOTE and once for BASE and compared only against the fee summed in the same asset |
| the cross-path fixture now asserts agreement | `tests/test_replay_forward_fill_parity.py:234-257`: fee, cash, holdings and valuation all `MATCH`; `posted_fees_quote` is `0` because the BUY fee is posted in BTC; the zero-fee case (`:269`) still agrees on every field |
| the venue contract itself is pinned | `tests/test_paper_fee_denomination.py` (5 tests): `wallex` and `WALLEX` → `"received"`, an undeclared venue and an empty id → `"quote"`, a Wallex BUY on `BTC`, a quote-fee venue unchanged, per-asset reconciliation, and a zero fee rate moving nothing |

Two consequences kept in the record rather than smoothed over:

- **The pinned pilot receipt did not move.** The concern stated above — that `posted_fees_quote 9.508608` /
  `nav_marked 9990.329392` "would be re-pinned" — does not materialise: that receipt is `"venue": "bybit"`
  (`data/paper-pilot/inputs/2026-12-04.json:31`), which declares no fee schedule in this module, so its fee mode
  stays `"quote"` and the numbers are unchanged before and after the fix. What changes is any receipt whose venue is
  Wallex.
- **`posted_fees_quote` now under-reports total cost on a Wallex BUY**, because the base fee is visible only as
  `fee_base_quanta` on the order row; `statement(...)` was not redefined and no base-to-quote valuation was invented.
  `tests/test_paper_pilot_completion.py` therefore had to be re-pinned (`909.69 / 1019.69 / 0.31` →
  `909.89 / 1019.67 / 0.11`), and the follow-up that gives "total fees" one declared valuation is still open.

## C2 outcome

**Status: PARTIAL.** The durable slot result and the published generation now have one writer and both paper entry points use it; the journal writers still do not publish through that pipeline (although, since the C2/C3 consolidation below, they do share one append contract), and the scheduled run is not registered on this host.

### The defect this was built on

A1 recorded it and it reproduced exactly: the CLI stored `{slot: payload}` through `JobResults.deliver` and then published `latest.json`, while `scripts/build_pilot_receipt.py --run` wrote a **bare** payload and published nothing. A slot the builder produced was therefore invisible to the desk and not resumable by the CLI — two entry points, two on-disk contracts for the same file.

### What changed

`commands/paper_pilot.py` now exposes the two pieces the entry points share:

- `store_slot_result(root, slot, result)` — writes the `{slot: result}` envelope through `JobResults`, so a second call for the same slot returns the committed result instead of replacing it.
- `publish_latest(cohort, slot, result)` — the monotonic publish guard, unchanged in behaviour.

`main` delegates to `publish_latest`, and `scripts/build_pilot_receipt.py --run` now calls `store_slot_result` then `publish_latest` instead of writing its own file. `run_receipt` also creates its own root directory, so no entry point has to know that the ledger needs one first — a gap I introduced by removing the builder's `mkdir` and then closed properly.

### Evidence

`tests/test_pilot_slot_publication.py` (9 tests):

| Claim | Assertion |
|---|---|
| the envelope is what the CLI resumes | `result.json` has exactly `{slot: result}`, and `JobResults.deliver(slot, boom)` returns it **without calling `boom`** |
| a conflicting result cannot replace a committed one | storing a different payload for the same slot returns the original and leaves the bytes unchanged |
| the A1 defect is closed end to end | after `build_pilot_receipt.main([... "--run"])`, the desk projection is `LIVE` with the same slot, `RECONCILED` status and matching `nav_marked` |
| both entry points write the same fields | the builder's `latest.json` and the CLI's stored result have identical key sets |
| a late rerun does not regress the desk | publishing an older slot after a newer one leaves `latest.json` on the newer slot |
| republishing is a no-op | the same generation twice leaves the file byte-identical |
| a missed slot is labelled, not invented | `job_status == "MISSED"` and `statement is None` |
| nothing published | `state == "NO_MARKET_GENERATION"` |
| the published generation rests on the ledger | the slot's `ledger.sqlite3` holds the committed transactions, and the order's `unfilled_quanta` survives to the desk |

Regression: `48 passed` across this file plus `test_paper_fill_policy`, `test_paper_pilot_completion`, `test_paper_pilot_statement_and_venue_ownership`, `test_scheduled_gate_and_live_projection`, `test_desk_projections`, `test_reference_desk` and `test_protective_scheduler`.

### What is not done

- **The journal writers are not in this pipeline.** `champion_forward_journal`, `champion_v2_journal` and `leader_forward_journal` still write their own JSONL rather than publishing through `store_slot_result` / `publish_latest`. They no longer use three different lock contracts, though: V1 and V2 both commit through `commit_journal_record` and the leader appends through `append_leader_entry` under the journal lock, and `append_jsonl_locked` has since been deleted outright (see [C2/C3 journal-writer consolidation](#c2c3-journal-writer-consolidation)). C2 asks for "the CLI replay, journal command and scheduled paper path" to share the pipeline; only the last two of those are unified here.
- "Wire the real forecast, configuration identity and cutoff into the ordinary paper job" is still open: the ordinary job admits the order list frozen in the receipt, and the receipt producer's own docstring says that decision is deliberately trivial.
- **The scheduled run is still unverified, and its prerequisite is genuinely absent.** No `TradingGYM Paper Pilot` task is registered on this host (A1 recorded this), so "verify the actual installed scheduler invocation when authorised" has nothing to verify. The gate logic itself is covered by `test_scheduled_gate_and_live_projection`.
- **EN and FA were not exercised in a browser.** The desk labels are translated through `workspace-config.js`, but I did not run the UI at a narrow viewport, so that part of C2's item 3 is untested rather than passed.

## Change set (A1–C2; C3 changed only this record)

| Path | Change | Task |
|---|---|---|
| `gym-core/scripts/compare_replay_parity.py` | new: ordered replay-payload diff with runtime-key exclusion | A2 |
| `gym-core/tests/test_compare_replay_parity.py` | new: 8 tests, including the negative control | A2 |
| `gym-core/src/gym/domain/forecasts/market_snapshot.py` | new: the snapshot records and the declared rules | B1 |
| `gym-core/src/gym/adapters/decision_snapshot.py` | new: the only SQL that resolves a snapshot | B1 |
| `gym-core/tests/test_decision_snapshot_parity.py` | new: 9 tests covering the required B1 cases | B1 |
| `gym-core/src/gym/adapters/candle_reader.py` | delegates to the shared rule; `CandleObservation` moved to the domain | B1 |
| `gym-core/src/gym/services/data_portal.py` | `venue_candles` delegates; inclusive cutoff; volume may be unknown | B1 |
| `gym-core/src/gym/services/feed_crosscheck.py` | guards an unknown volume instead of raising | B1 |
| `gym-core/tests/test_candle_vintages.py` | pins the corrected inclusive cutoff | B1 |
| `gym-core/src/gym/domain/forecasts/expected_return.py` | new: the one score-to-expected-return boundary | B2 |
| `gym-core/tests/test_expected_return_boundary.py` | new: 13 tests, including the parity and single-source checks | B2 |
| `gym-core/tests/test_combined_book_verification.py` | new: 14 tests, including the solver-vs-enumeration check | B3 |
| `gym-core/src/gym/domain/portfolio_policy.py` | adds `BookLimits`, `CombinedBook`, `verify_combined_book` | B3 |
| `gym-core/src/gym/services/forward/champion_v2_journal.py` | the slow+fast blend routes through the verifier and records its reasons | B3 |
| `gym-core/src/gym/domain/execution/fill_policy.py` | new: the declared fill scenario, quote-age budget and partial-fill rule | C1 |
| `gym-core/tests/test_paper_fill_policy.py` | new: 10 tests, including the stale-quote expiry and one-effect-per-repeat checks | C1 |
| `gym-core/src/gym/commands/paper_pilot.py` | declares and records the policy, expires a stale quote, reports requested/unfilled quantity | C1 |
| `gym-core/tests/test_pilot_slot_publication.py` | new: 9 tests, including the end-to-end desk visibility of a builder-produced slot | C2 |
| `gym-core/scripts/build_pilot_receipt.py` | `--run` now stores the envelope and publishes through the shared writer | C2 |
| `gym-core/src/gym/domain/covariance_models.py` | `s1_s5_gross_return` delegates to the boundary | B2 |
| `gym-core/src/gym/services/forward/champion_v2_journal.py` | slow-allocation conversion delegates; keeps only the V2 blend | B2 |
| `gym-core/src/gym/services/forward/forward_helpers.py` | self-financing arm conversion delegates | B2 |
| `docs/architecture/consolidation-a1-a2-inventory.md` | new: this record | A1, A2, B1 |
| `docs/architecture/tradinggym-consolidation-and-profitability-plan.md` | register rows for the discovered overlaps, and a pointer to this record | A1 |

### Change set after C2 (the tasks appended to this record)

The table above is the A1–C2 set and is unchanged. What later passes added, each path verified present in the tree:

| Path | Change | Task |
|---|---|---|
| `gym-core/src/gym/domain/forecasts/provider.py` | new: `ForecastProvider`, `ProviderRegistry`, `ReferenceSleeveProvider` — the provider seam | B2 |
| `gym-core/tests/test_forecast_provider_seam.py` | new: the seam's contract, registration and delegation cases | B2 |
| `gym-core/src/gym/domain/portfolio_policy.py` | `reference_allocation` bands then verifies; `book_limits(policy)` translates declared limits | B3 |
| `gym-core/tests/test_reference_journal_intent_parity.py` | new: one forecast through both callers, intents compared | B3 |
| `gym-core/src/gym/domain/venue_contracts.py` | `venue_fee_mode` reads the declared schedule's `fee_in_received_asset` | C1 |
| `gym-core/tests/test_paper_fee_denomination.py` | new: the venue-decided fee mode, per-asset reconciliation | C1 |
| `gym-core/src/gym/services/forward/io_utils.py` | `append_jsonl_locked` deleted; `commit_journal_record` / `commit_journal_records` are the append contract | C3 |
| `gym-core/scripts/run_store_reachability.py`, `gym-core/tests/test_run_store_reachability.py` | new: the run-store reachability instrument and its 10 cases | O2 |
| `docs/architecture/consolidation-o2-reachability.md` | new: the full-store measurement | O2 |
| `docs/architecture/consolidation-c1-fee-denomination.md` | new: the field-by-field fee-denomination record | C1 |

## C3 outcome
**Status: MET** (2026-12-06). Every duplication candidate was checked and **none was safely retirable**, which is
the honest result rather than a fake retirement; the parity difference is explained; and the writer consolidation
this section said was still owed has since been done — V1 and V2 commit through `commit_journal_record`, the leader
appends under the journal lock, and `append_jsonl_locked` has been deleted with zero remaining references. One
unlocked append survives outside the journal services and is named in *What was not done here, and what closed
afterwards*.

**The status as first written (kept, superseded):** PARTIAL — every duplication candidate was checked and **none was
safely retirable**, which is the honest result rather than a fake retirement; the parity case had a recorded,
explained difference. What C3 still owed at that point was the writer consolidation it was meant to finish.

### The retirement check came back negative, and that is the finding

C3's first instruction is to remove redundant writers and copies. I ran the caller check on all nine A1 candidates across `src`, `tests` and `scripts`, by symbol and by module path. **Every one has a required caller.** Each disposition, with the exact call sites, is in the duplication table above. Two of A1's leads were simply wrong:

- `paper_ticket_ledger.py` was recorded as "no importer" — it is the independent parity oracle in `test_single_engine_parity.py`.
- `templates.py`'s three posting helpers were recorded as duplicating `WorkflowOMS` — they are the *independent reconstruction* of those postings in `tests/verification_oracles/test_accounting_templates.py`. Deleting them would remove the only check that the OMS posts correctly, which is the opposite of what C3 is for.

No deletion was invented to make the task look finished. The A1 table's `LEAD` grade is now `VERIFIED` with named callers, which is what "update the A1 inventory as callers migrate" asks for.

### Parity: re-ran the A2 reference case through the migrated code

`astra-paper --lookback-days 120 --paper-cash 1000`, twice, compared with `scripts/compare_replay_parity`.

| Comparison | Result |
|---|---|
| current vs current (determinism through B1–C2) | **0 differences** over 256 leaf fields; economic digest `ad8b822b…` identical; exit 0 |
| A2 baseline vs current | 23 field differences; A2 `53dce6ed…`, current `ad8b822b…` |

**Superseded, in part.** The comparison above predates B3, which then moved the reference-path baseline
(`ending_nav 953.62 → 953.15`, `fills 64 → 71`, `fees_usdt 4.35 → 4.40`) and left `current` at a new digest; the
current stable baseline is the re-pinned one in [B3 outcome](#b3-outcome), re-verified deterministic in two fresh
runs (256 leaf fields, 0 non-runtime differences). The `23` differences and their single-cause explanation stand as
the measurement taken before that change.

Every one of the 23 differences is explained by a **single** cause: the evaluation window advanced one calendar day because the collector kept recording (`1d` max `t` moved `2026-12-04` → `2026-12-05`, so the window moved `2026-08-07..2026-12-05` → `2026-08-08..2026-12-06`). The payload proves this about itself — `window_start` and `window_end` are among the differing fields.

What moved, and why:

- `window_start`, `window_end` — the cause itself.
- `opening_hour_archive.zero_volume_symbol_hours` 588→579 and `positive_volume_symbol_hours` 965→974 — the same session hours, one day shifted.
- `arms[i].ending_nav` by ±0.01 on a ~955–973 NAV (≈1e-5 relative); `v3_gated_arm.ret_pct` −3.60→−3.59.
- every `leave_k_out[*].sum_bps` by ≈0.10 bps, uniformly across arms — a leave-one-out statistic on a shifted sample.

The one change in this run that *is* on the reference path is B2's `s1_s5_gross_return`, which now delegates to the shared boundary. `test_expected_return_boundary` asserts that delegation is bit-identical to the pre-B2 expression across five parameterisations including float operation order, and the movement here (0.01 USDT on ~955) is far too small and too uniform for a conversion change. Recorded as an explained difference, not as parity, because the two runs did not see the same data.

### What was not done here, and what closed afterwards

- **One writer per economic record: closed for the journals.** As written, the three forward journals each wrote
  with their own lock contract and the leader's append took no lock. Since then V1 and V2 both commit through
  `commit_journal_record`, the leader appends through `append_leader_entry` under the journal lock (control run: 2
  lines without it, 1 through it), and `append_jsonl_locked` has been deleted. **Residual, named:** the standalone
  research script `scripts/record_mix_journal_v2.py:184` still calls `append_mix_journal_v2` without the journal
  lock — it is the only unlocked append left, and it is not on the scheduled journal path.
- **No retirement record exists**, because nothing could be retired. The `feed_crosscheck` strict filter and `upsert_candles`' inability to archive an unknown volume stay carried forward.
- C3 asks to run the parity cases through *each* migrated caller. When this section was written only the reference replay had been re-run; the forward side has since been driven through the same economic fixture by `tests/test_replay_forward_fill_parity.py`, which compares quantity, price, fee, cash, holdings and valuation across both paths. The paper pilot still keeps its own parity (`test_paper_fill_policy`, `test_pilot_slot_publication`) rather than the A2 fixture.

## O1 outcome

**Status: PARTIAL (analysis only).** O1's measurable, non-destructive half is done; the checkpoint itself needs the owner's maintenance window, and the audit explains exactly why.

### Segment state — measured twice, agreeing

Read-only probe of `data/live/market.db` (`PRAGMA journal_mode = wal`):

| Quantity | Value |
|---|---|
| `segments` rows | 2,279 |
| `SEALED` | 2,251 (≈51.9 GB) |
| `OPEN` | 3 |
| `OPEN_OR_UNCLOSED` | 25 |
| `sha256 IS NULL` | **28** |
| `segment_quarantine` rows | 0 |
| `packed_trades` / `packed_book_top` rows | 19,039,969 / 67,849,281 |
| `market.db` | 39.53 GB, `-wal` **3.51 GB** and growing |

So "28 unsealed segments" is precise and means two things at once: 27 historical orphan rows (2026-11-10..2026-11-29, 843 MiB of raw evidence that can no longer be sealed) plus the one currently open segment. Those 27 rows also permanently block `move_raw_days`, so no raw day can ever leave the system volume while they exist.

### The highest-value O1 fix, confirmed by query plan

`_quarantine_segment_refs` (`adapters/segments.py:410-428`) runs one query **per segment per table**, with a predicate of the form `substr(col,1,21)=?`. `EXPLAIN QUERY PLAN` on the live store returns `SCAN packed_trades`, `SCAN packed_book_top` and `SCAN global_reference_observations` — the predicate cannot use an index, and `SELECT *` through the compact view materialises every column. That is **3 full scans per candidate segment**, so **81 scans across 86.3 M rows** for the 27 orphans alone.

**Correction to what this section first claimed.** I wrote that batching would turn that into "3 indexed lookups per batch". It cannot. `pragma_index_info` over the live store shows indexes only on `instrument_id` plus one expression per table (`book_top_avail`, `book_top_time`, `idx_trades_dedup`, `trades_avail`, `trades_event`) and **nothing on `seg_ref`, `depth_ref`, `bid_ref` or `ask_ref`**. So rewriting `substr(col,1,21)=?` as the equivalent range (`col >= ? AND col < ?`) changes nothing, and batching would reduce 81 scans to 3 **scans**, not to lookups. That is still a 27× reduction, but it requires restructuring `recover_segments`' per-segment `_register_recovery` flow so the quarantine runs once after the loop — a semantic change in the crash-recovery path that the plan's own "recovery regression cases agree" clause must cover, and one that cannot be measured here without multi-hour scans against the live 39.96 GB store while the collector writes.

So the honest status of this fix: it needs either an owner-approved index build on `packed_*` (a write to the live store) or a recovery-path restructure with a measurement window. It is **not** the unblocked engineering item I first called it.

### The checkpoint, and why the window is required

`compact --wal-only` → `maintenance.py:203-211` opens `mode=rw` with `timeout=0` and runs `PRAGMA wal_checkpoint(TRUNCATE)`. It does **not** coordinate with the collector, takes no lock of its own, and does **not** verify readability afterwards (no `integrity_check`, no post-checkpoint read). TRUNCATE needs the exclusive WAL lock, so while the collector runs it returns `BUSY` and exits 2. That is the concrete reason a maintenance window is needed, not a formality.

### Disk pressure is real and recurrent — my earlier snapshot was mid-churn

The audit observed the WAL go from **20.55 GB (free 1.34 GB)** to **311 MB (free 20.07 GB)** and back to 712 MB, and my own probe now reads **3.51 GB**. During the 20.5 GB phase the `TradingGYM Collector` task fired every 5 minutes and exited **2** each time, which `cli.py:100-112` documents as the low-disk stop against a 5 GiB floor — ingestion was frozen from 03:00 to 06:22 UTC while free space sat at 1.34 GB.

This corrects two things I wrote earlier: the "14.62 GB free / 5.13 GB WAL" figure was a snapshot of a churning system, not a settled state; and the WAL does grow back at roughly +120 MB/min under live ingestion. The urgency I attached to it was right in substance even though my reasoning ("it only ever grows") was wrong.

### A change in this checkout that is not mine

The live store is now on a **packed "compact layout"**: `trades`, `book_top`, `venue_candles` and `candle_vintages` are **VIEWs over `packed_*` tables**, with `compact_market_layout` version 1. That layout, plus `adapters/compact_market.py`, `adapters/compact_candles.py`, `scripts/stage_compact_market.py`, `scripts/benchmark_market_storage.py`, `scripts/windows/Reclaim-WorkspaceSpace.ps1` and edits to `adapters/store.py`, `adapters/segments.py` and `services/historical_universe.py`, was written by **a parallel session in this checkout** (file times 15:xx–18:xx, versus 09:49–09:56 for my own agents' outputs). I did not write it, have not reviewed it, and have not modified or reverted it. Every storage number above describes that layout, so it is the layout any O2 decision must be made against.

Two consequences worth flagging: `market.db` grew from 37.62 GB to 39.53 GB (so my O2 inventory's figure is stale), and the segment/recovery code the audit analysed is their edited version, which means the `SCAN` finding applies to the current tree rather than to `19af4ed`.

### UNVERIFIED

- What released the 20.5 GB WAL at ~09:45 (a clean last-connection close is consistent, but was not observed).
- Why the collector task read `Disabled` with result 1 at ~09:47 and `Running` again at 09:48:16; no watchdog code exists in `gym-core`.
- The wall-clock cost of one `SCAN packed_book_top` (deliberately not run against a live writer).

## O2 outcome

**Status: PARTIAL, and deliberately non-destructive.** O2's first three instructions produce an inventory and a dry
run; the fourth and fifth require deletion, which is the owner's call. The measured inventory and the reference
check are here, **the full-store reachability pass has since been run** (see *The reachability instrument* below and
[consolidation-o2-reachability.md](consolidation-o2-reachability.md)), and **nothing was deleted**.

### Measured inventory (`data/live`, logical bytes)

| Class | Files | Logical | Owner | Reference check | Disposition |
|---|---|---|---|---|---|
| `raw/YYYYMMDD/` | 2,440 | 47.47 GB | collector + archive | 35 days `20261030`..`20261205`, required by replay | **keep** — retention needs coverage verified against registered replays first (item 5) |
| `market.db` | 1 | 37.62 GB | collector | live source of truth | **keep** |
| `market.db-wal` | 1 | 5.13 GB | collector | write log, explicitly *not* a cache | **keep**; checkpoint via `gymctl compact --wal-only` in a maintenance window |
| `runs/*.json` | 52,980 | 22.39 GB | research runs | see below | **keep for now** — a reachability pass is required before any pruning |
| `events.jsonl(.1-.3)` | 4 | 167 MB | event log | — | keep, rotate |
| `experiments.sqlite3` | 1 | 175 MB | experiments | no `run` column | keep |
| `research.sqlite3` | 1 | 137 MB | research jobs | no `run` column | keep |
| `multi_venue_quotes.sqlite3` | 1 | 44 MB | multi-venue recorder | — | keep |
| `sweeps/*.sqlite3` | 4 | 29.5 MB | sweep runner | `runs` table keys by symbol/strategy/config hash, **not** by run id | keep |
| `studies/` | 454 | 3.86 MB | research | — | keep |
| `allocation/` | 26 | 403 KB | forward journals | the one generation the desk reads | keep |

**The `runs/*.json` row is superseded by the full-store pass:** `53,037` files / `22.41 GB` logical, measured
2026-12-06 (see *The reachability instrument* below).

Free space **14.62 GB**, used 155.38 GB. `runs/*.json` are `Archive, Compressed` on NTFS, so the 22.39 GB is already a compressed figure.

### The reference check, and the correction it forced

A first pass looked only outward and reported that **5** of 52,980 run ids appear in `evidence/`, that none appear in `allocation/`, `studies/`, `sweeps/`, `models/` or `watchlists/`, and that neither `research.sqlite3` nor `experiments.sqlite3` has a `run`-named column. Read alone, that would make ~52,975 payloads look disposable.

An independent review disagreed, reporting 50,518 of 52,015 runs "referenced by named IDs in the local registries". I first accepted that and wrote here that the payloads cross-reference each other. **That was wrong, and I verified it rather than leave it.**

Direct test against the actual id universe — the 52,972 distinct stems under `data/live/runs`:

| Measurement | Result |
|---|---|
| 16-hex tokens in six sampled payloads | 21 to 880 per file |
| of those, tokens that are a **run-store id** | **0 in all six** |
| random 300-file sample | 94,569 tokens, and **0 of the 300 sampled ids cited by another sampled file** |

So the near-miss is decided: those tokens are config hashes, data digests and output digests, **not** run references. My acceptance of the review's framing was premature, and the review's own number is not reproducible from the surfaces I can read. Both claims are now recorded as unproven rather than as fact.

What is actually established: the run store is a write-only archive with a *near-empty* internal reference graph. The ids are cited from `evidence/` (5 of them) and nowhere else I could scan, and the `sweeps` tables key by symbol/strategy/config-hash rather than by run id. A reachability tool is still the right instrument — it is being written precisely so the number is measured rather than assumed — but the honest current candidate set is "not yet established", not "52,975" and not "50,518".

**Superseded: the instrument was written and the full store has since been measured.** It no longer needs to be
described as pending — see *The full-store pass* below. The candidate set is now stated as `52,991` ids, which is
still not the same as "disposable".

### The reachability instrument, built and measured on a sample

`gym-core/scripts/run_store_reachability.py` (new) streams the run store, separates real run ids from other 16-hex tokens by testing membership against the id universe, and reports roots, edges and the unreferenced set. Default is a read-only dry run; it has no deletion path at all. `tests/test_run_store_reachability.py` → 10 passed, covering a cited run, an isolated run, a root-only citation, a citation cycle, a malformed file, and a real-shaped payload whose tokens are digests (must yield zero false edges).

A measured 5,000-file run (`--limit 5000 --roots-file evidence`, 152.6 s):

| Quantity | Value |
|---|---|
| files / runs / id universe | 5,000 / 5,000 / 4,998 |
| `evidence/` tokens in that universe | **0** (157 root files, 639 tokens) |
| run→run edges | **2** — two cited ids from two citing runs |
| unreferenced | **4,997 of 5,000** |
| unparseable / duplicate stems / ambiguous tokens | 0 / 0 / 0 |

Two facts follow directly. First, the internal graph really is near-empty — 2 edges in 5,000 files, against the 21–880-tokens-per-file figure I had wrongly read as cross-references. Second, `evidence/` cites no run id inside this sample, so the 5 citations found earlier sit outside it; only a full pass can state the true root count. Extrapolated linearly, a full 52,980-file pass takes roughly 27 minutes single-threaded, which is the cost of ever settling this number.

### The full-store pass (supersedes the sample above)

`scripts/run_store_reachability.py` was then run over the whole store with `--limit` absent, read-only, on
2026-12-06. Report: [consolidation-o2-reachability.md](consolidation-o2-reachability.md).

| Quantity | Value |
|---|---|
| wall-clock | **1,397 s (23 min 17 s)**, single-threaded — the 27-minute extrapolation above was close |
| files scanned | **53,037** (52,972 in `runs/`, 62 in `runs/portfolios/`, 3 in `runs/validations/`), **22.41 GB** logical |
| run-id universe | **53,011** distinct stems; 0 duplicate stems; **0 unparseable**, 0 non-object payloads |
| `evidence/` roots | 157 files, 639 tokens (480 distinct), **5 of them run ids** |
| run→run edges | **41** as counted by the instrument, of which **26** are store sidecars naming their own parent run; residual **15 edges over 15 distinct ids, from 3 payloads** (arithmetic from the measured totals, not a second pass — the report says so) |
| ids cited by another payload | **15 of 53,011** (0.028 %) |
| candidate set | **52,991** ids cited neither from `evidence/` nor by another payload (53,011 − 15 − 5) |

What it settles: the sample's zero `evidence/` citations were a **sampling artefact** (the full pass finds 5), and
the sample's 2 edges extrapolate badly (the store has 15 real ones over 3 payloads); any claim that run payloads
cross-reference each other at scale is refuted at full scale, and digest-shaped tokens are still not mistaken for
references (`run_id_in_digest_field` 0).

What it does **not** settle, and the dry run stands on: the deletion candidate set is still not established,
because the non-id readers (`research.sqlite3`, `experiments.sqlite3`, `sweeps/*.sqlite3` key by
symbol/strategy/config hash) and the `allocation/`, `studies/` and registered-replay paths were not scanned as
roots, and nothing here tests rebuildability or the owner's retention policy. **Nothing was deleted:** bytes
deleted 0, reclaimed 0, the store's file count and newest mtime unchanged before and after the pass.

### Two corrections to earlier conclusions

1. **The write log was not growing on its own.** I said three times that the 11.6 GB `market.db-wal` was "the only item that gets worse by waiting". It is now **5.13 GB** and free space rose from 10.10 GB to **14.62 GB** — the running collector checkpointed it. O1's checkpoint is routine maintenance, not an emergency.
2. **The run payloads are already compressed**, so any JSON-to-columnar change has far less headroom than the raw 22.39 GB implies.

### Tooling restriction, recorded as O2 asks

True per-file **allocated** bytes are unavailable here: `fsutil file queryallocatedrange` is not a valid verb on this build, and for compressed files allocation can be *smaller* than logical size, so cluster-rounding the logical length (22.49 GB for `runs`) is an upper bound. The only reliable allocated figure is the volume counter, which is where 14.62 GB free comes from.

### Dry-run receipt

| Item | Value |
|---|---|
| classes inventoried | 11 |
| bytes deleted | **0** |
| reclaimed | **0** |
| candidate class | none proven — the full-store reachability pass has since been run (52,991 ids cited by neither `evidence/` nor another payload) and that is a reference-graph fact, not a disposability verdict |
| reason for not acting | deletion needs the owner's authorisation **and** a scan of the non-id readers; the reference check says the set is still not established |
| references verified afterwards | not applicable — nothing was removed |

## R1 outcome
Registration, attempt counting, replay and qualification now share one receipt discipline. Detail and the
full path table: [consolidation-r1-registration-map.md](consolidation-r1-registration-map.md).
- The matched comparison wrote to `experiments.sqlite3` and `trial_ledger.sqlite3` in an order that commits the
  ledger first, so a crash between them left counted attempts with no registration — an over-counted
  denominator, invisible and unrecoverable. It now opens a receipt before either write and finalizes after
  both; `reconcile_comparison_receipts` converges a pending receipt, and `evaluate_comparison` refuses to
  decide on an unresolved one.
- The independent-reuse rule existed with no caller. `evidence_protocol.window_already_seen` is now its single
  owner, `qualification_gate.recorded_windows` supplies the durable windows from three stores, and
  `gate_qualification` returns `INVALID_INPUT`, `ENGINEERING_ONLY` or the statistical verdict.
- Evidence: `tests/test_registration_recovery_orders.py` 6 passed; `tests/test_qualification_gate.py` 11 passed.
- Not done: no CLI or API path invokes `gate_qualification`, and both flows still build their own configuration
  digests. Measured on the live store: 0 evaluations, 0 `PROSPECTIVE_COMPARE`, and no `trial_registrations`
  table — both cross-store windows are latent, not active.

## V1 outcome
Detail: [consolidation-v1-installed-host.md](consolidation-v1-installed-host.md).
- Seven register invariants are exercised through `VenueOwnershipLedger` and `evaluate_treasury_state`
  (`tests/test_multi_venue_invariants.py`, 7 passed): similar names stay distinct, headroom is consumed once,
  funds in transit are spendable nowhere, competing proposals cannot spend one unit twice, frozen and
  in-transit balances stay out of spendable, currencies do not cross-fund, and fees and scale conversions
  reconcile per asset.
- Nothing in `src` calls those components, so this is a design check rather than installed behaviour.
- `cargo` and `rustc` are not installed on this host, so no pinned native build could be recorded. V1.2 —
  installed submit, cancel, settlement, restart and STOP — is **blocked**, not skipped.

## D1 outcome
- `governance/trial_design.py` freezes one design before training: venue, daily decision schedule, dated
  investable universe, account sizes, starting state, the Astra control plus an exposure-matched benchmark,
  cost policy, worthwhile-improvement, drawdown and capacity limits, uncertainty method, estimand, and a
  chronological train/tune/test split with a reserved label gap and three artifact digests.
- The registration is append-only and digest-addressed; the registry's `frozen_event` and `retain_event`
  triggers refuse rewrite and delete, and `reconstruct_trial` refuses a record read under another identity.
- `assess_cohort` reports `SUFFICIENT` or `INSUFFICIENT_EVIDENCE` with `UNDERPOWERED`, `INCOMPLETE_COHORT`,
  `NO_DECISIONS` and `EVIDENCE_ALREADY_SEEN` reasons, reusing `compute_ex_ante_power`,
  `estimate_effective_sample_size` and `window_already_seen` instead of inventing thresholds.
- Matched arms remain the property of `register_comparison` (R1), which owns attempt counting and receipt
  recovery; the freeze does not duplicate it.
- Evidence: `tests/test_trial_design_freeze.py` 24 passed.
- Not done: no cohort has been registered in the live store, so no sufficiency verdict exists for a real trial.

## C2/C3 journal-writer consolidation

Register row 49 asks for one append contract per journal, gated on a restart-after-append test.

- V1 (`champion_forward_journal`) appended through `append_jsonl_locked` and **discarded its return value**, so a slot
  that was not written was still reported as `RECORDED`. It now commits through `commit_journal_record` and reports
  `ALREADY_RECORDED`, `CONFLICT`, `STALE_PREDECESSOR` or `LOCK_TIMEOUT` instead of claiming a write it did not make.
- The leader writer appended through `append_mix_journal_v2` with **no lock**: it reads the existing day/symbol keys
  and then appends, so two concurrent runs could both decide a slot was free and write the same entry twice.
  `append_leader_entry` now takes the journal lock around that read-decide-append.
- `tests/test_journal_writer_contract.py` (4 passed) covers the restart-after-append case on the surviving contract —
  identical replay, a conflicting payload in the same slot, and a stale expected head — plus a two-thread race on the
  leader path. **Control run:** the same race without the lock wrote **2 lines**; through `append_leader_entry` it
  writes 1, so the test can actually fail.
- **The leftover is retired (2026-12-06).** `append_jsonl_locked` has been **deleted** from
  `services/forward/io_utils.py`, whose append surface is now `commit_journal_record` /
  `commit_journal_records` over the shared `append_jsonl` from `_journal_lock`. Its call sites were migrated with
  it: `champion_forward_journal` commits through `commit_journal_record` (`:528`) and no longer even imports the old
  helper. **Zero references remain** in `src`, `tests` or `scripts`; the only mention left in the tree is
  `tests/test_journal_writer_contract.py:103`, which asserts its absence
  (`assert not hasattr(champion_forward_journal, "append_jsonl_locked")`). The two test modules that used it as a
  utility were migrated, so the register row's "retire the unlocked path" instruction is now fully satisfied rather
  than partially.

## Disproved leads

Recorded so a later implementer does not spend time on them:

- **"The desk reads a different paper-pilot directory than the producer writes."** False. `_paper_operations`
  uses `runs.parent.parent`, and `runs` is `<data>/live/runs`, so it resolves to `<data>/paper-pilot/latest.json`
  — the same path `commands/paper_pilot.py:184` writes. The desk shows an empty paper block because
  `latest.json` was never written, not because of a path mismatch; see defect 5 above.
- **"No producer of `inputs/<slot>.json` exists."** False.
  [`build_pilot_receipt.py:198`](../../gym-core/scripts/build_pilot_receipt.py:198) writes exactly that path under
  `journal_lock` and refuses to overwrite.

## Release checks after B1–C3

| Check | Result |
|---|---|
| full suite, first run (snapshot module wholly in `domain`) | `2675 passed, 14 skipped, 2 failed in 2166.20s` |
| full suite, final run (after the layering split) | `2676 passed, 14 skipped, 1 failed in 2183.97s` — the single failure is the G57 SLO benchmark below |
| `tests/test_slo_budgets.py::test_g57_end_to_end_slo_and_memory_budgets` | **load-sensitive, not a regression.** It failed at `rate_fps` 984–1149 during three ~36-minute suite runs, and **passed** in the shorter 8.5-minute run below. `scripts/benchmark_v51_slo.py` imports none of the modules changed here, so the miss tracks host load rather than this code. The G57 target stays at 2,000; recorded as a flaky budget on a busy host, not silenced and not claimed as met under load. |
| targeted re-run after the layering fix | `47 passed` (`test_architecture`, `test_decision_snapshot_parity`, `test_candle_vintages`, `test_decision_time_inputs_and_journal_commit`, `test_feed_crosscheck`) |
| plan's selected release files + neighbour services | `67 passed` |
| B2 regression | `72 passed` (`test_expected_return_boundary`, `test_financial_engine`, `test_single_engine_parity`, `test_promoted_strategies`, `test_champion_v2`, `test_reference_ledger_audit`, `test_decision_snapshot_parity`) |
| full suite, after B2 | `2689 passed, 14 skipped, 1 failed in 2170.96s` (+13 over the B1 run, exactly the new B2 tests); the single failure is the G57 SLO benchmark above, unchanged |
| full suite, after B3 | `2703 passed, 14 skipped, 1 failed in 2202.51s` (+14 over the B2 run, exactly the new B3 tests); the single failure is the same G57 SLO benchmark |
| `astra-paper`, current vs current | **0 differences** over 256 leaf fields, identical economic digest `ad8b822b…`, exit 0 |
| `astra-paper`, A2 baseline vs current | 23 differences, all explained by a one-day window advance (see the C3 section). **Both `astra-paper` rows above predate B3**, which then re-pinned the baseline — the current comparison is the re-pinned one in [B3 outcome](#b3-outcome) (two fresh runs, 256 leaf fields, 0 non-runtime differences) |
| C3 itself | no source file changed, so the after-C2 suite result stands |
| full suite, after C2 | `2723 passed, 14 skipped, 0 failed in 480.44s` (+9 = the new C2 tests) |
| C2 targeted | `48 passed` across the C2 file plus the seven pilot/desk/scheduler test files |
| full suite, after the two review fixes | `2726 passed, 14 skipped, 0 failed in 660.51s` (+3 = the new paper-execution regressions) |
| review fixes, targeted | `49 passed` across the paper, publication, gate, desk and reference-desk files |
| the eight test files this work added, in the current tree | `79 passed in 5.30s` — run after a parallel session had edited `store.py`/`segments.py`, so this is against the live tree, not `19af4ed` |
| O2 reachability instrument | `tests/test_run_store_reachability.py` → 10 passed; a measured 5,000-file run took 152.6 s |
| O2 full-store reachability pass | 53,037 files / 22.41 GB scanned in **1,397 s (23 min 17 s)**, read-only; 41 edges of which 26 are sidecars, so **15 of 53,011 ids cited by another payload**; 0 deleted — report in [consolidation-o2-reachability.md](consolidation-o2-reachability.md) |
| full suite, after C1 | `2714 passed, 14 skipped, 0 failed in 513.54s` (+10 = the new C1 tests, and the G57 budget passed on this quieter run) |
| B3 targeted | `88 passed` across the B3 file and the seven engine/journal test files it touches |
| B2 targeted | `38 passed` (`test_expected_return_boundary`, `test_champion_v2`, `test_single_engine_parity`) |

## Remaining dependencies

**Current shape (reconciled against the code on 2026-12-06):** **met** — A1, A2, B1, B2, B3, C1, C3, R1, D1, E1;
**partial** — C2, O1, O2, V1; **blocked** — D2–D5. Each entry names what it rests on, and the residuals that a "met"
does not silently absorb stay in the record.

- **Met — A1.** Every active entry point reaches a named owner. The pilot result-envelope defect is closed by C2
  (`test_pilot_slot_publication` proves the desk now sees a builder-produced slot); the leader-journal lock gap is
  closed by the C2/C3 migration (`append_leader_entry` takes the journal lock); and all nine duplication candidates
  have named callers, two of A1's leads having been wrong.
- **Met — A2.** The pinned reference case is repeatable and its baseline is now the **re-pinned** one —
  `ending_nav 953.15`, `ret_pct -4.69`, `fills 71`, `fees_usdt 4.40` — re-verified deterministic in two fresh runs
  (256 leaf fields each, 0 non-runtime differences). The paper-pilot case still has a single observed receipt; a
  second one is what A2 would add next and is not claimed here.
- **Met — B1.** One snapshot rule, two adapters, identical observations for identical captured inputs.
- **Met — B2, with a residual.** The score-to-expected-return boundary is single-sourced and the provider seam now
  exists (`domain/forecasts/provider.py`, `tests/test_forecast_provider_seam.py`). **Residual:** no production caller
  fetches from the registry — wiring one is the next act, and a fake caller was not invented to close the item.
- **Met — B3, with a residual.** The V2 journal and the reference path both terminate at `verify_combined_book`, and
  `tests/test_reference_journal_intent_parity.py` pins identical ordered intents. **Residual:** the callers agree only
  where the reference path's declared cost-aware band cannot fire; unifying that band would change the strategy
  itself, which is D3's subject.
- **Met — C1, with two residuals.** The fee denomination is derived from the venue contract, so identical fill events
  give identical cash, holdings, fees and valuation across replay and forward paper, and the fill policy is visible in
  the run inputs and its digest. **Residuals, recorded and not closed:** a mid-life cancellation is still
  unreachable, and the comparison arms do not each own an account.
- **Met — C3.** No duplication candidate was safely retirable (the honest result, kept in the table), the parity
  difference is explained field by field, and the writer consolidation landed: `append_jsonl_locked` is deleted with
  zero remaining references. The one unlocked append left in the tree is `scripts/record_mix_journal_v2.py:184`, a
  standalone research script that is not on the scheduled journal path.
- **Met — R1 and D1.** R1's receipt discipline and reuse gate are done; its only open item is the duplicated
  registration glue, which the plan permits but does not require retiring. D1's freeze reconstructs from its record
  and its cohort test refuses insufficient evidence; no cohort has been registered, which is a D2 prerequisite rather
  than a D1 gap.
- **Partial — C2.** One slot writer and one publish path hold and both entry points use them, but "wire the real
  forecast, configuration identity and cutoff into the ordinary paper job" is still open, no `TradingGYM Paper Pilot`
  task is registered on this host (so the installed invocation cannot be verified), and EN/FA at a narrow viewport is
  untested.
- **Partial — O1.** The checkpoint needs an owner maintenance window because `wal_checkpoint(TRUNCATE)` takes the
  exclusive lock, and the batched-quarantine fix is unstarted while `adapters/segments.py` belongs to a concurrent
  session.
- **Partial — O2.** The inventory, the dry run and now the **full-store reachability measurement** exist: 53,037
  files / 22.41 GB in 1,397 s, 15 of 53,011 ids cited by another payload, candidate set 52,991. Deletion is the
  owner's call and the candidate set is still not established, so **nothing was deleted**.
- **Partial — V1.** The invariants are verified through `VenueOwnershipLedger` and `evaluate_treasury_state`, but
  nothing in `src` calls those components, so it remains a design check rather than installed behaviour.
- **Blocked — D2–D5**, on reserved data and a registered cohort. **E1 is met on its own terms** and published as
  [consolidation-e1-outcome.md](consolidation-e1-outcome.md): no profitability claim, and the plan's fallback applies.
- Carried forward: the load-sensitive G57 budget; the `feed_crosscheck` strict filter; `upsert_candles` being unable
  to archive an unknown volume; the two research scripts that keep an explicit `ic_prior` (B2); B2's unwired
  registry; B3's cost-aware band; C1's cancellation path and per-arm accounts; `posted_fees_quote` having no declared
  base-fee valuation for a venue that debits in the received asset; and the unlocked append in
  `scripts/record_mix_journal_v2.py`.
