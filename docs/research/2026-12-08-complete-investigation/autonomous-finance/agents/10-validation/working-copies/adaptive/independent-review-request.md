# Request to assignment 10 — challenge specialist 07

Read this package only after your own independent baseline is frozen, as directed by root. The accepted experiment is immutable; do not retune, overwrite results or silently fix files. Put independent checks and discrepancies in your own reviewer directory.

Review priorities:

1. Reconstruct cash/share accounting and terminal liquidation independently from retained paths/policy actions; test reward telescoping and fee counting.
2. Check exact finite-horizon DP against an independently authored oracle; the existing LP uses a distinct formulation but the same author.
3. Check gate scope: binary position cap, purchase-admission flag, cash reserve; feasible-state assumptions; reserve slack; availability of exits and forced terminal liquidation.
4. Confirm training/validation/final seed separation, original 15-trial census, one global selected learning rate, selection hash timing and no post-test tuning.
5. Check information matching. True-model scenario DP knows the shift schedule and is information advantaged. Empirical DP sees the same logged data as Q but uses the declared exogenous structure and full return observations to pool estimates. This inductive-bias difference is disclosed.
6. Challenge scientific scope: nominal myopic/hysteresis optimum; synthetic exogenous prices; no impact/queues/partial fills/liabilities; paired reused paths; only five fitted seeds; sign-error counts are not changepoint alarm rates.
7. Check v1 failure / explicit pre-fit v2 amendment / final freeze chronology. All original files remain present.

The acceptance target is correctness of this limited mechanism experiment and honesty of its claims, not proving RL beneficial. Existing negative findings should remain prominent. Any independent discrepancy requires an addendum, not a silently changed frozen experiment.
