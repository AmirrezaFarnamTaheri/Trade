# ECON-X01 — Registered economic feasibility mechanism experiment

**Registration stage:** before execution; independent baseline already frozen.  
**Evidence class:** deterministic hypothetical cost/capital/capacity arithmetic. No financial-return samples, backtest, actual positions, credentials, protected cohort or empirical alpha estimation.  
**Inputs:** `assumptions.json`. **Production model:** `economic_model.py`. **Independent exact oracle:** `exact_oracle.py`. All scripts require only Python standard library. Monetary inputs are USD planning assumptions, not vendor quotes and not facts about owner resources.

## Questions and hypotheses fixed before running

1. How do cash outlay and full recurring resource cost differ across six alternative scopes? Hired labor and unpaid owner labor are distinct.
2. How much annual gross benchmark-relative edge on active equity is arithmetically required to cover execution, actual financing, reserve-relative drag and fixed resources at each stated equity level?
3. For each gross-edge hypothesis, is the minimum-equity cost bound below both liquidity/capacity bounds? Empty intervals must be retained. No finite equity rescues a nonpositive variable surplus.
4. How do side costs, liquidity and labor assumptions alter feasibility? Scope is the fully enumerated grid declared in JSON, not adaptively selected favorable cells.
5. How do reserve shares and benchmark choices change gross-edge hurdles? All-reserve and active-sleeve benchmarking are not silently conflated.
6. How many nominal people are implied by continuous staffing, both pooled and separate-role rounding, and leave/absence assumptions? Pager duty is conceptually distinct.
7. Can a sleeve pre-fund an assumed linear collateral/variation-margin scenario without immediately available external reserves? Preserve failures.
8. What verified hours or hypothetical retained paying-user counts would cover research/intelligence resource costs? These are benefit hurdles only, not saved hours or demand observations.
9. How do market/horizon/strategy combinations and agent-pair topology multiply the scope of potential interactions? Count possibilities; do not equate them to actual tests or revenue.

## Methods and endpoints

The production implementation uses ordinary floating-point arithmetic. The independent oracle uses exact rational arithmetic from the same declared inputs, without importing production code. It reconstructs dollar cash flows rather than calling model functions and checks all principal output rows, feasibility flags, capital boundaries, reserve consistency, collateral, coverage and benefit hurdles. Manual fixtures establish 14.5% gross-edge hurdle and $44,000 annual excess at 20% gross edge for a separately specified example; six round trips at 40bps total equal twelve one-way units at 20bps. Symbolic dimensions separate USD capital from USD/year expense. Serialized-output comparison tolerance: relative1e-10, absolute1e-8.

Results include all six budgets;30 base capital rows;21 base edge/capacity frontier rows;756 full sensitivity frontiers (three trading scopes × seven edge hypotheses × four costs × three liquidity assumptions × three labor multipliers);360 reserve sensitivity rows;27 collateral stresses; staffing, benefits and complexity tables. If implementation counts differ from this registration, retain and explain the mismatch.

## Fixed stopping and interpretation criteria

- Arithmetic pass: all oracle checks pass; any fail produces a retained failed-run record and a separate documented correction, with changed hashes preserved.
- Economic negative: nonpositive variable surplus or required equity above capacity is explicitly infeasible in that stated scenario. It does not prove that the real owner has no possible strategy.
- Economic positive: only an arithmetic interval under assumptions; never promote to demonstrated edge, realistic capacity, authorized funding, solvency or expected profit.
- No fabricated returns or tuning of the assumption grid after seeing outputs. Any amended model or scenario is separately versioned.
- Tax, financing access, broker margin dynamics, nonlinear impact, options convexity, uncertainty in alpha, real-world fees, hiring availability, sales demand, and owner's real budget remain outside the experiment's empirical reach.

## Reproduction

Run `python economic_model.py`, then `python exact_oracle.py`, from this directory or by absolute path. Outputs are local in `results/`. File hashes and UTC registration time are bound in `experiment-freeze.json` before the first run. Results will be provided to the root and independent validation specialist for challenge.
