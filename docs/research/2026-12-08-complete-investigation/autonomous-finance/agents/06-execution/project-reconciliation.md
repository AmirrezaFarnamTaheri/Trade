# Read-only project reconciliation

## Provenance and scope

The independent baseline was frozen before project/previous-report inspection: SHA256 `ae33343fb1338b2dc3bf8d75f45c0c94a31c65bb6704456d67af4cc88937d4e7`. Parent release then authorized read-only Phase B. Independently verified clean source trees were main `3459570ee606ccaf9a794bd7588503891012242f` at `/workspace/scratch/d0ff2123179f/Trade` and separate unmerged repairs `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a` at `/workspace/scratch/d0ff2123179f/Trade-follow-through`. No project imports, test runs, mutations, connections or deployment occurred in this assignment.

Exact inspected paths/hashes are in project-evidence.json. This is a bounded execution reconciliation, not an exhaustive audit. Local source presence, prior test receipts, operational qualification and financial authority are separate evidence classes.

| Capability | Actual main evidence | Separate repairs / validation | Gap or conclusion |
|---|---|---|---|
| Currency balances and fill costs | CashBook retains actual currency balances; `_settle` posts received-asset fees; market_order selects qualified later receipts and has optional depth/cost/rule/capacity models [P01] | Prior common synthetic native receipts match their oracle [P08]; no rerun here | Preserve unit discipline. General fee currency, funding, settlement and instrument lifecycle remain separate qualification work. |
| Immediate capacity sharing | SharedMarketReceipt allocates capped displayed best-level capacity, consumes it across calls and reports canceled residual [P01] | Prior partial IOC receipt supports this exact atomic boundary [P08] | It is not a general asynchronous resting-order simulator. |
| Passive execution | Arrival post-only classification, initial displayed-size queue proxy, print capacity, fee denomination, cancel/repeg timing and ambiguous-duplicate modes [P02] | Static source read only this turn | Proxy/scenario behavior must not be called observed queue rank or exact venue fills. New witness shows public L2 non-identifiability. |
| Aggressive arrival inside passive model | With post_only=False and crossing arrival, selected branch fills requested quantity at touch without an explicit depth cap [P02] | Not exercised here; this is a source-derived modeling observation | State full-fill assumption explicitly and qualify/amend before using for thin-market economic claims. Default post_only=True does not use this branch. |
| Order lifecycle and cancel uncertainty | Rust Attempt distinguishes lifecycle, effect, settlement and cancellation; CancelAcknowledged changes cancellation state only; unknown/rejection/settlement states remain distinct [P03] | Offline state-machine source, no live venue claim | This already embodies an important target boundary. Extend rather than replace it with an agent. |
| Authority | Pure admission checks deliberately always retain funded_authority=false; restricted service must authenticate and reserve separately [P04] | No action taken | Preserve boundary. A positive feasibility/model result must not produce new authority. |
| Native operator path | Documentation describes manually reviewed LIMIT buys/sells, disarmed/unpublished/unqualified host, separate administrator helpers and prospective 2027-02-08 checkpoint [P05] | Documentation status is not an installed-host attestation | No automated strategy/cancel/withdrawal/certified protective exit may be inferred. No checkpoint change proposed here. |
| Exact arithmetic bridge | ADR describes optional Rust integer-quanta kernel, shared fixtures and pending default-engine/contextual rounding gate [P06] | Prior documentation/test claims inspected, not reproduced | Preserve known rounding/version identities. Shared money code does not establish a complete live fill model. |
| CashBook rejected posting | Main assigns new balance before rejecting a negative value [P01] | Unmerged repair validates finite/nonnegative balance and prepares posting before mutation [P07] | Main and repaired states must be reported separately. Repair is source-present, not assumed merged/deployed. |
| External-engine replacement | Prior pinned1.221.0 study is a scoped negative unmodified-adoption result [P08–P10] | Frozen native reconstruction and installed engine/fee/license hashes checked; current repaired source hash differs as documented | Adaptation remains possible; do not extrapolate old outcomes to new releases or claim default engine parity. |

P01–P10 above mean EXE-P01–EXE-P10 in project-evidence.json.

## Independent target versus implementation

The project is materially stronger than a signal-only prototype: exact financial arithmetic, independent authority, uncertainty-aware state distinctions and per-currency bookkeeping are meaningful foundations. The remaining target is a typed portfolio-approved intent and reservation contract spanning actual venue/account resources, plus a capability/lifecycle registry, independent fact reconciliation and instrument-specific qualification. Existing passive and atomic simulators should retain explicit model scope. Multi-asset settlement, financing, multi-venue unmatched legs, DEX finality and portfolio-wide execution allocation are proposed extensions, not capabilities validated by this assignment.

## Bound on prior validation

The prior 24-process engine study is preserved as earlier evidence. Receipt inspection supports its reported scoped comparison; this specialist did not execute those processes again. The new 17-outcome study is independent of project code and proves only its frozen mechanisms. Neither study supplies genuine HFT feasibility, future returns, a maintained-engine superiority ranking, custody safety, durable live recovery or funded-operation authorization.
