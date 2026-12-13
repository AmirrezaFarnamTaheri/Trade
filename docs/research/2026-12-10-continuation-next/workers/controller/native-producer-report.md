# Native source production and recurring canonical PAPER control

## Delivered runtime

The recurring controller now has an implemented local native-market producer and a single bounded invocation that runs producer and controller workers under the existing account process owner. It does not need an external program to construct target envelopes between cycles.

The producer reads an explicitly permitted local Wallex or Nobitex MarketDB archive, freezes a bounded SQLite snapshot, derives native closed bars, evaluates an explicitly selected native EMA trend or SMA crossover strategy, publishes derived evidence through the native research journal, and writes a source-bound immutable controller input. The controller applies its declared entry/exit policy and the canonical persistent PAPER decision API against the same account. Existing holdings, treasury reserves, orders, liabilities and financial history are retained.

No provider credentials, external orders, funded authority, installed service, current venue fee claim, source authentication or strategy efficacy claim is introduced. Actual user Windows market files were not mounted. The real-worker demonstrations create new explicitly synthetic archives and native evidence receipts; they never edit an old observation's timestamp to make it current.

### Public APIs

```python
from gym.services.paper_market_producer import (
    produce_paper_controller_input,
    read_paper_market_producer,
)
from gym.services.paper_native_controller import run_native_paper_controller

produced = produce_paper_controller_input(
    account_root, producer_request,
    market_root=market_root, evidence_root=evidence_root,
    inbox_root=inbox_root, store="demo",
)

outcome = await run_native_paper_controller(
    account_root, controller_plan, producer_request,
    market_root=market_root, evidence_root=evidence_root,
    inbox_root=inbox_root, delivery_root=delivery_root,
    max_source_attempts=16, store="demo",
)

history = read_paper_market_producer(account_root, producer_id, store="demo")
```

The native runner accepts existing controller `/1` controls plus an explicit producer seed. It stores a new immutable controller plan `/2` containing `native_producer` and `max_source_attempts`; the market path is part of the immutable plan path binding. The separately versioned controller **input** `/2` carries its producer record, original account revision/state, frozen market hash and original closed-bar clock. Existing plan `/1`, input `/1`, and their exact historical retries remain readable.

The producer request schema is `tradinggym-paper-market-producer/1`. It requires an expected account state and revision, producer/request/sequence identities, venue and supported symbols, native strategy and parameters, fixed bar resolution and lookback, original-bar and collector-publication age limits, explicit clock policy, source-use declaration and expiry, native mandate, purpose, horizon, declared target weight, explicit fee and simulation model. The first seed must be sequence one and match the controller's owner, mandate, account and producer. Later requests derive a stable operation ID from the immutable controller plan and sequence, and bind the actual canonical account state before computation.

## Source and chronology contracts

- Raw instrument metadata must match the declared venue, symbol, base, quote and `SPOT` kind. A constructor's inferred instrument type cannot override a missing or conflicting stored row.
- Original quote/event/receipt clocks are validated before SQL ordering. Collector publication must use canonical UTC representation and be nonfuture and fresh. A proven event clock is required when the selected policy says so; the alternative explicitly labels the stored availability clock as a proxy.
- Native `Consolidator` bars must be closed, contiguous and available at the collector watermark. The forming bar is excluded. Each strategy snapshot uses a strictly earlier qualified quote.
- Computation and native evidence receipt times are new timestamps for new computation. The original bar end/availability, collector cut and execution quote clocks are retained separately. A new computation receipt cannot renew an old bar.
- Repeating the same closed bar cannot mint a new producer request. The integrated worker returns `WAITING_FOR_NEW_SOURCE`; source attempts remain bounded.
- The selected base strategies recompute a fixed declared warmup window using the actual current holding state. No hypothetical warmup fills are invented, and unsupported strategy wrappers are rejected.
- Every available canonical noncash holding must have a supported current quote. Pending native operations, unsettled orders and reconciliation breaks prevent new derivation.

The bounded source scope is one or two BTC/ETH spot instruments quoted in USDT. A snapshot is limited to 512 MiB, each selected quote window to 20,000 receipts, clock validation to 2,000,000 values, and warmup to at most 1,000 bars and 31 days. Venue terms are retained and raw spot scope is verified. Execution uses the canonical PAPER simulator's precision and fill rules; retaining venue metadata does not certify exchange-order compliance. Fee inputs are explicit declarations, not authenticated account tiers.

## Immutable production, publication and consumption

The native experiment family `PAPER_MARKET_PRODUCER_V1` contains `PRODUCER_REQUEST` and `PRODUCER_RESULT` records. A request binds the original account state, source snapshot, derived report, runtime identity, path identities and configuration. Producer identity cannot change its source, strategy, mandate or controls between sequences. An unfinished request must be resumed before a later identity is admitted.

Publication verifies the complete constructed envelope against that frozen request and derivation, including native observation IDs, action, original account state/revision, source hash, bar clock and maximum age. Correctly hashing an altered envelope does not make it valid. The result must also retain the producer/account/store/parent scope of its registration.

Before publication, the service fully verifies the account and frozen source. Within the final `BEGIN IMMEDIATE` transaction it checks the current canonical head and pending operations using that same registry connection, checks original source clocks again, appends the result, validates the response, and commits. It never acquires the native account file lock while holding the SQLite writer lock. This preserves the established native writer lock order and closes account-publication races.

Controller admission verifies the immutable producer result and source bytes, then checks that its canonical account state and revision still match. The integrated controller also verifies its seed configuration and deterministic producer operation identity. It cannot silently retarget an earlier signal against newly changed capital.

The controller's `PREPARED` record freezes the native operation and rolling budget. If native registration has not occurred, a retry rechecks source age, permission, producer state and original frozen bytes. Once native registration exists, historical recovery uses that exact operation. A committed native effect can recover its missing controller receipt without repeating a trade or reacquiring a source after expiry.

## Recovery and status

Completed producer output can be redelivered after the original mutable market or evidence directory has been retired. Exact saved recovery checks retained immutable semantics and path identity; it does not read current source data or renew any clock. First acquisition still checks the entire source directory path for links and reparse points. Inbox publication verifies existing bytes and never overwrites a conflicting immutable sequence.

`read_paper_market_producer` reports `PENDING_PUBLICATION` or `PUBLISHED`. It explicitly labels publication scope as `IMMUTABLE_JOURNAL_RESULT`, sets `delivery_inspected` to false, and reports delivery availability as `NOT_INSPECTED`. A published journal record is not a claim that the current inbox still exists or is usable.

The native loop first recovers controller/native work, then recovers missing source publication or delivery, and only then considers another source. It uses the existing `ProcessOwner`, heartbeat, isolated research worker, bounded output and cancellation cleanup. Source and financial uncertainty are separate fields: `producer_may_have_published` and `worker_may_have_committed`.

| Outcome | Meaning | Exit |
|---|---|---:|
| `COMPLETED` | Every declared controller cycle has a verified durable result | 0 |
| `PAUSED_SOURCE_ATTEMPT_BUDGET` | No more source workers may start in this invocation | 4 |
| `PAUSED_CYCLE_BUDGET` | Invocation's new-cycle allowance is exhausted | 4 |
| `PAUSED_TIME_BUDGET` | Invocation's elapsed budget is exhausted | 4 |
| `BLOCKED_NATIVE_RECOVERY` | Canonical operations, orders or reconciliation require recovery first | 4 |
| `PRODUCER_FAILED` | Source worker failed; retained source state must be inspected or resumed | 2 |
| `RUN_FAILED` | Controller/native worker failed; exact durable state remains authoritative | 2 |
| `DELIVERY_FAILED` / `RECEIPT_RECORDING_FAILED` | Delivery or final invocation receipt failed; financial effects are not rolled back | 3 |
| `STOPPED` | Cancellation waits for worker exit and retains uncertainty | 130 |

At this checkpoint the original account's 128-revision ceiling remains explicit. The native runner has at most 127 total cycles, 16 new cycles per invocation, 128 source attempts per invocation, a 3,600-second wall budget and 600-second worker ceiling. A separate durable-history migration task is now required; this report does not call a higher cap a storage solution.

## Verification checkpoint

Author runtime source is `04019f2`, verified with treasury order correction `21b49f4` applied locally as `99397c7`. The complete owned test selection passed **89 tests in 136.28 seconds**:

```text
tests/test_paper_controller_contracts.py
tests/test_paper_controller_policy.py
tests/test_paper_controller.py
tests/test_paper_controller_result_integrity.py
tests/test_paper_market_producer_source.py
tests/test_paper_market_producer.py
tests/test_paper_market_producer_recovery.py
tests/test_paper_native_controller.py
tests/test_research_process.py
```

This includes actual isolated producer and controller workers, native BUY followed by new-bar EXIT on the same account, original-clock staleness, changed capital, native receipt recovery, source publication/delivery failure, producer cancellation, unchanged-bar waiting, source-attempt bounds and unresolved canonical work before acquisition. Ruff passed for the changed source/tests and the complexity ratchet reported zero functions above 20 and zero problems.

Independent producer review retained baseline failures and reran **19 unchanged source, integration, recovery and correction-boundary witnesses**, all passing after `0a31caa` (review receipt `e1a15e1`). Independent controller/workspace review passed **13 cases**, including the original readback assertions and a normal native completion, after `dccc830` (review receipt `1bc534c`). The new integrated-loop review was assigned separately to the treasury author and was pending when this checkpoint was written.

The shared controller readers now reject foreign child scope, missing native identity fields, wrong native request/revision/status, a borrowed legitimate decision, mismatched PREPARED operation, altered signal consumption and terminal no-effect receipts that hide a registered native operation. Historical result reads verify native financial ancestry and exact canonical fill-derived signal consumption.

## Commit handoff

Own implementation commits: `f9e3756`, `a708fa2`, `b016736`, `dccc830`, `ef813e7`, `0a31caa`, `04019f2`. Earlier controller source-expiry correction: `57658ce`. Treasury dependency aliases in this worktree (`04f5ae9`, `e44bcba`, `8d6cc2d`, `99397c7`) correspond to author commits `561ce6d`, `cd0670f`, `7d8e666`, `21b49f4` and must not be duplicated during integration.
