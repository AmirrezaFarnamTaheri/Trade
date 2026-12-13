# Horizon review checkpoint

Base: `d6148a96f7b22cd7c5d7832b47784dae272a1373`.

The recovered continuation already implements immutable holdings/evidence review, literal/numeric event rules and documentary horizon routing. This worker adds a separate **observational financial resource scenario** that calls the existing native `CapitalArbiter` and `holding_exposure`, binds the canonical account revision, and retains an immutable research receipt. It does not create a competing balance store or execute an order.

Public seam: `gym.services.portfolio_horizon_review.assess_portfolio_horizons(root, request, store="demo")`.
Schema: `tradinggym-portfolio-horizon-review/1`.

The initial public test failed at collection because the service did not yet exist. After implementing the vertical service slice it passed. The expanded 20-case public suite found that invalid empty journals inherited a native account-read lock-file side effect. An existing-schema read-only preflight was added before any account lock/writer; all 20 cases now pass. The journal bytes remained unchanged even in the failed witness.

Implemented scope:

- Rank declared purposes before exact declared value per capital-time using `CapitalArbiter`.
- All-or-nothing ENTRY/HOLD/EXIT scenario selection; conflicting asset intentions remain unresolved, repeated ENTRY preserves existing holdings, duplicate selections cannot consume an asset twice.
- Native available USDT6, treasury holds, caller-declared additional cash floor, total/objective entry budgets and fixed noncash gross exposure cap.
- Native positive available/reserved/transit/unsettled holdings count in exposure. Missing marks keep exposure unknown and block new entries. Proposed exits never release actual cash or risk capacity.
- Exact integer/fraction arithmetic and conservative rounding to a whole quote quantum.
- Point-in-time account/request/mark clocks, proposal freshness, account-revision compare-and-swap on publication, immutable identity/retry and historical snapshot-based response verification.
- Native pending orders, treasury movements, registered unfinished actions, access constraints and reconciliation breaks cause abstention.

Final scoped implementation: 43 horizon cases plus dependent instrument/transfer cases and two independent transfer-marker regressions passed as a **99-test cohort in 59.67 seconds**. The cases include saved-record/restart/race/publication failures, read-only workspace summaries, /2 SOL6 scales and pinned fees/expiry, historical pending-transfer barriers and exact native closure validation. Ruff passed; the unchanged complexity ceiling reports zero functions above 20 and zero problems. `validation.json` pins all six changed source/test files and the lockfile, with the exact retained output in `scoped-tests.log`.

The independently supplied marker witness exposed a same-family terminal-marker bypass. The shared pending-transfer helper now requires both verified native account effects; malformed markers remain unfinished. Root owns central CLI/API/UI wiring, complete-suite/CI acceptance and publication. Root's spot48d5276 and paired-transfer16067b2 dependencies were applied locally as608bd10 and6970beb solely for integration validation. The coordinator and independent worker will review the final integrated source.

Protected decisions: original STRAT-04 runtime gate, RL0/RL1 `NO_ADOPTION`, external-engine `NO_RUNTIME_REPLACEMENT`, and the February 2027 checkpoint remain unchanged. Declared proposal values/quotes are unqualified scenarios, not authenticated observations or calibrated forecasts. A selected scenario grants no strategy eligibility, capital lease, financial write or promotion authority.
