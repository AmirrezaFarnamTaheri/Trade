# PORT-EXP-01 results — synthetic mechanism evidence

Protocol SHA256 `86936b9112629d4ec92ac0a2704a55ddb3640d5525d1cb4b795438efe761b004` was frozen before code execution. `run-manifest.json` records timestamps, source/config/result hashes and package versions. The economy has100 CU initial capital,45 CU dated liabilities, a required purchase, a premium/collateral-bearing hedge, a10 CU cash floor and global cash/factor/gross/net/counterparty limits. All opportunities are deterministic and disclosed at t0. Four arbitrary equal periods do not constitute a year.

| Policy | A | B | C | D | Feasible | Terminal cash CU |
|---|---:|---:|---:|---:|---|---:|
| Obligations only |0|0|0|0|Yes|55.500000|
| Fixed allocation |20|20|15|5|Yes|59.650000|
| Independent maximal sleeves |45|35|40|30|No|Not attainable|
| Feasible per-period-return ranking |5.05|35|40|0|Yes|59.556000|
| Joint allocation |26.072368|35|17.039474|0|Yes|60.701053|

Joint allocation gains1.1450526 CU relative to feasible ranking, under exactly the same declared constraints. The result is a coordination mechanism, not alpha. Do not describe terminal cash as a return:45 CU has already left the portfolio for liabilities. The static allocation also beats the active ranking heuristic here, a useful negative finding.

## Independent mathematical checks

The exact objective bound over base55.5 is4941/950=5.2010526316. Multipliers3/95 on the t3 cash inequality,42/475 on the t2 factor inequality and147/4750 on B<=35 reproduce A/B/C objective coefficients and exceed D's coefficient by329/9500. All multipliers are nonnegative. The feasible solution A=3963/152, B=35, C=1295/76, D=0 attains the bound, giving an exact rational duality gap0. A separately implemented vertex enumeration and SciPy/HiGHS LP agree to approximately2.04e-14 in floating-point objective.

These independent algorithms were written by the same specialist. Independent mathematical implementation is not independent reviewer authorship; root's assignment10 challenge is still required. Runtime was approximately0.20 seconds for this tiny test and is not a production benchmark.

## Preregistered stress replays

| Stress | Frozen base plan failure | Stress known at t0: feasible terminal CU |
|---|---|---:|
| B settles at t2 instead of t1 | t1 cash floor gap19.111842 |60.102503|
| B earns0% instead of3% | t3 cash floor gap1.05 |59.617895|
| t3 liability rises20→30 | t3 cash floor gap10 |50.257887|
| Hedge loses factor effectiveness | factor excess3.572368 at t0 and10 at t2 |59.721429|
| Gross cap falls90→50 | gross violations at all dates0–3 |58.934862|

The stress counterfactual assumes stress knowledge at t0. It is not evidence that a realized controller can anticipate shocks or undo prior capital commitments. A cash-floor breach may be a reserve failure rather than a missed liability; the test does not simulate emergency discretionary cancellation or default allocation. A real system needs authorized contingency actions and conservative uncertainty bounds.

## Netting, hedge and reservation subcases

Same-owner/account purchase10 and sale15 reduce external turnover25→5 through an internal attribution transfer10 and external sale5. With0.001 CU proportional cost per unit, cost falls0.025→0.005 CU. Actual units55 equal sleeve attribution50+5; the internal transfer creates no P&L. Incompatible owner/account netting is rejected by the design case. Removing the protected10-unit hedge would raise factor45→55 above cap50 and is rejected.

Two12 CU requests against30 CU cash and12 CU obligation buffer cannot both reserve. A simple atomic version/idempotency mechanism accepts the first, rejects stale/insufficient second admission, does not re-spend on retry, retains resources through cancel-pending/clock expiry, and releases only after acknowledged cancellation. A partial fill8 leaves4 reserved and12 protected. Exact event logs are in raw-results.json. These are arithmetic assertions and a small state machine, not financial-grade software.

## Reproduction

Run `python run.py` in this directory (Python3.12.16, NumPy2.3.5, SciPy1.17.0 in the recorded environment). Run `python plot.py` for the PNG/SVG. No randomness, network, market data or project module is used. Reproduction regenerates output files; frozen protocol and independent baseline remain unchanged.

Limitations: deterministic returns, one currency/account, linear principal-based exposures, continuous sizes, no taxes, order impact, hidden liquidity, stochastic margin, or full execution/settlement state. The study establishes feasibility/oracle behavior, not expected returns, financial readiness or deployment permission.
