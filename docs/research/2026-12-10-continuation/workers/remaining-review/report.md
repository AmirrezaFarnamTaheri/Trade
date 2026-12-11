# Remaining implementation and acceptance review

**Current follow-through:** [Continuation acceptance overlay](continuation-acceptance-overlay.md) records the later independently reviewed implementation pins and precise remaining software/external gates. The body below is the original source-pinned planning review.

Reviewed source: `559e7028f59c6a532f9088ca4ccf4a2e898b22a3`. Review date: 10 December 2026 (Asia/Tehran).

The selected workflow is autonomous trading with multi-asset portfolio and treasury management. The current implementation already executes bounded source-bound paper decisions and autonomous historical replay. The most useful next work is persistence across decisions and more accurate portfolio/capacity semantics. This is a continuation of the selected workflow, not a reason to build every speculative research direction in the historical catalog.

## Concrete implementation sequence

| Priority | Remaining item | Existing integration points | Finite acceptance |
| --- | --- | --- | --- |
| P0 | Persistent canonical PAPER account | `decision_workflow`, `FinancialStore`, `WorkflowOMS`, native experiment registry | Once-only explicit initialization; sequential decisions preserve cash/positions and financial history; exact retry and revision conflicts; crash/unknown-commit recovery without duplicate financial effects. |
| P0 | Nonempty opening portfolio | `autonomous_paper`, native portfolio setup/reporting | Explicit asset quantities and basis; strictly causal starting marks; no synthetic opening trade or fee; no-trade outcomes preserve original assets; sales never exceed holdings. |
| P0 | Joint capacity across accounts | Native portfolio event/quote processing | Explicit shared mode; combined fills cannot consume one venue/symbol/side/receipt level more than once; deterministic documented allocation; account cash/fees remain separate. Existing independent scenarios retain their original semantics. |
| P1 | Recoverable local autonomous request runner | `ResearchJobStore`, `ResearchJobSupervisor`, `ProcessOwner`, `thesis_monitor_watch` | Frozen bounded manifest; exact job/request/source identity; exclusive owner; resume committed undelivered results first; immutable local reports; cancellation/failure/unknown completion distinguishable. |
| P1 | Treasury observation independent of alpha cadence | `liquidity_ladder`, `liquidity_io`, persistent account snapshots | Fresh pinned observation; dated liabilities, access expiry and buffers checked even without alpha; no conversion of modeled payments into executed transfers; owner/account/currency separation. |
| P0 | Publication and tracker closure | Exact Git tree, final-head hosted CI, additive tracker | Publish approved reviewed package; observe checks for actual final head; current public PR/Page links; preserve original gates and pin each result to its own source. |

The two implementation workers own the first three rows. Root owns the approved publication and local runner. Treasury monitoring can consume the persistent contract after that contract stabilizes; it should not duplicate the existing cash ladder.

## Runner review requirements

A persistent queue does not itself make interrupted work safely retryable. `ResearchJobStore.recover` deliberately records `INTERRUPTED` and `automatic_retry_allowed: false`, because the calculation might already have committed. The new runner must reconcile the exact autonomous request/result before any retry. Replacing the request identity would create a second experiment.

The fixed manifest must bind request content, source choice and external adaptation pin, research store and output identity. Reject conflicting content under a reused key. Bound job count, input/result size and invocation duration/cycles. Serialize ownership and retain heartbeat failures through waits and work. Deliver a committed result before starting later manifest work. Existing output content must match exactly; a path collision is an error, not permission to overwrite.

Independent witnesses should cover interruption before/after commit, acknowledgement loss, report collision, changed request identity, source or engine mismatch, duplicate owner and partial-manifest resume. Historical runs must retain independent opening capital unless an explicit persistent account contract is selected. Local invocation is not installed-service qualification.

## Actual inputs and external gates

Accessible raw source bytes remain absent: the retained Windows-host `market.db` and `multi_venue_quotes.sqlite3` paths are not mounted here. The retained Wallex/Nobitex calibration files are available and the local adapter can consume explicit copied CSV/native snapshots. Their availability does not authenticate a current venue fee tier or private account state.

Actual balances, holdings, dated liabilities, owner/account/venue rights, risk budget and fee entitlements need genuine declarations/receipts. Installed-host qualification needs the intended artifact/configuration, SCM/access drill, operator coverage and custody/recovery observations. Prospective usefulness requires a permitted frozen cohort, full costs and independently retained outcomes. None can be generated by additional synthetic tests.

The exact missing continuation export with external anchor `f37f21b54f80a126f3af8db009e4819220f3844ea55812114fc4b5b5a27022a3` remains missing. The newly verified export is additional evidence, not a replacement for those original bytes.

## Preserved research decisions and explicit scope

The original traceability crosswalk contains 133 recommendations and 28 capabilities. All 161 original `all_original_acceptance_criteria_satisfied` flags remain false. Their counts are record coverage, not a completion percentage. Many original clauses require broad product lifecycles or external/empirical evidence beyond these finite increments. Current status belongs in an additive overlay; the historical record must stay reproducible.

The frozen RL0/RL1 result remains **NO_ADOPTION**. The pinned external-engine experiment retains its failed conformance gates and **no runtime replacement** decision. The protected **8 February 2027** checkpoint stays unchanged. Broad derivatives, corporate actions, stablecoin redemption, DeFi, tax, generalized multi-horizon utility and legal entitlement semantics require separate contracts and qualification; they cannot be silently closed as spot simulation features.

Original STRAT-04 specifically requires multiple independently validated decision streams before general purpose-aware orchestration. No new multi-strategy optimizer, solver or learned scheduler is justified simply to expand the feature count. Current work should improve the chosen coherent path and retain simpler baselines.

## Tracker correction

`progress.json.local_full_validation_source` still names `f6f20afa3cbb1569f7f7364a8b637f45ad82b00f`, while its current embedded validation receipt correctly names `f52198957e0321f5f27e8a3433c0e69e4a3510be` and tree `df885b56de7d7a4d7cbb7648ad9da5f2f16750d2`. Root should correct the top-level current pointer during the next tracker update. Historical receipt bytes should remain unchanged.

Machine-readable inventory and exact original disposition counts are in `inventory.json`. This initial review has not yet qualified the new implementation worker branches; their pinned source and independent witnesses will be recorded separately.
