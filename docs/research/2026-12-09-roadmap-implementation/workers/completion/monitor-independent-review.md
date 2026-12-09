# Independent thesis monitor review

Status: completed for the bounded monitor increment. Source: Trade PR #123 at `455ad4f84d5a47fc77138e5ecb432946f76b15a2`, confirmed current on 9 December 2026.

Scope: native lifecycle journal record cap, bounded scheduled evaluation, projection/capacity state, CLI and regression tests. Remote changes are not authorized for this worker.

Fetched and inspected exact source files: thesis_lifecycle.py, thesis_lifecycle_state.py, experiment_registry.py, workbench.py, investment_thesis.py, claims/sources.py, domain/model.py and lifecycle/CLI tests. Then repeated the review against the real checked-out repository and its scheduled-thesis-monitor.md and INV-11 traceability scope.

## Conclusion

No reproducible correctness defect was found in the new bounded monitor tick or record-cap guard. No source modifications are proposed from this review. This is a scoped semantic review, not certification of every roadmap item, a deployed service, or live investment qualification.

## Verified behavior

- The append guard prevents the next event from crossing the existing readable journal limit. Exact operation retries are resolved before append and still work at capacity.
- The immediate write transaction encloses due-state selection and every evaluation append. Each next evaluation rereads the current transactional history. Concurrent callers therefore recompute due state after acquiring the lock.
- Candidate ordering is deterministic by due time and version ID. Repeated ticks defer rather than discard unprocessed versions; terminal versions and already-recorded expiry results do not create repeat evaluations.
- Native completion time anchors cadence, while the separate reference gate checks consumed-evidence age and expiry at completion. A slow evaluation cannot gain freshness merely from its later receipt.
- Native evidence is read through the existing read-only evidence reader; the evaluator owns its read snapshot. The tick does not authenticate a reviewer, auto-review evidence, grant financial authority, or send messages.
- A batch interruption after an earlier append rolls back the entire batch. Retrying completes the due work once.
- CLI dispatch and strict request validation use the existing lifecycle/evidence contracts. Caller clocks, JSON evidence paths, invalid budgets and absent stores are rejected.

## Executed validation

Exact repository tests, using the repository environment and real production modules:

```text
cd /workspace/scratch/ccc213fb78bf/Trade/gym-core
.venv/bin/python -m pytest -q tests/test_thesis_lifecycle.py tests/test_workbench_thesis_lifecycle.py
60 passed in 1.72s
```

Independent review witnesses in `/workspace/scratch/ccc213fb78bf/monitor_adversarial_test.py`:

```text
PYTHONPATH=/workspace/scratch/ccc213fb78bf/Trade/gym-core .venv/bin/python -m pytest -q /workspace/scratch/ccc213fb78bf/monitor_adversarial_test.py
3 passed in 0.22s
```

Those three witnesses check: (1) a two-version batch with only one journal slot remaining, plus exact retry at full capacity and readable history; (2) interruption after the second append, proving rollback of the first append as well; and (3) expiry crossed during evaluation, preventing reference eligibility and producing one terminal expiry receipt on the next tick.

## Scope limits retained

The increment is one bounded invocation. Continuous process scheduling, lifecycle of a long-running host, notification delivery, and behavior after the finite journal capacity is exhausted still need their own implementation and operational evidence. The monitor reports capacity/deferred counts and unknown liveness; those fields are not proof that an external scheduler is running. The maximum-record boundary intentionally stops new events, so future unattended operation needs explicit capacity handling and cannot silently treat every zero-work tick as proof of health.

The local tests used the Python implementation and synthetic local evidence. Broader hosted Python/native/Windows results are handled by the separate CI review. All source and test files in the repository were left unchanged by this worker.
