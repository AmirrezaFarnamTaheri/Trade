# Treasury reserves and autonomous allocation bridge

## Completed finite contract

Commits `ad117bf`, `4b3edc7` and `9502eed` extend the persistent canonical PAPER account with a named treasury reserve and an explicit source-bound allocation bridge. A verified native autonomous result contributes selected policy weights and provenance. Fresh paper evidence and supplied books, the current canonical account revision, independent risk admission, capital leases and the existing WorkflowOMS determine any new paper financial effects.

The mapping is deliberately explicit: `POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS`. A READY policy target can precede the native strategy's first entry intent. Selecting it is a new allocation-policy choice by the controller. It does not replay a historical strategy order or establish continuity with that strategy's entry/exit signals. Native hypothetical balances, cash amounts, fills, liability-payment projections and return estimates are never inserted as canonical account facts.

The scope remains BTC/USDT and ETH/USDT spot, USDT at six decimal places and base assets at eight, at the financial `paper` venue. Supported native source labels are `wallex` and `nobitex`. Those labels and their declared mapping grant no account access, source entitlement, custody or live order authority.

## Canonical treasury reservation

Initialization accepts an optional field of the following shape:

```json
{
  "treasury": {
    "minimum_buffer": "100",
    "liabilities": [
      {
        "liability_id": "due-1",
        "amount": "200",
        "due_at": "2026-11-30T00:15:00Z",
        "priority": 0,
        "evidence_ref": "declared:due-1"
      }
    ]
  }
}
```

Cash must cover the entire minimum buffer plus every liability. Amounts must be whole USDT quanta; liability IDs must be unique; due times must be timezone aware; at most 32 liabilities are accepted. Existing noncash holdings cannot silently fund the reserve. The initialization uses native opening-equity postings and a native admission transaction to move quote cash from `ASSET_AVAILABLE` to `RESERVATION_HOLD`, under the exact account scope and sub-key `paper-treasury-reserve`.

The immutable opening declaration binds the entire treasury contract. Readback recomputes the protected amount and checks the exact canonical hold. Continuation allows this hold while rejecting unmodeled outstanding holds or commitments. BUY, SELL, partial and late fills, abstention, failed private attempts, identical retries and later initialization retries must preserve the amount. Changing the declaration under the same initialized account is rejected. There is no reserve-release, reserve-resize or liability-payment operation in this slice. Past-due liabilities remain protected; the report explicitly says `treasury_payments_executed=false`.

Protected quote remains part of full NAV and attribution. Portfolio target weights apply to **investable equity**, comprising available quote cash plus the marked value of existing risk-asset holdings. They exclude protected quote. For example, 1,000 USDT cash with a 300-USDT reserve and no positions gives 700 USDT of investable equity; a 40% weight implies 280 USDT of marked exposure before fees and exact quantity rounding. The native capital arbiter and reservation mechanics independently prevent spending the protected balance.

## Bridge API and exact request

```python
from gym.services.autonomous_paper_bridge import autonomous_paper_account_bridge

state = autonomous_paper_account_bridge(
    account_root,
    request,
    autonomous_root=autonomous_root,
    evidence_root=evidence_root,
    store="demo",
)
```

The schema is `tradinggym-autonomous-paper-account-bridge/1`. It takes the existing persistent request fields `request_id`, `environment`, `simulation`, `as_of`, `expires_at`, `mandate`, `markets` and `expected_account_revision`. It replaces caller-written `proposals` with the following three fields:

| Field | Required content |
| --- | --- |
| `source` | Exact registration ID, result ID, report SHA-256, native account and venue, selected `target_at`, and explicit `max_target_age_seconds` from 1 second to 31 days. |
| `mapping` | Matching native `source_venue_id`, financial `target_venue_id="paper"`, `execution_policy="FRESH_BOOK_QUOTE_FEE_BUY_CEIL_SELL_FLOOR"`, and `target_semantics="POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS"`. |
| `proposal` | Explicit purpose, bounded horizon, priority and a native evidence-reference mapping for each selected target symbol. The symbols must match the selected weights exactly. |

The retained [complete bridge request](bridge-example/bridge-request.json) includes every field, actual source identities, clocks, current-book declarations, evidence references, risk limits and expected revision. It is an expired historical execution receipt, not a new executable decision. [The example script](bridge-example/run.py) regenerates separate fresh synthetic evidence and books and a fresh account for demonstration; it never changes the historical source target's clock.

The source and new mandate must match owner ID, mandate ID and account ID. The source quote currency/exponent and symbol scope must be supported. The source account must have been available for trading and not treasury blocked, and its documentary access declaration must not have expired. The initialized canonical account must contain an explicit treasury declaration matching the normalized source buffer and every complete liability record. Matching only the reserve total is insufficient; replacing one liability with another or changing its evidence reference is rejected.

The canonical account's latest revision supplies balances and holdings. The source's historical cash amount is only provenance. The bridge cannot initialize an account, reset cash or disregard a stale expected revision. The result uses the normal persistent `ACCOUNT_STATE` contract, preserving its predecessor identity and full canonical history.

## Provenance and chronology

The bridge reads an existing regular native autonomous research journal and verifies the selected registration and result records. It checks family, type, store, digest, parent linkage, request/source digest and report digest, and uses the native result reader to verify the captured frozen market artifact. It selects exactly one source account and one READY target at the requested cutoff. Unavailable, ambiguous, changed or corrupted sources are refused before changing the canonical account.

The chronological relation must be:

```
source window start <= target cutoff <= source window end
source window end <= registration recorded_at <= result recorded_at <= decision as_of
```

The selected target retains its original timestamp, weights and exact hash. The explicit maximum age is checked against the new decision cutoff and again at actual native consumption for a new registration. Fresh current-book observations and native evidence keep their own source/receipt clocks and existing expiry/permission checks. Historical quotes are not restamped as current quotes. A later source publication cannot authorize an earlier canonical decision.

The persistent registration stores the selected registration/result/report/request/source/snapshot identities, exact target and target hash, source strategy/configuration, source publication time, target-age/access policy, treasury contract, declared mapping and the bridge request hash. `native_fills_imported` and `native_balances_imported` are both false. The saved report exposes this context under `automation_source` and reports `proposal_basis="AUTONOMOUS_POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS"`.

## Recovery and accounting

The bridge delegates all financial effects to the existing persistent account protocol. It does not introduce a second ledger, balance engine or booking path. Only a completed private paper round can be promoted. Old authoritative state survives a precommit failure; a durable postcommit result survives lost acknowledgement; exact retries do not double-book. New requests with stale revisions fail without appending new financial state. Historical retry returns the exact earlier receipt without reverting the latest account.

Registered inputs are frozen. An unfinished retry is historical replay of its original decision, not a fresh decision at the retry clock. It requires the registered runtime identity and cannot run before the original native receipt cutoff. Completed historical receipts remain retrievable after clock rollback. The native frozen autonomous artifact remains required for bridge-source verification; removal of the original mutable market store or original evidence store does not authorize substituting new input data.

BUY principal uses cumulative ceiling rounding; SELL principal uses cumulative floor rounding. Fees are separately ceiling rounded per fill in USDT. SELL reserves/releases the base asset and disposes of FIFO thesis-lot basis exactly. Fully reserving cash still permits selling owned inventory when independent risk approves it. Settled sale proceeds become available for a later decision while the protected reserve remains unchanged. This finite protocol still refuses unresolved external commitments and does not claim external order saga recovery.

## Actual-clock synthetic execution

The retained example ran under runtime source `9502eed0e1cf64f72e6dc62a512029379c2e6f5f`, with actual native receipt clocks and no clock monkeypatching. Its historical native result is `674b4fab9e6e72bc43c89a07f91847e99335eba0556b6a0f3d8196ef9dbe0def`. The selected target remained at **2026-11-30 00:31 UTC**, with 40% BTC and 40% ETH weights. The new synthetic scenario ran **2026-12-10 03:40:09 Asia/Tehran** and explicitly chose a 31-day target-age bound. That long allowance is a declared research-example policy, not a recommendation for trading freshness.

| Quantity | Observed value |
| --- | --- |
| Source historical opening cash | 1,000 USDT; not copied |
| New canonical declared opening | 1,500 USDT plus 0.5 BTC, with 40-USDT cost basis |
| Protected canonical reserve | 300 USDT throughout |
| Newly declared synthetic books | BTC bid/ask 99/100; ETH bid/ask 49/50; fee rate 0.001 |
| Full opening NAV at supplied mids | 1,549.75 USDT |
| Investable equity at supplied mids | 1,249.75 USDT |
| Canonical simulated BUY quantities | 4.52412060 BTC; 10.09898989 ETH |
| Final available quote / protected quote | 241.681082 / 300 USDT |
| Final canonical base holdings | 5.02412060 BTC; 10.09898989 ETH |
| Exact quote fees | 0.957363 USDT |
| Account revision | 1 to 2 |
| Canonical financial head sequence | 2 to 18 |
| Exact retry and verified readback | Identical structured result |

The new synthetic books are independent scenario declarations. They are not observed venue prices and do not pretend to be the original source quotes. The historical allocation's simulated fills and cash were never imported. The financial head at completion was `66e29838d1bcb9935726a09a339fdf8b641dcc414a43f15bdc227f8007cfebec`. Inputs, evidence receipt, initial state, result and [execution receipt](bridge-example/receipt.json) are retained together. Private simulated fill/settlement clocks can extend slightly beyond the actual wall-clock return; subsequent decisions must still respect the authoritative journal through-time.

## Verification and remaining acceptance boundaries

The worker's combined run at `9502eed` passed **91 tests in 46.32 seconds**, covering persistent accounts, recovery, treasury, bridge, the existing isolated paper workflow, native OMS, FinancialStore, capital arbiter and spot risk. Scoped Ruff passed and the unchanged complexity ratchet reported zero functions above 20 and zero problems. Exact commands and pins are in [the paired-slice checkpoint](treasury-bridge-checkpoint.json), with the retained [test log](treasury-bridge-targeted-tests.log).

Two independent review tracks reported no blocker in this finite contract. The first reproduced treasury conservation across a fully reserved inventory sale, partial-fill interruption and abstention, then passed 30 bridge/recovery cases including separate frozen-source-corruption, early-READY-allocation and historical-retry witnesses. The second added seven complementary witnesses on native `/1` and `/2` sources, checking exact rational principal/fees/basis, nonempty positions, continuation after settled sales, reserve preservation and revision nonrollback. Their repository cases overlap with the worker suite; these are not additive full-project counts.

This slice establishes canonical treasury reservation and a declared autonomous policy-allocation integration. It does not establish liability payment execution, strategy entry/exit continuity, installed recurring operation, authentic private-account reconstruction, verified data rights, authenticated ownership, funded authority, live exchange reconciliation, daily aggregate risk budgets, other quote currencies/instruments or prospective strategy efficacy. The existing 128-revision and 8-MiB-snapshot limits remain unchanged. Root integration owns the current-head CLI, full project coverage and hosted checks; this worker evidence does not substitute for them.
