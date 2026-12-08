# Read-only project reconciliation — economics

**Release:** explicit root instruction after the immutable baseline freeze.  
**Inspected main:** `3459570ee606ccaf9a794bd7588503891012242f`.  
**Separate, unmerged repair head:** `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`.  
Both heads were read with `git rev-parse HEAD`. No project source was changed, no protected cohort read, and no project test suite rerun. Individual source hashes and read scope are in `project-evidence-manifest.json`; sources are ECON-S13–S27.

## Findings and integration implications

| Source seam | Verified source behavior | Economic implication and limit |
|---|---|---|
| `domain/accounting/capital.py` | Rank-first arbitration uses exact expected net wealth per regularized locked capital-hour; scoped leases enter drain-only revocation and cannot release while linked orders remain unsettled | Preserve transparent baseline and reservation discipline. A score is not a forecast validator, annually repeatable return, dated liability plan or global utility optimum. |
| `domain/cost_gate.py` | Pre-registration declaration requires round-trip cost at least two venue fees and declared edge strictly above cost; reports monthly cost drag under declared trade count | A valuable inexpensive rejection gate. Passing says only the operator's declarations are arithmetically consistent, not that edge or fill assumptions are true. Do not mix its round-trip basis with the new annual active-equity basis. |
| `domain/execution_costs.py` | Bounded public-trade/prior-mid proxy fit with dated profile checks, explicit unavailable states and no funded authority; modeled uplift subtracts half-spread already present in quote | Preserve provenance and no-double-count design. Do not use a public proxy residual as an independently observed own-fill/slippage estimate. |
| `services/strategy_capacity.py` | Half-edge impact estimate requires eligible historical inputs and emits unavailable cases; output explicitly disclaims scalable alpha or funded capacity | Preserve the negative states. Add recurring resource cost and independently credible stressed capacity rather than interpreting `capacity_usdt` as a deployable allocation. |
| `domain/execution/capacity_curve.py` | Replays independent scaled order grids, aggregates side turnover and uses supplied gross edge bps per executed notional; reports largest tested positive modeled NAV | Useful counterfactual sensitivity. Per-notional edge is different from annual benchmark-relative return on equity; map actual turnover and lifecycle costs before comparing. Exogenous historical liquidity does not prove capacity. |
| `domain/dual_numeraire.py` | Snapshot deducts a supplied `incremental_operating_cost_usdt`; reports native balances, executable liquidation and residual value | Cost support already exists. The new gap is a versioned full-resource estimate and its allocation, not an absence of operating-cost handling. |
| `domain/execution/maker_quote_planner.py` | Finite joint-scenario planner takes `operating_cost_quote` and an inventory penalty | Preserve both but keep a utility/risk penalty distinct from a booked cash expense. Source does not estimate full staff/data/licensing cost. |
| `docs/paper-costs-and-stops.md` | Fee provenance resolves recent account receipts known at replay start; fallback and overrides are recorded; fees are frozen at run start | Account-specific fees are already acknowledged. Future long runs need dated fee-tier changes where material; external generic quotes must not replace actual eligible account evidence. |
| `services/storage_runway.py` search hit | Disk/archive collection runway exists | Disk runway is not business cash runway. Use distinct names/units in economic reporting. |

A targeted read-only search for staffing, salary, full-cost economics, data licenses and financial runway did not establish a complete owner-specific annual economics layer in the inspected source/docs. This is a scoped finding, not proof that no related material exists anywhere. No owner capital, team, demand or eligibility facts were supplied by the source.

## Prior repair and new experiment boundaries

The accepted earlier repair receipt reports local verification on the separate repair commit, including passing default/kernel runs and `funded_authority:false`. It lists native Windows/disposable-host integration, real browser smoke and same-head remote CI as open gates. These are reported historical local results, not tests performed by this specialist and not merged-main or funded readiness evidence [ECON-S21].

The central independent review qualifies new specialist prototypes: some arithmetic and finite mechanism results reproduce while malformed-event handling, reservation semantics, vintage selection and general control claims remain deficient. Economic cost/benefit claims may use the supported mechanism only. Neither passing exact arithmetic nor a fast synthetic runtime is a substitute for realistic action-sensitive data, safe lifecycle behavior, staffing, permission or actual returns [ECON-S22].

Portfolio work reinforces dated cash/resource constraints and the limits of capital-time ratios; timeframes/execution work reinforces the missing empirical capacity interval; adaptive work explicitly rejects extrapolating its few-second CPU timings to total operating cost; risk work distinguishes posted collateral, accessible liquidity, equity and debt. These are compatible with the frozen economics baseline. No baseline edit is required [ECON-S23–S27].

## Proposed integration contract, not implementation

Introduce an `EconomicCase` alongside existing proposal/cost/capacity evidence, containing: owner and mandate identifier; benchmark and return basis; cost schedule version and knowledge time; one-way notional/turnover basis; actual account fee/financing terms; reserve and collateral map; fixed cash and full resource budget; setup and runway; independently qualified capacity range; uncertainty; time horizon; current evidence class; and stage stop criteria. Reference canonical ledger and existing financial authority rather than making an economic model a second balance or permission source.

The affordability gate evaluates the whole business/mandate at its appropriate horizon. Incremental order admission uses incremental costs and resource constraints; allocating all fixed historical spend to each order would overcharge and distort it. Portfolio and service budgeting should reconcile bottom-up marginal choices with top-level avoidable fixed costs. Sunk costs are disclosed separately, not used to keep an uneconomic strategy alive.
