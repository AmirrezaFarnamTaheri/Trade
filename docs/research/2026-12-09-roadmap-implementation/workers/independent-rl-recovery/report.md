# Independent RL and investigation-recovery review

## Decision and scope

**Accept the bounded implementation and retained synthetic evidence for research use. Keep the RL adoption decision negative and all operational, prospective and financial gates open.** This is an independent agent review of the W09 inventory challenger and W08 local checkpoint service, not an authorized human approval or a review of every repository file.

The original reviewer did not author either implementation or its original tests. After interruption, a separate reviewer resumed the saved checker, receipt and checkpoint rather than assuming an unfinished review had passed. `verification.json` identifies the exact reviewed sources, original experiment commit and evidence hashes. The integrated label amendment changes reporting metadata; it does not change policy fitting, accounting, actions or the frozen results.

One material reporting ambiguity was found and corrected: `cash_after_debt` and `remaining_debt` mean hypothetical surplus/shortfall after applying available cash to debt. No repayment transition occurs. The current callable explicitly labels these diagnostics, keeps `debt_settlement_performed: false`, and retains actual `cash_before_debt` and the complete `gross_debt`. Both zero-cash and surplus-cash witnesses pass. The original registered result remains unchanged, with the clarification appended separately in `../rl-challenger/terminal-debt-basis-amendment.json`.

No additional accounting, source-to-fit leakage, guard or checkpoint-transaction defect was demonstrated in the reviewed scope. This statement is limited to the inspected code, tested cases and retained synthetic run.

## Independent reconstruction

`review_evidence.py` imports only the Python standard library. It independently reconstructs sale proceeds by summing per-unit prices, subtracts exact fees, preserves inventory and gross debt, applies protected inventory and fee-budget bounds, evaluates finite chance-tree values with rational arithmetic, and replays the saved policy tables against the saved paths. It does not import the application or train a policy. The resumed separate-interpreter run reproduced the earlier `replay-result.json` byte for byte.

| Evidence checked | Verified scope |
|---|---|
| Original source freeze | All five files match their declared hashes at registered source commit `5356e0f83770d793ec99c13bcee4d74adca07eae` |
| Current source amendment | Only the reviewed challenger report labels/limitations and two focused test cases differ among those frozen files |
| Training observations | All 3,840 transitions: state continuity, actual fills, exact cash/fee/inventory legs, terminal reward and observation schema |
| Fit census | All 9 fits, their observation/policy hashes, declared budgets and nonselection status |
| Final observations | 640 distinct path identities, each shared across its 14 policy/fit records; all 8,960 outcomes independently replayed |
| Privileged oracle | Five exact initial DP values and corresponding policy-table digests reconstructed independently |
| Report summaries | All 70 summary groups and 20 paired comparisons recomputed; conditional means and intervals agree |
| Recovery export | Three canonical hash-linked records and one content snapshot; STARTED then FAILED retained; external head anchor matches |

The protocol commit precedes the implementation and retained-results commits in the original worker history. This verifies recorded ordering and source identities, not trusted third-party timestamps or independent custody.

The independent checker has adversarial controls. It rejects altered outcome utility and altered training cash even after outer archive hashes are recomputed. It rejects a genuine valid-prefix recovery rollback after the removed tail's snapshots are also removed and schema guards restored; the failure specifically identifies the retained external head anchor. Running the checker with Python assertions disabled refuses to produce a review result. These controls demonstrate that the checker performs substantive arithmetic/anchor checks rather than accepting a matching outer checksum alone.

## Information, control and interpretation

Inspection of the fitting and evaluation path confirms that each seed's Q, empirical DP and empirical MPC receive the same recorded observations, and fitting occurs before final paths are generated. The input records contain observed requested action, actual fill, successor and reward, without latent unexecuted capacity. Changing only the final evaluation seed leaves the fitted policy census unchanged in the contract tests. All fits remain in the report; no favorable seed is selected.

DP and MPC have an explicit structural advantage: they pool observed market/action outcomes across time and financial states using known accounting, while tabular Q fits individual state/action pairs. All receive the same update ceiling, but actual computation differs and is recorded. This is a declared comparison, not a proof of identical inductive bias or equal wall-clock cost. The true-model oracle additionally knows the simulator and stress schedule and is correctly labeled privileged.

The constraint layer remains outside learned policy logic. Proposed sales must satisfy current visible depth, remaining inventory, protected inventory and the fee budget. Unsupported policy states abstain; invalid proposed actions are separately rejected. The accounting transition is pure and validates integer quantities before constructing a new state. Horizon end leaves gross debt, accrued interest and residual inventory visible; indicative inventory marks are not sale proceeds. The debt-label amendment resolves the only reporting ambiguity found here.

The statistical denominator is each case's 128 independent synthetic path streams, conditional on its frozen fits. It is not 8,960 policy records or the sum of seed/path comparisons. The normal-approximation intervals are descriptive, unadjusted for multiple comparisons, and do not establish population-wide learning superiority. The 640 paths span five deliberately different cases; they are not pooled into one homogeneous efficacy sample.

The retained conclusion is appropriate: Q loses to same-data DP in nominal, terminal-halt and unseen-liquidity mean-of-fits comparisons; its fee-shock result varies strongly by seed and coincides with unsupported-state fallback and guard rejections; protected-inventory evidence is inconclusive. Immediate liquidation remains competitive and often stronger. The reviewer found no basis to advance this learner into execution authority or to retune against these final paths.

## Recovery guarantees and limits

The reviewed service uses `BEGIN IMMEDIATE`, FULL-synchronous SQLite transactions, expected-head comparison, immutable request identities and artifact bytes stored in the same transaction as their checkpoint. Inspection and tests cover missing/corrupt state, conflicting retry, concurrency, immutable guards, typed charter identity and acceptance-state conditions. Tests terminate actual child processes at three transaction boundaries; incomplete writes roll back, and a committed-but-unacknowledged result is recovered idempotently.

The exported drill contains the original failed attempt, rather than reporting it as successful recovery work. The separate standard-library checker verifies canonical record bodies, chain identity, referenced artifact bytes and an externally retained head. Production tests additionally cover schema guards and refusal behavior; the small independent checker is deliberately specific to the retained drill.

Hashes cannot prevent an administrator from replacing an entire unanchored local history. A valid-prefix rollback needs an independently retained expected head to be detectable. Export is a local copy with `durable_upload_verified: false`; remote durability must be established by the coordinator's publication and readback. Qualification dimensions and reviewer names are reported metadata, not authenticated grants. The service explicitly keeps independent custody and financial authority false. Export/restore interruptions can leave an incomplete new destination; they do not justify overwriting that destination or treating it as accepted evidence.

## Validation and resumption

The resumed run passed **89 tests**: 45 RL contracts, 40 checkpoint contracts and four independent-checker controls. After strengthening the valid-prefix rollback control, the four checker tests passed again; lint and `git diff --check` passed. The original combined test output is retained as `validation-tests.txt`.

Two review-setup failures remain recorded in the checkpoint/verification history: a metadata update initially used a path relative to the wrong working directory, and the checker test initially omitted an explicit `check=False` in its expected-failure subprocess invocation. Both were corrected. Neither changed registered study bytes or concealed an experiment outcome.

From the repository root, run the retained-evidence checker with a fresh output destination:

```sh
python -I docs/research/2026-12-09-roadmap-implementation/workers/independent-rl-recovery/review_evidence.py --output /path/to/new-review.json
```

The script refuses to overwrite an existing output. Run its four adversarial controls explicitly with pytest; the directory is an evidence package outside the application's default test collection. The 85 application contracts remain in `gym-core/tests/test_rl_inventory.py`, `test_rl_challenger.py`, and `test_investigation_checkpoint.py`.

Remaining requirements are full integrated final-head CI, remote artifact readback, permitted real action/outcome support, market calibration, protected prospective evidence, actual owner and data-rights facts, installed-host/operator qualification, and independent authorized approval. RL2/RL3 and funded operation remain blocked. A new research hypothesis must receive a new protocol and run identity; this review does not authorize consuming protected cohorts or overwriting the negative benchmark.

## Append-only public-source and fresh-checkout readback amendment

The historical worker commit IDs above identify the original investigation. Authenticated publication creates different remote commit objects with the same verified file trees; a fresh GitHub checkout need not contain the worker objects. For the frozen RL implementation, use published commit [`600e44e5a34b248a78ffed1f14f6c28c5426ecc1`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/600e44e5a34b248a78ffed1f14f6c28c5426ecc1). All five entries in `../rl-challenger/implementation-freeze.json` were independently hashed from that public commit and match exactly. Worker commit `5356e0f8` remains original provenance; it is not a required Git lookup for reproduction.

The named artifacts were retrieved afresh from public branch head `f4e7ee9087c14f13edb9d6e29d5d3d34f2698ef8` into a GitHub-only partial/shallow repository with no local object alternates. Its only cached commit objects were that public head and the explicitly fetched public frozen-source pin. The original worker commits `5356e0f8`, `0518d272` and `36b6940d` were absent. Both the standard-library RL/recovery replay and `verify_store.py` passed there, reproducing the retained results and the exact three-record/one-snapshot recovery head. No policy was retrained or original receipt rewritten.

`public-source-readback.json` records the source-pin mapping, five frozen-file hashes, eight artifact readbacks, commands, public commit identities and remaining limits. This closes remote readback for those specific retained bytes at the observed public head. It does not retroactively change the earlier receipt's `remote_durability_verified: false`, prove indefinite availability, establish independent custody or grant authority.

The replay and store verifier do not resolve Git commit IDs or execute historical command strings embedded in the saved database. Historical absolute paths are retained evidence, not portable commands to run. A new optional `recovery_drill.py` invocation obtains its current checkout's `HEAD`; it does not require the original worker commit. Use an ordinary Python interpreter with assertions enabled for the retained store verifier. For a shallow checkout, fetch the public frozen-source commit explicitly before inspecting its five files:

```sh
git fetch origin 600e44e5a34b248a78ffed1f14f6c28c5426ecc1
```

The retained-artifact replay itself needs only the checked-out evidence files and a fresh output path; it does not need that historical source fetch or application dependencies.
