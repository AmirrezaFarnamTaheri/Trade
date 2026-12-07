# Training and execution revisions

[Training and policy audit](training-revision-findings.md) covers the original revision. [Training techniques and split sensitivity](training-techniques-findings.md) covers the subsequent comparisons. Both are development studies.

| Module | Responsibility |
|---|---|
| `data.py` | Development bar loading, label maturity, shared folds, feature summaries and scaling |
| `training_revision.py` | Shared neural fit loop, checkpointing, forecast scoring and simulated trade scoring |
| `training_techniques.py` | Batch order, scaling, optimization, cost-aware forecasts and an alternate architecture |
| `split_diagnostic.py` | Matched comparison of random, purged and strictly prior training sets |
| `temporal_conv.py` | Causal convolutional predictor used by the architecture comparison |
| `rl_revision.py` | Allocation transitions and paired order-timing fits |
| `timing_stability.py` | Order-timing sensitivity to individual UTC days |
| [Results](results/) | Machine-readable reports with data source digests |

Run the modules from the parent study directory with the project's Python environment and `gym-core/src` on `PYTHONPATH`. The findings pages list the commands and required cache files. The parent directory holds the earlier frozen replay inputs and manifests.

Set `OPENBLAS_NUM_THREADS=2` and `OMP_NUM_THREADS=2` to reproduce the recorded forecast artifacts. Changing the thread count can change floating-point rounding and the logistic optimizer's stopping point.
