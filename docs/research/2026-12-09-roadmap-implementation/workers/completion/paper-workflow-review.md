# Independent paper decision workflow review

## Final result and source pin

**No unresolved blocking defect remains in the reviewed bounded paper-workflow scope.** Both independently reproduced findings below were corrected and covered by meaningful regressions. This is a scoped semantic review of an isolated software simulation, not certification of the entire repository or authorization to trade.

Final clean worktree commit: **`796fb52950a9f48648c11a09c6e63b9924bc51eb`**, in `/workspace/scratch/ccc213fb78bf/Trade-orchestration`. It builds on domain-contract commit `2184dcc88a14301b91c38604956a653e64f089ff` and core-composition commit `14df8b2f11d999bc039707149d612e463d308523`. The review covered the committed domain contract, source adapter, orchestration, simulation, runnable example, workflow tests, implementation report and checkpoint. Relevant existing native evidence, accounting, risk, feasibility, lot and registry contracts were inspected at their integration points.

After pinning the final commit, independently executed:

```sh
PYTHONPATH=src /workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q tests/test_decision_workflow.py
```

Working directory: `/workspace/scratch/ccc213fb78bf/Trade-orchestration/gym-core`.

Observed result: **29 passed in 12.35 seconds**. Earlier independent incremental runs were 21 passed and then 29 passed; these overlapping runs are not additive. The implementer's broader 171-test result is recorded in its checkpoint, not represented here as an independently executed review run. Root's final integrated repository and CLI validation remains a separate gate.

No source was changed by this reviewer. Findings, witnesses and dispositions were communicated directly to the implementing agent and root before integration.

### Final file identities

Paths below are relative to the reviewed worktree.

| File | SHA-256 |
| --- | --- |
| `gym-core/src/gym/domain/decision_workflow.py` | `6252e3ffe15fdc63c844104d00bcce3c79960a673ba3623052f67a368574ee5a` |
| `gym-core/src/gym/services/decision_workflow.py` | `f5c45b3ded567be367d29ef859a9a8a301681051658d6532fdc5ffedbd900853` |
| `gym-core/src/gym/services/decision_workflow_sources.py` | `93d739971b7aad795e38f0eca730158615409e4ad0aefeb66426892002d8435b` |
| `gym-core/src/gym/services/decision_workflow_simulation.py` | `880374e9f143d3249d07658cce32de1e082fa706749be2b2ef16dc2df0fb99f7` |
| `gym-core/src/gym/services/decision_workflow_example.py` | `3ecbfdf5cf07594c0ce211bd387c4d9139119a55de1bdf651f97cfce9633f461` |
| `gym-core/tests/test_decision_workflow.py` | `557a4419a31c0cedd646adbc2d6037d5079d92af433564d7e1d2c4f4dbac2759` |

## Finding 1 — resolved: committed publication misclassified as discarded

At `14df8b2`, `paper_decision_workflow` catches any exception around result publication/commit, rolls back, then `_failure` unconditionally records `FAILED_ATTEMPT` with `financial_effects: DISCARDED_ISOLATED_SCENARIO`. A commit can have succeeded before its return is interrupted. In that case the immutable result and financial artifact already exist and the discard claim is false.

Independent fault injection used a forwarding SQLite connection proxy: when committing the first transaction containing a RESULT, it first invoked the real `commit()` and then raised `KeyboardInterrupt`. Observed records, in order:

1. REGISTRATION.
2. RESULT with the full verified financial artifact retained.
3. FAILED_ATTEMPT claiming DISCARDED_ISOLATED_SCENARIO.

The subsequent exact retry safely returned the original SIMULATED result with journal head sequence 9, so this is a receipt/outcome classification defect rather than duplicated external financial effects. Requested fix: inspect whether a valid terminal result is already committed before writing a failure receipt, preserve the committed result identity or an explicit uncertain-return outcome, and add a real postcommit lost-return regression. Existing result-insertion interruption tests cover rollback before publication commit and do not cover this case.

**Verified final disposition:** `_failure` now starts its immediate transaction and checks `_saved_result` before writing any discarded-scenario receipt. When a terminal result already exists, it preserves that publication and does not append the false FAILED_ATTEMPT. The regression `test_lost_return_after_durable_result_commit_cannot_claim_discarded_effects` uses a real forwarding connection whose commit first succeeds and then raises. It asserts exact retry without recomputation, only REGISTRATION/RESULT records, and the retained artifact head matching the returned report. This regression passed in the final 29-test run.

## Finding 2 — resolved: unknown legacy receipt labeled actual

At `14df8b2`, capture_sources labels the frozen evidence availability ACTUAL_RECEIPT and decision_context constructs an ACTUAL_RECEIPT knowledge basis without checking that the observation has an actual received_at value. The existing native schema-v1-to-v2 migration intentionally preserves historical bodies and conservative known_at gates while leaving the unavailable original received_at null.

Independent witness followed the native migration test: create an ordinary typed fixture observation, remove the received_at column and set schema version 1, then reopen ResearchProtocol to migrate it through its normal path. The new paper workflow returned SIMULATED with the source AVAILABLE_DECLARED, received_at null, and both frozen-input availability and the decision context labeled ACTUAL_RECEIPT. No observation body identity changed.

This does not prove a causal look-ahead: the native known_at gate remains conservative. It does prove an unsupported actual-receipt provenance claim. For the current narrow actual-receipt-only contract, requested fix is explicit receipt-unknown abstention and a migration regression. An alternative would require a distinct conservative/unknown knowledge basis throughout the contract and report, not treating an unknown receipt as observed.

**Verified final disposition:** `_source` rejects a null native received_at with RECEIPT_UNKNOWN before copying the observation. The regression `test_migrated_unknown_receipt_cannot_claim_actual_receipt_provenance` performs the real native migration and asserts ABSTAIN, no financial artifact and no copied observation. It passed in the final run. The runnable synthetic example separately passed using actual native receipt time without patched clocks.

## Reviewed integration boundaries

- Strict request validation restricts the scenario to PAPER, two supported spot instruments, bounded cash/weights/prices/fees/quantities and exact decimal strings. Proposals must match mandate owner, account, venue, instrument and evidence subject. Declared allowed purposes and minimum/maximum horizon are explicitly enforced. Decision/quote clocks are aware and causally ordered; supplied quote freshness is checked both at decision time and native registration consumption.
- Native EvidenceJournalReader selection uses actual receipt timing and a coherent read-only snapshot. Sources are resolved for DERIVE and separately checked for STORE and DISPLAY before copying observations. Unavailable or unpermitted observation bodies are not copied. Native later-at-consumption supersession is checked; observation freshness is evaluated at registration. Retries explicitly report historical registration freshness and reuse the frozen inputs.
- Priority arbitration is deterministic. Conflicting equal-priority targets abstain; agreeing equal-priority declarations are corroborating targets, not independent evidence of efficacy. Targets remain declared inputs, with no claimed return inference from evidence values.
- Decision contexts bind native evidence IDs, causal interval clocks and the verified opening canonical journal head and scoped sequence. All proposals use the same opening decision frame; actual order admission still uses current canonical balances, scoped sequence and risk checks.
- Simulation runs in a complete isolated temporary canonical FinancialStore with an explicit PAPER scope. It uses existing planner, exact feasibility rules, CapitalLeaseService and WorkflowOMS rather than a second persistent financial ledger. Mandatory SpotGrossRiskPolicy is applied both before grants and during OMS admission, with pending orders included in shared account risk.
- Canonical fill, settlement, lease revocation/release and AccountDigitalTwin projection are used. Closing projection refuses unresolved breaks or residual order reserves. Attribution uses the existing native implementation. SQLite backup creates the retained artifact, and scope_snapshot verifies that exact backup before publication.
- Both declared schedules were inspected: full fill and UNKNOWN delivery/cancellation followed by partial and late fills. The latter keeps native order holds through cancel acknowledgment and terminal reporting, uses cumulative principal ceiling and separately padded per-fill fee ceilings, refuses quantities that cannot produce two positive base/quote fills, and releases residuals only after canonical settlement. Its intermediate state trace reads the actual native order and balances. Stages run chronologically across both markets, and context execution/holding/settlement clocks match the selected schedule.
- Public simulation calculations run inside a fixed research Decimal context. Request validation uses bounded plain decimal strings and exact integer-quanta conversion. The tests exercise hostile ambient precision, rounding, traps and exponent bounds. Two-market tests check shared risk/cash and chronological canonical transaction times.
- Registration and result publication use the existing experiment registry and serialized transactions. Request identity includes exact request, source path and store. Changed inputs under an existing request ID are rejected. Unfinished runs require the exact registered source/runtime identity; completed runs return the stored result without re-reading evidence or recomputing.
- Final tests exercise interruption after lease grant, native fill, late fill, settlement, precommit result insertion and successful publication commit with lost return. They also cover two concurrent first invocations publishing one registration/result. Replaying a discarded private scenario retains the registered evidence and yields one terminal publication; a committed result is retrieved without repeating effects.
- Reports explicitly deny funded authority, account updates, submitted orders, owner/source authentication, verified rights and promotion authority. Supplied full-fill books and research evidence declarations do not establish prospective efficacy or a funded mandate.

## Residual limitations and separate gates

The supported operation begins from declared cash in a fresh isolated PAPER scope. It does not continue an existing shared financial account, retain unresolved venue obligations across distinct decisions, authenticate a beneficial owner, submit orders, model empirical fill probabilities, or establish that a declared source-use permission is legally valid. Its target weights, books, cash and synthetic execution schedules are inputs, not evidence of prospective trading benefit. Two modeled instruments and two schedules do not establish generalized multiasset or cross-horizon optimization.

Exact completed retries retrieve historical reports. Unfinished registered computations require the same registered source/runtime identity. The SQLite backup and digest identify the retained canonical simulation artifact; they are not independent custody, external timestamps or real account attestations. This review did not perform a full operating-system path/race audit, full financial-store family audit, external venue reconciliation, independent source authentication or exhaustive adversarial database-forgery testing.

The final implementation report accurately preserves these boundaries and leaves broader roadmap acceptance separate. Root's cherry-picked integration, shared CLI wiring, full repository tests, hosted platform/CI checks and publication readback need their own results against the final integrated commit. This receipt does not substitute for those gates or authorize merge/promotion.
