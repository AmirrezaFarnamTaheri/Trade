# Full integrated Python validation

Date: 9 December 2026 (Asia/Tehran). Execution timestamps in the receipts are UTC.

## Exact scope and outcome

**All nine local validation commands passed** against the detached source commit `f6f20afa3cbb1569f7f7364a8b637f45ad82b00f` and Git tree `8324fb114014efdca7734c6f493d3f99705859d4`. Production source, tests, contracts, executor files and workflows stayed unchanged throughout execution. This worker added only evidence records after the pin and created the receipt branch after all commands completed.

| Profile | Main tests passed | Subtests passed | Skipped | Failures / errors | Pytest elapsed |
|---|---:|---:|---:|---:|---:|
| Default Python, with coverage | 3,369 | 35 | 11 | 0 / 0 | 246.39 s |
| `GYM_RUST_KERNEL=1` | 3,369 | 35 | 11 | 0 / 0 | 162.79 s |

These are overlapping executions of the same suite, not 6,738 distinct tests or independent market observations. Pytest 9's JUnit report includes the 35 subtests as extra entries: 3,404 passed entries and 3,415 total entries in each XML document. Initial machine receipts retained those XML aggregates under generic labels; `test-count-basis-amendment.json` records the exact interpretation without replacing those original receipts.

## Coverage gates

The existing `.github/workflows/validate.yml` floors and include patterns were used without modification. Default-profile line coverage is:

| Gate | Covered / executable lines | Measured coverage | Required floor | Result |
|---|---:|---:|---:|---|
| Domain | 13,269 / 14,129 | 93.91% | 93% | PASS |
| Entire active package | 39,953 / 45,126 | 88.54% | 86% | PASS |
| Five listed forward modules | 891 / 1,222 | 72.91% | 50% | PASS |

The five forward modules are `champion_forward_journal.py`, `champion_forward_scorer.py`, `champion_v2_journal.py`, `operational_health.py`, and `gru_engine.py`. Coverage CLI output rounds the core and forward totals to 89% and 73%; the table uses the exact line counts from the JSON report. That report and the coverage database are hashed in `verification.json`; complete command output is retained under `evidence/`.

## Other gates and explicit skips

Ruff over all `src` and `tests`, the simulator C901 ceiling, and the repository complexity ratchet all pass. The ratchet reports zero functions above 20 and zero problems. The full suites include architecture, frozen-source, import-boundary, financial, evidence, recovery and scientific-governance tests available on this Linux host.

Each suite skips exactly 11 Windows-only cases: scheduled-task tools (2), PowerShell publication self-check (2), manifest byte binding (1), Job Objects (1), and DPAPI (5). These are not qualified by a Linux skip; remote Windows CI and actual installed-host qualification are separate evidence. Three existing `aiohttp` deprecation warnings occur in each suite and are preserved in the logs.

## Reproduction and interruption recovery

The worker created `/workspace/scratch/a3b28978b659/final-validation` as a detached Git worktree from the pinned commit. It used the existing project environment through its explicit Python executable and `PYTHONPATH` pointing to the pinned worktree's `gym-core/src`. Only `coverage==7.6.10` was added with `uv pip --no-deps`; no environment sync, lockfile change or removal of the installed native kernel occurred. `runtime-identity.json` records Python, native-binary, project-lock and workflow hashes; `checkpoint.json` records exact package versions.

Default and native profiles ran concurrently with distinct `--basetemp`, `TMPDIR`, `COVERAGE_FILE`, logs and JUnit paths. The original 5 GiB disk guard was preserved. Every command has a STARTED receipt written before execution and a separate terminal result with exact arguments, environment, source identity, exit code, elapsed time and log hash. An unfinished STARTED record would remain unfinished; no successful rerun has replaced a failure. No command failed and neither suite was rerun.

A resumer should read `verification.json`, `test-count-basis-amendment.json`, `runtime-identity.json`, the paired attempt records and `checkpoint.json`, then verify the retained log hashes. Successful logs and all skip/warning summaries are committed; large raw JUnit and coverage files remain at their recorded scratch paths with hashes. The committed logs preserve the decisive outcomes even if those larger intermediates disappear.

## Qualification boundary

This is independent cross-worker test execution on a pinned Linux source checkout. It is not externally authorized human review, final-head remote CI, a real-browser result, an actual Windows installed-host qualification, actual legal or data-rights verification, prospective task efficacy or permission to operate financial accounts. The coordinator's later source changes require their own applicable validation. The separate Rust-workspace receipt is owned by the coordinator and is not included in these Python counts.
