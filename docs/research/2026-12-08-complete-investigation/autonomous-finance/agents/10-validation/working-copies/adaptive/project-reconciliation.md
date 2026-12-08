# Project reconciliation — adaptive intelligence and control

## Inspection boundary

The independent capability baseline was frozen at 2026-12-08T17:15:29.675083+00:00 with SHA256 `c0b60dbf81d3d36a2271e8d02571b49a10dd8d7ae67b719406b6f2c8b371f8bd`. Parent released read-only reconciliation afterward. No project or prior report was inspected before the freeze.

Current main: `/workspace/scratch/d0ff2123179f/Trade`, commit `3459570ee606ccaf9a794bd7588503891012242f`. Separate **unmerged repair branch**: `/workspace/scratch/d0ff2123179f/Trade-follow-through`, commit `3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a`. Both working trees were clean when checked. No project file was changed. Relevant source hashes are in project-evidence-manifest.json. Prior verification receipts were read, not rerun in this specialist assignment.

## Current-main implementation versus demonstrated capability

| Component and source | Implemented behavior observed | What is not established |
|---|---|---|
| `domain/meta_combiner.py`, `DecayedShrinkageCombiner` | Strictly advancing observation sequence; exponentially decayed return moments; shrinkage toward a prior; bounded risk-adjusted scores; exact Fraction allocation and cash remainder for unavailable/unqualified sleeves. | Economic advantage of those scores, suitable half-life, aligned data provenance, correct qualification, switching costs, and independent promotion. This is an adaptive heuristic, not RL. |
| `domain/portfolio/meta_allocator.py`, `MetaAllocator` | Qualified/available stream intersection; covariance shrinkage; equal, ERC-like, opportunity-conditioned and confidence-tilted allocation modes. | The label “nested-OOS” is not enforced by the stream record itself: it accepts float return tuples without decision/outcome clocks or training provenance. It does not by itself establish nested evaluation. The `BLACK_LITTERMAN_UNCERTAINTY` branch is an ERC/mean-variance confidence tilt, not a complete canonical Black–Litterman posterior calculation. |
| `domain/meta_gateway.py`, `AdaptiveVoteGateway` | Updates aggregate realized-return moments, caps signal weights and retains abstention remainder; used by forward helpers. | Despite its “decayed” docstring, the inspected class accumulates sums/counts without a decay factor. It should not be conflated with the separate genuinely decayed combiner. No general online-learning regret or financial-performance claim follows. |
| `domain/meta_gateway.py`, `LogisticVetoGateway` and `scripts/meta_label_fit.py` | Supervised logistic veto/ranking research, fold-local preprocessing, chronological calibration conventions and expected-value gating. The script sizes and executes nothing. | Causal/overlap-safe independent qualification is not created by model fitting. Class calibration diagnostics score the calibration rows used to fit its sigmoid, so they are not an untouched calibration confirmation set. The main script's overlapping-label normal lower approximation is not a valid general confidence bound. |
| `domain/regime.py`, `RegimeGate`; `domain/forecast_graph.py` | Closed/available-bar checks, warm-up, deterministic trend/range thresholds, optional Parkinson EWMA, slow parent forecasts separated from faster execution overlays. | A heuristic regime label is not a latent-state posterior, a validated changepoint detector or a probability of persistence. The breadth multiplier labeled `P(S_t)` is a bounded transform, without probability calibration evidence in the inspected code. |
| `domain/forecasts/safe_model_weights.py`, `SafeModel` | Bounded data-only JSON model format; explicit preprocessing and fit timestamps; deterministic Decimal inference for ridge, shallow GBDT and bounded GRU; inference returns hashes and `funded_authority=False`. | This is inference representation and input validation, not a qualified training pipeline, pretrained financial skill, RL policy or proof of good predictions. External GRU representation details still require adapters. |
| `domain/forecasts/proposals.py`; `domain/forecast_evaluation.py` | Typed immutable economic proposals and provenance hashes; timestamp-filtered forecast scoring with explicit `inputs_verified=False` and `independent_evaluation_verified=False`. | Hashes and caller-supplied records do not prove source authenticity, admissibility or independent evaluation. Those explicit flags should remain truthful. |
| `domain/portfolio/multiperiod_challenger.py` | A forecast/diagonal-variance target and gradual weight glide, with transaction costs calculated for the resulting path. | The main code calls this a solution but does not optimize the cost-aware multiperiod objective: costs are calculated after target construction. Turnover clipping is per asset rather than an aggregate portfolio bound. No MPC/DP optimality certificate exists. |
| `services/adaptive_twap.py` | Bounded retrospective paper proposals using prior public print volume and quotes, participation limits, passive nonfill when queue evidence is unknown, and cost comparison only for matched complete quantities. | No venue order authority, calibrated queue model, live execution saving or RL. The explicit `PAPER_ONLY`, nonfill and comparability boundaries are strengths to preserve. |

Source names above are relative to `Trade/gym-core/src/gym` except the named script. These are source-level findings, not claims that every path is reachable in production or every test has been independently rerun.

Scoped search of Python `src`/`tests` for reinforcement learning, Q learning, contextual bandits, Thompson sampling, LinUCB and MPC found no corresponding qualified runtime learner. Absence from that search is not proof of total repository absence. The inspected material supports **adaptive deterministic/statistical research components and supervised inference**, not a demonstrated general financial RL system.

## What the unmerged repair branch changes

The repair branch must not be reported as current-main behavior.

- `bounded_proportional_allocation` centralizes exact rational budget normalization and finite nonnegative score validation. `MetaAllocator._project_bounds` no longer independently rounds every normalized share. This addresses a monetary invariant; no learned model should replace that invariant.
- The multiperiod challenger explicitly declares `BOUNDED_HEURISTIC_COMPARISON`, `optimality_certified=False`, and `funded_authority=False`. It compares hold-current, cash-glide and forecast-glide trajectories with consistent costs and aggregate L1 turnover. It remains a finite candidate heuristic, not a certified stochastic MPC solver.
- `meta_label_fit.py` no longer calls its overlapping five-close IID approximation a qualified lower confidence bound. It reports `NOT_ESTABLISHED` and requires an independent dependence-aware evaluation contract.
- The prior follow-through report and receipt describe broader qualification, chronology, ledger, source-identity and numerical repairs. They retain `funded_authority=False` and open platform verification gates. These changes support future honest adaptive research; they do not prove adaptive alpha.

Evidence: direct commit diff of the four files above; `tradinggym-follow-through/TradingGYM-Follow-Through-Report.md`; `17-accepted-verification.json`. The latter records 3,098 default Python passes and 3,116 kernel-mode passes with skips and separate environment corrections. Those are historical local engineering receipts, not an independent experiment by this specialist or evidence of returns.

## Prior bounded capabilities versus proposals

The prior report describes 32-case GRU representation conformance, with an explicit adapter and `production_export_supported=False`. It also describes five interval-oracle checks for research queue telemetry while actual workload utility, compute costs and mandatory-job coverage remained unavailable. These support limited representation/measurement claims. They do not establish profitable forecasts, a learned scheduler or deployment eligibility. I did not silently promote these prior results or rerun them as if they were new independent evidence.

The new synthetic control experiment is a separate artifact: it uses no project execution or modeling module, has its own frozen protocol, and establishes only the mechanisms described in experiment-results.md. It cannot certify TradingGYM's runtime action gate, financial ledger, data or forecast models.

## Target gaps and preservation decisions

Preserve typed proposal boundaries, cash abstention, exact budget arithmetic, causal bar/fit timestamps, data-only model artifacts, independent qualification flags, honest paper/nonfill labels and immutable research records. Generalize those seams before adding adaptive algorithms.

Missing or unestablished capabilities include a single typed adaptive-decision contract; demonstrated end-to-end label/provenance custody; time-aligned specialist return streams; outcome delay and unresolved-order semantics in the adaptive state; a common cost-aware evaluation harness; calibrated model/regime uncertainty; measured total switching/retraining costs; supported logged-action evaluation; bounded model update/rollback policies; and independent promotion tied to economic rather than purely numerical gains.

A practical next experiment is **estimated-model MPC versus the repaired trajectory heuristic and frozen simple policies** on one explicit economic task, using independently reconciled accounting and strict action/knowledge parity. A separate forecast experiment should compare downstream portfolio utility under identical allocation/execution rather than improve a prediction metric in isolation. Execution RL remains conditional on intervention-relevant fill/queue/cost evidence; hedging RL remains conditional on authorized instrument semantics and calibrated stress models.

The project can evolve into a more capable adaptive decision workbench, but neither a heuristic's ambitious name nor a successful local test makes it an autonomous financial operator. The independent target model is broader than current code; the evidence remains bounded.
