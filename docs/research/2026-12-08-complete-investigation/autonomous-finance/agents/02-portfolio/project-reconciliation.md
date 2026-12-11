# Read-only project reconciliation — Portfolio and capital hierarchy

## Scope and independence

The independent baseline was frozen at2026-12-08T16:55:12.112731+00:00 with SHA256 `21b959c6953e4a933017b76921b6837d8e39f090d7ea5c7836b048c0141f4caf`. Root subsequently froze the combined target model, SHA256 `a1ad33b2612fbbb83f2df69792dd3a17182970c920b83a75e08877d5e319281a`, and explicitly authorized Phase B. No project material was inspected before that release. The independent baseline is unchanged.

Read-only comparison:

- Main repository `/workspace/scratch/d0ff2123179f/Trade`, commit `3459570ee606ccaf9a794bd7588503891012242f`.
- Separate, unmerged repair worktree `/workspace/scratch/d0ff2123179f/Trade-follow-through`, commit `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`.
- Prior repair report and `tradinggym-follow-through/17-accepted-verification.json` read only after release.

Exact inspected-source hashes appear in `project-source-manifest.json`. This was a targeted source review, not a full repository audit or rerun of the project's test suite. Main and repairs must remain distinct in central reporting.

## Existing capabilities worth preserving

| Capability | Actual main evidence | Scope and implication |
|---|---|---|
| Exact scoped financial ledger | `gym-core/src/gym/domain/accounting/double_entry_ledger.py`: `JournalPosting`, `AccountingTransaction`, `DoubleEntryLedger.apply` | Integer quanta; per-commodity balanced postings; nonnegative owned asset buckets; available, reserved, unsettled, in-transit and suspense balances; liabilities, external flows, income and expenses. A strong foundation. Writable environment enum explicitly includes backtest/paper/shadow/digital twin, not live financial authority. |
| Single spendable balance per scope/asset | Same file: `LedgerAccount` | Available cash disallows subkeys, discouraging fictitious independent strategy cash. This supports the independent model's one-ledger requirement. |
| Durable proposal versus observed-fact separation | `adapters/persistence/store_replay.py`: `_commit_command`, `_commit` | Reservations/order admissions require proposal commands; economic fill/settlement events require observed evidence; scoped revision and idempotency mechanisms are present. Do not replace these with an agent memory. |
| Capital leases | `domain/accounting/capital.py`, `services/trading/capital_arbiter.py` | Grant/revoke/drain/release lifecycle; venue/account/denomination checks; exact held allocations; unsettled linked orders prevent release. Preserve and extend temporal resources rather than starting another cash subsystem. |
| Typed financial proposals | `domain/forecasts/proposals.py` | Directional forecasts, target exposures, capital requests, thesis forecasts, protective exits, reservation and settlement receipts already exist. Proposed contracts should extend these with mandate, goal, clock, resource-calendar and purpose semantics. |
| Attribution lots and internal transfers | `domain/accounting/lot_projection.py` | Strategy/engine/thesis identity, immutable lots, exact units/basis, internal transfer conservation; ledger rejects financial postings for internal transfers. Useful precedent for cross-sleeve netting without fake economic gains. These are thesis lots, not a complete jurisdiction-specific tax engine. |
| Paper risk allocation | `domain/portfolio_policy.py`: `PortfolioPolicy` | Equal/inverse-volatility/risk-parity/HRP; covariance shrinkage; cash and asset caps; correlation-group cap; prior-data checks; per-bar volatility/expected-shortfall downscaling; drawdown and daily-loss entry latches. Do not recommend rebuilding these as missing. |
| Constrained target optimization | `domain/target_portfolio.py`: `NormalizedTargetProblem`, `TargetCertificate`; `target_portfolio_planner.py` | A spot target problem supports current/locked inventory, costs/impact/holding cost, gross/cash/turnover, venue cash, issuer and absolute factor constraints, variance/CVaR/forecast uncertainty, and primal/dual/stationarity/complementarity checks. This is stronger than a simple weighting engine. |
| Actual research integration | `services/trading/reference_v2.py` | A daily venue-denominated reference challenger imports the target planner, capital lease service, simulated order journal, sale-settlement prerequisites and accounting attribution. The code is a research/backtest pathway, not operational authority. |
| Treasury foundations | `services/treasury/treasury_service.py` | Available/restricted balance classification, venue buffers, issuer caps and transfer suggestions. Useful but limited in main; repairs address consequential behavior below. |

## Gaps against the independent target

**Capital-time ranking is not joint opportunity cost.** Main `CapitalArbiter.rank` gives explicit rank priority, then sorts by expected net wealth divided by regularized locked capital-hours. That is transparent and a suitable baseline. It does not evaluate marginal continuation utility under dated liabilities, future capacities, shared exposures or reserve option value. The independent experiment demonstrates a difference even when the ranking heuristic receives the same full feasibility gate. Keep rank priority as policy; challenge the within-rank scalar score with dated LP/MPC and causal scenario planning.

**A file named multiperiod does not establish a jointly optimized multiperiod capability.** `domain/portfolio/multiperiod_challenger.py` explicitly calls itself deferred. It forms decaying, diagonal-risk long-only targets and glides toward them; it does not jointly solve all horizon decisions with a dated self-financing balance sheet, liabilities, tax, counterparty and settlement constraints. Costs are evaluated along the glide, not used to derive a global optimum. Its `max_step_turnover` applies to each coordinate. An isolated read-only probe with two assets, current weights0, equal forecasts0.1, diagonal variances0.1, horizon1 and parameter0.25 produced weights(0.25,0.25), aggregate absolute turnover0.50. This establishes current semantics, not an assertion about an unstated intended contract. See `project-probe-protocol.json` and `project-probe-result.json`. No source was changed.

**Spot global limits are a useful but bounded capability.** The inspected normalized target enforces nonnegative locked inventory and gross<=1. It is not proof of global derivative Greeks, counterparty potential exposure, collateral wrong-way risk, owner-wide legal netting or all-pending-order fill combinations. Expand instrument-specific risk adapters deliberately. The optimizer's estimated risk remains separate from deterministic reservation and actual accounting.

**External liabilities and mandates differ from borrowing ledger entries.** Liability principal/interest/deficit classes are present; they do not alone define an owner-approved education/retirement/payment schedule, inflation-linked goal, partial-goal utility or priority waterfall. Searches across `gym-core/src/gym` for investment-policy, goal-based, tax-lot and Black–Litterman terms plus inspection of the relevant contracts did not establish these complete capabilities. This is a scoped evidence gap, not proof no related text exists anywhere in the repository.

**Attribution and wealth planning need different semantics.** Thesis lots contain basis and realized P&L, and reference code uses cash-flow metrics. A legally correct tax-lot disposal engine requires residence/account/ownership/acquisition-date rules and cross-account context; it cannot be inferred from thesis basis. Likewise, a base-currency valuation or USDT/TMN risk convention does not by itself establish multi-currency liability matching.

## What the separate repair actually changes

The relevant `git diff` from main to repair contains changes in treasury, portfolio publication precision and financial-store replay plumbing. The substantive distinctions are:

1. Treasury suggestions consume a shared source budget and consider multiple deficit destinations; main can reuse its first source surplus across suggestions.
2. Repair checks typed statuses, destination restrictions and blocked-transfer posting behavior. It publishes post-suggestion spendable resources, unfunded shortfalls and `suggestions_reserved=False`.
3. Repair requires canonical dated valuation and an explicit numeraire to establish issuer utilization. Missing/stale marks, unreconciled balances, inconsistent NAV or contradictory mark representations produce unavailable risk information. Main's bare marks can default missing assets to zero and nonpositive NAV can report zero utilization.
4. Repair rechecks publication weights with exact rational arithmetic before downward quantization to preserve cash, individual and group caps. Main's bounded Decimal calculations can differ at precision boundaries.
5. Financial-store replay gains an explicit lot-persistence hook instead of indirect module lookup; useful for fault injection/maintainability, not new investor authority.

These are accepted-local-repair evidence, not merged main capabilities. The prior accepted manifest reports default3098 passed/29 skipped and kernel3116 passed/11 skipped, with local quality gates passing at repair head; this specialist did not rerun them. That manifest also records remaining native Windows, real browser and same-head remote CI gates, and `funded_authority=false`. Passing local accounting tests never supplies funded authorization.

## Integration recommendation

Preserve exact accounting, immutable proposals, leases, observed facts, risk latches, existing allocation baselines and target certificates. Integrate accepted repairs only through the separately authorized repository workflow. Extend the existing types rather than create a parallel portfolio ledger. Build an owner-approved mandate and dated obligation layer; then add a small exact time-expanded allocation challenger using the existing canonical snapshots and admission gate. Validate the new planner against independent oracles and strong simple baselines. Only after these steps should goal-based wealth planning, tax integration, complex derivatives or learned allocation expand scope.

No real trade, transfer, credential access, deployment or repository write occurred. Main and repair snapshots remain source evidence, not financial recommendations for the user's money.
