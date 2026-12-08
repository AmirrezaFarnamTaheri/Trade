# Phase B — Read-only reconciliation with TradingGYM

## Independence and source identity

This document was created only after the root investigator released Phase B following the combined independent model freeze. `independent-baseline.md` remains unchanged at SHA256 `468e96334ac9498e4a21f8684b8b4b09eb40d5b744baf72ed2ab3e1bc4b8b0af`. No source code was modified and no funded, credential or account action was attempted.

Inspected source states:

- Original main: `/workspace/scratch/d0ff2123179f/Trade`, commit `3459570ee606ccaf9a794bd7588503891012242f`.
- Separate, unmerged follow-through: `/workspace/scratch/d0ff2123179f/Trade-follow-through`, commit `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`.
- Prior local verification receipt: `tradinggym-follow-through/17-accepted-verification.json`, explicitly associated with the second commit. Its prior test results were read, not rerun by this specialist.

Both worktrees were clean when checked. `project-evidence.json` records exact inspected paths and file hashes. This is a targeted architecture/authority review, not a fresh exhaustive security audit or native-host certification.

## 1. Main finding

TradingGYM already contains substantial parts of the independent target's financial substrate. The correct direction is **preserve, generalize and make ownership explicit**, rather than replacing that substrate with a new agent framework. Typed proposals, scoped simulated capital leases, exact financial records, a shared arithmetic kernel, multidimensional qualification and a separate protected executor are concrete source foundations.

The principal missing capability is an independently evidenced end-to-end system connecting broad investment intelligence, mandate-aware portfolio decisions, capability-specific permissions, complete product/venue lifecycle support and operationally qualified execution. An existing type, tested pure function, simulator, historical result or README status does not establish that whole capability.

## 2. Source-confirmed foundations and limits

| Target responsibility | Evidence in original main | What the source establishes | What it does not establish |
|---|---|---|---|
| Separate research and money authority | `executor/exec-core/src/execution_admission.rs`; `executor/exec-svc/src/lib.rs`; `executor/exec-svc/src/main.rs` | Pure entry/exit assessments deliberately keep `funded_authority=false`; service stop gate starts disarmed | An authenticated funded capability, current installed host state or permission to operate |
| Explicit authority tiers | `executor/exec-core/src/authority.rs`, `permits` | Observer/operator/administrator action floor; protective stop requests differ from privileged custody/reconciliation actions | Caller authentication or a capability grant; module explicitly labels itself a pure permission floor |
| Native reviewed financial admission | `native_admission.rs`, `vault_submit.rs`, `native_effect.rs` | Owner-reviewed ticket, policy lease, epoch/freshness/balance/inventory/ceiling checks, durable reservation before one attempted transport path | Installed/qualified/armed operation, universal venue support, cancellation or protective-exit transport |
| Durable order journal | `executor/exec-store/src/lib.rs`; `offline_recovery/mod.rs` | SQLite WAL/FULL commit, single-writer semantics, stored-byte hash verification and replay; begin-send before transport | Physical durability on an untested host, global exactly-once effects or complete external reconciliation |
| Capital reservation lifecycle | `exec-core/src/holds.rs`; `native_admission.rs`; `domain/accounting/capital.py` | Native active holds and simulated scoped leases; simulated revocation drains before release; release refuses unsettled linked orders | One broad approved multi-market treasury mandate or live global capital optimization |
| Typed strategy proposals | `domain/forecasts/proposals.py` | Immutable provenance, directional/maker/arbitrage/thesis/target/protective proposals and reservation/settlement receipts | Full fundamental investment-thesis evidence graph, cryptographically authenticated capability grants or regulated-advice suitability |
| Portfolio targets and horizon coordination | `target_protocol.py`; `target_portfolio.py`; `strategy_sleeves.py`; `services/trading/portfolio_engine.py` | Versioned expiring targets, held-plus-working delta, constrained target models and causal slow sleeves; paper plan settlement | A universally valid capital allocator, operationally validated multi-horizon execution, all product lifecycles or positive economic utility |
| Financial accounting and reconciliation | `domain/accounting/double_entry_ledger.py`; `domain/accounting/reconciliation.py`; `adapters/persistence/financial_store.py` | Scoped exact accounting/persistence and signed reconciliation resolution structures | A unified live custody ledger across external institutions, independent real-account confirmation or error-free deployment |
| Treasury/risk scope | `services/treasury/treasury_service.py`; `domain/accounting/capital.py` | Available/reserved/unsettled/in-transit balance concepts, issuer caps, liquidity buffers and advisory capital ranking | Withdrawal/transfer authority, real financing availability or stablecoins being equivalent to cash |
| Scientific qualification | `services/governance/qualification.py`; `holdout_ledger.py`; `trial_ledger.py` | Six independent qualification dimensions, family-specific baselines, degradation modes, holdout-look tracking and immutable trial/governance records | Funded authority or proof of independently controlled evaluator credentials/data. `eligible_for_custody_consideration` is a condition for consideration, not a money token |
| Bounded research operations | `services/research_process.py`, `research_worker_limits.py` | Fixed bounded paper calculations, controlled process environment, time/output/resource constraints and explicit uncertainty after failure | Full research/evaluator/promotion isolation or a general autonomous agent research platform |

These are source inspections, not new execution receipts. A function's stated invariants still need operational and adversarial evidence in its actual deployment path.

### Native admission follows the intended boundary

`native_admission::admit` obtains the durable approved ticket, checks the armed gate and epoch, constrains account/symbol/fee data, verifies balances and ownership, applies installation limits, obtains a policy lease, bounds validity by evidence expiry, and calls `reserve_prepared_with_hold`. `vault_submit.rs` invokes both admission and `native_effect::execute`. The latter logs begin-send before transport, distinguishes failure before the first byte from uncertain delivery after it, and retains holds on uncertainty. These are valuable structures to preserve.

The surrounding source and status documentation still describe the installation as disarmed/not certified and identify cancellation/protective exits as unfinished. A source-wired one-shot path is not a generally qualified executor. This distinction must survive future multi-agent interfaces and dashboards.

### Existing qualification should be extended, not overwritten

`QualificationRecord` already separates research, prospective evidence, economics, operational integration, host certification and owner authorization. The proposed twelve-capability × nine-level autonomy model adds a different axis: what a particular capability can do autonomously. Preserve the existing six evidence dimensions and its accepted policies; do not replace them with a single autonomy number. A mature research capability may coexist with an execution grant of zero.

The current family's baseline register includes no-quote, fixed-offset, static buffers, equal-weight/equal-risk, cash and asset-appropriate comparators. Those are a useful basis for testing future agentic orchestration and adaptive allocation. The existence of the register is not evidence that every registered method has passed prospective qualification.

## 3. What is repair work versus new architecture

The separate follow-through diff contains 111 changed paths. The selected architecture-relevant changes inspected here are:

- **Fencing clock repair:** `executor/exec-core/src/fencing.rs` adds rejection for negative clock/age inputs and future-dated anchors, with corresponding boundary cases. This tightens an existing control; it does not introduce new financial authority.
- **Exact publication limits:** `domain/portfolio_policy.py` rechecks cash, per-asset and correlation-group bounds using exact rational arithmetic before downward publication. This addresses rounding errors in an existing advisory target path; it is not evidence of profitable allocation.
- **Explicit persistence dependency:** `adapters/persistence/financial_store.py` exposes an explicit lot-persistence hook instead of relying on an indirect facade lookup. This clarifies ownership while retaining the existing fault-injection seam.
- **Current ownership documentation:** `docs/current-ownership.md` maps Python module owners, protected executor boundaries and verification limitations. It is an unmerged documentation improvement, not proof that the original main already carries that map.

The prior verification receipt reports 3,098 default-mode and 3,116 kernel-mode passing tests, with explicit skips, source identity and environment corrections. This specialist did not rerun those suites. The receipt also retains open native Windows/disposable-host, real-browser and same-head remote-CI gates and explicitly records `funded_authority=false`. Those limits remain material.

The prior external-engine conformance study in the follow-through report records fee/accounting and lifecycle mismatches for a pinned NautilusTrader configuration. This specialist inspected its report, not reran its experiment. Current maintainer documentation is a separate evidence source at a mutable version. Neither source justifies silently replacing native financial semantics or transplanting pass/fail results across versions.

## 4. Gap analysis against the independent target

| Gap | Priority and useful next step | Scope/evidence caution |
|---|---|---|
| Full actor/contract ownership map across research, portfolio, accounting and native execution | High: document each contract's producer, approver, reject owner, side-effect owner and replay behavior using existing types | The map must reflect source wiring, not historical ADR status alone |
| Capability grants distinct from pure advisories and qualification labels | High before any funded expansion: explicit principal/action/resource/account/venue/model/version/expiry/epoch binding | No new grants are authorized by this investigation; extend current native boundary rather than a Python bypass |
| Broad investment thesis and evidence lifecycle | Research priority: extend `ThesisForecast` with claim/evidence/valuation/assumption/catalyst/invalidation structures and instrument-specific models | Search did not locate a full financial-statement/DCF investment-thesis pipeline in inspected source; this is a targeted non-discovery, not proof of total absence |
| Research/evaluation/promotion data and principal separation | High for autonomous research: preserve current trial/holdout registries and add enforcement of protected evaluator access and promotion rights | Process/time limits alone do not prove independent scientific authority; current access segregation was not exhaustively audited |
| Global cross-horizon ownership and product-aware capital model | High for paper expansion: reuse leases/proposals/journal; specify protected sleeves, aggregate obligations and coherent target arbitration | Existing rank and locked-capital-hour heuristics are not universal utility or tail-risk optimizers |
| Product/venue lifecycle coverage | Conditional: add one instrument/venue family only after eligibility, valuation, fees, financing, settlement and recovery contracts | Broad market metadata or paper simulations do not mean legally/practically executable markets |
| Qualified cancellation, uncertain-order resolution and protective management | Mandatory before proposed funded promotion | Owner/native-host/platform/venue evidence is distinct from architecture and simulation |
| Broad agentic orchestration | Experiment after contract/evaluation boundaries; use bounded research tasks and cost-matched baselines | No economic or operational need for agents to own accounting, permissions or every domain module |

The proposed “single authoritative ledger” means one authoritative financial history per real authority domain, with common immutable event semantics and a consistent consolidated exposure view. It need not become one global database transaction spanning all venues. If domains are partitioned for scale, central approved budgets must be delegated conservatively and cannot be reclaimed while externally uncertain obligations remain.

## 5. Documentation reconciliation and uncertainty

Historical ADR 0001 describes three runtimes, including a model gateway. The tracked root layout and inspected source expose the current Python and Rust owners; a standalone `model-gateway` runtime was not found. The ADR's security principle is useful, but its runtime inventory should not be repeated as a fresh deployment fact.

Likewise, reservation ADRs and executor README text contain layered historical implementation statuses. Actual inspected call sites show native admission invoking active-hold reservation through the journal. Status words such as “exported,” “wired,” “installed,” “certified,” and “armed” must remain separate. The unmerged ownership documentation already moves in that direction.

No current live host receipt was obtained. Dated README collector/scheduler statements describe historical observations. No fresh evidence of profitability, market access, operator staffing, current holdings, financial permissions or legal eligibility was collected, and no such inference is made.

## 6. Recommended project direction

Preserve the research/executor separation, exact arithmetic and financial journals, typed proposals, capital leases, qualification dimensions and explicit failure/uncertainty semantics. Integrate the current repair branch only through the user's existing review/governance process; this assignment makes no source or publication change.

Build the new financial-intelligence layer above those boundaries: structured investment evidence, asset-specific research, mandate-aware hierarchy, scoped autonomous research and transparent capability grants. Keep the financial core small and auditable. Measure whether agent teams improve research quality per unit cost before adopting them as standard machinery.

The project is a credible foundation for a broader financial intelligence platform. Its current source and prior local evidence do not establish readiness for conditionally autonomous funded multi-market operation. The most practical initial path is richer, independently evaluated investment/portfolio proposals and complete paper/shadow coordination while the existing disarmed boundary and unresolved native/venue gates remain intact.
