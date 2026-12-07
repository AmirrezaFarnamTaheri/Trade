# Qualification status surface — the read-only caller the four decision gates never had

**Status: implemented and verified read-only. It authorizes nothing.** No store is written, no order
is staged, no capital is allocated.

## The gap this closes

Four governance components are proven by tests and had **no caller anywhere in `src`**:

| Component | Function | Proof today |
|---|---|---|
| Qualification gate | `gym.services.governance.qualification_gate.gate_qualification` | `tests/test_qualification_gate.py` |
| Cohort sufficiency | `gym.services.governance.trial_design.assess_cohort` | `tests/test_trial_design_freeze.py` |
| Trial freeze | `gym.services.governance.trial_design.freeze_trial` | `tests/test_trial_design_freeze.py` |
| Window reuse | `gym.services.governance.trial_design` / `qualification_gate` reuse rules | `tests/test_qualification_gate.py` |

The plan's R1 step 4 asks that a checkpoint be able to reference verified receipts for the claims it
substantiates. Nothing in the running system could reach that decision, so the claim and its evidence
stayed in prose. `gymctl qualification` is that surface: it reads, it prints, it decides nothing itself.

## The command

```
gymctl qualification list    [--demo]
gymctl qualification cohort  --design-id <64-hex> --cohort <observed-cohort.json> [--demo]
gymctl qualification gate    --claim <qualification-claim.json> [--demo]
```

- `--data <dir>` selects the workspace (default: repository `data/`); the command reads
  `<dir>/live/experiments.sqlite3` or, with `--demo`, `<dir>/demo/experiments.sqlite3`.
- `list` takes no input file.
- Exit codes: `0` the component answered; `2` missing or malformed input (one JSON object with an `error`
  field on stdout, never a traceback); `1` (list mode only) a stored `TRIAL_DESIGN` event did not
  reproduce its own identity — it is reported under `rejected`, never silently dropped.

## What each mode prints

All three print one JSON object on stdout. The component's own `authority`, `funded_authority` and
`independent_final_evidence` fields are printed as the component emitted them, not restated.

### `list`

```json
{"schema": "qualification-status/1", "mode": "list", "store": "live",
 "registry": "PRESENT", "designs": [{
   "design_id": "<64-hex>", "event_id": "<64-hex>",
   "strategy_id": "…", "control_id": "…", "venue": "…", "decision_schedule": "…",
   "window": {"train": ["<from>", "<to>"], "tune": [...], "test": [...]},
   "digests": {"data": "<64-hex>", "code": "<64-hex>", "fee": "<64-hex>"},
   "record": { … the frozen trial-design/1 record … }}],
 "authorizes": "NOTHING", "read_only": true}
```

Designs come only from `kind='TRIAL_DESIGN'` events of the selected store, decoded with
`trial_design.reconstruct_trial` (which re-derives the design and refuses a record that does not
reproduce itself). Nothing is inferred from code, defaults or a template: a store with no frozen
design prints `"registry": "ABSENT"` or `"designs": []`.

### `cohort`

Prints `trial_design.assess_cohort(design, ObservedCohort(…))` unchanged: `schema` `trial-cohort/1`,
`design_id`, `outcome` (`SUFFICIENT` | `INSUFFICIENT_EVIDENCE`), `reasons` (`NO_DECISIONS`,
`INCOMPLETE_COHORT:<n>_MISSING`, `UNDERPOWERED:<power><<required>`, `EVIDENCE_ALREADY_SEEN`), the
`evidence` block (`decision_slots`, `effective_n`, `power`, `required_power`, `complete`,
`missing_slots`, `unfilled_orders`), `authority: PAPER_ONLY`, `funded_authority: false`,
`independent_final_evidence: false`, and the component's own `limitation` text.

Cohort JSON: `decision_slots` (int) and `complete` (bool) are required; `missing_slots`,
`unfilled_orders` (int), `returns` (array of numbers) and `consumed_windows` (array of `[from, to]`
zoned ISO pairs) are optional.

### `gate`

Prints `qualification_gate.gate_qualification(<store root>, claim)` unchanged: `schema`
`qualification-gate/1`, `plan_id`, `strategy_id`, `family_id`, `verdict`
(`QUALIFIED` | `NOT_ESTABLISHED` | `ENGINEERING_ONLY` | `INVALID_INPUT`), `statistical_verdict`,
`evidence_use` (`INDEPENDENT` | `ENGINEERING`), `holdout_class`, `receipts`, every `reason`, the nested
`qualification` record, `authority: PAPER_ONLY`, `funded_authority: false`,
`independent_final_evidence: false`, and the component's `limitation`.

Claim JSON: `plan` (the `ComparisonPlan` record: strategy, primary benchmark, required controls,
`test_from`/`test_to`, sample unit, `min_net_effect_bps`, `min_power`, `trial_count`,
`executable_cost_bps`, `fill_fidelity`, optional `gap_policy`/`coverage_floor`/`notes`), `evidence`
(the `QualificationEvidenceInput` fields, with `net_returns_by_cost_bps` keyed by cost bps),
`receipts` (list of registration-receipt ids, read from the selected store root),
`holdout_class`, and `consumed_windows`.

## How read-only is kept

- The registry is opened through `sqlite3.connect(<file>.resolve().as_uri() + "?mode=ro", uri=True)`,
  the same pattern `qualification_gate._query` already uses. The mutable `ExperimentRegistry`
  constructor (which creates the file, WAL and triggers) is never called.
- Nothing else is opened for writing. `gate` only reads receipt files via `read_receipt`.
- Measured on the real workspace (`data/live`, 2026-12-06): `qualification list` left
  `experiments.sqlite3` byte-identical (`Get-FileHash` unchanged) and created no file in the store
  directory. The same byte-identity assertion is in the test suite.

## What this surface does **not** prove

- `gate` reads the plan, the evidence sample, the receipt ids, the holdout class and the consumed
  windows **from the operator-supplied claim JSON**. It verifies the receipts exist and are
  `FINALIZED`, and it refuses a reused window — but a caller who omits a consumed window is not
  detected. `qualification_gate.recorded_windows(root)` already exists as the durable reader for that
  set; wiring it into this command is a later step, not a claim made here.
- `assess_cohort` is a sufficiency prerequisite, not a result. `SUFFICIENT` says the cohort could
  count; it does not say the strategy qualified.
- Every verdict remains `PAPER_ONLY`, `funded_authority: false`, `independent_final_evidence: false`,
  because one filesystem user can still alter the store, the data or the clock. Nothing here is
  custody, and nothing here arms or funds a strategy.

## Verification

- `gym-core/tests/test_qualification_status_command.py` (new, 6 cases, all driving `cli.main`): a
  frozen design listed with its window, control and three digests plus byte-identical store; a store
  with no registry printing no designs; a 20-slot cohort reported `INSUFFICIENT_EVIDENCE` with its
  underpowered reason; a reused window printing `ENGINEERING_ONLY` / `evidence_use: ENGINEERING`; an
  unknown design id and a malformed cohort file each returning exit `2` with a JSON error and no
  traceback.
- `tests/test_qualification_gate.py` and `tests/test_trial_design_freeze.py` still pass unchanged;
  together with the new file: 41 passed.
- `python -m ruff check` clean on the three touched Python files.
