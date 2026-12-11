# W09 RL0/RL1: bounded synthetic liquidation challenger

## Decision

**Keep this as an isolated research benchmark. The registered run does not support replacing the simpler controls or adopting a learned execution policy.** Q-learning underperformed same-data estimated-model DP in nominal, terminal-halt and unseen-liquidity cases on the frozen mean-of-fits comparison. Its fee-shock advantage was sensitive to the training seed and accompanied by extensive unsupported-state abstention. The protected-inventory comparison was inconclusive. The prescribed negative and mixed results were retained without tuning or another registered run.

Implementation status: RL0 exact environment/oracles and RL1 frozen experiment are implemented and tested locally. Independent reviewer acceptance, complete final-head CI, a permitted real action/outcome dataset, simulator calibration and protected shadow remain open. No financial operation or promotion follows this benchmark.

## What changed relative to the historical study

The original `agents/07-adaptive/` protocol and negative results remain unchanged. That study always permitted sales and terminal liquidation, and its normal reserve was provably slack. This separate task liquidates a bounded initial inventory under partial fills, a real modeled trading halt, a fee budget and a protected-inventory floor. Horizon end leaves inventory, accrued interest and unpaid debt intact. A terminal mark is reported as noncash value and never converted into proceeds.

The environment uses integer money and quantities. A policy proposes a sale size; an independent action mask checks visible depth, remaining inventory, protected inventory and worst-case fee budget. The transition then records an actual modeled partial fill and exact price/impact/fee legs. Sales whose proceeds cover their fees do not require preexisting cash. No buys, real venue adapters, credentials, permissions or custody logic enter this module.

The default experiment has five periods, three initial inventory units, three fee-budget quanta and a 250-quanta liability accruing one quantum of interest per period. State includes time, inventory, cash, fee budget and observed market state. Price, depth and transitions are explicitly synthetic. The objective includes net cash, indicative residual inventory marks and gross debt, with separately disclosed noncash residual-inventory and cash-shortfall penalties. Reported utility units are not investment returns or alpha.

## Information and compute matching

Three training seeds each generate 256 randomized-behavior trajectories, yielding **3,840 observed transitions total**. Q-learning, empirical DP and horizon-two MPC receive the same records for each seed. The records contain only observed state, requested action, actual fill, next state and reward; no unexecuted latent fill capacity is provided to a learner.

Q-learning performs eight fixed replay epochs at learning rate 0.1 and chooses only observed state-action pairs. DP/MPC pools action-conditioned fill/next-market observations across time and financial states using known exact accounting. This structural modeling advantage is disclosed. Every learner has the same 250,000-update upper budget; actual update counts are recorded and are not claimed equal. All nine fits remain in the census. There is no hyperparameter search, selected seed or winner-only result.

The true-model DP is explicitly privileged: it knows the simulator and each stress schedule. Immediate, integer TWAP, a fixed-price threshold and wait are separate simple baselines. Learned tables freeze before any final paths are generated. New unsupported states cause abstention; an out-of-scope proposed action can additionally be rejected by the actual guard. This is safe refusal within the declared toy, not proof that waiting is economically safe when debt and inventory remain.

## Registered results

There are **128 unique paths per case**, **640 unique final paths total**, and **8,960 policy/path records**. A path is reused across policies and frozen fits, so the latter count is not an independent sample size. The following Q-minus-DP differences first average the three frozen fits within each path and then compute a descriptive interval across that case's 128 paths.

| Case | Mean Q − same-data DP utility | Descriptive 95% interval | Scoped interpretation |
|---|---:|---|---|
| Nominal | −7.4479 | [−10.1335, −4.7623] | Negative |
| Fee shock | +12.3906 | [+6.2537, +18.5275] | Conditional positive with substantial seed variation and support failure |
| Terminal halt | −25.2240 | [−30.9521, −19.4958] | Negative |
| Unseen liquidity state | −12.4427 | [−18.8813, −6.0041] | Negative; learned policies abstain in the unseen state |
| Protected inventory | +1.3411 | [−0.6062, +3.2885] | Inconclusive |

These are normal-approximation intervals conditional on the frozen models. They are not multiplicity-adjusted discoveries or general claims about RL. Per-seed differences are preserved in `registered-summary.json`; the fee-shock seed means are −0.6094, +15.0625 and +22.7188, while the unseen-state seed means have opposite signs.

The simple baselines matter. Immediate liquidation has mean utility −13.5781 nominally versus Q's −19.9661; −43.7031 in terminal halt versus Q's −79.8646; and −56.0938 in unseen liquidity versus Q's −134.8281. There is no consistent evidence that the extra learner complexity earns its cost.

In the fee-shock case the unchanged fee budget is binding. Mean Q behavior has about 2.96 unsupported-state steps and 0.78 guard rejections per five-period episode. Fitted DP also has support failures and guard rejections. Such differences in fallback behavior help explain the comparison; they are not reliable out-of-distribution competence. In the unseen-liquidity case all fitted methods abstain for the final three periods. Protected inventory remains held despite proposed liquidations, and debt remains reported rather than silently discharged.

## Verification

**43 tests passed** for the RL implementation. Tests include 12 independently enumerated tiny chance-tree optima against exact rational DP, a one-step closed-form oracle, integer cash/fee/inventory/debt reconstruction, partial fills, halts, binding fee budget, protected inventory, malformed action rejection, seed separation, complete fit census, paired-path counting and unchanged fitted policies when only final seeds change. Runtime checks independently reconstruct each evaluated cash path using per-unit execution prices and verify the inventory, cash and fee-budget invariants.

This is mathematical implementation independence, not independent authorship: the worker wrote the production and oracle code. A separate reviewer remains required. Ruff and the repository complexity ratchet pass. No runtime or test package was installed for this increment.

Source bytes were frozen in `implementation-freeze.json` after tests and before the registered run. The registered source commit is `5356e0f83770d793ec99c13bcee4d74adca07eae`. Exactly one registered run was executed; its nine fits, raw observations, policy tables, full exogenous final paths, all episode metrics and representative full traces are retained in `registered-result.json.gz`. The compressed artifact is 120,153 bytes and expands to 3,933,384 bytes. Additional traces can be reconstructed from the recorded policies and paths.

The first persistence receipt's native-object comparison was false because Python tuple state keys become JSON lists. That original receipt was preserved. `registered-readback-amendment.json` confirms the compressed and decompressed SHA-256 values, byte-exact canonical JSON roundtrip and parsed-value equality. No data, fitting, policy or evaluation result changed, and the experiment was not rerun.

## Callable interface and reproduction

```python
from gym.services.rl_challenger import evaluate_rl_study

result = evaluate_rl_study({"schema": "tradinggym-rl-study/1"})
```

The registered defaults are in `registered-request.json`. A bounded smoke profile is permitted and explicitly reports `registered_default_profile=False`:

```json
{"schema":"tradinggym-rl-study/1","training_seeds":[3],"training_episodes":16,"evaluation_seed":901,"evaluation_paths":8,"q_epochs":2,"spec":{"horizon":3,"initial_inventory":2}}
```

Returns are JSON-serializable. They include request/source identities, source data, every frozen fit, trial census, shared final paths, per-trajectory outcomes, summaries and paired comparisons. Runtime measurements can differ across reproductions; compare the source/request, training, policy and path hashes and deterministic outcomes rather than expecting identical runtime fields. The coordinator owns CLI integration. Raw results are substantial and should be written to a file rather than printed into chat.

## Limits and next gates

- The market process is exogenous to the action. Immediate market impact is a declared integer depth cost; queue position, outstanding asynchronous orders, latency, cancel races, venue fees, taxes and market calibration are absent.
- The liquidation problem has a fee budget and protected inventory; it is not a full cash-reserve, leverage, credit or multi-owner portfolio environment. Existing OMS/accounting and the W07 scoped-liquidity work remain authoritative for their own responsibilities.
- Maturity cashflows, owner/hedge optimizer semantics, LP/QP/MPC portfolio comparisons and allocation attribution are not closed by this execution benchmark. The local MPC here only controls this finite liquidation toy.
- No real offline action support, observed behavior-policy propensity, real counterfactual identification, protected fresh shadow or prospective benefit was established. Those remain **BLOCKED**, not accepted.
- No adaptive drift detector was tested; unsupported-state abstention is a coverage check, not a calibrated false-alarm/detection-delay result.
- The preregistered stopping decision is to retain the benchmark and its mixed/negative evidence. Any new hypothesis, budget or configuration gets a new protocol/run identity and cannot overwrite the original files.

## Recoverable handoff

Read `checkpoint.json`, this report, `protocol.json`, `implementation-freeze.json`, and the two persistence receipts before resuming. Verify both compressed and decompressed hashes and the exact code/request identity. Review the deterministic financial/DP witnesses, then integrate the callable into the read-only CLI and run final-head gates. Do not silently repeat or select away this run, retune from final paths, or call the workstream financially qualified.

## Append-only reviewer clarification: terminal debt diagnostics (2026-12-09)

Independent review identified an ambiguity in two report fields. `cash_after_debt` and `remaining_debt` are **hypothetical** diagnostics: they show cash surplus and debt shortfall if available cash were applied to the gross obligation. The environment has no repayment transition. `cash_before_debt` and `gross_debt` are the actual modeled balances, and all gross debt remains outstanding at the horizon. Neither terminal inventory marks nor the hypothetical diagnostics discharge a claim.

The current callable adds `debt_settlement_performed: false` and `terminal_debt_diagnostic_basis: HYPOTHETICAL_FULL_CASH_REPAYMENT_WITHOUT_SETTLEMENT` at study and episode level, with the explicit basis in limitations. All existing arithmetic, policies and outcome comparisons are unchanged. The original registered result, request, summary, protocol and receipts remain byte-identical; `terminal-debt-basis-amendment.json` records their interpretation and rechecked result hashes. There was no registered-study rerun or retuning.

A focused independent assertion now checks both zero-cash and surplus-cash paths: actual cash is never deducted and gross debt is never reduced. The combined RL tests now pass **45/45**, with Ruff and the complexity ratchet passing. These are non-default QA witnesses, not additional registered fits.

## Append-only public reproduction pin

The original source commit `5356e0f83770d793ec99c13bcee4d74adca07eae` is a worker-history identifier. Fresh GitHub checkouts should use published commit [`600e44e5a34b248a78ffed1f14f6c28c5426ecc1`](https://github.com/AmirrezaFarnamTaheri/Trade/commit/600e44e5a34b248a78ffed1f14f6c28c5426ecc1) to inspect the exact frozen implementation. All five source/protocol hashes in `implementation-freeze.json` match that public pin; this mapping does not change the original protocol, source receipt, results or later label amendment.

The independent retained-evidence replay was also run successfully from a fresh GitHub-only partial/shallow checkout lacking the worker commit objects. It needs the saved observations, policy tables, paths and receipts, not the old worker Git history, application dependencies or another training run. See `../independent-rl-recovery/public-source-readback.json` and the append-only section of that review report for exact public heads, hashes and commands. Shallow checkouts can fetch the public source pin explicitly with `git fetch origin 600e44e5a34b248a78ffed1f14f6c28c5426ecc1` when source inspection is needed.
