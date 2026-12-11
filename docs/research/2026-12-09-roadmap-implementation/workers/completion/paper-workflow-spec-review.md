# Paper decision workflow: independent specification review

Source reviewed and tested: `796fb52950a9f48648c11a09c6e63b9924bc51eb`, clean `Trade-orchestration` worktree. No implementation files were edited by this reviewer.

## Scored finding

**PASS WITH EXPLICIT SCOPE: all 11 finite paper-acceptance items are demonstrated for the two declared isolated scenarios.** This score applies to the bounded matrix in `roadmap-closure-review.md`, not completion of the 133 recommendations, 28 capabilities or general autonomous platform.

The supported chain is concrete: native point-in-time evidence and declared mandate → caller-supplied target proposals → deterministic arbitration → constrained portfolio plan → independent native risk admission → capital reservation and simulated OMS → verified reconciliation and exact attribution → immutable result and verified financial SQLite snapshot.

The two earlier gaps are closed in this scope. The mandate now constrains allowed purposes and minimum/maximum horizons; out-of-mandate proposals fail before registration. The second scenario exercises UNKNOWN delivery, cancellation uncertainty/acknowledgment, a partial fill, an unmatched terminal quantity, a late fill and final verified settlement through the integrated native path. Holds remain reserved through uncertainty and unmatched terminal quantity. Scenario clocks and expiry follow the modeled schedule. An independent omitted-late-observation witness confirms that unmatched terminal quantity cannot publish a successful result.

Recovery remains **isolated replay recovery**: an interrupted temporary journal is discarded, frozen inputs are replayed, and one result is atomically published. Lost post-commit acknowledgment returns the existing result on retry without falsely recording discarded financial evidence. This satisfies the coordinator's bounded no-duplicate-effects criterion. Persistent working-account continuation and external order-saga recovery remain separate open capabilities.

Explicit remaining scope: proposals and priorities are declared; supported assets are cash-only BTC/ETH–USDT at the paper venue; the two fill schedules are synthetic assumptions. General proposal generation, calibrated forecasts, opportunity discovery, multi-period portfolio continuation, general horizon coordination, recurring paper scheduling, broader instruments and external operational qualification remain incomplete. No financial, promotion, owner-authentication or source-authenticity authority is inferred.

## Acceptance evidence map

| Matrix item | Scoped disposition | Inspected evidence |
|---|---|---|
| 1. Native evidence, time and rights | Demonstrated | Native reader checks cutoff, actual receipt, subject, declared DERIVE/STORE/DISPLAY rights and consumption freshness. Unavailable evidence abstains before simulation. Unknown-receipt and consumption-staleness regressions pass. |
| 2. Mandate agreement | Demonstrated | Exact scope checks plus allowed purposes and minimum/maximum horizons. Independent public-path refusals verify no registry initialization. |
| 3. Arbitration/no action | Demonstrated | Bounded deterministic declared priority; independent empty and tied-conflict cases return no orders and zero PnL. |
| 4. Balances and budgets | Demonstrated | Existing planner, feasibility and capital service use the actual isolated opening journal with exact cash, gross, order and notional limits. |
| 5. Independent risk | Demonstrated | Native gross/stress risk is assessed separately and supplied again to OMS admission under scoped financial sequence checks. |
| 6. Typed simulated execution | Demonstrated | Both supported schedules invoke existing typed OMS operations; no venue submission adapter is present. |
| 7. Partial/late/UNKNOWN holds | Demonstrated | Integrated trace retains native holds/heads through uncertainty and unmatched terminal quantity. Missing late fill refuses settlement and cannot publish RESULT. |
| 8. Reconciliation/attribution | Demonstrated | Reopened native SQLite snapshot, per-transaction/per-commodity conservation and Fraction-based PnL oracle, including split-fill fees and rounding. |
| 9. Repeat/restart/concurrency | Demonstrated for isolated replay | Frozen registration and one publication; reserve/fill/late-fill/settlement/publication interruptions and lost durable-commit return are tested. Shared-account continuation is not claimed. |
| 10. Durable lineage | Demonstrated | Evidence IDs, input/context/source hashes, arbitration/rejection/risk details, native receipts, execution trace, attribution and verified financial snapshot are retained. |
| 11. Unsupported scope and benefit limits | Demonstrated | Exact schemas/asset whitelist and explicit declared-target, synthetic-schedule, historical-retry, unauthenticated-owner/rights and unestablished-efficacy labels. |

## Executed validation

At the exact clean pin, the repository workflow suite plus two earlier independent public-path witnesses passed:

```text
PYTHONPATH=src:. /workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q tests/test_decision_workflow.py /workspace/scratch/ccc213fb78bf/paper_workflow_spec_test.py
31 passed in 13.15s
```

Four additional independent witnesses then passed:

```text
PYTHONPATH=src:. /workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q /workspace/scratch/ccc213fb78bf/paper_workflow_spec_test.py -k 'forbids_out or missing_late'
4 passed, 2 deselected in 0.81s
```

Those cases verify public-path purpose/minimum-horizon/maximum-horizon refusal before registration, and deliberately suppress the late fill observation before settlement. The latter preserves positive held quote with filled quantity below terminal quantity, raises the native settlement error, and leaves only REGISTRATION plus FAILED_ATTEMPT, never RESULT. Its stricter settlement-error assertion also passed in a one-case rerun.

The total is **35 distinct passing cases: 29 repository workflow cases plus 6 independent specification witnesses**. Repeated execution is not counted as additional coverage. The scratch witness file is `/workspace/scratch/ccc213fb78bf/paper_workflow_spec_test.py`.

## Review inventory and limits

Requirements read: supplied `Pasted text(4).txt`, particularly unified decision orchestration, simulated execution, shared-authority and recovery requirements; `roadmap-closure-review.md`, C03–C05 and its eleven-item matrix.

Implementation inspected: domain/decision_workflow.py; services/decision_workflow.py, decision_workflow_sources.py, decision_workflow_simulation.py and decision_workflow_example.py; tests/test_decision_workflow.py; paper-decision-workflow/report.md and checkpoint.json. The relevant native OMS settlement guard was checked for the independent missing-late-fill witness.

This is specification and acceptance review of the declared integration. The separate financial/evidence semantic review, coordinator-owned CLI tests, full integrated-head CI and actual installed-host qualification are not replaced by this report. No new blocking specification mismatch remains in the inspected supported case.
