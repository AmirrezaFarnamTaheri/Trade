# Canonical PAPER treasury action interface

## Entry point

`gym.services.paper_treasury_actions.apply_paper_treasury_action(root, request, store="demo")` returns the same verified account envelope as `read_paper_account`. The public envelope includes immutable `owner_id`, `mandate_id`, the current versioned `treasury` state and `pending_treasury_movements`. The opening declaration remains immutable; later state changes are tied to registered actions and reconstructed during history verification.

Each request uses schema `tradinggym-paper-treasury-action/1` with these exact fields:

```json
{
  "schema": "tradinggym-paper-treasury-action/1",
  "request_id": "explicit-unique-request",
  "owner_id": "declared-owner",
  "mandate_id": "research-mandate",
  "account_id": "case-1",
  "expected_account_revision": 1,
  "as_of": "2026-12-10T09:00:00+00:00",
  "expires_at": "2026-12-10T09:05:00+00:00",
  "max_fact_age_seconds": 60,
  "facts": {
    "status": "ACTIVE",
    "access_expires_at": null,
    "observed_at": "2026-12-10T09:00:00+00:00",
    "known_at": "2026-12-10T09:00:00+00:00",
    "evidence_ref": "explicit-synthetic-account-access"
  },
  "operation": {
    "type": "SET_RESERVE",
    "treasury": {"minimum_buffer": "100", "liabilities": []},
    "reason_ref": "explicit-synthetic-reserve-decision"
  }
}
```

The timestamps are illustrative historical syntax, not reusable fresh facts. A new action needs its actual new observation/knowledge/consumption clocks, an unexpired request and the current expected revision. The synthetic identities above establish no real ownership or access.

## Operations

| Type | Additional operation fields | Canonical effect |
| --- | --- | --- |
| `SET_RESERVE` | `treasury`, `reason_ref` | Replace the declared current buffer/liabilities. Move only the difference between available USDT and the named reserve. Zero cash difference still records the new declaration and advances the account revision. |
| `PAYMENT_INITIATE` | `movement_id`, `liability_id`, `amount`, `fee`, `destination_ref` | Move outstanding liability principal from reserve to its own in-transit account. Expense the initiation fee from available USDT. Outstanding liability principal is unchanged until settlement acknowledgment. |
| `PAYMENT_ACKNOWLEDGE` | `movement_id`, `outcome`, `acknowledgement` | For `SETTLED`, remove the exact in-transit principal as external-flow equity and reduce/remove that liability. For `RETURNED`, return principal and restore its reserve in the same promoted snapshot. Initiation fees remain expensed. |
| `TRANSFER_INITIATE` | `movement_id`, `amount`, `fee`, `destination_ref` | Move available USDT principal into a separate in-transit account and expense its fee. It cannot consume the treasury reserve or discharge a liability. |
| `TRANSFER_ACKNOWLEDGE` | `movement_id`, `outcome`, `acknowledgement` | Settle the outbound leg as external-flow equity or return its exact principal to available USDT. No destination account is implicitly credited. |

A liability has exact fields `liability_id`, `amount`, `due_at`, `priority` and `evidence_ref`. Amounts are decimal strings representable in six USDT decimals; amounts are positive, fees/buffers are nonnegative. At most 32 liabilities and 128 movements are accepted. `priority` is an integer from zero through 100. A new liability deadline cannot exceed 366 days after the request cutoff.

An acknowledgment has exact fields `observed_at`, `known_at`, `evidence_ref`, `amount`. Its principal must equal the initiated amount and its clocks cannot precede initiation. Partial acknowledgments, implicit fee refunds, losses, FX, destination credits and unknown delivery outcomes are not invented. `RETURNED` means an explicit declared return of the entire principal, not merely a failed request or an elapsed timeout. A completed movement ID cannot be reused.

## Capital and access

The named reserve equals the current minimum buffer plus outstanding declared liability principal, less liability principal already allocated to pending payment legs. Transfer principal is never deducted from liability obligations. Pending payments prevent replacement of their underlying liability terms and cannot overcommit the remaining liability. Available cash must cover any reserve increase, transfer principal and every initiation fee. Inventory is not used as cash.

Pending cash movements block new trading before a decision is registered. They remain visible and can still be acknowledged, so an attempted trade cannot strand the account behind a failed registration.

New payment/transfer initiation requires declared active access. Acknowledgment can drain a pending leg even during a declared freeze. Explicit action facts also constrain later trading: `FROZEN` and `UNCONFIRMED_DEPOSIT` refuse admission, while `WITHDRAWAL_HALTED` permits trading but refuses a new outflow under that declaration. Access validity is the earliest of request expiry, the supplied observation plus its age limit, and any supplied access expiry. Expired action access refuses new trading before registration. Older observation/knowledge facts and conflicting same-vintage facts cannot replace a newer access state. Settlement acknowledgments can still drain a pending leg while retaining the newer restriction; identical old facts cannot extend its validity. A fresh explicit `SET_RESERVE` request, including an unchanged reserve, can record new access facts. Exact historical retries cannot refresh access.

New decision cutoffs must also follow their canonical predecessor's actual publication and consumption; new example sources must therefore be captured after account initialization. Exact historical retries remain retrievable.

Legacy account records and earlier action records without access metadata remain readable without inventing retrospective access facts. Current registrations carry a transition-version marker; version-one receipts retain their original transition semantics. Read-only reassessment remains observational and cannot resize reserves, change this admission state or pay obligations.

## Atomicity and recovery

The existing immutable experiment journal and persistent-account lock coordinate account revisions. A new action binds its exact request, expected predecessor, source/runtime identity, consumption time and planned treasury state. Every financial effect is replayed in a private copy of the canonical FinancialStore. Only the complete verified snapshot and its report/state are promoted together.

A crash after a private cash leg leaves the previous authoritative account intact. A crash before state promotion rolls back the state and snapshot together. An ambiguous return after a successful promotion is resolved by returning the saved receipt. New operations cannot pass an unfinished registered decision or treasury action. An unfinished replay needs the original runtime and a nondecreasing receipt clock; a completed exact request remains historical and retrievable without rerunning its economic effects.

All effects are simulated PAPER effects. Ownership, access, obligations, payees and acknowledgment evidence are explicit caller declarations, not authenticated financial facts. No external API submits a payment, trade or transfer. The single-account outbound transfer contract does not establish a paired destination ledger, real custody, bank settlement or FX conversion.
