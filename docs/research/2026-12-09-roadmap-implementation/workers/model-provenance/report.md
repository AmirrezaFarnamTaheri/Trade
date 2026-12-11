# DATA-08 — model knowledge clocks and contamination diagnostics

## Result and scope

The missing software contract is implemented. `gym.domain.model_provenance` validates bounded model, retrieval, unit and forecast declarations. `gym.services.model_provenance` appends their immutable versions, registered attempts, forecasts, outcomes and terminal results to the existing `ExperimentRegistry`. It creates no parallel trial database, introduces no dependency, and grants no trading or funding authority.

This work implements the software portion of DATA-08 in `docs/research/2026-12-08-complete-investigation/autonomous-finance/S-recommendations.json`. That recommendation identifies a specific gap: authenticating when documents were available does not authenticate the information encoded in model parameters. It requires honest treatment of unresolved training information, provider updates and limited contamination probes. The original research recommendation and central review qualifications remain unchanged.

**Verified locally:** the strict adapter rejects or disqualifies the adversarial cases below, exact binary loss calculations match hand calculations, and the native experiment census retains incomplete/aborted attempts. **Unknown:** actual model artifacts, provider training/adaptation histories, authenticity of supplied evidence, independent outcome custody and prospective predictive performance. No model inference, training, paid provider access or protected cohort evaluation was performed.

## Model and information identities

Every model version records a logical model key, immutable version tag, provider, provider version, checkpoint SHA-256, release time, pretraining cutoff, adaptation status/cutoff, provenance status and bounded evidence references. Nullable fields explicitly represent unknown information. A declared document reference is metadata; the service never claims to authenticate it.

Changing metadata requires a new version tag. A new tag or local name cannot erase an update attached to the same provider/version/checkpoint binding. `record_update` appends `UNDOCUMENTED_PROVIDER_CHANGE`, `PIN_MISMATCH` or `WITHDRAWN` evidence; the original version survives. A new artifact needs a distinct declared binding and its own review. Declared hashes are not proof that a remote provider actually served those weights.

Each protocol freezes baseline and candidate version IDs, a retrieval policy and snapshot identity, 1–32 paired units, two or three input variants per unit, and an attempt budget of 1–16. Unit ID, declared independent-unit ID and original item hash must be unique within the protocol. Reusing an independent-unit ID or item hash in another registered protocol is disclosed and blocks temporal eligibility. Hashes cannot establish real-world independence if a caller supplies false identities; independence remains declared.

| Clock | Meaning | Contract treatment |
|---|---|---|
| Model release/training/adaptation | Declared provider or artifact history | Unknown fields stay unknown; known cutoffs cannot follow release or assert a future observed date |
| Item event/publication/receipt | Event occurrence, public release and declared research receipt | Known chronological order must end before decision; unknown/order violations block eligibility |
| Retrieval availability | Declared availability of the frozen manifest | Must be known and available by both forecast creation and decision when retrieval is enabled |
| Protocol/attempt receipt | Native registry receipt time | Model version precedes protocol; attempt registration precedes forecast creation |
| Forecast creation | Caller-declared creation time | Cannot be future relative to native receipt; available item/retrieval information must precede it |
| Forecast receipt | Native local append time | For prospective claims, must precede decision and the later target outcome |
| Outcome event/observation/receipt | Frozen target date, declared observation and native append | Observed no earlier than target and no later than native now; complete paired forecast matrix freezes before any outcome is appended |

Native receipt times come from the registry and are not request fields. Caller-declared clocks and evidence references remain unverified. A local database/hash chain is not an independent timestamp or custody service.

## Eligibility is separate from scientific acceptance

For `CLEAN_HISTORICAL`, unresolved pretraining/adaptation information, unpinned identities, post-decision model releases or cutoffs, unknown item clocks, provider changes and invalid freeze order block temporal eligibility. Passing those declaration checks only produces `eligible_for_independent_temporal_review=true`. `clean_historical_skill_established` remains **false** even for internally consistent documentation: supplied metadata cannot prove parametric cleanliness.

For `PROSPECTIVE`, protocol registration must precede all future decisions. Model/protocol/attempt/forecast freezes must be ordered; the native forecast receipt must precede each decision and later target. Each outcome refers to a hash of the same complete forecast matrix. The service does not expose an outcome before that matrix is complete and refuses new forecasts once any outcome is recorded. Unknown pretraining content does not itself invalidate a genuinely later native prediction clock, but actual served identity and later outcome custody still require external verification. `prospective_performance_established`, `provider_provenance_authenticated`, `independent_custody` and `funded_authority` remain **false**.

An `EXPLORATORY` protocol can retain descriptive evidence but never qualify as a clean claim. Repeated local attempts are exploratory; the service chooses no winner. A `COMPLETED` result means the paired matrix was completed, not that a research hypothesis passed.

## Bounded paired probes

Every declared unit must have predictions for both fixed model versions and every frozen input variant. `ORIGINAL` is required, together with `ANONYMIZED`, `COUNTERFACTUAL`, or both. Anonymization preserves the declared binary target. The counterfactual target is explicitly `1 − original outcome`; this is a synthetic label intervention and is not another observed world or a general causal model.

The report calculates exact Decimal Brier losses, candidate-minus-baseline mean loss and paired variant-minus-original loss for each model. It reports the declared independent-unit count and never estimates significance or establishes leakage causality. Identical performance after anonymization does not prove clean pretraining. A performance change may arise from ordinary task difficulty, altered signal or other causes. Either direction is possible.

The real-clock fixture contains two synthetic units and twelve supplied predictions. Baseline loss is 0.25 on all variants. Candidate losses are 0.25 original, 0.01 anonymized and 0.81 counterfactual: candidate sensitivity is **−0.24** and **+0.56**, respectively. `contamination_status=NOT_DETERMINED` and `cleanliness_proven_by_probe=false`. Its candidate release/training cutoff follows the historical decision, and adaptation information is unresolved, so temporal review eligibility is false. Its old outcomes were known to the fixture author; it is not a prospective experiment.

## Strict adapter

```python
from gym.services.model_provenance import model_provenance_action
result = model_provenance_action(root, request, store="demo")
```

Requests require `schema: "tradinggym-model-provenance/1"` and an exact action-specific shape. Writes require a bounded `request_id`; census reads do not. Unknown fields, malformed identifiers, nonfinite/non-JSON values and inputs larger than 1 MiB are refused. Store must be `demo` or `live`; neither label grants authority.

| Action | Additional request fields | Result |
|---|---|---|
| `register_model` | `model` | Immutable model-version event |
| `record_update` | `model_version_id`, `reason`, `evidence_ref` | Appended binding update/withdrawal observation |
| `register_protocol` | `definition` | Frozen model/retrieval/unit/attempt-budget protocol |
| `begin_attempt` | `protocol_id`, `trial_label` | Registered attempt before forecast submission |
| `forecast` | `attempt_id`, `forecast` | One immutable model/unit/variant slot |
| `outcome` | `attempt_id`, `outcome` | One unit outcome bound to the whole forecast set |
| `evaluate` | `attempt_id` | Terminal `COMPLETED` or `INCOMPLETE` result; no partial metrics |
| `abort` | `attempt_id`, `reason` | Terminal `ABORTED` result, retained in the census |
| `census` | `protocol_id` | All protocol attempts/results, no selected attempt, unfinished IDs, overlaps, updates and native registry census |

Write responses contain `schema`, `action`, `event`, `idempotent` and `funded_authority:false`. The content-addressed ID is `event.id`. Census responses contain their own `through` and `as_of` from the same boundary used by the native registry census. New concurrent events beyond that boundary do not silently alter the returned model records.

The exact request repeated with the same operation ID returns the same receipt. Reusing an operation ID with changed content is refused. Duplicate forecast/outcome slots cannot overwrite prior values. A terminal result cannot be reopened; continuation needs another visible registered attempt within the frozen budget. Invalid submissions do not create a replacement result: the attempt stays visible and unfinished until explicitly evaluated or aborted.

Full nested field definitions are in the domain module. `example-register-model.json` is a valid single-action request; `run_example.py` demonstrates all registrations, paired forecasts, outcomes, evaluation and census without requiring placeholder IDs.

## Run and recover

From the repository root, using a Python environment with the project's dependencies installed:

```bash
PYTHONPATH="$PWD/gym-core/src" python docs/research/2026-12-09-roadmap-implementation/workers/model-provenance/run_example.py --root /absolute/new/model-example --output /absolute/existing/model-example-result.json
```

Both the evidence root and output file must be new. The output file's parent must already exist. The example refuses overwrite, uses the native receipt clock, and journals each exact request with `fsync` before invoking the adapter. It then journals the response. An exception leaves the evidence root available for review instead of deleting an inconvenient attempt.

On interruption:

1. Preserve `experiments.sqlite3`, request/response journals and any SQLite WAL files together before resuming. For a portable snapshot of an active database, use SQLite's backup API; copying only the main file while a writer runs can omit committed WAL content.
2. Match the last saved request's `request_id` to the response journal. If its outcome is uncertain, replay that exact saved request against the same root/store. Idempotency returns the original receipt after a committed write; an uncommitted write rolls back. Do not replace its forecast value or choose another outcome.
3. Read `census` for the saved protocol ID. Retain every attempt, incomplete result and provider-update observation. A record timestamp does not prove process liveness; the census explicitly reports `UNKNOWN`.
4. Continue an unfinished attempt only within its frozen units, model versions and clocks. If required evidence is unavailable, append `abort` with a concrete reason, or evaluate the incomplete matrix. Preserve either terminal outcome. A new attempt consumes budget and cannot rewrite the old one.
5. Save a native database backup, a complete paginated registry export at a fixed `through` boundary, journal hashes, source hashes and the result. Commit a new checkpoint before delegating or changing the question. Keep prior checkpoints and receipts; a changed protocol is another visible registered protocol.

`example-01/` preserves the original requests, receipts, 21-event export, closed native database and result from this run. Native timestamps/IDs differ on a new execution; expected counts, blocking reasons and exact losses do not. Reproduction uses files in the current checkout and does not require unpublished worker Git objects. Recorded worker commit IDs are provenance only.

## Validation and remaining gates

The targeted model/census run passed **59 tests**, and existing architecture/import-boundary checks passed **8 tests**. These cover unknown and post-decision information, stale item/retrieval availability, forecast and attempt freeze order, incomplete/unpaired/duplicate evidence, immutable requests/slots/results, provider changes surviving cosmetic renames, protocol/item reuse, concurrent census snapshots, separate stores and exact positive/negative/zero sensitivity calculations. Ruff passes and the complexity ratchet reports no function above 20. The initial pytest collection failure and subsequent successful runs are retained in `development-tests-*.txt`; the failed run executed no product tests.

The synthetic example demonstrates software behavior only. Real artifact verification, legitimate provider provenance, outcome authenticity, independent evaluator acceptance, a scientifically justified cohort/metric plan and prospective performance remain open. The adapter cannot prove a caller did not inspect outcomes elsewhere or search outside this registry; it reports no independent custody. It supplies no universal contamination detector, no decontamination guarantee, no model recommendation and no claim that leaked knowledge must improve returns.

## Independent review amendment — 9 December 2026

A separate delegated implementation review reproduced and fixed same-binding baseline aliases, repeated variant inputs within and across protocols, an attempt-local outcome freeze, and census initialization of absent journals. The fix commit is `eb098ab0ed2701d51137508450fa5cc367520eb0`; the scoped report and exact before/after receipts are in `independent-review/`. Seventy-six focused model/census/architecture/import tests pass; native records and explicit non-authority flags remain intact. Existing pre-fix aliased/duplicated protocols remain visible but receive blocking reasons when evaluated. Exact idempotent retries still recover the original committed forecast after outcome exposure.

Correction to an intermediate review assumption: the saved `example-01` already contains six distinct variant hashes across its two units; repeated inputs were in an old unit-test helper. The actual saved protocol passes the stricter structural contract. Read-only verification checked all 22 requests/responses, 21 native/exported events, 12 forecasts, two outcomes and frozen-matrix digests. All five original example files are byte-for-byte unchanged, and its historical eligibility remains false. No replacement example or model call was made.

A further census boundary regression confirmed that an existing empty/legacy database could still be initialized or have journal mode changed. Census now uses a query-only read-only SQLite connection to the existing current-schema journal, preserving live-WAL visibility and leaving writer initialization to explicit writes. The follow-up passed79 focused integration tests plus a dedicated live-WAL/write-refusal case. See the independent review amendment and original failure receipt for the precise observation/mutation boundary.
