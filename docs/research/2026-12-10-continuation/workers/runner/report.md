# Recoverable local autonomous runner

## Supported operation

The runner executes a finite ordered plan of already frozen autonomous PAPER research registrations. It uses the existing experiment journal, native OS process ownership and the existing isolated research worker. It does not create another general job queue or change the public HTTP action allowlist.

Preparation binds the request, exact source snapshot, strategy, runtime and source identity before a job can enter the plan. A plan includes the registration ID and separate request/source hashes. One runner ID cannot be rebound to a different plan. All source pins are verified before any worker starts. An unfinished registration from a different runtime is refused; a verified completed result remains deliverable.

The runner checks for committed results at startup and publishes their immutable local reports before new execution. A child returns only a small result receipt. The parent verifies that receipt against the native result and source, then writes the complete report through the existing atomic, fsynced, content-addressed publisher. The common worker's 2 MiB response limit is unchanged. Full local reports are bounded to 16 MiB plus 8 KiB of envelope metadata.

## API and commands

`prepare_autonomous_paper_research(root, request, market_root=..., store="demo")` freezes native inputs; the existing adapted-manifest arguments are also supported. It returns `registration_id`, `request_sha256` and `source_sha256` without running the strategy.

`resume_autonomous_paper_research(root, registration_id, store="demo")` uses exactly that frozen registration, including after an uncertain worker exit. `saved_autonomous_paper_result` verifies an existing committed result without executing unfinished work. `inspect_autonomous_paper_preparation` checks source/result identity and the current runtime match.

```bash
gymctl workbench autonomous-prepare RUN_ROOT REQUEST.json --market-root MARKET_ROOT --store demo
gymctl workbench autonomous-runner RUN_ROOT PLAN.json --delivery-root REPORT_DIRECTORY --store demo
```

The adapted preparation route uses `--adapted-manifest BUNDLE.json --adapted-manifest-sha256 EXACT_HASH`. The runner consumes registrations already stored at `RUN_ROOT`; it never rereads a mutable original source path to create a different trial on retry.

A plan has schema `tradinggym-autonomous-runner/1`, `runner_id`, `max_jobs` (1–16 new executions per invocation), `wall_seconds` (1–3,600), `worker_seconds` (1–600), and 1–16 distinct jobs. Each job supplies `job_id`, `registration_id`, `request_sha256`, `source_sha256` and a timezone-aware `not_before`. Jobs run in declared order. Repeating the same plan resumes the unfinished remainder; it does not recreate completed requests.

| Outcome | Exit code | Meaning |
| --- | --- | --- |
| `COMPLETED` | 0 | All planned results are committed, verified and delivered locally. |
| `RUN_FAILED` | 2 | Validation, ownership, runtime, source, worker or result verification failed. An uncertain worker outcome retains its exact registration identity. |
| `DELIVERY_FAILED` | 3 | A native result may be committed, but its local report was not successfully delivered. Restart reconciles that result before new work. |
| `RECEIPT_RECORDING_FAILED` | 3 | Invocation outcome could not be appended; existing native results and report files remain authoritative. |
| `PAUSED_JOB_BUDGET` / `PAUSED_TIME_BUDGET` | 4 | Work remains. No completed-plan claim is made. |
| `STOPPED` | 130 | Cancellation or keyboard interruption stopped this invocation after child cleanup. A started worker may have committed. |

The wall budget controls waits, worker admission and isolated worker deadlines. Source verification, report durability and child cleanup can extend total elapsed time. The existing background worker also enforces its native OS memory/CPU limits. An OS failure or output failure is not proof that a native transaction rolled back.

## Verification checkpoints

Preparation pin `cd85e7d` passed 33 existing autonomous/adapted/CLI tests and four new preparation tests. Independent review reran the four preparation tests and found no blocking issue in the finite preparation/replay contract.

Runner pin `479e3c0` passed 21 preparation, plan, real-worker and runner cases. A separate public-command/research-process/queue run passed 23 tests with one explicit Windows-only skip. The groups overlap and are not a project-wide total. Ruff and the repository complexity ratchet passed without changes to their thresholds.

Covered cases include exact retry, removal of the original source after freezing, store/key conflicts, job-budget continuation, real isolated subprocess execution, lost commit acknowledgement, report-write failure, damaged existing report refusal, source-pin mismatch before any work, duplicate process ownership, child cancellation, runtime mismatch and finite waiting. The native journal retains one result per registration.

Independent review subsequently passed 22 repository cases and three separately written fault witnesses at `479e3c0`. The prepared-execution clock correction at `875608e` passed nine focused preparation/review cases, including historical completed-result retrieval under clock rollback. See [the runner review](../remaining-review/runner-final-review.json) and [clock review](../remaining-review/prepared-clock-review.json). Both request schemas were exercised through preparation and the actual isolated-worker CLI. The full combined runtime is pinned separately in [local integrated validation](../../validation/local-default.json); focused counts overlap and do not qualify a later untested tree.

## Scope limits

This is an explicitly invoked local process over bounded historical research requests. It is not an installed recurring trading service. Each planned autonomous request retains its own declared account scenario; the runner does not roll cash or holdings between requests. Persistent canonical PAPER accounts are a separate explicit service. No real orders, transfers, financial authority, human delivery, source rights or prospective strategy benefit are established by this runner.

`store="live"` remains a research namespace. No public API action, execution permission, coverage floor, freshness constraint or protected research decision is widened by this implementation.
