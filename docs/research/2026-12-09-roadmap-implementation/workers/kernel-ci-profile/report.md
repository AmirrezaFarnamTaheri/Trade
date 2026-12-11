# Rust-kernel CI dependency-profile repair

## Observed failure

[Validate run 48187019224](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48187019224), rust-kernel job `147904797058`, ran against head `f4e7ee9087c14f13edb9d6e29d5d3d34f2698ef8`. Rust formatting, Clippy, kernel build and wheel installation succeeded. The whole-suite step stopped during **collection**, because `tests/test_liquidity_ladder.py` imports `hypothesis`, which was absent. The job exited 2 with three optional-module skips and one collection error; it never executed the suite. The decisive original trace is retained in `original-ci-failure.txt`.

The job installed `--group dev --group research`. Hypothesis is correctly declared in the existing **verification** group alongside CVXPY and skfolio. The main Python job and the earlier successful full local validation installed that group. Thus the local full-suite result remains valid for its recorded profile, while it did not reproduce the kernel job's smaller profile.

## Repair

The rust-kernel job now installs `--group dev --group research --group verification` before building and installing the same native wheel. This makes its whole-suite environment consistent with the Python job and keeps the property and external-oracle tests active. Runtime dependencies, the lockfile, kernel code, financial guards, test assertions, coverage floors and mutation gates are unchanged.

The minimal runtime installation remains available. The **whole validation suite** requires the verification group; this change does not declare that every test module supports a dev-only or runtime-only installation. We did not suppress collection of the liquidity module or turn the new property cases into skips.

## Reproduction and validation

An isolated worktree began at `8edd76e048ce53842eecf94cb6d807d645178c8d` with a fresh project environment.

1. `uv sync --locked --group dev --group research` installed the same locked package profile used by the failing job.
2. Collecting `tests/test_liquidity_ladder.py` reproduced the same `ModuleNotFoundError: hypothesis`, exit 2. `local-before.log` preserves that result.
3. Adding the locked verification group installed Hypothesis 6.170.23 and its peer-oracle dependencies.
4. `uv run --no-sync pytest -q -ra tests/test_liquidity_ladder.py tests/test_external_conformance.py --basetemp=/workspace/scratch/a3b28978b659/pytest-kernel-profile` passed **45 tests, zero skips**, in 4.42 seconds. This includes the property test and the live frozen external probe. `local-after.log` preserves the result.
5. `git diff --check` passed, and the dependency declaration and lockfile have no diff.

The local environment used Python 3.11.18 / uv 0.13.9; the failed runner used Python 3.11.15 / uv 0.11.23. The reproduction establishes the dependency-profile cause across these recorded patch versions; it is not an assertion of byte-identical environments. The fresh local reproduction did not rebuild the native kernel. The earlier full kernel execution with verification installed is separately retained under `workers/full-validation/`.

An initial local checkpoint-writing command used a repository-relative path from `gym-core` and failed. The collection reproduction nevertheless executed and its original log was preserved. The corrected checkpoint records that command failure rather than hiding it. No failed test run was overwritten.

## Remaining gate

The original remote job remains failed. The coordinator must publish this focused workflow repair and observe the **full remote rust-kernel job on the repaired head**. This receipt closes only the demonstrated local dependency-profile diagnosis and repair; it grants no installed-host or financial authority.

## Subsequent developer-profile isolation amendment

The CI repair above intentionally keeps the entire verification group installed. A separate developer-profile issue remained: the ordinary liquidity test module imported Hypothesis unconditionally for one property test, so users of the smaller `dev + research` profile could not collect any of its ordinary tests.

Starting from `617b36b4e5a9aee535454c71acd99958286c7a1b`, only `test_exact_conservation_and_deadline_oracle_for_late_receipts` was moved into `tests/property_stateful/test_liquidity_ladder.py`. That module follows the repository's existing `pytest.importorskip` pattern for optional Hypothesis checks and imports only the four fixture helpers from the ordinary test module. The property function and its decorator are copied byte for byte; an AST comparison also confirms the assertions, generated ranges, budgets and seeds were not changed. The ordinary module now has no Hypothesis import.

Two dependency-profile checks used the prior task's isolated project environment and explicit `PYTHONPATH` pointing to the new source worktree:

| Installed groups | Invoked checks | Observed result |
|---|---|---|
| `dev + research` | Ordinary and optional-property liquidity modules | **23 passed, 1 optional module skipped**, in 0.39 seconds |
| `dev + research + verification` | Both liquidity modules and external conformance | **45 passed, zero skips**, in 3.71 seconds |

The minimal profile was checked to contain no Hypothesis before execution. Its single skip is the optional property module; all ordinary liquidity tests executed. The full profile executes all 24 liquidity tests and 21 external-conformance checks. Both full CI jobs retain the verification group, so the relocated property test remains active there. Runtime source, dependency declarations, lockfile and workflow are unchanged by this amendment. Ruff and `git diff --check` pass.

`profile-isolation-amendment.json` retains STARTED/result observations, source identity, the matching property-body digests and the two new log hashes. `minimal-profile-after.log` and `verification-profile-after.log` preserve both outcomes. The original remote failure and earlier local failure remain untouched. Final-head remote CI still controls acceptance of the integrated branch.

### Committed-delta whitespace check clarification

A subsequent check of the actual committed delta, `git diff --check 395b717d^ 395b717d`, found one surplus EOF blank line in the newly added property-test file. The earlier working-tree check did not cover that then-untracked file; running it after a clean commit would also be vacuous. The follow-up removes only that terminal separator. Complete module AST and decorated function body (excluding terminal separator whitespace) are unchanged. The staged follow-up check (`git diff --cached --check`) and the combined committed-delta check (`git diff --check 395b717d^ HEAD`) both pass with exit code 0. The earlier 23-pass/one-optional-skip and 45-pass/no-skip test results remain applicable; no whitespace-only test rerun is counted.
