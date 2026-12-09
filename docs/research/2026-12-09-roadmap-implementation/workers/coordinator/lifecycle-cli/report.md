# Thesis lifecycle workbench integration

`gymctl workbench thesis-lifecycle ROOT REQUEST --store demo|live --evidence-root PATH` exposes the existing lifecycle service. The explicit evidence path is optional and accepted only for evaluation. Strict JSON cannot nominate a path. Missing source journals produce retained abstention; missing queue registries are never initialized. The workbench guide describes every action, exact retry, declared capacity, terminal obligations and remaining external gates.

The focused final invocation passed **81 tests**, including the lifecycle service, arithmetic witnesses, all workbench interfaces and architecture/import boundaries. Five new CLI cases cover native evidence receipt/retry, source bytes remaining unchanged, missing evidence, missing queue registry and disallowed path inputs. The successful receipt binds the uncommitted command/test bytes by SHA-256; the following commit preserves those same bytes. Ruff and C901 (maximum 20) also passed. Final full-suite validation is recorded separately.

Two unsuccessful coordinator invocations remain recoverable:

- `focused.json`: collection failed with exit 4 because the command named the nonexistent `test_domain_service_imports.py`; no tests ran. Corrected to the repository's `test_import_boundaries.py`.
- `focused-corrected.json`: 80 passed, one failed because a synthetic thesis fixture used its fixed historical expiry with the current clock. The test now uses the existing fixture clock, consistent with the native-evidence CLI case. Production clocks and expiry validation were not changed.

Their raw logs are preserved losslessly as `.log.gz`; the original receipts' `output_sha256` values refer to decompressed bytes. `focused-final.json` and `focused-final.log` contain the corrected successful invocation. These are retained attempts, not independent samples of economic or scientific usefulness.
