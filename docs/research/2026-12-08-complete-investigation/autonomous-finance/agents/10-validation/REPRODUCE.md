# Reproduction and immutable evidence

The accepted reviewer outputs are `review-results/authority-portfolio.json`, `adaptive.json`, `cadence-investment-forecast-markets.json`, `execution-risk.json`, `data.json`, `economics.json`, and the copied independent monitoring receipts. `monitoring-output/` retains its frozen first run, all first-alarm/delay arrays,256-sequence noise audit, summaries and manifest. Input manifests identify original/copy hashes; baseline freeze identifies the independent-start boundary.

To repeat, use a **new copy of this reviewer directory** with separately named output destinations. The six `review_*.py` programs read copied study artifacts and exclusively create results. Preserve original code/results; do not remove accepted evidence merely to make a rerun succeed. Any altered reviewer output destination should have a separate code/run hash receipt. Never change source-study frozen inputs to reproduce a preferred conclusion.

Adaptive review fits no new candidates: it reads retained policies and paths, independently reconstructs all existing episode core metrics and computes an exact rational oracle. Cadence review reconstructs existing tapes. Portfolio/execution/risk use finite calculations and retained event records. No broad project tests, network or trading interfaces are required.

The monitoring program verifies frozen protocol/config/code and refuses an existing output directory. Its root reviewer checked existing seeds/records and did not add trials. Accepted outputs remain unchanged, including tiny raw interval-rounding and a95% interval missing exact truth.

The two `build_*.py` files document initial register assembly. Authoritative JSON registers include later independent-monitoring amendments; do not overwrite final registers with an earlier template without retaining those receipt fields.

Reviewer dependencies: Python, NumPy, pandas, SciPy, jsonschema and standard-library Fraction/Decimal. Current runtime versions are in manifest.json; source-study versions remain in their preserved manifests. No external financial dataset is needed.

Final-stage `review_data.py` and `review_economics.py` use only retained copies. They create no new random draws or fitted candidates. DATA reconstruction uses analytic likelihood factorization, existing raw draws/counts, exact binomial recurrence and a separately labelled source-authority witness. ECON reconstruction uses separate dollar ledgers and exact rational invariants, not author imports. `review-stage4-freeze.json` is a post-inspection review-code freeze, not a preregistered financial study. `review-stage4-amendment.json` preserves the old staged placeholder and replacement IDs. Initial handoff artifacts are under `handoff-snapshots/initial`; do not overwrite that snapshot.
