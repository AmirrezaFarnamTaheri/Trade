# PORT-EXP-01 — Preregistered synthetic cross-horizon allocation and conflict experiment

**Version:** 1.0. **Date:** 2026-12-08. **Evidence class:** synthetic mechanism demonstration, not alpha, historical simulation, market validation or production readiness. **No project code/data.**

## Questions and hypotheses

1. Does a common dated cash-flow optimization outperform a feasible rank-and-fill heuristic in its own declared deterministic objective while preserving identical hard constraints?
2. Do independent sleeve requests create capital or exposure infeasibility when their local requests are aggregated?
3. Can an independent analytical dual bound and separately implemented vertex enumeration verify the joint LP optimum?
4. Do atomic reservations and explicit hedge/netting semantics prevent double commitments and silent hedge removal?
5. Which fixed-plan obligations fail under explicitly specified timing/return/liability/hedge stress, and what is feasible if that stress was known at decision time?

Success does not establish predictive edge. A solver result is accepted only with feasibility and independent certificate. Negative results and implementation corrections will be preserved.

## Deterministic economy, all known at t0

Dates are t=0,1,2,3,4 with arbitrary equal duration; they are not a calendar year. Currency is synthetic CU. Capital is 100 CU, all settled at t0. No borrowing, external inflows, or forced early liquidation is allowed. No cash interest. Positive investment quantities are continuously divisible. All returns below are net contractual synthetic payoffs, available once at their stated entry date; no automatic renewal.

| Opportunity | Decision quantity | Entry | Settled maturity | Capacity | Net payoff |
|---|---:|---:|---:|---:|---:|
| Long strategic A | A | 0 | 4 | 45 | 1.12 A |
| Short B | B | 0 | 1 | 35 | 1.03 B |
| Tactical C | C | 1 | 3 | 40 | 1.06 C |
| Swing D | D | 2 | 4 | 30 | 1.05 D |

Additional non-discretionary commitments: hedge premium 1 at t0; hedge collateral 5 at t0, returned t4; hedge reduces factor exposure by 10 throughout dates 0–3 and adds gross notional 10; liability 25 at t1; pre-authorized execution obligation to buy asset M for 15 at t2, settled receipt 16.5 at t4; liability 20 at t3. M has factor exposure 12 and gross/net notional15 while held. Cash after all obligations and discretionary entries at each date 0–3 must be at least10. Liabilities and M are not optimized away. M's purchase cash is reserved in the dated plan, rather than subtracted twice as both cash and asset.

Goal: maximize true terminal cash at t4 after liabilities, premium and all maturities. Base terminal cash is 55.5 + .12 A + .03 B + .06 C + .05 D. Baseline obligations alone terminal55.5; this is not a return, because45 was withdrawn as liabilities.

## Cash constraints

With variables x=(A,B,C,D), base cash floors imply:

- t0: A+B <=84.
- t1: A+C-.03B <=59.
- t2: A+C+D-.03B <=44.
- t3: A+D-.03B-.06C <=24.

These inequalities will be checked against a separately implemented cash event simulation.

## Global exposure constraints

Measure current synthetic exposures in fixed principal/notional units, not mark-to-market. This simplification is a limitation; no stochastic price gaps are modeled.

Factor beta vector A=1, B=.5, C=.7, D=.6, M=.8; hedge=-10; global upper factor bound40 at every date:

- t0 A+.5B<=50.
- t1 A+.7C<=50.
- t2 A+.7C+.6D<=38.
- t3 A+.6D<=38.

Gross notional limit90: A+B+10<=90; A+C+10<=90; A+C+D+25<=90; A+D+25<=90.

Signed net notional upper70 (no short assets besides the fixed hedge): A+B-10<=70; A+C-10<=70; A+C+D+5<=70; A+D+5<=70. Lower bound -20 is nonbinding but checked.

Counterparty X carries A and C, so A+C<=55 when overlapping. Counterparty Y carries B/D (non-overlapping), each limited35. M and hedge sit with separate hypothetical counterparties; no cross-counterparty margin netting. Cash/account risk is not otherwise modeled.

## Predeclared policies

1. **Protected no discretionary action:** A=B=C=D=0; all fixed obligations still happen.
2. **Static feasible allocation:** (20,20,15,5). No tuning after results.
3. **Independent sleeve requests:** (45,35,40,30), diagnostic only; report infeasibility and never label its apparent terminal value as attainable.
4. **Feasible repeatability-naive ranking:** geometric per-period return ranks B, C, A, D; greedily maximize each quantity in that order while fixing prior decisions and retaining the complete same feasibility constraints. This is an intentionally flawed opportunity-ranking baseline, but unlike policy3 it has the full admission gate. Future C is reserved before A; hence it is implementable with all opportunities disclosed at t0.
5. **Joint multiperiod LP:** scipy.optimize.linprog HiGHS maximizes the exact terminal objective under all constraints. This one-shot deterministic plan is equivalent to MPC with no new information; do not claim a learning benefit.
6. **Independent vertex oracle:** enumerate sets of four active inequality boundaries; solve their intersections and evaluate all feasible vertices with no optimizer calls. Same declared economic specification, independently constructed mathematical constraints.
7. **Independent analytic dual certificate:** combine the t3 cash inequality and t2 factor inequality and B<=35 with nonnegative multipliers chosen to match A,C,B objective coefficients. The resulting coefficient on D must dominate .05. Feasible solution attaining the bound certifies global optimality. Compute exact rational coefficients and solution separately with fractions; no LP solution is read by this oracle.

## Predeclared stress cases

Each stress first replays the frozen base joint plan without retroactive decisions, recording every floor/limit violation. Then resolve the corresponding changed LP *as if the stress had been known at t0*. Report the latter only as a stress-aware planning counterfactual, never as a realized adaptive policy or foresight-free strategy.

- B settlement delayed from t1 to t2, same total payoff. t1 cash changes to69-A-B-C.
- B return zero instead of3%; payoff1.00 B at t1 and objective coefficient0.
- Liability at t3 increases by10 to30.
- Hedge factor effectiveness falls from10 to0, same premium/collateral and gross notional.
- Gross-notional cap decreases from90 to50.

All stresses are mechanistic, selected in advance, not sampled market probabilities. Do not compute Sharpe, CAGR, p-values or statistical significance from these deterministic paths.

## Conflict and ledger subcases

**Order netting:** Actual holding U=60 at price1; strategic attribution40, swing20. Same owner/account/instrument/settlement. Strategic requests+10, swing-15. An approved internal allocation transfer10 and external sell5 should end at actual55 with attribution50+5. Separate execution turnover25 versus net external5; proportional cost.001/CU gives explicit savings. Internal transfers generate no financial gain. Repeat with different beneficial owners/accounts; refuse internal netting.

**Hedge protection:** After the netting subcase U=55 and hedge=-10 give factor45 under cap50. A tactical proposal to buy10 hedge units would remove the hedge and increase factor55; reject on protected-purpose authority and global factor limit. Do not treat hedge cancellation as a harmless net trade.

**Reservation race/replay/cancel:** Initial settled cash30 with dated obligation buffer12; available18. Two requests12 each share a stale snapshot. A naive local admission accepts both, leaving6 unencumbered; atomic CAS reservation admits the first and rejects the second. Repeating the accepted idempotency key cannot consume additional capital. Sending/uncertain cancellation/clock expiry cannot release an active reservation. Confirmed cancellation releases it; subsequent independent request can then be admitted. Additional partial-fill subcase converts8 of a12 reservation to actual cash debit/asset credit, with4 still reserved until cancellation acknowledgment; liability buffer remains12. All events will be logged.

## Metrics and stopping criteria

For each policy: allocations, terminal CU, every cash date, liability and execution completion feasibility, minimum cash, exposure maxima, rejected/infeasible constraints, objective gap to oracle, solver status, enumeration feasible-vertex count, and analytical gap. For subcases: actual/sleeve conservation, external turnover/cost, buffer coverage, duplicate admission count, rejected hedge actions, reservation balance over events.

Acceptance: LP and analytic objective absolute gap<=1e-8; allocation feasibility violations<=1e-8; independent vertex objective gap<=1e-7; netting identity and ledger conservation exact within1e-10; no successful duplicate commitment, premature release or unauthorized hedge removal. Any failure is a negative result requiring a separately documented correction; protocol cannot be silently edited. Record Python/package versions, input/config hashes, source hashes and raw JSON/CSV. Stop after these cases; no parameter search.

## Limits

Perfect deterministic disclosed payoffs, linear factor approximations, one currency/account, continuous lots, no taxes, market impact, stochastic liability, intraday margin movement or uncertain fills in the allocation LP. Settlement/cancel tests are isolated state machines, not a financial-grade event-sourced ledger. The experiment tests coordination and feasibility only. It cannot determine whether any live strategy has alpha or whether any implementation is operationally safe.
