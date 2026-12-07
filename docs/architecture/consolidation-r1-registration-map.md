# R1 registration map: identity, write order, attempt counting and failure outcome

Scope: the registration and qualification paths the plan names for R1 — `research_protocol.py`,
`prospective_comparisons.py`, `research_receipts.py`, `research_ledger.py`, `trial_governance.py`,
`evidence_protocol.py`, `services/governance/qualification.py`. Read from the checkout at plan baseline
`19af4ed` plus the working tree.

The two flows write to **different stores**, so the map is per flow:

| Store | File | Owner |
| --- | --- | --- |
| Evaluation registry | `research_protocol.sqlite3` | `ResearchProtocol` |
| Experiment registry | `experiments.sqlite3` | `ExperimentRegistry` |
| Trial ledger | `trial_ledger.sqlite3` | `TrialLedger` |
| Holdout ledger | `holdout_ledger.sqlite3` | `HoldoutLedger` |
| Registration receipts | `research-receipts/<id>.json` | `research_receipts` |

## 1. Registration paths

| Path | Entry point | Identity | Order of writes | Attempt counting | Evidence window | Failure outcome |
| --- | --- | --- | --- | --- | --- | --- |
| Single evaluation | `ResearchProtocol.register` (`research_protocol.py:103`) | `digest(body)` over the frozen configuration | 1 receipt `PENDING` → 2 `evaluations` row (`REGISTERED`, committed) → 3 `trial_attempts` row → 4 receipt `FINALIZED(attempts=1)` | One attempt per evaluation id in `trial_ledger.sqlite3`; `consume` flips `REGISTERED`→`CONSUMED` before reading data, so a failed run cannot be retried | `[test_from, test_to)`, future, disjoint, ≤31 days, ≥1 purge period after `selection_end` | Receipt `PENDING` → converge on restart; `FAILED` + `DANGLING_ATTEMPT_WITHOUT_REGISTRATION` when the registry row is absent; `consume` raises `registration receipt is unresolved` |
| Matched comparison | `register_comparison` (`prospective_comparisons.py:42`) | `digest(body)` over the frozen configuration (also the budget id) | 1 receipt `PENDING` → 2 `PROSPECTIVE_COMPARE` event (`BEGIN IMMEDIATE` open) → 3 `trial_registrations` row (when a budget is declared) → 4 `trial_attempts` rows, one per candidate → 5 registry commit → 6 receipt `FINALIZED(attempts=len(candidates))` | One attempt id per candidate, `comparison_attempt_id`, stable across retries: `"<registry-or-config-digest>.<index>"` | `[test_from, test_to)`, future, disjoint, ≤31 days and ≤1440 fixed-bar decisions | Receipt `PENDING` → converge on restart; `FAILED` + `DANGLING_ATTEMPT_WITHOUT_REGISTRATION` when the event never committed; `evaluate_comparison` raises `registration receipt is unresolved` |
| Holdout look | `consume_holdout` (`prospective_holdout.py:24`) | `digest({store, coverage, comparison_id, attempt_id})` | One append to `holdout_ledger.looks` before any holdout observation is read | One look per attempt id; `verify_holdout` re-derives the same window and checks it was the *first* look | `[test_from, test_to)` at microsecond resolution, scoped to the symbol and store | Data read is refused when the look cannot be recorded; a missing or altered look fails verification |
| Qualification | `evaluate_strategy_qualification` (`governance/qualification.py:222`) | The caller supplies the series; the function holds no store and no identity | None — pure function over `QualificationEvidenceInput` | `r02_effective_n` discounts dependent observations; `r01_power` gates the verdict | `common_timestamps`, required non-duplicate UTC instants | `INVALID_INPUT` with a structured reason list; `NOT_ESTABLISHED` when underpowered; `FAILED` on a named gate; `QUALIFIED` otherwise |

## 2. Cross-store windows these orders create

A receipt exists because two of these steps cannot commit together.

- **Single evaluation** commits the registry *before* the ledger. A crash in between leaves a
  registered evaluation with no counted attempt — an under-counted denominator. Recovery re-records the
  attempt; the ledger is idempotent on `attempt_id`, so the repair cannot double-count.
- **Matched comparison** commits the ledger *before* the registry (the ledger write is the budget
  guard, so it must land first). A crash in between leaves counted attempts with no registration behind
  them. This is the reverse exposure: an **over-counted** denominator. The ledger is append-only, so
  those attempts cannot be withdrawn; recovery records the receipt as `FAILED` so the surplus is
  visible instead of being silently re-counted on the next registration.
- **Legacy receipts** written before R1 carry no `kind` field. They are read as `evaluation`, which is
  the flow that wrote them.

## 3. What changed in R1

- `research_receipts` gained a `kind` (`evaluation` | `comparison`) stored in the receipt body and
  filtered by `pending_receipts` / `reconcile_receipts`. Both flows share one receipt directory, so
  without it a comparison pass would converge an evaluation receipt against the wrong attempt store
  and report a healthy registration as dangling.
- `register_comparison` now opens a receipt before either store is written and finalizes it after both,
  with `attempts_recorded = len(candidates)`.
- `reconcile_comparison_receipts` converges pending comparison receipts, per receipt, using that
  comparison's own candidate count.
- `evaluate_comparison` converges its receipt before any decision and refuses to evaluate when it is
  unresolved.

`tests/test_registration_recovery_orders.py` interrupts the real flow at each order the plan names:
before the registry write, after the ledger commit, and before publication, and requires that the retry
neither creates a second attempt nor evaluates without its counted attempts. `tests/test_research_protocol.py`
already covers the single-evaluation orders.

### The reuse gate and the qualification caller

`check_comparison_inputs` already returned `WINDOW_ALREADY_SEEN`, but nothing supplied it with the
windows already in use — the rule had no caller. R1 adds both halves:

- `evidence_protocol.window_already_seen` is now the single owner of the overlap test; the comparison
  freeze calls it instead of restating the comparison.
- `governance/qualification_gate.recorded_windows` reads every window a local registration has already
  claimed, from `research_protocol.sqlite3` (consumed, evaluated or incomplete), `experiments.sqlite3`
  (`PROSPECTIVE_COMPARE`) and `holdout_ledger.sqlite3` (each recorded look's coverage), read-only.
- `governance/qualification_gate.gate_qualification` composes a `QualificationClaim` — frozen plan,
  evidence, registration receipts, holdout class, consumed windows — and returns a verdict:
  `INVALID_INPUT` when a required input is missing or invalid, `ENGINEERING_ONLY` when the window was
  already seen, otherwise the statistical verdict from `evaluate_strategy_qualification`. A claim may
  raise the bar it is judged against but never lower it.

`tests/test_qualification_gate.py` exercises the positive, insufficient, invalid and reused cases, and
reads the durable windows back out of real registrations.

## 4. Still open for R1

1. **No installed caller.** `gate_qualification` is proven by tests; no CLI or API path invokes it yet.
   The same is true of `check_comparison_inputs`, so this is the existing shape of these gates rather
   than a regression introduced here.
2. **Duplicated registration glue** was not retired: both flows still construct their own configuration
   digest and their own attempt tuples. The caller checks that the plan requires before retiring it now
   pass, so this is available follow-up rather than a blocker.
