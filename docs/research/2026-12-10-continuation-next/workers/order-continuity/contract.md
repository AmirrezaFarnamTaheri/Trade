# Canonical PAPER order continuity

Implementation scope: explicit local PAPER orders in the existing USDT account,
using the native planner, risk policy, capital leases, `WorkflowOMS`, FIFO lots,
and `FinancialStore`. No external venue transport or authenticated venue evidence
is claimed.

Public API:

```python
from gym.services.paper_order_actions import apply_paper_order_action

apply_paper_order_action(root, request, evidence_root=evidence_root, store="demo")
```

`evidence_root` is required for a new `ADMIT`; continuation observations use their
explicit immutable PAPER declaration. Exact historical retries preserve their
original bindings and receipt.

Schema `tradinggym-paper-order-action/1` requires `request_id`, `owner_id`,
`mandate_id`, `account_id`, `expected_account_revision`, `as_of`, `expires_at`,
`max_observation_age_seconds`, `evidence`, and `operation`. Evidence has
`basis: DECLARED_PAPER_SCENARIO`, `observation_id`, `observed_at`, `known_at`, and
`source_ref`. Original observation/knowledge clocks are retained; actual native
consumption is recorded separately. New decisions cannot predate predecessor
publication, consumption, decision cutoff or financial journal time.

| Operation | Exact operation fields after `type` | Effect |
|---|---|---|
| ADMIT | `decision`, `replaces_order_id`, `lease_seconds`, `max_fill_events` | One native declared target proposal; reserve capital and retain a pending SUBMITTING order |
| OBSERVE | `order_id`, `event`, `quantity_quanta` | Native working, unknown, cancellation and terminal lifecycle; quantity only for TERMINAL |
| FILL | `order_id`, `quantity_quanta` | Exact partial fill at the pinned admitted limit; cumulative principal rounding and per-fill fee ceiling |
| SETTLE | `order_id`, `filled_quanta`, `residual_holds` | Match terminal total, fills and explicit residual holds; release only the native remainder |
| VOID_UNSENT | `order_id` | Release an order only when the native lifecycle proves it unsent |

`decision` is the existing strict persistent decision request. Its request ID,
expected revision, account mandate, as-of and expiry must exactly match the
outer operation. It contains one proposal and `FULL_FILL_AT_SUPPLIED_BOOK` as
the pinned price/fee model; this API stops after native admission instead of
running that model to completion. The lease lasts 1–86400 seconds and at most
1–32 fill events are declared at admission, reserving their fee-rounding padding.

Cancellation acknowledgment does not release capital. A replacement is a fresh
ADMIT referencing an existing CLOSED, SETTLED order in the same instrument and
side. Current capital, quotes, evidence, treasury access and risk are assessed
again. Ordinary persistent decisions keep refusing unresolved orders.

Each accepted operation creates one new canonical account revision. Native
observations that cannot be translated safely retain their immutable quarantine
and freeze further admissions; this slice does not add a reconciliation signer
or change the native protected signed-resolution mechanisms. Pending order IDs,
native cancellation/settlement state, residual holds and reconciliation breaks
are exposed through the public account read in `order_continuity` and
`pending_order_ids`.

Rolling controller accounting will count one admitted decision for ADMIT and
charge only newly committed fill principal at that fill revision's actual
publication. Cancellation, settlement and historical cumulative fills must not
create or duplicate turnover. Outstanding reservations remain blocked capital.

## Lifecycle details

OBSERVE accepts `WORKING`, `DELIVERY_UNKNOWN`, `NOT_SENT`, `BEGIN_SEND`,
`BEGIN_CANCEL`, `CANCEL_NOT_SENT`, `CANCEL_UNKNOWN`, `CANCEL_ACK`, `TERMINAL`,
and `REJECTED`. Native lifecycle rules control which successor is safe. Unknown
delivery cannot be treated as definitely unsent. A known NOT_SENT allows only
the native bounded resend, within the original decision/evidence freshness and
actual capital-lease expiry. Cancellation and observed fills may drain an
existing order while treasury access is frozen. A new admission or resend may
not.

An ordinary successful sequence is ADMIT → WORKING → FILL → BEGIN_CANCEL →
CANCEL_ACK → TERMINAL → SETTLE. Terminal reporting may precede the last known
fill; any late fills must fit its exact declared total before settlement. The
service does not fabricate a terminal or balance acknowledgment from a cancel
ACK. SETTLE's residual map names only positive native held quanta; zero amounts
are omitted. Native fill receipts are hashed independently from the caller's
declared PAPER balance acknowledgment, and both are required by the native
settlement event.

Fills are explicitly modeled at the original admitted limit. Different
execution prices or fee denominations require a later versioned contract. A
partial fill whose quote amount cannot be represented as a positive native
quote quantum is not recorded as a free fill. Native fee rounding retains
expenses after cancellation; a zero-fill rejection and settlement returns the
original held principal without inventing trading fees. SELL proceeds stay in
native clearing until verified settlement and FIFO basis is reduced by the
actual filled base quantity.

The immutable admission contract stores the original maximum fill count. Its
fee reserve includes the native per-fill rounding allowance; later observations
cannot enlarge that count. At most 128 canonical account revisions remain the
shared account bound. An accepted pending action must leave enough revisions
for terminal/fill/settlement closure, and a fresh ADMIT also leaves room for at
least one fill. Optional observations are refused before registration when
they would consume this closing capacity.

`ORDER_OBSERVATION_QUARANTINED` retains a syntactically valid but economically
inconsistent observation, its native evidence and its blocking reconciliation
break. The new snapshot format `SQLITE3_WITH_RECONCILIATION_V1` explicitly binds
the verified break count. Existing `SQLITE3` snapshots retain their original
zero-break rule. A quarantine does not mint assets, release order holds or add
principal to the rolling budget. Protected signed reconciliation remains
unchanged and is not exposed through a per-request trust key here.

Each new action freezes the complete current treasury state, original account
scope, predecessor head/revision, observation identity, consumed time, source
inputs and implementation manifest. Exact retries return the original historical
receipt. A registered but unfinished action must recover under its original
implementation and frozen inputs; a completed receipt can be read after source
expiry without rerunning the engine. A new request cannot reuse a previously
consumed observation ID. Concurrent identical requests converge on one revision;
concurrent different requests cannot both consume the same expected revision.

Admission contexts retain all eight native planned clocks. Their execution,
holding and settlement intervals are explicitly declared service windows, with
actual completion requiring later observations. They do not reuse the previous
automatic two-second settlement assumption or promise a venue completion time.
