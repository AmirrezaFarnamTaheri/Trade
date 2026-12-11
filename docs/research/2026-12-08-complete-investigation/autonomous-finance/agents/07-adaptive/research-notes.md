# Incremental research notes

## 2026-12-08 Phase A

Read complete user brief, including sections hidden by initial tool display truncation. Frozen baseline established from primary methodological and official-framework sources before project inspection. Baseline SHA256 is recorded in baseline-freeze.json.

Official documentation already establishes a useful adoption split: Gymnasium for interfaces, SB3 for reference implementations, TorchRL for modular machinery when needed, and FinRL for financial environment patterns requiring independent financial validation. All four repository licenses observed are MIT. TorchRL's license must not be inferred from parent PyTorch conventions.

Primary recent preprints from 2026 examine runtime shielding and adaptation speed in driving simulations. They are research leads, not independently reproduced financial evidence. Their feasible-fallback and correct-risk-model assumptions deserve explicit attention; an action set may be empty during financial distress, and a hard limit on a model proxy does not bound unknown liquidation loss.

## Experiment design decision

Small tabular finite-horizon control is chosen because exact expected values and an independent linear-programming oracle are feasible. Use identical synthetic logged data for model-free Q-learning and an estimated-model DP/MPC comparator. Known-dynamics DP is explicitly information-advantaged. Inventory switching and terminal liquidation incur real modeled costs. All exploration is in an isolated synthetic generator, never financial capital. Explicit data partitions, multiple fixed training seeds, a frozen finite trial census and stress cases precede evaluation.

## Phase B release

Parent authorized read-only project reconciliation after baseline freeze. Main commit 3459570ee606ccaf9a794bd7588503891012242f; separate unmerged repairs 3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a. Initial file search identified meta allocator, meta combiner, regime detector, forecast contracts, and adaptive TWAP; broad RL/bandit/MPC keyword search found no corresponding runtime implementation. This is a scoped search result, not a proof of absence. Detailed inspection pending.

## Completed findings

Detailed source inspection is now in project-reconciliation.md. Existing adaptive heuristics and supervised inference are useful foundations; labels such as OOS, Black–Litterman, decay and optimization must be matched to actual mechanisms and evidence. The unmerged repair branch is distinct from current main and truthfully narrows several claims. Prior full-suite engineering receipts were read, not rerun or relabeled as financial performance.

Experiment protocol/code/config were frozen before scores. Original v1 scalar type-promotion failure was preserved and fixed before fitting in separately frozen v2. Q selected by validation lost to empirical-model DP in all registered case/seed comparisons. The simple nominal optimum removes any claim of demonstrated need for long-horizon learning. Fast adaptation's reversal gain comes with stationary false-sign/turnover costs. Fee shock leaves policies' assumed fees frozen, while the information-advantaged oracle knows actual fees. Routine cash reserve remains slack; purchase admission is not a market halt and exits/terminal liquidation are assumed available. All these restrictions are explicit in the results/negative register.

External research stopped after the material gaps were clear: financial intervention data, causal support, mandate utility, adaptation costs and independent promotion cannot be supplied by more literature. One alphaXiv discovery call and raw primary-paper pages supplemented official framework/source inspection and foundational methodological papers. No generated academic summary or popularity ranking is treated as evidence. Final source count: 29.
