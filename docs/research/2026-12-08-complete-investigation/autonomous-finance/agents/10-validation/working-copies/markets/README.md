# Reproduction and evidence class

## Independent Phase A mechanism demonstrations
Run `python mechanisms.py` in this directory. The script reads `mechanisms-config.json` and writes `mechanisms-results.json`. There are three AMM scenarios and two fixed-cost yield scenarios. All amounts/rates/reserves are hypothetical. No network, historical prices, accounts or credentials are used. The output is a mechanism demonstration, not profitability, real exit capacity, detector validation or a current rate quote. V2-style pool assumptions are explicit; V3/V4, other venues, gas, MEV and malicious token execution are outside scope.

## Authorized Phase B dimensional probe
Run `python -B project-nav-probe.py`. It imports the exact local main and unmerged repair source snapshots with bytecode writing disabled, compares three USD/USDT basis inputs to a dimensional oracle, and saves `project-nav-probe-results.json`. It does not modify either checkout or make external calls. Exact commits/source hashes are recorded. The result verifies the narrow arithmetic difference, not operational readiness.

Independent central review remains requested for both demonstrations and their interpretation. No broad test suite was rerun by this specialist.
