# Independent autonomous paper coordinator review

## Conclusion and exact pins

No unresolved blocker was identified in the reviewed finite historical PAPER research scope after the two confirmed defects below were fixed. This conclusion is pinned to implementation commit `e0970aea6cdd8c5ca1ee12468a495da75b61495c` and clean worker HEAD `4cf08f22135be7aa5cdb3807e1e064fb29fa5be0`. The latter changes only documentation and example artifacts. The independently observed focused run at that clean HEAD passed **29 tests in 12.21 seconds**, exit code 0; HEAD and tracked working-tree state were unchanged across the run.

The initial reviewed implementation was `b1834f272cf2d14caf281d849d3b7ccad23f4495`. Follow-up `707960c5d02c9a3a39181696c0b0fcb85d9e2e21` made independent account capacity and native Decimal accounting limits explicit. `16b2ec502b1a1004ee91585d11dda626a01d58a8` fixed exact-byte consumption; `e0970aea6cdd8c5ca1ee12468a495da75b61495c` fixed timestamp admission.

This is a scoped semantic review, not certification of the repository, prospective profitability, provider authenticity, financial authority, a deployed service, or all original roadmap requirements. Root owns integrated CLI, full-suite and hosted validation. The separate monitor reviewer owns the finite SPEC and adapted-data bridge review.

## Reviewed material and observed validation

Worktree: `/workspace/scratch/ccc213fb78bf/Trade-autonomous`.

Read in full for this scope:

- `gym-core/src/gym/domain/autonomous_paper.py`.
- `gym-core/src/gym/services/autonomous_paper.py`, `autonomous_paper_sources.py`, `autonomous_paper_replay.py`, and `autonomous_paper_treasury.py`.
- `gym-core/tests/test_autonomous_paper.py`, including actual interruption, lost-commit acknowledgement, snapshot replacement and timestamp regressions.
- Final worker `report.md`, `checkpoint.json`, and `example-receipt.json` under `docs/research/2026-12-09-roadmap-implementation/workers/autonomous-paper/`.

Selected existing dependencies inspected were ResearchLedger registration, ExperimentRegistry append/read/transaction behavior, journal locking, native run-store publication, MarketDB read/write setup, native quote quality, DataPortal temporal selection, portfolio replay boundaries and liquidity-ladder payment/access semantics. All underlying strategies, the complete market schema, the whole financial subsystem and every existing test were not independently audited here. Adaptation tests were run in the focused suite; their deeper semantic review belongs to the separate reviewer.

Observed test command, from the worker `gym-core` directory:

```bash
TMPDIR=/workspace/scratch/ccc213fb78bf/tmp PYTHONPATH=src \
/workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q \
  tests/test_autonomous_paper.py tests/test_autonomous_paper_adaptation.py \
  --basetemp=/workspace/scratch/ccc213fb78bf/ci-review-autonomous-pinned
```

Evidence: `/workspace/scratch/ccc213fb78bf/autonomous-paper-independent-tests.json` and `/workspace/scratch/ccc213fb78bf/autonomous-paper-independent-pytest.log`. The JSON records the command, environment overrides, clean source pins, elapsed wall time, log digest, and SHA-256 for all six coordinator source files and both test files. Pytest reported 12.21 seconds; process wall time was 12.419 seconds. This reviewer did not rerun or claim the author's Ruff, complexity, CLI or full-suite results.

## Finding 1 — frozen-market path check did not bind consumed bytes

**Confirmed initially; fixed and independently reverified.** The original `frozen_market` hashed an artifact path and then opened that path separately through MarketDB. An independent A-to-B-to-A witness created valid native snapshot A with 360 book rows and valid snapshot B with zero book rows. It replaced A with B immediately after the digest function returned A's hash. The reader consumed zero rows under A's retained source identity. Restoring A afterward left the retained digest valid.

The original witness's declared snapshot SHA-256 was `442003468d47723b4090de5662090281bd8b7e09b49c262131f3e95829ce3f1c`. Both images were valid native SQLite files. This established why matching path hashes before and after the operation did not identify the bytes consumed in between.

Correction `16b2ec502b1a1004ee91585d11dda626a01d58a8` captures bounded bytes with `read_pinned`, verifies their digest and declared length, and passes those bytes to a private in-memory SQLite instance through `deserialize`. The native MarketDB query API operates on that instance, with `PRAGMA query_only=ON`; no second artifact-path read supplies replay data.

The inspected and passing regression `test_frozen_market_consumes_exact_verified_bytes_during_path_replacement` replaces A with valid B after capture. It proves the path contains B while the reader still sees A's 360 rows, proves a DELETE is refused as read-only, restores A, and checks its final digest. The final focused run includes this regression. The fix binds computation to verified bytes rather than relying on a final path recheck.

## Finding 2 — native rule vintages could be selected before their true UTC time

**Confirmed initially; fixed and independently reverified.** Native preflight and DataPortal temporal selection rely on lexicographic SQLite timestamp text. Initially the coordinator accepted supplied archive timestamps without requiring native canonical UTC representation.

An independent witness used BTCUSDT instrument specs with a boundary stored as `2026-10-29T09:10:00-00:10`, representing 09:20 UTC. The prior spec ended at that boundary, and a successor began there with `minNotional=123`. `market_preflight` returned no refusal reason. At a 09:15 UTC decision, native `metadata_at` and `spec_at` selected the successor, reporting parsed `valid_from=09:20 UTC` and minimum notional 123. A future rule became usable five minutes early despite successful preflight.

Correction `e0970aea6cdd8c5ca1ee12468a495da75b61495c` validates all requested instrument-spec `valid_from`/`valid_to` values, requested quote availability and available clock columns, and rule-event timestamps before temporal window/as-of selection. Non-null values must equal the existing native `iso(instant(value))` representation, including fixed microsecond width and UTC `Z`. The scan is bounded at 2,000,000 non-null clock values. On schema 8, recorded receipt cannot follow availability, and a proven event must be present and cannot follow availability; invalid clock-status values are refused.

The three passing `test_noncanonical_native_clock_cannot_select_future_inputs_before_registration` variants cover the original future-spec witness, quote availability and rule-event ordering. The spec case first demonstrates native future selection, then proves coordinator refusal before any ExperimentRegistry event is registered. Two additional passing variants refuse receipt and proven-event times later than availability. Unknown event clocks remain unknown. The native writer already emits the required representation; this validates supplied archives without claiming the collector normally writes adversarial offset strings.

Two exploratory offset-book witnesses in the initial review failed closed through existing native chronology checks. They were not successful data-leakage demonstrations. The confirmed temporal defect was the specification-vintage witness above.

## Other substantive checks

| Area | Reviewed behavior and observed evidence |
| --- | --- |
| Native freeze | SQLite backup runs from a read transaction and includes committed WAL data. The copy is checked, closed into self-contained DELETE journal mode, bounded, hashed and published at its content address. The WAL/source-change regression observes 180 rows per requested symbol after deletion from the original source. |
| Frozen retry | Registration binds request, source location, source object/snapshot, store, strategy/hypothesis mapping and code/runtime identity. Unfinished replay uses the frozen source and requires registered engine identity. Completed retry returns the committed result; deletion of the original source does not refresh input. Changed request identity or changed frozen bytes is refused. |
| Uncertain result commit | Terminal lookup and publication use an immediate transaction. The lost-acknowledgement test performs the real SQLite commit and then raises. Failure handling re-reads terminal state before recording failure. Retry does not rerun strategy, and the registry contains exactly REGISTRATION and RESULT. |
| Interrupted computation | An interruption after native immutable run saving leaves an explicit failed attempt. Retry recomputes from the same frozen inputs after source deletion, publishes one terminal result and retains one content-addressed native run. This is safe restart of isolated research computation. |
| Concurrent entry | Existing cross-process journal_lock surrounds registration and result handling; the default wait is bounded at 15 seconds. Source inspection supports serialization. This reviewer did not add or claim a coordinator-specific multiprocess contention test. |
| Hypothesis census | Every accepted account/symbol pair receives a native strategy hypothesis and account/venue/quote wrapper, including no-trade scopes. The four-pair venue/currency test checks the exact set. Native identities can intentionally be shared between accounts; the wrapper preserves experiment association. |
| Treasury reserve | Exact declared quanta partition cash into all horizon liabilities, minimum buffer and investable cash before native allocation. The tested 1,000 / 200 / 100 example allocates 700. Underfunded/past-due obligations, unavailable access and insufficient access horizon prevent investment. Conditional receipts and nonempty opening holdings are refused. |
| Conservation | A separate Fraction calculation replays native postings, rejects negative intermediate asset balances, checks every ending asset balance and verifies opening quote cash minus modeled liabilities plus trading quote postings equals combined closing quote cash. Hostile Decimal context preserves account output. |
| Scope isolation | Native instruments must be stored as spot in the requested venue and quote currency. Each account receives only its own investable cash. A Wallex/USDT shortfall is not financed by the separately replayed Nobitex/TMN account. No implicit FX conversion, transfer or shared cash account is introduced. |
| Temporal replay | The suite includes unchanged earlier targets/postings when only post-cutoff prices change. Canonical-clock admission closes the reproduced native specification ordering defect. These checks do not authenticate historical source assertions or prove unrecorded real-world receipt times. |

ResearchLedger and ExperimentRegistry registration use separate SQLite transactions. A failed experiment registration can leave a registered but unexecuted native hypothesis; no executed outcome is thereby omitted. The complete census claim here is the explicit request's account/symbol mapping, not all prior human trials, all campaigns, or a prospective multiple-testing denominator. General workbench campaign counters were not certified.

## Final report limits checked against implementation

The final worker report preserves the material limitations:

- This is bounded historical PAPER research starting from declared cash. It does not update a financial account, submit an exchange order, pay a liability, create an enforceable financial reservation, authenticate the owner, or grant funded authority. `store="live"` selects a research namespace.
- Native portfolio Decimal booked notionals may have finer fractions than treasury currency quanta. `NATIVE_DECIMAL_BOOKED_NOTIONAL_NOT_FINANCIAL_QUANTA` is explicit. This is not the earlier canonical FinancialStore/WorkflowOMS journal.
- Accounts have independent modeled tape capacity. `INDEPENDENT_REPLAY_SCENARIOS_NOT_SHARED_MARKET_CAPACITY` is explicit; summing their fills does not prove jointly executable venue capacity.
- Liability payments are modeled analytical outcomes. The reserve holds all declared obligations and the buffer for the replay, without cross-account financing or hypothetical receipt spending.
- The entry point is not persistent working-account continuation, a recurring production decision/recovery service, multi-strategy arbitration, general derivative margin, transfer/FX orchestration, or support for nonempty opening portfolios.
- Adapted synthetic quotes, unknown event/receipt clocks, additional native participation limits and source-price freshness remain explicit. The example uses invented OHLCV, a dated retained study and declared costs; it does not establish current fee entitlement, observed L2 or prospective efficacy.
- Actual user dataset discovery/coverage, authentic current venue/account terms, host qualification, prospective evidence, operational adoption and live authority remain factual or operational gates. The already selected owner use case and permission to use ordinary research providers/local adaptation are not relabeled as missing choices.

The example receipt and numerical narrative were inspected for consistent scope; this reviewer did not independently rerun its CLI example. Root owns that execution evidence. Full default/native/hosted results remain separate receipts. No implementation source was edited by this reviewer during the coordinator review.

