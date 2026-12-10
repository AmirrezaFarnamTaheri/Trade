# Canonical PAPER treasury operations

Source baseline: `f3f5fefdf7c093f0b9199f065af21ec8450255c4`.

## Checkpoint

Implementation is in progress. The first slice separates the immutable opening declaration from a versioned current treasury contract and explicit cash movement history. Legacy states without the new field still derive their original reserve, while new account responses expose verified owner/mandate and current treasury metadata. Native decisions and read-only liquidity assessments use the current contract.

Intended next slices are explicit reserve replacement, liability payment initiation/acknowledgment, separate USDT external transfer legs, and atomic recovery witnesses. All financial effects remain simulated PAPER effects with no venue API calls.

The pinned root CPython 3.11.18 environment was restored without source/lockfile changes. The first combined treasury/account/recovery/bridge slice passed 71 tests in 50.46 seconds, with full focused Ruff and unchanged complexity ratchet (zero functions above 20). A later redundant invocation omitted PYTHONPATH and failed collection against the root checkout; it did not test this worktree. No thresholds or guards have been changed.
