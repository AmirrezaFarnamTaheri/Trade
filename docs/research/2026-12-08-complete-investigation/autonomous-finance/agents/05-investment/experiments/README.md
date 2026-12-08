# Reproduce the isolated investment mechanisms

All inputs are fictional. No project imports, network, accounts, credentials or trading are used.

## Retained first-run artifacts

- `protocol.md` and `cases.json`: frozen before implementation/execution; verify against `protocol-freeze.json`.
- `run_mechanisms.py`: standard-library implementation with Decimal DCF and separate Fraction reverse-polynomial oracle.
- `raw-results.json`: all 21 fixed case rows, 9 sensitivity rows, wrong comparator values, negative-case retention, code hash and first-run time.

To preserve the first-run evidence, copy this experiment directory to a new scratch replay directory and run `python run_mechanisms.py` there. The script writes `raw-results.json` in its own directory. Compare every case and sensitivity result; runtime timestamp is expected to differ. Do not overwrite or edit the retained first-run evidence to obtain a pass.

The constant cashflow case has exact enterprise value 1000, equity 800 and per-share value 16 under the declared assumptions. The nine varying-cashflow grid values have an independently formulated rational oracle. These are arithmetic checks, not independent researchers.

## Thesis contract verification

Copy the complete `05-investment` directory to a separate replay directory, then run `python thesis_contract.py`. This requires the `jsonschema` version recorded in `runtime.json`; it validates one fictional positive example and 14 negative mutations. It writes `contract-validation.json` in the replay copy. The schema is a proposed design and the validator is bounded, not a production entitlement/security/legal-reasoning system.

`build_contract_artifacts.py` reconstructs the schema/example from the retained experiment output and fictional fixtures; `build_recommendations.py` reconstructs the recommendation register from its authored content and reads the central recommendation schema for required fields. Neither builder is needed to reproduce the experiment arithmetic or contract check.

## Evidence limits

21 fixed cases plus 9 grid rows do not constitute a statistical backtest or profitability estimate. The 15 contract checks do not prove complete semantic correctness, authentic issuer rights, forecasting calibration, legal scope or funded safety. No trial was tuned against real returns. All planned cases passed; unresolved real-world questions remain in `open-questions.md` and `negative-findings.json`.
