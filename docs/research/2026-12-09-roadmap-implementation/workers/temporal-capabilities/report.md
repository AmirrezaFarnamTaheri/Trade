# Decision context and capability-scope implementation

## Scope and source

This continuation starts from published commit `38698d7e7e9573a06d9c620e3438286bfd99b284`. Its hosted Validate run 48190352934 passed all ten applicable jobs, with the two scheduled-only jobs skipped. `../coordinator/hosted-checkpoint-38698.json` preserves the actual default/native test-count difference; the native job executes the 18 kernel-specific tests skipped in the default job. Those observations qualify that source only.

The implementation follows original recommendations TIME-01, PORT-04 and the P0 design/reporting part of ARCH-03. It reuses existing immutable forecasts, targets, the legacy strategy adapter, the current MajorsSwing controller and the workbench command interface. It does not replace the six existing qualification dimensions, native arming, financial reservations or the ledger.

## Temporal and ownership context

`domain/decision_contracts.py` defines eight explicit planned clocks: observation, lookback, forecast, decision, execution, holding, settlement and rebalance. Each clock carries an interval, an event rule, an explicit not-applicable explanation, or an unknown reason. Knowledge based on actual receipt remains distinct from public-information reconstruction. Calendar identity/version are declared inputs, not an assertion that the calendar is qualified.

The context binds a proposal to owner, mandate, purpose, account, venue, instrument, snapshot, financial-state sequence/hash and evidence references. The serialized context has a stable SHA-256 identity. Missing metadata in old callers remains `None`; it does not become an invented complete context or qualify an old strategy for promotion.

New typed bindings reject unresolved clocks, mismatched snapshots/accounts/instruments, incorrect forecast elapsed time, and intent expiry disagreement. The legacy adapter checks source availability, closed bars and qualified quote timestamps before calling the stateful strategy. A malformed future observation therefore cannot update its state first. The current MajorsSwing path carries one identical context through both normal and neutral forecast/target outputs. Existing target arithmetic is unchanged when metadata is present or absent.

Intervals are compared in actual zoned time. The elapsed-horizon check uses integer days/seconds and rejects nonzero microseconds; it does not use rounded floating-point duration. An explicit event-based settlement plan is not a realized receipt and never releases cash. The module does not claim to reconstruct every historical input held inside a legacy indicator, authenticate declared references, implement every market calendar or migrate every strategy consumer.

## Capability proposal review

`services/governance/capability_scope.py` represents all twelve capability dimensions and nine descriptive levels from the original autonomy model. An action must match one exact declared scope, principal, capability, explicit verb, model, guard, currency and policy epoch. Used plus requested resources must fit the declared finite limits. Expiry is exclusive; future, stale and revoked proposals are unavailable. Multiple simultaneously applicable grants are ambiguous even if only one has enough budget. Historical expired/revoked records remain visible when a new explicit proposal is reviewed.

The reviewer checks self-issuance, wildcard scopes, malformed evidence, unknown qualification states, duplicate identities and invalid revocations. Demotion of one capability leaves a different capability's declared scope intact. A descriptive level never creates verbs or combines budgets. All six original qualification dimensions remain separate and may be explicitly unobserved.

This API reviews **proposals**, not authenticated grants. Every result states issuer authentication and revocation completeness are unverified, counters are declared rather than atomic, and `effect_permission`, `funded_authority` and `order_submitted` are false. Financial/host/model deployment effects explicitly require their existing native or independent authority. A passing JSON assessment cannot be passed off as an operational permission. Authentic issuer custody, effect-boundary integration and higher financial levels remain outside this P0 review surface.

## Validation and executable examples

- 67 temporal-contract tests cover strict schema/identity, missing clocks, causal cuts, exact elapsed duration across a repeated daylight-saving wall-clock hour, expiry, context preservation, and rejection before strategy mutation.
- 190 capability-scope tests cover every dimension/level and explicit verb, exact scope and artifact binding, finite resource use, expiry, epochs, local revocation/reinstatement, ambiguity, malformed inputs and unconditional effect-boundary separation.
- Together with the existing target, controller, treasury and trading-framework checks, **329 tests passed** with zero skips. Counts overlap; 257 is the new-module subset of that combined run.
- The temporal module's focused line coverage was 174/175 executable statements before the integer-duration refinement; this is a targeted diagnostic, not a substitute for final integrated coverage.
- Ruff and the repository complexity ratchet passed. An initial test-format lint failure was corrected without changing assertions or weakening checks.

From `gym-core`:

```sh
gymctl workbench decision-context ../docs/research/2026-12-09-roadmap-implementation/examples/decision-context-synthetic.json
gymctl workbench capability-scope ../docs/research/2026-12-09-roadmap-implementation/examples/capability-scope-synthetic.json
```

Both examples were executed successfully. They return declared-context assessments with explicit unverified source/owner/calendar or issuer/counter status; neither submits an order or changes financial state. The original owner task, actual rights, product conventions, installed host, independent approval and prospective usefulness remain external gates. This increment requires independent changed-source review and exact final-head CI after integration with the other workers.
