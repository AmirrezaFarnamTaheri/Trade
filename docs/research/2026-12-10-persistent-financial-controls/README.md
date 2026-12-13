# Persistent financial controls

Base: `c8fd9df5daf13e878cbc79020adb71d0c48a32df`. This increment connects the native simulated cash FX and risk contracts to persistent PAPER history. There is no provider execution, actual payment, live order submission, authenticated market fact or funded authority.

## Implementation and ownership

| Contract | Owner | Verified scope |
| --- | --- | --- |
| Strict instruction and freshness rules | [paper_financial_actions.py (domain)](../../../gym-core/src/gym/domain/paper_financial_actions.py) | Bounded, revision-bound FX execute/settle or explicit single-account risk enrollment/renewal; exact native terms and consumption clocks |
| Atomic application | [paper_financial_actions.py (service)](../../../gym-core/src/gym/services/paper_financial_actions.py) | Existing account lock and registry transaction, verified previous snapshot, exactly one native event, immutable registration and state published together; rollback on failure |
| Historical lineage | [paper_financial_records.py](../../../gym-core/src/gym/services/paper_financial_records.py) | Native prefix and event verification, request/receipt/clock/scope binding and quote uniqueness across account snapshots in one store; exact historical retries |
| Capacity | [paper_history_policy.py](../../../gym-core/src/gym/services/paper_history_policy.py) | Reserve space in the revision budget for outstanding FX settlement and preserve existing order/treasury closure capacity when adding a financial action |
| Native decision and order guards | [persistent_paper_decisions.py](../../../gym-core/src/gym/services/persistent_paper_decisions.py), [paper_order_actions.py](../../../gym-core/src/gym/services/paper_order_actions.py), [decision_workflow_simulation.py](../../../gym-core/src/gym/services/decision_workflow_simulation.py) | Reject incomplete FX valuation and stale or missing policy marks before registration; enforce both decision-local and registered policy in native spot admission |
| Operator surfaces | [paper_accounts.py](../../../gym-core/src/gym/commands/paper_accounts.py), [paper_workspace.py](../../../gym-core/src/gym/services/paper_workspace.py), [account_twin.py](../../../gym-core/src/gym/services/trading/account_twin.py) | Additive workbench command, verified risk mandate projection, conditional read-only workspace fields and explanatory FX/mandate blockers |

## Operational contract

See the [current PAPER account guide](../../paper-accounts.md#financial-controls). Instructions consume only an existing, declared account revision. FX supports USDT (6 decimals), USD (2), IRR and TMN (0) as cash; no FX cash denomination may overlap an explicitly declared base instrument. Execution requires closed orders, no in-transit treasury movements, usable treasury access, reconciled balances and unused declared quote evidence. The destination claim is not spendable before settlement. Only one FX conversion may be outstanding. A settlement does not borrow a new quote or require the original quote still be fresh, but its own instruction must be timely and preserve the original terms. A different request cannot reuse a native event. A matching completed request returns its historical receipt, not the current head.

The account's existing planner still uses USDT spot valuation. Pending FX or nonzero foreign cash without a compatible spot-instrument contract blocks new spot decisions and admissions before registration; a fresh return conversion can clear that blocker after settlement. Foreign cash is not treated as an investment lot. The workspace reports only these specific financial-control conditions, not trading readiness. Separate treasury movements and observed native order closure remain governed by their own existing contracts.

The risk mandate is explicit, single-account and USDT-denominated in this persistent integration. Renewal must identify the prior mandate, preserve membership and carry a valid declaration. The native decision simulator retains its independent local policy and also assesses the registered policy; the native OMS receives the exact registered policy if present. Recurring control inherits this guard through the existing canonical decision path. Missing or expired marks refuse new work; observations and settlement are not silently discarded. Accounts without a registration retain their original admission rules. No default enrollment, group renewal, or inferred owner authorization was introduced.

## Verification

The final combined focused cohort passed 93 tests under Python 3.13.5, including 14 new persistent-financial witnesses. The new witnesses cover atomic rollback, retries across later revisions and paged storage, quote reuse across accounts, scope/expiry/protected cash, reserve closure headroom, risk registration and renewal, strict and permissive policy decisions, pre-registration FX and mark guards, return conversion, read-only workspace and a recurring controller cycle. The broader initial cohort exceeded its time limit and is not included in the pass count. The first HTTP/CLI worker run failed because isolated Python could not import the source package; a disposable venv with explicit source and available site-package paths reproduced and passed the test. No production worker launcher was changed.

The full locked Python 3.11 suite and native validation remain outstanding. Prior hosted CI covers its published commit only. All source and acceptance evidence is bounded to the recorded revision; the new tests use declared synthetic terms, not authentic venue facts.

## Remaining gates

See [roadmap overlay](roadmap-overlay.json). Pending work includes multi-quote valuation and risk with authentic marks, automatic controller enrollment and renewal with explicit owner-supplied policy, cross-account/cross-venue/cross-journal settlement and netting, complete external order saga and economic reconciliation, specialized derivatives and DeFi lifecycle accounting, broader document intelligence, semantic/external compatibility review and independent evidence custody. The original 133 recommendations and 28 target capabilities retain their acceptance criteria. The negative RL and external-engine research decisions, funded authority boundary, and protected prospective checkpoint remain unchanged.
