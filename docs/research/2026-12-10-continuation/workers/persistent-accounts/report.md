# Persistent canonical paper accounts

## Supported result

The new workflow preserves a canonical PAPER account across separately requested decisions. Initialization declares USDT cash and optional BTC/ETH positions with explicit cost basis. Later source-bound decisions use the latest verified account holdings, native portfolio planner, independent spot risk assessment, capital leases and `WorkflowOMS`. They append to the existing canonical financial history. They cannot silently create opening cash again.

This completes a finite persistent-account continuation slice. The supported financial scope is unleveraged BTC/USDT and ETH/USDT at the local `paper` venue, with USDT at six decimal places and base assets at eight. Follow-on commits through `9502eed` add immutable canonical treasury reserves and an explicit bridge from verified native autonomous policy allocations to fresh canonical account decisions. The full contract, request, evidence and limits are in [Treasury reserves and autonomous allocation bridge](treasury-and-allocation-bridge.md). This bridge does not claim strategy entry-signal continuity. Treasury payments, external venue order reconciliation and installed recurring operation remain separate work.

## API and request contract

All three public functions are in `gym.services.persistent_paper`:

| Function | Behavior |
| --- | --- |
| `initialize_paper_account(root, request, *, store="demo")` | Create one canonical opening journal and revision 1. An identical later initialization call returns its original receipt and does not reset the latest account. Changed opening inputs for the same account are rejected. |
| `persistent_paper_decision(root, request, *, evidence_root, store="demo")` | Register one source-bound request, privately replay from its pinned predecessor, and atomically promote its verified final journal and report as the next account revision. |
| `read_paper_account(root, account_id, *, store="demo")` | Return the latest authoritative account after verifying its canonical SQLite journal, projection, report digest and retained history anchors. A missing journal is refused rather than initialized by the read. |

Initialization uses schema `tradinggym-persistent-paper-account/1`, with the required fields: `schema`, `initialization_id`, `owner_id`, `mandate_id`, `account_id`, `venue_id`, `quote_asset`, `opened_at`, `opening_cash`, `opening_positions`. Each position has exactly `symbol`, `quantity`, `cost_basis_quote`. Cash may be zero if nonzero supported positions are declared. Values must be plain exact decimal strings and whole declared asset quanta. Opening assets are balanced equity-opening postings; no fictional purchase is inserted to account for them. Position cost basis is an explicit unverified declaration, not a reconstruction of authentic account history. The optional `treasury` field added in `ad117bf` declares a cash-funded minimum buffer and exact liabilities; its named canonical hold is described in the follow-on contract.

Continuation uses schema `tradinggym-persistent-paper-decision/1`. It retains the existing paper-workflow fields `request_id`, `environment`, `simulation`, `as_of`, `expires_at`, `mandate`, `markets` and `proposals`, and adds `expected_account_revision`. Its mandate omits `opening_cash`; including that field is rejected. Owner, mandate, account, venue and quote asset must match the opening declaration. Every held asset requires its current supported market quote, including holdings without a selected new target.

The native decision contract remains strict: at most two markets, eight proposals and four source references per proposal; explicit STRATEGIC/TACTICAL purposes and 60-second through 30-day horizons; causal source/receipt clocks, observed/available quote clocks, freshness at actual consumption, documentary source permissions and an explicit expiry. The research `store` namespace can be `demo` or `live`; financial effects always remain PAPER and have no funded authority. `max_order_quote` and `max_total_notional` are **per-decision** limits. This API does not claim a cumulative daily notional budget.

The account supports at most **128 revisions**, including initialization, and each financial snapshot is bounded to **8 MiB**. A new request must have the current expected revision. An exact older request can still retrieve its original committed result after later revisions, because this is historical idempotent retrieval rather than a new decision.

## Authoritative state and recovery

The authoritative working account is the latest valid `ACCOUNT_STATE` event in the existing append-only `ExperimentRegistry`, together with the exact canonical `FinancialStore` database bytes embedded in that event. This uses the existing financial journal schema. No competing balance calculator or alternate financial journal is introduced.

Each state records its previous state ID, opening declaration identity, revision, canonical `decision_as_of`, report digest and full financial artifact identity. Readback checks account scope, SQLite financial verification, exact byte/hash/size agreement, report-to-projection agreement, and each retained ancestral financial head against the latest journal. Foreign account scopes in the embedded database are rejected. Existing canonical transaction prefixes survive promotion unchanged.

A cross-process journal lock and immediate SQLite transactions serialize registrations and state promotion. The first transaction freezes the complete request, predecessor, source evidence and transitive source/runtime manifest. At most one unfinished registered request is permitted for an account. A new request cannot bypass that pending operation; the original request must be retried.

The next transaction computes on a private copy of the predecessor financial journal and atomically appends the final canonical snapshot and result in one state event. A crash after a private capital grant, admission, fill or settlement leaves the previous authoritative account unchanged. The same applies to a failure after inserting the final state but before its SQLite commit. Retry starts from the same authoritative predecessor and consumes the frozen evidence; it does not read a newer source or double-book the partial private effects. Unfinished replay requires the registered source/runtime identity.

If the final SQLite commit succeeds but its acknowledgement is lost, failure handling reads the terminal state back before appending failure evidence. It does not claim unchanged account state after a successful durable promotion. An exact subsequent request retrieves the committed result without running the engine again.

This is transactional private PAPER replay with durable account continuation. The workflow refuses unresolved working orders, unrecognized held balances, transit/unsettled balances and reconciliation breaks as inputs to a new round. The sole retained hold allowed by the follow-on contract is the exact immutable named treasury reserve. It does not claim external order saga recovery. Simulated UNKNOWN delivery, cancellation, partial execution and late fills are fully resolved inside a completed round before that round is promoted. Commit `9502eed` additionally rejects unfinished replay before its original frozen native receipt cutoff; completed historical receipts remain retrievable.

## Holdings, sales and chronology

The existing planner now receives actual holdings from the canonical predecessor. A missing or conflicted target preserves the existing position; it does not mean “sell everything.” Selected explicit zero targets can sell. Current quotes for all positions remain available to independent risk assessment even when only a subset has selected proposals.

BUY principal retains cumulative ceiling rounding. SELL principal uses cumulative floor rounding, and both sides retain separate per-fill fee ceilings. A sale leases/reserves the base asset and releases the correct residual base amount after settlement. Proceeds are handled by the existing canonical OMS settlement rules. The planner does not spend sale proceeds before settlement in the same round.

Sales dispose of existing thesis lots in deterministic FIFO order by opening transaction sequence and lot ID. Partial sales retain the remaining exact cost basis. Closing a lot removes its entire remaining basis. Realized P&L is allocated from actual net integer quote proceeds; independent rational-arithmetic witnesses cover odd-quantum quantities, odd cost bases, two partial/late-fill sales, final cash, and complete basis conservation.

Every authoritative state advances its decision cutoff even when the outcome is `NO_ACTION` or `ABSTAIN` and no new financial postings are produced. A new decision cannot predate either the previous decision cutoff or the financial journal through-time. Independent review identified and reproduced the earlier omission of the no-action/abstention clock; commit `0b8d78a` corrected it and the same independent witnesses then passed. Historical exact request retrieval is still allowed.

## Runnable example

The example helper creates an explicitly synthetic native evidence observation using actual receipt clocks and returns fresh request documents:

```python
import json
from pathlib import Path
from gym.services.persistent_paper import (
    initialize_paper_account, persistent_paper_decision, read_paper_account,
)
from gym.services.persistent_paper_example import create_persistent_paper_example

root = Path("persistent-paper-example")
example = create_persistent_paper_example(root / "evidence")
(root / "initialization.json").write_text(json.dumps(example["initialization"], indent=2) + "\n")
(root / "decision.json").write_text(json.dumps(example["decision"], indent=2) + "\n")
initial = initialize_paper_account(root / "account", example["initialization"])
result = persistent_paper_decision(root / "account", example["decision"], evidence_root=root / "evidence")
assert result == persistent_paper_decision(root / "account", example["decision"], evidence_root=root / "evidence")
assert result == read_paper_account(root / "account", "paper-example")
print(json.dumps(result, indent=2))
```

This example declares 1,000 USDT and 0.5 BTC with a 40-USDT basis. The retained actual execution under `examples/` used fresh native clocks, produced one simulated BUY, moved revision 1 to 2, advanced the canonical financial head from sequence 1 to 9, and returned byte-equivalent structured results on retry and readback. The archived request is a historical receipt; regenerate fresh requests for new decisions instead of changing its expiry or pretending old quotes are current. Subsequent requests must wait until their decision clock is at or after the last simulated settlement time and use newly declared fresh inputs.

## Validation and original acceptance limits

The worker's focused tests cover exact initialization/quanta/basis, no cash reset, account scope, source staleness and abstention, missing/conflicted targets, BUY then SELL continuation, chronological decisions, immutable canonical prefixes, foreign-scope rejection, adverse Decimal contexts, faults at all material native commit stages, state insertion rollback, real post-commit acknowledgement loss, concurrent duplicate requests, engine identity, and real-clock example execution. The worker checkpoint records the final command outputs and source pin. The independent reviewer reran 26 repository cases and three separate semantic witnesses at the corrected core pin, obtaining **29 passing cases**; these overlap with worker counts and must not be added as independent full-project totals.

The original [checkpoint](checkpoint.json) and core example retain their exact historical pins and test counts. The [treasury/bridge checkpoint](treasury-bridge-checkpoint.json) records the later source pin and combined 91-case verification. Counts overlap and are not additive full-project totals.

Original recommendations with broader criteria remain open where they require authentic account/data facts, liability payment transactions, strategy entry-signal continuity, other instruments/currencies, daily aggregate limits, external unresolved orders, prospective empirical outcomes, independent custody, or installed-host qualification. Canonical treasury reservation and explicit autonomous policy-allocation mapping are implemented in the follow-on slice. Owner authentication, source authenticity, real venue submission and funded authority remain explicitly false. No live order, transfer, service installation or research promotion follows from this software increment.
