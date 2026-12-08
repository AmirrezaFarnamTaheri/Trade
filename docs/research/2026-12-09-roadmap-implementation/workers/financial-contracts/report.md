# Financial contracts: W02 / W06 / W07

## Increment 1 — active OMS evidence and typed settlement

Baseline: `a51d8a94` (runtime source inherited from PR head `8f66cfeb`). Status: implementation and scoped local tests complete; independent review and remote CI pending.

### Reproduced defects

1. Both `SpotFill(..., unsettled="false")` and `TradeFillTerms(..., unsettled="false")` accepted a string. Python truthiness then directed received value into unsettled clearing. Settlement intent must be an actual boolean.
2. `WorkflowOMS.fill` rejected a received-asset fee of 101 quanta on a 100-quanta fill while constructing postings. The original observation and discrepancy were never journaled: the reproducer returned zero matching `observed_venue_events` rows and zero `reconciliation_breaks`, with the existing hold still 9,968 quanta. Unknown orders and fee-scale mismatches had the same pre-transaction failure path.
3. The OMS duplicated the existing canonical `spot_fill_postings` template, including fee, rebate and clearing rules. This was an active semantic overlap, not grounds for removing independent oracles or the protected Rust boundary.

### Change

Require boolean settlement flags and typed, bounded fill identities/scales. Route the OMS through the canonical posting template while preserving posting order, sale-proceeds gating, fee currency and rebate clearing. Add `FinancialStore.quarantine_observation`: untranslatable facts are retained as immutable evidence with an unresolved break, without inventing financial postings. This freezes new admissions through the existing reconciliation guard. Identical retries are idempotent; conflicting evidence under the same observation ID retains the original plus the conflicting payload in its separate break. Valid economic histories and existing journal schemas are unchanged.

The caller still supplies simulated observations; this does not authenticate a live venue report. A quarantined impossible event requires an independently adjudicated disposition and cannot be promoted to a valid financial effect automatically.

### Validation

Commands run from `gym-core` with `PYTHONPATH=src` and the shared pinned `.venv/bin/python`:

- Baseline: `pytest -q tests/test_workflow_oms.py tests/test_financial_store.py tests/test_capital_arbiter.py tests/test_followthrough_financial.py tests/test_specialists_and_treasury.py` → **120 passed**.
- After change: same files plus `tests/test_roadmap_financial_contracts.py` and `tests/verification_oracles/test_accounting_templates.py` → **156 passed**. New witnesses cover malformed numeric types, settlement flags, direct independent commodity legs, fee/scale/unknown-order quarantine, restart, duplicate/conflicting evidence, cancellation followed by overfill, and admission freeze.
- Broader consumers: position barrier, settlement buy, strategy stop, arbitrage workflow, maker archive, frozen spot settlement, financial conservation, signed reconciliation and stateful simulated store → **41 passed, 1 blocked failure**. The maker archive test stopped in the existing `DiskLow` guard with only **4,975 MiB** free. The financial change was not reached by that fixture. The guard was preserved; this is not recorded as a pass.
- Changed-file Ruff check → **passed** after fixing one test import order. `scripts/complexity_ratchet.py` → **0 functions above 20; 0 problems**. `git diff --check` → passed.

### Existing acceptance evidence preserved

The active runtime already has strict positive integer reservation quanta, typed finite spot limits, per-commodity conservation, scoped compare-and-swap lease admission, owner/strategy lease checks, UNKNOWN/cancel holds, late fills after cancel acknowledgement, exact parent-sale settlement prerequisites, signed reconciliation and immutable replay. The named historical ARCH/PORT/EXE prototypes are not these runtime interfaces; their counterexamples must not be reported as all-current runtime bugs. Existing tests and the added active-interface witnesses establish finite scoped conformance only.

## Next increment

Implement a read-only dated-liquidity projection over explicit scope, asset scale, owner, source evidence, cash, reserves, receivables and liabilities. Keep it separate from the canonical financial writer. Require explicit access/settlement assumptions; retain earlier missed deadlines when later receipts arrive. Actual owner obligations, rights, real account access and financial authority remain unknown.
