# TradingGYM financial integration review

## Scope and checkpoint

Initial source: Trade audit head 455ad4f84d5a47fc77138e5ecb432946f76b15a2. Read-only inspection covers the ce898683...455ad delta and selected money/authority interfaces: reference_v2, reference_audit, WorkflowOMS, FinancialStore, store replay/admission, capital leases and arbitration, DecisionContext and typed proposals. This is a targeted integration review, not a complete repository audit.

## Confirmed finding and implemented repair: capital lease clocks

CapitalLeaseService.grant added an elapsed-seconds TTL to a local-zone datetime using wall-clock arithmetic. An actual-module witness granted a 3600-second PAPER lease at Europe/Berlin 2026-10-25 02:30, fold 0. Its stored expiry was 02:30 UTC rather than 01:30 UTC, granting 7200 actual seconds; it remained usable 90 elapsed minutes later and the journal verified successfully. Spring transitions shortened TTLs: a 7200-second Berlin grant became 3600 elapsed seconds; a 3600-second Lord Howe grant became 1800 elapsed seconds.

Direct LeaseGrant/CapitalLease/apply_lease_event comparisons also treated repeated local times as wall-clock order: a valid grant before its second-fold expiry was rejected, while an earlier real-instant revoke could be accepted. CapitalLease accepted unzoned changed_at and later failed inconsistently.

With coordinator authorization, repaired in isolated worktree Trade-financial-review: normalize grant time before TTL addition and normalize stored expiry/change times plus direct lifecycle/query inputs using the existing canonical domain.periods.instant helper. UTC receipts retain their format; no financial journal, authority mechanism or schema was added.

Six new regression cases failed on the exact original modules. After the repair, all six plus the existing capital arbiter, workflow OMS, maker quote planner, financial store and reference reality suites passed: 31 tests total. The regressions verify actual elapsed expiry across three seasonal transitions, rejection at the native order admission/transmission boundaries, forward/backward ordering within the repeated hour, and rejection of unzoned direct lease state/query times. A separate 41-test run also passed import boundaries, the roadmap financial contract regressions, strategy stops, protective position barriers, and the stateful financial-store property suite. These two selected runs cover 72 tests, not the full repository suite. Ruff and git diff --check passed. Local commit: 6d786aa7c1d013add8ebd2a259a02c72893b3771. The isolated worktree is clean. No remote push was performed.

## Integration requirements already confirmed

- FinancialEnvironment deliberately permits only BACKTEST, PAPER, SHADOW and DIGITAL_TWIN. Use an explicit PAPER LedgerScope for a paper workflow. ReferenceV2 and ReferenceAudit have fixed BACKTEST scopes and cannot be relabeled as paper results.
- WorkflowOMS accepts an optional risk_policy. A new orchestrated workflow must supply its mandatory SpotGrossRiskPolicy; a typed DecisionContext or granted capital lease alone is not a risk approval.
- FinancialStore's idempotency is scoped by environment, venue, account and transaction key; exact transaction retries resolve before stale-sequence rejection. Conflicting identities create a reconciliation break instead of overwriting history.
- A capital lease grant and order admission are separate transactions. A persistent runner must reconcile the canonical journal after a crash between them. The coordinator's proposed isolated, deterministic whole-run simulation can discard only its incomplete scratch computation and publish one complete artifact/result atomically; it must not claim per-order crash recovery for a shared live account.
- DecisionContext validates declared identity, clock consistency and evidence hash syntax. It explicitly does not authenticate the owner, source rights or financial state. The integrating workflow must compare its supplied financial sequence/hash to the actual verified canonical journal and bind evidence references to the frozen inputs it consumes.
- ReferenceV2 derives simulation order IDs from in-memory transition ordinals and carries balances/scales/epochs in memory. It is not a generic resumable persisted-account runner. It is useful as a bounded replay reference, not a durable orchestration service.
- Expected ledger revisions are scoped: use scope_sequence(scope), not a global verify().seq if the journal contains multiple scopes. They coincide in a deliberately isolated one-account simulation.
- A published SQLite artifact must contain the committed WAL state. Close/checkpoint all relevant handles or use SQLite backup, then verify the exact artifact with FinancialStore.scope_snapshot. Record its own digest together with the verified journal head; a hash of the main file while a WAL remains active is insufficient.

## Review conclusion and limits

The selected #114 changes consistently reuse spot_fill_postings, preserve syntactically valid but untranslated fill evidence, freeze new admission, and retain reconciliation breaks and exact retries. The selected regression suite exercises malformed fee terms, overfills, settlement residue and retained observations. No additional reproducible defect was found in this targeted pass after the lease-clock repair.

New workflow verification should prove: rejected or stale evidence cannot create a published financial result; changing any request/context/rights/price/mandate input under a previously committed run identity fails rather than overwriting; an exact retry returns the prior result without new economic effects; a failure before publication leaves no success record; the published financial artifact verifies and contains only the intended PAPER scope; and risk rejection leaves the canonical financial head unchanged apart from explicitly retained administrative evidence. If an isolated computation restarts, construct its IDs and explicit commit timestamps from the same frozen request.

Portions not reviewed exhaustively: cross-venue arbitrage recovery, real venue adapters/operational fencing, all financial command families and every original roadmap module. The new paper integration itself did not exist in this worker's inspected base; this report defines requirements and is not approval of uninspected future implementation.
