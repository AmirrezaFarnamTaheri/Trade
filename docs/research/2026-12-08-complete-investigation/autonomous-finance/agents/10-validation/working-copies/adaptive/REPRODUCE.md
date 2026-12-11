# Reproduce the accepted synthetic experiment

The immutable accepted artifacts are already present. Do not delete, overwrite or silently modify them.

Create a separate empty directory and copy only these four accepted input files into it: `experiment-v2.py`, `experiment-config.json`, `experiment-protocol.md`, and `experiment-amendment-v2.md`. Do not copy existing freeze or output files into the new run directory. Run, in order:

```bash
python experiment-v2.py freeze
python experiment-v2.py verify
python experiment-v2.py train
python experiment-v2.py evaluate
```

The script resolves its output paths relative to its own location. It refuses to overwrite an existing freeze, training directory, selection freeze or final directory. The runtime used for accepted results was Python 3.12.16, NumPy 2.3.5 and SciPy 1.17.0. No GPU, network, real financial data, credentials, venue connector or RL framework package is used.

Compare numerical arrays and metric values as well as inputs, not merely compressed-container file hashes: generated archives and timing/timestamp metadata can differ across executions even with the same numerical result. Protocol/input hashes are the scientific identity. The accepted full result manifest records exact bytes for the retained original run.

## Evidence locations

| Artifact | Purpose |
|---|---|
| `independent-baseline.md` / `baseline-freeze.json` | Independent design before project inspection |
| `experiment.py` / `experiment-freeze.json` | Original v1, retained after structural verification failure |
| `failed-executions.json` / `experiment-amendment-v2.md` | Failure and pre-fitting correction chronology |
| `experiment-v2.py` / `experiment-freeze-v2.json` | Accepted immutable code and input hashes |
| `experiment-output-v2/verification.json` | DP/LP, analytic and hard-gate checks |
| `experiment-output-v2/training` | Shared raw training data, all 15 Q candidates, empirical models, controls and validation paths |
| `experiment-output-v2/training-trial-census.json` | All original Q trials and validation scores |
| `experiment-output-v2/selection-freeze.json` | Selected rate and all training/validation hashes before final generation |
| `experiment-output-v2/final/paths-*.npz` | Complete final exogenous paths, identical across policies within each case |
| `experiment-output-v2/final/episode-results.csv.gz` | 573,440 episode-policy records |
| `experiment-output-v2/final/ledger-traces.csv.gz` | First 16 full ledger paths for every policy/case |
| `experiment-output-v2/final/summary.json` | Aggregates, paired comparisons and exact expected static-policy values |
| `experiment-output-v2/final/result-manifest.json` | Hashes of accepted final artifacts and scope |

Every other policy trajectory can be reconstructed from its frozen table or specified causal EWMA rule and the retained complete exogenous paths. This reproducibility does not establish market realism, financial safety or independent authorship. Assignment 10 is the separate challenge workstream.
