# Paired canonical PAPER account transfers

## Delivered interface

`gym.services.paper_account_transfers.apply_paper_account_transfer(root, request, store="demo")`
advances two initialized, same-owner PAPER accounts in one experiment journal.
The existing canonical `FinancialStore` supplies every financial posting; the
service introduces no parallel balance ledger. The operation returns an immutable
paired receipt containing the ordinary verified source and destination account
envelopes.

The request contract is `tradinggym-paper-account-transfer/1`. The following is
syntax using synthetic historical facts, not an executable current instruction:

```json
{
  "schema": "tradinggym-paper-account-transfer/1",
  "request_id": "transfer-1-initiate",
  "transfer_id": "transfer-1",
  "owner_id": "declared-owner",
  "asset": "USDT",
  "source": {
    "account_id": "source-account",
    "mandate_id": "research-mandate",
    "expected_account_revision": 1
  },
  "destination": {
    "account_id": "destination-account",
    "mandate_id": "research-mandate",
    "expected_account_revision": 1
  },
  "as_of": "2026-12-10T12:00:00+00:00",
  "expires_at": "2026-12-10T12:05:00+00:00",
  "max_fact_age_seconds": 60,
  "source_facts": {
    "status": "ACTIVE",
    "access_expires_at": null,
    "observed_at": "2026-12-10T12:00:00+00:00",
    "known_at": "2026-12-10T12:00:00+00:00",
    "evidence_ref": "synthetic-source-access"
  },
  "destination_facts": {
    "status": "ACTIVE",
    "access_expires_at": null,
    "observed_at": "2026-12-10T12:00:00+00:00",
    "known_at": "2026-12-10T12:00:00+00:00",
    "evidence_ref": "synthetic-destination-access"
  },
  "operation": {
    "type": "INITIATE",
    "amount": "100.000001",
    "fee": "0.000002"
  }
}
```

To acknowledge, use a new request ID, the same transfer ID/owner/asset/accounts/
mandates, the current revisions and fresh request/access clocks. Replace
`operation` with:

```json
{
  "type": "ACKNOWLEDGE",
  "outcome": "SETTLED",
  "acknowledgement": {
    "observed_at": "2026-12-10T12:01:00+00:00",
    "known_at": "2026-12-10T12:01:00+00:00",
    "evidence_ref": "synthetic-settlement",
    "amount": "100.000001"
  }
}
```

`RETURNED` uses the same acknowledgement shape. It means an explicitly declared
return of the entire principal, never an inferred timeout or failed transport.

## Financial and operational behavior

| Action | Source | Destination |
| --- | --- | --- |
| `INITIATE` | Available principal moves to named transit; fee is expensed | Account revision records its bound participation; cash and financial head stay unchanged |
| `ACKNOWLEDGE / SETTLED` | Transit principal leaves through external-flow equity | The identical principal enters available cash through external-flow equity |
| `ACKNOWLEDGE / RETURNED` | Exact transit principal returns to available cash; fee remains expensed | No credit and no financial head change |

The aggregate available and in-transit cash across the pair declines by precisely
the initiation fee. Principal is never recognized in both accounts. The two
external-flow equity legs cancel on settled acknowledgement. Existing inventory,
lots, orders, leases and treasury reserve obligations remain unchanged.

Both account states and the final pair receipt commit in the same SQLite
transaction. Failure after either private financial leg or either state insert
cannot expose half a transfer. Registration remains durable so the exact request
can resume under its original source/runtime identity. A completed retry returns
the original historical pair without repeating economic effects, even after its
request clocks expire or the wall clock moves backwards.

An unfinished registration blocks both accounts. A completed initiation also
retains an explicit operation barrier until its paired acknowledgement succeeds.
This reserves the closing revision and prevents unrelated actions consuming it.
Initiation requires both accounts to have settled orders and treasury movements;
therefore the barrier cannot strand an already-working native order. Acknowledging
through the older one-account treasury endpoint is rejected before registration.
The workspace's existing pending-operation list exposes the barrier IDs.

The cutoff and native consumption must follow both predecessor publication and
consumption clocks. Both access declarations must be fresh. New outflow and
destination credit require declared active access. A full declared return may
resolve the pair even if either account is frozen. A destination access declaration
does not silently replace that account's existing treasury access contract.

## Identity and scope

Both accounts must already exist in the same selected journal/store, use USDT
with six decimal places and match the declared common owner and each explicit
mandate. Acknowledgement must match the original source/destination binding and
exact principal. Transfer IDs cannot be recycled. Foreign-owner, changed-mandate,
missing-account, changed-principal, stale, future, expired and unbacked requests
fail before registering a new operation. Readback verifies pair identity, both
published state IDs, source treasury transition, exact balance deltas, principal,
fee and native financial head advancement.

These are declared PAPER effects. The service neither authenticates the declared
owner nor sends an external transfer. It does not perform cross-journal transport,
FX, multi-currency settlement, partial acknowledgement, fee refunds, automated
netting, post-settlement chargebacks or external reconciliation. A post-settlement
reverse movement must be a separately declared new transfer with its own available
cash, fees and lifecycle. Existing treasury movement-history limits still apply.

## Relationship to broader product stages

This closes the previously missing paired destination-credit/return path for the
bounded same-journal USDT PAPER workflow. It does not close multi-quote valuation,
FX denomination conversion or broader security lifecycles. The separate spot
instrument expansion must bind scale, tick, lot, minimum and fee rules throughout
opening inventory, native admission, fill/lot accounting and continuation. Equities
and ETFs still need corporate actions; fixed income needs accrual, maturity and
credit events; derivatives need margin, funding, liquidation and lifecycle rules;
DeFi requires explicit protocol/state, custody and redemption contracts. Those are
software and domain-model requirements, not merely missing authentic input data.
