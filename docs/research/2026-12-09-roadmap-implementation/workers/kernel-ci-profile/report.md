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
