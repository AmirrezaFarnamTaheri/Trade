# W08 registered-attempt census repair

## Verified baseline defects

At application baseline `7a48e075c36bacf04671604ce811f3f5f770f27a`, targeted fixtures demonstrated two incorrect progress summaries: an unregistered RESULT could subtract from the count of genuinely pending ATTEMPTs, and a newer RESULT under the wrong parent experiment could replace a valid earlier failed outcome. `baseline-failures.txt` preserves the initial regression output. New diagnostic-field tests also initially failed because those fields did not exist; those missing fields are enhancements, not independently observed deployed defects.

The `append()` helper additionally permitted caller values to override reserved envelope fields such as kind, store, parent, recorded_at and returned id. Seven explicit boundary cases demonstrate this. Existing reviewed internal callers do not require these collisions; the repair rejects them before any insert. This is a demonstrated helper weakness, not a claim of a remotely exploited endpoint.

## Changes and behavior

Progress now resolves each result to a previously registered ATTEMPT in the **same store and parent experiment**, then chooses its latest matching outcome. An unlinked or wrong-parent result remains an observation but cannot close another attempt. The result sample marks whether each record has a matching registered attempt; its readiness/trade counts require that registration.

New diagnostics preserve all result observations by state, count unlinked result records and count registered attempts with repeated results. Thus an ABORTED/FAILED observation remains visible after a later COMPLETED result, while the registered trial count does not increase merely because an outcome was recorded again. These are counts of records or registered attempts, not independent samples. Process liveness and financial authority remain UNKNOWN and false respectively.

No existing event or negative result is deleted. This change does not invent an outcome for crash-interrupted attempts. Existing trial budgets, multiplicity correction, holdout overlap policy, frozen evaluation criteria and the protected 8 February 2027 protocol remain unchanged.

## Validation

**96 tests passed**, covering the 11 new census/envelope cases and existing research workspace, scorecard, market campaign, walk-forward, replay annotations, global trial ledger, multiplicity, holdout, trial-governance and ResearchProtocol behavior. Python lint and maximum cyclomatic complexity 20 both pass. The original 11 failing regressions are retained separately; new post-fix acceptance is recorded in `verification.json`.

Reviewed existing safeguards: TrialLedger registers attempts before observations, deduplicates explicit attempt identities without conflating repeated invocations, and includes the complete committed attempt set in multiplicity assessment. Preregistration cannot follow existing attempts, exhausted budgets reject new attempts, and stale assessments fail release lookup. Holdout overlap remains conservative for missing or malformed historical coverage; the governed prospective path calls the single-look gate with rescore disabled. Local release bundles and signature verification do not grant independent custody or financial authority.

These are scoped source observations and passing local tests. Actual production registry contents, independently sealed holdout custody, remote integrated CI and the eventual 2027 checkpoint outcome are not established here.

## Reproduction

Run from `gym-core`:

```sh
uv run --no-sync pytest -q tests/test_experiment_census.py tests/test_research_workspace.py tests/test_experiment_scorecard.py tests/test_market_campaign.py tests/test_walk_forward.py tests/test_replay_annotations.py tests/test_global_trial_ledger.py tests/test_trial_multiplicity.py tests/test_holdout_ledger.py tests/test_trial_governance_and_alerts.py tests/test_research_protocol.py
```
