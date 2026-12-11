# Recurring canonical PAPER controller

## Delivered contract

The new controller reads successive immutable local producer envelopes and continues one existing canonical PAPER account. Source acquisition preserves producer, observation, availability and decision clocks; it never replaces old clocks with a current timestamp. Native evidence resolution still checks source references and permitted uses at actual consumption. Local permission declarations are retained as declarations, not authenticated rights.

Public Python interfaces:

```python
from gym.services.paper_controller import run_paper_controller, read_paper_controller
from gym.services.paper_controller_inputs import publish_controller_input

receipt = publish_controller_input(inbox_root, envelope)
outcome = await run_paper_controller(
    account_root, plan, inbox_root=inbox_root, evidence_root=evidence_root,
    delivery_root=delivery_root, store="demo",
)
status = read_paper_controller(account_root, plan["controller_id"], store="demo")
```

The account must already exist. The controller does not initialize or recapitalize it. Each source file is `<sequence:06d>-<sha256>.json` with canonical ASCII JSON and a maximum of 256 KiB. `publish_controller_input` validates and durably publishes that immutable file. Ambiguous sequences, link/reparse paths, changing reads, bad hashes, duplicate JSON keys, malformed contracts and unexpected account scope are rejected.

The plan uses schema `tradinggym-paper-controller/1` and explicit `controller_id`, `producer_id`, `owner_id`, `mandate_id`, `account_id`, `execution_policy`, `max_cycles`, `max_new_cycles`, `wall_seconds`, `worker_seconds`, `poll_seconds`, `source_max_age_seconds` and `rolling`. The rolling object declares `window_seconds`, `max_notional_quote` and `max_decisions`. Limits are exact quote-decimal strings, not binary floats. A controller plan and its source/evidence/delivery paths are immutable under its ID.

The input uses schema `tradinggym-paper-controller-input/1` with `producer_id`, `sequence`, `produced_at`, `rights`, `decision` and `signals`. Rights contain an explicit basis identifier, the exact four required uses RESEARCH_READ/DERIVE/STORE/DISPLAY and expiry. `decision` is the existing persistent PAPER decision contract without `request_id` and `expected_account_revision`; the controller owns both. `signals` is empty for policy targets or contains one declared signal per proposed instrument in entry/exit mode. Each signal has `signal_id`, `instrument_id`, `action` and `available_at`.

## Capital and rolling limits

Each cycle reads the verified current account and its native history, then freezes a request against that exact expected revision. A separate manual decision or treasury operation between the read and admission makes the expected revision stale. Native account locking and promotion remain authoritative; there is no second cash ledger.

Rolling accounting includes **all canonical account decisions**, including manual decisions and allocation-bridge decisions. It reads actual immutable publication clocks, excludes the left window boundary and includes the right boundary. It sums each native filled principal exactly once in integer quote quanta, across BUY/SELL and partial/late fills. Fees are excluded from this principal-notional policy and still charged by the native cash/lease/OMS contract. NO_ACTION and ABSTAIN count against the decision-frequency limit.

The native decision's notional cap is the smaller of its declared cap and remaining rolling principal budget, less one quote quantum per quoted market for conservative cumulative principal-rounding headroom. It cannot reset prior spend. If either budget is exhausted, the cycle receives BLOCKED_ROLLING_BUDGET without a financial revision. A new producer envelope is needed for a later decision. Native 128-account-revision capacity remains unchanged.

## Declared strategy continuity

`DECLARED_POLICY_TARGETS_V1` retains native policy-allocation semantics. `DECLARED_ENTRY_EXIT_V1` requires an explicit positive target on ENTRY and zero target on EXIT. ENTRY only admits a flat instrument; HOLD and repeated ENTRY preserve an existing position. Native risk, fees, cash, treasury protection and capacity still decide executable effects.

A signal binds its original action, instrument, availability and supporting proposal. Reusing an ID for different signal/proposal inputs is refused. After a signal causes native fills, its ID cannot cause a second action in that controller, including an old ENTRY replayed after a later EXIT. This is declared signal processing, not evidence that the underlying strategy is useful or qualified. Source and signal age limits are checked at actual consumption.

## Recovery and supervision

The native experiment journal stores PLAN, CYCLE, PREPARED, RESULT and invocation records in family PAPER_ACCOUNT_CONTROLLER_V1. Acquired source, engine identity, frozen native request, expected account state, budget and signal trace are retained before execution. Exact cycle execution is serialized. Completed native effects are recovered even if the controller receipt was lost; fresh sources and changed runtime are not consulted to invent another trial. An unfinished cycle refuses a different source/runtime identity.

The existing ProcessOwner protects the account workload. The existing bounded research-process isolation executes internal-paper-controller-cycle and returns a small receipt; the action is not added to HTTP HEAVY_ACTIONS. Cancellation awaits worker cleanup and marks the outcome uncertain until native receipts are reconciled. A committed result survives report-delivery failure. Existing immutable deliveries are verified before new inputs are acquired, and a corrupt delivery is never overwritten.

Exit codes: 0 all planned cycles handled, 4 finite wall/acquisition budget paused, 2 run failure, 3 delivery/receipt failure, 130 stopped. A handled source refusal or exhausted rolling budget is explicit in the cycle state; exit 0 does not imply trades or profit. Invocation limits are finite: total cycles 1–127; new cycles per invocation 1–16; wall time 1–3600 seconds; worker time 1–600 seconds; polling 1–60 seconds; at most 1024 invocations per controller. Source verification, durable cleanup and receipt reads can extend elapsed time beyond the worker/poll deadline. No installed daemon or funded/external trading is created.

## Verification

The focused suite passed 41 tests covering strict contracts and parser failures, original-clock source aging, one real isolated child using genuinely current synthetic source receipts, two fresh cycles preserving canonical capital, actual principal budget arithmetic, manual-operation history, expected-revision races, exact native-commit/controller-receipt recovery, lost acknowledgments, delivery corruption, process ownership, child cancellation, concurrency, changed runtime and consumed signal replay. Counts overlap existing research-process coverage and are not an independent profitability or live venue test.

The first recovery test run exposed an invocation identity collision when multiple starts had the same clock. Invocation sequence numbers now distinguish immutable attempts, and the same tests pass. A new signal-replay test initially asserted against all balanced-ledger postings rather than ASSET_AVAILABLE inventory; the corrected oracle checks available inventory and FIFO open quantities, while leaving execution behavior unchanged.

Incremental commits: 9bf1d5a (input contracts), bfcaf44 (native cycle and budget), be27197 (supervision). The current-treasury dependency 2139854 is separately inherited and does not belong to this track's implementation inventory. The signal-replay refinement and this report follow in the next commit. Full combined validation belongs to the coordinator after integration.

## Remaining factual and producer boundaries

The current inbox source is implemented and requires a producer to publish new explicit records. It does not itself fetch a network provider or generate strategy decisions from MarketDB. A native local-market/strategy producer adapter is the next separate integration slice. Actual user Windows market data is not mounted here. Synthetic integration examples do not establish authentic fees, current source rights, queue/venue behavior, strategy efficacy, installed-host reliability or funded authority. External unresolved orders remain under their existing qualification boundary; this controller continues the canonical bounded PAPER simulator.
