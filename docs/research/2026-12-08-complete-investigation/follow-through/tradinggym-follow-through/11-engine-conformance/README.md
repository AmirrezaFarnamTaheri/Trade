# Reproducing the bounded experiment

Read `REPORT.md` first. The adoption result is **DO_NOT_ADOPT_UNMODIFIED** for the exact pinned configuration. The frozen trace, independent oracle and expected results are already present; do not regenerate or revise them to fit an implementation.

Use a copy of this directory so completed receipts are preserved. The external environment is disposable and excluded from deliverables.

```bash
uv venv --python python3.11 venv
uv pip install --python venv/bin/python -r requirements-lock.txt
export GYM_PYTHON=/absolute/path/to/Trade/gym-core/.venv/bin/python
export GYM_SOURCE=/absolute/path/to/Trade/gym-core/src
"$GYM_PYTHON" run_experiment.py
"$GYM_PYTHON" compare.py
```

`GYM_PYTHON` must provide the project's existing dependencies. The native adapter imports the hash-verified `native-sim-frozen.py` under its ordinary `gym.domain.sim` module name; supporting native modules come from `GYM_SOURCE`. Use the source revision and final change packet identified by the parent follow-through report. This frozen snapshot deliberately predates the separate CashBook guard change and exists only to preserve the experiment's source contract.

`external_adapter.py` asserts NautilusTrader 1.221.0. It uses no venue connection, adapter credentials, broker account or network market data. The only network operation in setup is dependency installation. `run_experiment.py` writes each case's JSON/log and a gradually updated execution log. `compare.py` reads those receipts without rerunning engines and compares them with the independent oracle.

Key files:

- `trace.json`, `oracle.py`, `expected.json`, `freeze.json`: immutable experiment definition and pre-observation binding.
- `source-fingerprints.json`, `native-sim-frozen.py`, `source-churn-recovery.json`: exact source recovery evidence.
- `environment.json`, `requirements-lock.txt`, `sources.json`: dependencies, license and primary sources.
- `raw/run-1`, `raw/run-2`: authoritative repeats; earlier `initial-run-*` files are retained separately.
- `comparison.json`, `effort-and-runtime.json`, `REPORT.md`: structured results, measured resource/time evidence and interpretation.

No native or external production code is changed by the runner. Reset/replay and in-process streaming are the only lifecycle probes; there is no claimed durable crash-recovery or live-trading validation.
