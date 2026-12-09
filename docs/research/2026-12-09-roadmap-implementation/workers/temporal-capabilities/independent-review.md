# Independent temporal and capability review — 9 December 2026

## Outcome

Independent review reproduced concrete temporal and resource-identity defects, fixed their narrow contract boundaries, and retained the failing evidence. The corrected source passes **324 scoped tests**: 296 temporal/capability cases and 28 existing controller, treasury and trading-framework cases. Ruff and the complexity ratchet pass. Both supplied assessment examples run successfully and retain their unconditional no-authority fields.

The review baseline is local `00080f4c81ab5a23c36397ba0fe2f3e8fbb07eff`, published as `af4c38ad20ea8fec9e1a7a52ed18feb31e2174cc`, tree `23b24b0498ede594d6a10d20ecb1e867e140a649`. Reproduction uses the current checkout; those commit IDs identify provenance rather than a requirement to retrieve an unpublished worker object. The original author's report/checkpoint remains preserved and describes its earlier source. The review receipt hashes the corrected files separately.

## Reproduced findings and corrections

| Finding | Independent witness | Correction |
|---|---|---|
| Direct typed datetimes used wall-clock arithmetic across a daylight-saving fold | New York 00:30–02:30 on 1 November 2026 is 04:30–07:30 UTC: three hours. The prior typed path rejected 10,800 seconds and used two hours. A later observation in the repeated 01:30 hour could also compare equal to the earlier information cut. | `PlannedClock` and `DecisionTiming` now store aware values normalized to UTC. Exact interval and causal comparisons therefore operate on instants for direct typed callers as well as JSON callers. |
| Typed legacy-adapter TTL and direct target expiry also inherited wall-clock behavior | A 300-second intent created at 01:59 before the repeated hour was computed as 65 elapsed minutes. Two distinct 01:30 instants could make a target appear expired immediately. | The typed-context adapter computes expiry from a UTC decision instant. Typed `TargetIntent.is_expired` compares aware UTC instants. The original `context=None` compatibility behavior remains outside the new declared temporal qualification. |
| Planned settlement could start before execution | Both an EVENT at +30 seconds and an interval [+30,+120] were accepted when execution began at +60. | Known settlement starts must follow the decision and cannot precede the execution start. This checks the plan; no cash receipt or realized settlement is inferred. |
| Direct `TargetIntent` accepted unresolved context clocks | An UNKNOWN observation clock was rejected by other typed proposals but accepted by a directly constructed target. | Direct targets now reject unresolved clocks before binding the context, consistent with other typed proposal paths. Legacy missing context remains `None`, with no inferred qualification. |
| Invalid primary-bar metadata could enter a stateful strategy | A bar claimed availability one second before its own close; another claimed ETH while the snapshot declared BTC. Both reached the real EMA strategy. | Context binding checks bar chronology and primary instrument identity before calling the strategy. Tests verify both EMA update counters and adapter version remain zero after rejection. |
| Monetary resource quanta had incomplete units | The coordinator identified missing cost precision and virtual-capital asset/precision. Independent witnesses confirmed grants and requests with no such units were accepted. | `cost_scale`, `capital_asset` and `capital_scale` are required on both grant proposal and request. Exact units participate in scope matching; malformed or missing declarations fail closed. |

Nine focused witnesses failed against the unchanged baseline. The first draft of the fold witness encountered another representation issue—equivalent UTC/local instants compared unequal—before its intended late-observation assertion. The corrected witness reached the causal-cut assertion and failed as expected. Both pre-fix outputs are retained. Two additional expiry/TTL witnesses then failed against the first correction and motivated the narrowly scoped typed-target changes. No failing case was deleted or weakened to obtain a pass.

## Monetary unit contract

`cost_currency` and `cost_scale` identify `data_cost_quanta`; `capital_asset` and `capital_scale` identify `capital_quanta`. Scale means decimal places: amount is `quanta × 10^(-scale)`. Scales are exact integers in **0–18**; bools, strings, floats, negatives, nulls and excessive scales are invalid. Asset/currency identifiers use the existing bounded identifier rules. Units remain required for zero budgets, so a later nonzero request cannot inherit an unspecified denomination.

The resource limit, used count and requested count share the same declared units. A scale/asset mismatch between grant proposal and request returns `NO_EXACT_DECLARED_SCOPE`; no conversion, pooling or most-permissive selection is attempted. The updated synthetic capability example uses USD cents (`cost_scale=2`) and USDT millionths (`capital_scale=6`). A separate test compares a one-satoshi paper resource with exact BTC/8 units and verifies that the request remains unmodified and every effect/funding permission is false.

These are comparison units in a proposal-review API. They do not authenticate balances, entitlements, exchange rates, atomic counters or real capital reservations.

## Reviewed limits and preserved behavior

The current scope/account/venue/instrument/model/guard/epoch matching, exclusive expiry, revocation handling and concurrent-grant ambiguity remain intact. Every capability level stays descriptive. Even caller-declared highest qualification states cannot create operational permission; the effect actions still return their native or independent authority requirement. The result always sets `effect_permission`, `funded_authority` and `order_submitted` to false. Issuer authentication, revocation completeness and independent qualification remain unverified; resource counters remain declared and non-atomic.

The MajorsSwing normal and neutral paths carry the same supplied context through forecasts and targets. Their arithmetic was not changed. New typed horizon/expiry rules do not authenticate owner mandates, financial-state references, quote histories, calendars or the actual source evidence. The legacy adapter checks the supplied snapshot before invoking its stateful strategy, but cannot reconstruct all prior hidden indicator history. The legacy snapshot identifier is a declared correlation identity, not a new proof of complete payload authenticity. Actual issuer custody, native effect integration, owner authority and prospective economic usefulness remain external gates.

## Commands and evidence

From `gym-core`, using this checkout's source and an installed project environment:

```bash
PYTHONPATH="$PWD/src" python -m pytest -q tests/test_decision_contracts.py tests/test_capability_scope.py tests/test_specialists_and_treasury.py tests/test_trading_framework.py --basetemp=/absolute/new/workspace-test-root
python -m ruff check src/gym/domain/decision_contracts.py src/gym/domain/target_protocol.py src/gym/services/governance/capability_scope.py tests/test_decision_contracts.py tests/test_capability_scope.py
python scripts/complexity_ratchet.py
```

`temporal-independent-final.txt` records 324 passed and no skips. `independent-review-receipt.json` binds exact corrected source/test/example hashes and records the validation scope. This is a targeted local review, not final integrated hosted CI. One attempted consumer run referenced a nonexistent test filename and executed no tests; that command failure is retained separately from the corrected 28-test run. The root coordinator owns CLI integration, final publication and final-head CI.

For interruption recovery, read `independent-review-checkpoint.json` first, verify the receipt hashes, preserve the pre-fix logs and continue from the recorded next action. Run only a new witness or the scoped gate needed to resolve a concrete remaining risk. Do not treat a saved timestamp as evidence that a worker or CI job is still running, and do not promote external gates from these synthetic tests.

## Integration receipt packaging

The coordinator’s whole-increment diff check found trailing whitespace emitted by pytest in the three original failing logs. They are now stored as `.txt.gz` without any byte changes after decompression. `failure-log-archives.json` maps their original paths and SHA-256 identities to the exact archives; original review receipts remain historical. This corrects receipt packaging only, not a runtime assertion or research outcome.
