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

## Increment 2 — dated, location-aware liquidity

Status: implementation and scoped local tests complete; independent review and remote CI pending.

### Delivered interfaces

- `gym.services.treasury.liquidity_ladder.evaluate_liquidity_ladder`: typed, immutable, exact-quanta assessment with a current-cash/no-transfer baseline, an earliest-settlement conditional case and a latest-settlement conditional case.
- `gym.services.treasury.liquidity_io.evaluate_liquidity_body`: strict JSON interface with schema `tradinggym-liquidity-ladder/1`, canonical input SHA-256, source/owner/account/currency context in the result and explicit `SYNTHETIC` or `CALLER_SUPPLIED_UNVERIFIED` evidence labels.
- `gym.services.treasury.liquidity_io.accounts_from_journal`: read-only projection of an independently replay-verified `FinancialStore` snapshot. Reservations and outbound transfers remain unavailable. Outstanding reconciliation freezes the projected account. Journal source hash and observation time are bound to each account; a later snapshot cannot be used at an earlier cutoff.

The assessment preserves scoped currencies and ownership; it performs no FX conversion or cross-owner pooling. Only explicitly specified same-owner, same-denomination transfers enter conditional scenarios. Cash buffers, transfer fees, operational access and expiry are enforced. Receivable schedules cannot exceed the declared unsettled balance and cannot consume collateral or order reservations. Unknown latest settlement remains excluded from the latest case. Gross debt without a due-date schedule remains visible and prevents a feasible result. A later receipt can pay an overdue balance while the original missed-deadline amount stays recorded.

The saved `liquidity-example.json` and `liquidity-example-result.json` show a synthetic 25-quanta cash balance, 30-quanta unsettled claim and 46-quanta liability. The early case can pay on time; the latest case records a 21-quanta miss even after the receipt later reduces outstanding debt to zero. The baseline retains the 21-quanta outstanding liability. These are mechanics, not owner facts or evidence of product utility.

### Validation and amendment of the earlier storage limitation

The `/tmp` partition had triggered the existing disk guard. The coordinator identified sufficient free space on `/workspace`; rerunning the exact maker-archive test with `--basetemp=/workspace/scratch/a3b28978b659/pytest-financial` passed without changing the guard, production configuration or fixture.

A combined run of the prior financial suites, independent template/conservation oracles, stateful journal test, all wider workflow consumers and the new liquidity suite completed with **222 passed in 4.41 seconds**. After final report-context/authority and snapshot-cutoff refinements, the **24-test liquidity module** passed again. Its property test uses an independent exact conservation and deadline oracle for generated cash/claim/liability quantities. Ruff and the repository complexity ratchet pass; no function exceeds 20. No new runtime or test dependency was introduced.

Exact combined command (from `gym-core`, shared pinned Python, `PYTHONPATH=src`):

```text
python -m pytest -q --basetemp=/workspace/scratch/a3b28978b659/pytest-financial tests/test_liquidity_ladder.py tests/test_roadmap_financial_contracts.py tests/test_workflow_oms.py tests/test_financial_store.py tests/verification_oracles/test_accounting_templates.py tests/test_capital_arbiter.py tests/test_followthrough_financial.py tests/test_specialists_and_treasury.py tests/test_position_barrier.py tests/test_settlement_buy.py tests/test_strategy_stop.py tests/test_arbitrage_workflow.py tests/test_maker_queue_archive.py tests/test_frozen_spot_settlement.py tests/test_financial_conservation_oracle.py tests/test_signed_reconciliation.py tests/property_stateful/test_simulated_financial_store.py
```

### Acceptance map and remaining gates

| Workstream requirement | Current evidence | Remaining scope |
|---|---|---|
| W02 typed units and refusal atomicity | Strict active fill/template checks; rejected posting translation retains evidence and immutable holds | Cross-language/native CI, real venue contract qualification |
| W02 deterministic shared responsibility | OMS delegates to canonical posting builder; separate direct commodity oracle retained | Other OV clusters belong to their own migration/review work; no blanket consolidation |
| W06 uncertain delivery, cancel/late fill, restart and reconciliation | Existing lifecycle tests plus new quarantine/overfill/idempotency/replay tests; 222-test combined pass | Real fill/cost/depth observations and native operational qualification remain unavailable |
| W07 dated liabilities, currency/location/access constraints | Input-dependent branch and property tests for deadlines, receipts, fees, buffers, owner compatibility, protected reserves, expiry and gross debt | Actual owner obligations, legal claims and transfer rights are unknown |
| W07 benchmark and uncertainty | No-transfer/current-cash baseline; early/latest conditional settlement; unknown latest dates excluded | Settlement windows are assumptions, not empirically calibrated bounds; default and correlated custody failures require task-specific scenarios |
| W07 general held-asset maturity, portfolio optimization, cross-horizon allocation and marginal attribution | Existing financial journal remains canonical; new projection supports declared cash receivables only | Specialized instrument maturity/rights, FX, credit, LP/QP/MPC comparisons and allocation utility are not newly implemented or qualified by this increment |
| W05 user workflow | JSON API and source-linked synthetic example are available for the coordinator's read-only CLI | Real user baseline, measured task improvement, budget and permissions remain external gates |

No live order, funded transaction, automatic promotion, owner approval, installed-host proof or merge is performed. Results can remain useful as a read-only research tool while the external gates stay open.

## Resume

Coordinator reviews and cherry-picks both worker increments, wires the strict JSON API into the intended read-only workflow, then runs the final-head gates. See `checkpoint.json` for the latest exact state and the example files for a reproducible smoke input. Future changes should preserve the original failed evidence and append an amendment rather than overwrite this report's historical test scope.
