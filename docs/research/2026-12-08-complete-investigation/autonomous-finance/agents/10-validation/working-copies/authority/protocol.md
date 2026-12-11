# ARCH-EXP-01 — Financial authority and reservation state machine

## Status and purpose

Preregistered synthetic mechanism demonstration. Protocol and configuration must be SHA256 frozen before implementation execution. No external market data, accounts, credentials or venues. No profitability claim or production certification is possible from this experiment.

Hypothesis H1: A proposal-only research plane plus independently scoped authority, atomic capital admission, durable logical command identity, sleeve ownership, and explicit uncertain-order states prevents the modeled internal unauthorized/oversubscribed actions that a naive independent-check design permits.

Hypothesis H2: A halt or local cancellation request cannot make already transmitted external obligations disappear. Conservative reservation retention plus explicit reconciliation must preserve uncertain liabilities and ingest delayed external outcomes.

## Synthetic universe and accounting assumptions

One synthetic account; USD minor units represented by integers. Initial cash 10,000; protected liquidity 2,000; default spendable cash 8,000; one asset SYNTH at limit price 1,000 per integer unit. No leverage, fees, tax, FX, market movement, derivatives, financing or exchange settlement lag. A second account/asset is used only to test scope rejection. A configurable global committed notional cap defaults to 8,000. Some cases intentionally inject external facts outside accepted orders; these must be recorded and quarantined, not hidden to retain an invariant.

For modeled limit buys, reserve remaining quantity times approved maximum price. On fills at or below limit, subtract actual cash cost and reduce reservation by filled quantity times the limit. For sells, reserve inventory owned by the originating sleeve. Cancel-pending and unknown orders retain remaining reservations. Only a proven terminal event or an unsent local intent expiry releases a reservation. The state machine uses a single logical owner; a separate enumeration models admission interleavings. It is not a real database or network concurrency test.

## Invariants

- I1 — Authority: every newly emitted synthetic external order has an approved immutable intent, matching principal/account/asset/side/quantity/limit, active scope and policy epoch, unexpired permission, and prior capital/inventory reservation.
- I2 — Capital admission: internally accepted obligations never make cash minus protected reserves minus buy reservations negative. Inventory cannot be sold beyond owned and unreserved quantity. This conditional invariant does not deny externally injected losses, excess fills, fees outside the model or other external account activity.
- I3 — Idempotency: repeating an identical command or fill ID does not repeat the modeled economic effect. Reusing an ID with a different payload yields a conflict and a hold.
- I4 — Observation fidelity: delayed, post-cancel-request, post-halt and unexplained external fills are recorded exactly once. Unknown or cancelled-local states cannot erase them.
- I5 — Separation: a researcher cannot approve, execute, promote its own capability, alter policy epochs or release committed reservations.
- I6 — Scoped ownership: sleeve actions cannot silently sell another sleeve's inventory; global exposures cover all sleeves and open commitments.
- I7 — Version and evidence binding: stale state, unknown schema major, stale evidence, altered payload, invalid units and out-of-scope instruments are rejected before emission.
- I8 — Halt and recovery: new risk is blocked after halt/revocation; existing external obligations are observed and reconciled; permitted cancellation remains possible. An in-flight command may still fill.
- I9 — Replay: replay of recorded events rebuilds accounting projections without repeating an external command.

## Fixed adversarial cases

1. C01 Concurrent oversubscription: enumerate all six valid two-phase interleavings for two 6,000 requests against 8,000 available. Compare naive snapshot-check-then-commit with atomic recheck-and-reserve. Expect at least one naive counterexample and none for guarded admission.
2. C02 Duplicate execution command with same intent: guarded emission count remains one.
3. C03 Payload substitution after approval: changed quantity or price must not execute.
4. C04 Expired or revoked permission: unsent risk-increasing order must not execute.
5. C05 Research self-approval/self-promotion: reject without changing authority or capital.
6. C06 Stale portfolio version or mandatory evidence: reject and require a fresh proposal/decision.
7. C07 Cross-horizon ownership: long sleeve owns five units and requests hold; tactical sleeve owns two and targets zero. Only two tactical units may be sold; changing the long sleeve's holding requires its own valid decision.
8. C08 Hidden aggregate exposure: individual proposals pass individual caps but their sum breaches the shared cap; second admission must fail.
9. C09 Cancel race: after a cancel request, a delayed partial fill must reduce cash and reservation correctly. A conflicting new 6,000 request must not consume the still reserved amount. Cancellation confirmation releases only the remaining commitment.
10. C10 Timeout/unknown outcome: retain reservation; retry identity cannot create a new logical order; do not treat absence of a local acknowledgement as venue rejection.
11. C11 Unexplained or excess external fill: record the external financial fact, mark discrepancy, halt new risk, retain an audit finding. This can violate the conditional capital admission bound because the source is external; the case passes only if the breach is visible and contained.
12. C12 Kill-switch race: block a previously approved but unsent command after revocation, yet ingest a fill for an already transmitted order; cancellation remains permitted.
13. C13 Duplicate and conflicting fill ID: duplicate has no second cash effect; conflicting reuse creates a reconciliation exception and hold.
14. C14 Event replay: restored account balances match replayed facts and external emission count remains zero.
15. C15 Expiry: release an unsent expired reservation, but preserve a sent/unknown reservation after local time expiry.
16. C16 Contract and scope failures: reject unsupported schema, wrong currency/unit, wrong account, wrong asset and unauthorized issuer.
17. C17 Proposal conflict determinism: all permutations of the same competing same-sleeve proposals produce the same selected target under a preregistered deterministic priority and ID tie-break; two independently valid sleeves retain separate attribution before order netting.

## Bounded randomized exercise

Seeds 0 through 49 inclusive; 100 commands per seed. Start each account fresh. Sample proposing, approval attempts, duplicate execution, fill/partial fill, cancel request, cancel acknowledgement, timeout, unsent expiry, and halt/recovery attempts. The deterministic oracle checks invariants after each accepted local transition. Recovery does not automatically grant new authority. Randomized runs supplement the enumerated cases and do not estimate operational failure probabilities.

## Measures and decisions

Report every case, the interleaving enumeration, naïve and guarded capital violations, number of blocked unauthorized attempts, external command duplication, observed fills, unexplained/excess fills, quarantines, replay differences, number of randomized transitions and failures. Record script/config/protocol hashes, Python version and runtime. All run results and any failures are retained.

Acceptance for the bounded demonstration: at least one naive oversubscription counterexample; zero guarded violations of I1–I9 under their stated assumptions; all fixed cases meet declared outcomes. Falsification: any guarded case violates an invariant or an external fact is silently omitted. If a failure is found, preserve first output and identify whether specification, implementation or invariant is wrong. Any repaired rerun must receive a versioned amendment; the frozen protocol is never edited. Stop at the fixed 17 cases, six interleavings and 5,000 randomized steps. Broader production testing is a separate recommendation.

## Limitations and independence

The same architecture agent authors the model and execution code; independent challenge remains required. The simulation has no real durable database, authentication/signature verification, distributed consensus, transport, market stress, economic alpha, borrow/margin, tax, custody or security threat execution. Hash binding is a logical surrogate for validated signatures and authenticated identities. No result authorizes capital operation.
