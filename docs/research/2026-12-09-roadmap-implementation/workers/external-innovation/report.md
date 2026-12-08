# W10 external innovation and reuse review

**Status: source review and bounded experiment executed; current replacement configuration rejected.** This closes the scoped review of all fifteen workbook candidates and provides a recoverable, executable comparison. It does not establish empirical trading benefit, provider rights, commercial support, or completion of all possible external integrations. The recommendation is to retain external tools as isolated verification comparators while keeping the existing financial authority and accounting ownership.

Investigation date: **9 December 2026, Asia/Tehran**. Primary repository retrieval occurred on **8 December UTC**; exact per-request timestamps were not retained. The complete numerical result was written at **2026-12-08T23:09:03.996990Z**. `source-inventory.json` contains exact HEAD identities, license/readme blob identities, steward namespaces, observed repository flags and push/commit dates. A current HEAD pin is not a tested release or a maintenance commitment.

## Evidence and decisions

The primary-source review read repository metadata and pinned LICENSE/README content for all fifteen candidates. All observed repositories were unarchived and enabled. That observation does not establish ongoing staffing or a support SLA. Two current changes matter to the earlier workbook:

- **OpenBB is now under the `openbq-org/OpenBB` repository namespace.** The original endpoint redirected; the pinned current license declares Apache 2.0. GitHub's detected-license field is `NOASSERTION`, so the review did not substitute that field for the actual file. Official licensing documentation distinguishes current V5 Apache licensing from earlier V4 AGPL licensing and separately limits provider data rights. The official site describes the OpenBQ stewardship transition and a separate FINOS Workspace route. A future adapter must bind the actual version, provider entitlement, and maintained integration owner. Sources: [current pinned license](https://github.com/openbq-org/OpenBB/blob/97d575ea360144bafb71e986040f27f9df5d6cef/LICENSE), [official licensing documentation](https://github.com/OpenBB-finance/openbb-docs/blob/main/content-odp/python/faqs/license.mdx), and [official announcement](https://openbb.co/).
- **FinRL's pinned README points to FinRL-X evolution.** This is evidence of a stated project direction, not evidence that the successor's environments satisfy TradingGYM accounting or causal observation requirements. Treat the two as distinct potential integration targets. Source: [pinned FinRL README](https://github.com/AI4Finance-Foundation/FinRL/blob/d08e638dc7cafd374a631d48573ad354b37687ad/README.md).

The table is a recommendation based on scope and observed source evidence. Except for the separate installed skfolio/CVXPY probe, runtime behavior was not executed. Software licenses do not establish the user's rights to datasets, provider APIs, stored outputs, model training, redistribution, or trading operations. Those rights remain **UNKNOWN** until independently documented.

| Candidate | Observed steward | Exact source HEAD | License evidence | Scoped decision | Acceptance dependency |
|---|---|---|---|---|---|
| LEAN | QuantConnect | [58c3d0e53e](https://github.com/QuantConnect/Lean/commit/58c3d0e53eae4e39b51afab36c58bba6a5fdd680) | [Apache-2.0](https://github.com/QuantConnect/Lean/blob/58c3d0e53eae4e39b51afab36c58bba6a5fdd680/LICENSE) | DEFER: Isolated multi-asset lifecycle comparator | One pinned instrument/account lifecycle, exact fee/rounding/settlement/late-fill conformance and licensed data before any adapter. |
| NautilusTrader | nautechsystems | [663695d396](https://github.com/nautechsystems/nautilus_trader/commit/663695d39621a249858e2e05c64b1e2035d5b803) | [LGPL-3.0 family; exact distribution obligations not adjudicated](https://github.com/nautechsystems/nautilus_trader/blob/663695d39621a249858e2e05c64b1e2035d5b803/LICENSE) | INVESTIGATE: Bounded deterministic event/lifecycle comparator | Pinned isolated event adapter, replay/ordering/UNKNOWN-order and Decimal-unit parity; library integration/license review. |
| Hummingbot | hummingbot | [3351adad0a](https://github.com/hummingbot/hummingbot/commit/3351adad0a09f6a57a202219d3e52fe794672421) | [Apache-2.0](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/LICENSE) | ADAPT: Connector conformance cases and controller responsibility separation | Actual permitted venue need, source-specific parsing and failure matrix; no inherited live keys or autonomous execution. |
| Freqtrade | freqtrade | [6aba297484](https://github.com/freqtrade/freqtrade/commit/6aba2974846362a729021d053a48f0366fbfd50f) | [GPL-3.0 family; exact distribution obligations not adjudicated](https://github.com/freqtrade/freqtrade/blob/6aba2974846362a729021d053a48f0366fbfd50f/LICENSE) | DEFER: Independent candle-research and lookahead-analysis comparator | Same bars, fees, causal window and strategy definition; isolated report exchange and license review. |
| QuantLib | lballabio | [105d26b885](https://github.com/lballabio/QuantLib/commit/105d26b885d9af73a1931d9ec627ed805fffa41a) | [BSD-3-Clause-style license with contributor/third-party notices; GitHub SPDX NOASSERTION](https://github.com/lballabio/QuantLib/blob/105d26b885d9af73a1931d9ec627ed805fffa41a/LICENSE.TXT) | INVESTIGATE: Cash-flow/curve/valuation oracle for a selected instrument | Closed-form and holder-rights cases, exact conventions and serialization; no general engine installation before an instrument need. |
| Cvxportfolio | cvxgrp | [351c782b9b](https://github.com/cvxgrp/cvxportfolio/commit/351c782b9b8b395c1a5f886b77e0d55f1bc9396e) | [GPL-3.0-or-later (README declaration)](https://github.com/cvxgrp/cvxportfolio/blob/351c782b9b8b395c1a5f886b77e0d55f1bc9396e/LICENSE) | INVESTIGATE: Cost-aware constrained portfolio-control comparator | Match return/cost periodicity, cash, leverage, liabilities and infeasibility before comparison; isolate dependency/license boundary. |
| Riskfolio-Lib | dcajasn | [344b899eb7](https://github.com/dcajasn/Riskfolio-Lib/commit/344b899eb72e5636330647f08e3c5d88a8f71a84) | [BSD-3-Clause](https://github.com/dcajasn/Riskfolio-Lib/blob/344b899eb72e5636330647f08e3c5d88a8f71a84/LICENSE.txt) | DEFER: Additional risk-estimator/optimization challenger | A risk measure absent from current verified comparators and paired conformance/maintenance evidence. |
| skfolio | skfolio | [c2333a11dc](https://github.com/skfolio/skfolio/commit/c2333a11dc5654476aeb43f79c9ceb3c5ea1a409) | [BSD-3-Clause](https://github.com/skfolio/skfolio/blob/c2333a11dc5654476aeb43f79c9ceb3c5ea1a409/LICENSE) | ADAPT: Installed independent allocation and chronological-validation oracle | Analytic weights, covariance convention, constraint/cost/failure parity, finite JSON exchange. Tested version is 1.15.5, not current HEAD. |
| Qlib | microsoft | [8a16503731](https://github.com/microsoft/qlib/commit/8a165037314818e6d6b93dc165841e5582063a74) | [MIT](https://github.com/microsoft/qlib/blob/8a165037314818e6d6b93dc165841e5582063a74/LICENSE) | INVESTIGATE: Selected research workflow, factor and data-interface patterns | Rights, restatement/universe/corporate-action vintages, unsafe deserialization and full trial-family accounting. |
| OpenBB / Open Data Platform | openbq-org | [97d575ea36](https://github.com/openbq-org/OpenBB/commit/97d575ea360144bafb71e986040f27f9df5d6cef) | [Apache-2.0 at pinned current source; earlier V4 releases retain AGPL](https://github.com/openbq-org/OpenBB/blob/97d575ea360144bafb71e986040f27f9df5d6cef/LICENSE) | INVESTIGATE: Narrow read-only provider facade | Version-specific license, provider entitlements, source clocks/units/conflicts, integration ownership and maintained adapter; no dependency on assumed commercial continuity. |
| Gymnasium | Farama-Foundation | [87e6a07ddd](https://github.com/Farama-Foundation/Gymnasium/commit/87e6a07ddda432501f58c50c830cd0c6bb68f19b) | [MIT](https://github.com/Farama-Foundation/Gymnasium/blob/87e6a07ddda432501f58c50c830cd0c6bb68f19b/LICENSE) | ADAPT: Research-only environment contract and termination/truncation semantics | Debt, inventory, unavailable exits and settlement survive termination/truncation; guard/action support tests. |
| Stable-Baselines3 | DLR-RM | [95a40163c7](https://github.com/DLR-RM/stable-baselines3/commit/95a40163c78037363c0390263869236a85814dc8) | [MIT](https://github.com/DLR-RM/stable-baselines3/blob/95a40163c78037363c0390263869236a85814dc8/LICENSE) | DEFER: Matched-budget reference learner | Fixed observations/action support, seeds/budget, net reward, masks, OOD fallback and independent evaluation; no execution permission. |
| TorchRL | pytorch | [0645ec16fa](https://github.com/pytorch/rl/commit/0645ec16fa5d36c79b69d1b5e54979a40dd6dce4) | [MIT](https://github.com/pytorch/rl/blob/0645ec16fa5d36c79b69d1b5e54979a40dd6dce4/LICENSE) | DEFER: Advanced replay/loss tooling for demonstrated scale requirements | A reproducible need beyond simpler tools, pinned tensor semantics, checkpoint compatibility and cost comparison. |
| FinRL | AI4Finance-Foundation | [d08e638dc7](https://github.com/AI4Finance-Foundation/FinRL/commit/d08e638dc7cafd374a631d48573ad354b37687ad) | [MIT](https://github.com/AI4Finance-Foundation/FinRL/blob/d08e638dc7cafd374a631d48573ad354b37687ad/LICENSE) | DEFER: Research examples and environment assumptions to challenge | Audit exact selected environment's costs, actions, accounting, splits and invalid inputs; preserve local guarded environment/oracle. |
| OR-Tools | google | [6b4900eb55](https://github.com/google/or-tools/commit/6b4900eb5561e54f80301be6c135ba9e27cdf2b8) | [Apache-2.0](https://github.com/google/or-tools/blob/6b4900eb5561e54f80301be6c135ba9e27cdf2b8/LICENSE) | INVESTIGATE: Budgeted research acquisition and scheduling with complementarity | Exact small-instance exhaustive optimum vs greedy/cheap-first, integer/cost bounds, input-output serialization and no fabricated task utility. |

`ADAPT` means a bounded interface, test idea, or existing verification role. It does not authorize installing a replacement platform. `INVESTIGATE` requires the named concrete need and conformance gate before integration. `DEFER` reflects overlap or unproved incremental value. The tested skfolio configuration is specifically **rejected as a direct replacement for the native allocation policy**; this is not a claim that the project is generally unsuitable.

## Frozen portfolio experiment

The protocol was committed in `653ab721b274e1cf49888919250e3c5effe235e8` before solver execution. Its bytes remain unchanged with SHA-256 `7ad504a05e29ba543db0611f7bf2c3675ebddd9e1c081f469fb0cb0d8dd19f7e`. No tolerance, solver setting, fit configuration, data row or split was changed after observing the result.

The probe uses installed **CVXPY 1.9.4**, **skfolio 1.15.5**, **NumPy 2.4.6**, **SciPy 1.17.1**, **scikit-learn 1.9.1**, and **Clarabel 0.11.1** on Linux x86_64 / Python 3.11.18. skfolio's current reviewed HEAD is separate from the installed tested release. Official release tag resolutions identify skfolio `v1.15.5` at [`82bde7effbd407c38332d23242728d1a31c9d9d5`](https://github.com/skfolio/skfolio/commit/82bde7effbd407c38332d23242728d1a31c9d9d5) and CVXPY `v1.9.4` at [`eb47d595ca0f5bbd4f186531aec40e0c67783d97`](https://github.com/cvxpy/cvxpy/commit/eb47d595ca0f5bbd4f186531aec40e0c67783d97). Installed source hashes are retained; wheel-to-tag byte equivalence and signature authenticity were not established.

The fixed synthetic two-asset matrix has 36 rows of linear USD return fractions, zero sample covariance between assets and a 1:4 variance ratio. It is not market data. The expanding training folds are rows `[0,20)` and `[0,28)`; their respective eight-row evaluation windows are disjoint from that fold's training. Repetition and overlapping training windows mean the folds are not independent statistical samples. No annualization or compounding is implied.

Independent exact arithmetic gives minimum-variance weights **4/5, 1/5**, and equal-risk-contribution weights **2/3, 1/3**. Native equal weights **1/2, 1/2** are a transparent baseline with a different objective. The native policy consumes reconstructed exact-decimal closed prices; the external comparators consume the corresponding fixed return matrix. The probe checks the price/return result against the same analytic answer.

### Observed result

The complete protocol has **17 acceptance checks**. **15 passed and 2 failed**: the weight gate failed in both folds. The process intentionally exits **1** while saving the machine-readable failed result. This is a research finding, not a harness crash. All 21 harness tests passed.

| Comparator and objective | Fold 1 maximum absolute weight error | Fold 2 maximum absolute weight error | Frozen 0.00001 gate |
|---|---:|---:|---|
| Direct CVXPY minimum variance | 0.0000000971614 | 0.0000000976657 | Pass both |
| skfolio minimum variance | 0.0000105161428 | 0.0000103967008 | Fail both |
| skfolio risk budgeting | 0.0000064808871 | 0.0000303894161 | Pass first; fail second |
| Native risk parity | 0.0000000000006666 | 0.0000000000006666 | Pass both |

The observed differences are small in absolute weight terms, but exceed the previously chosen tolerance. The probe does not diagnose a library defect or identify its cause. A new experiment may study scaling, solver residuals or objective formulations, but must preregister a new protocol and preserve this result. Relaxing the tolerance after seeing the failure would not satisfy this protocol.

### Negative controls and interface behavior

- **Budget semantics differ.** With two weights capped at 0.4 and a full-investment equality, CVXPY reports `infeasible` and skfolio raises `ConvexOptimizationError`. The native capped equal policy returns 0.4 per asset and intentionally retains 0.2 cash. Direct substitution would change the feasible set.
- **Nonfinite inputs were refused.** The selected skfolio estimator rejects NaN; the native policy rejects a nonfinite closed price. This observation applies to the selected estimators, not every possible preprocessing configuration.
- **Zero variance has different error surfaces.** skfolio raises `NonPositiveVarianceError`; the native policy returns the typed `ZERO_VARIANCE` state with zero weights. Both avoid publishing a usable allocation in this case, but an adapter would need explicit status normalization.
- **Cost periodicity is material.** The skfolio portfolio diagnostic subtracts its configured transaction cost in the return period's convention. Dividing a one-off 10 bps entry cost across eight evaluation bars reproduces a total arithmetic cost of 0.001. Passing 0.001 on every bar yields approximately 0.008, or **8 times** the intended charge. These are linear diagnostic returns, not self-financing ledger P&L or realized exchange fees. See [official MeanRisk cost semantics](https://skfolio.org/generated/skfolio.optimization.MeanRisk.html).
- **Finite serialization preserves results without authority.** Each successful candidate is exported as bounded decimal-string weights plus exact asset/protocol identity and `authority: NONE`. Reloaded weights match within the frozen arithmetic tolerance. Duplicate keys, NaN, floats, wrong assets/protocol, excess or insufficient budget and attempted funded authority are rejected. No pickled estimator or executable object is exchanged.
- **A future-row mutation leaves fitted weights unchanged.** This checks the harness's training-slice boundary. It is not proof of causal correctness of arbitrary external pipelines or data preparation.

The result includes wall-clock durations and `tracemalloc` allocation peaks for each measured call. They are descriptive single-process observations after imports, not comparative performance claims: import cost, native solver memory, system RSS, concurrency, cold starts and workload scaling were not measured. No additional framework was installed.

## Build versus reuse priorities

| Priority | Concrete next choice | Expected impact / feasibility | Risk and dependency | Current maturity |
|---|---|---|---|---|
| P1 | Keep skfolio/CVXPY as verification peers; reject direct runtime replacement | High value for detecting semantic differences; already installed | Failure/status/cash/cost normalization and a separately registered tolerance study required | Bounded synthetic experiment executed; conformance failed; efficacy unknown |
| P1 | Adapt Gymnasium termination/truncation vocabulary and Hummingbot connector test ideas into existing owned boundaries | Moderate interface/test value; small isolated changes | Must preserve inventory, debt, settlement and UNKNOWN-order guards; no second financial writer | Source review only; implementation depends on W06/W09 evidence |
| P2 | Investigate one NautilusTrader event replay comparator if W06 requires it | Potentially useful event-order/fill audit; medium integration effort | Exact event clocks, fee/rounding/unit parity, legal distribution review and data rights | Source review; benefit unproved |
| P2 | Investigate QuantLib only for an identified valuation convention the finite DCF cannot represent | Potentially high for a real instrument; low value without one | Holder rights, calendars/day counts and independent closed-form fixtures | Source review; instrument need unknown |
| P2 | Investigate OpenBB/Qlib for a named read-only data/research job | May reduce connector effort | Provider rights, point-in-time vintages, unsafe serialization, provider/steward ownership | Source review; entitlements and maintenance effort unknown |
| P2 | Investigate Cvxportfolio or OR-Tools against a specified cost-control or acquisition task | Could help constrained optimization | Match periods/units/cash/infeasibility; require real task costs/value and a small exact oracle | Source review; task utility unknown |
| P3 | Defer LEAN, Freqtrade, Riskfolio-Lib, SB3, TorchRL and FinRL adoption | Avoids unmeasured platform/learner overlap | Need a demonstrated gap, pinned selected component, paired study, license and support review | Source review only |

The build choice for this increment is deliberately small: retain the canonical native financial semantics and add a research-only comparison script and evidence records. The reuse choice is the existing optional verification dependency set. This avoids creating another allocator, execution engine, provider entitlement layer or general-purpose research engine without evidence of net benefit.

## Validation and reproducibility

From `gym-core` with the existing verification dependencies available:

```bash
PYTHONPATH=$PWD/src python scripts/external_conformance.py --protocol ../docs/research/2026-12-09-roadmap-implementation/workers/external-innovation/conformance-protocol.json --output /absolute/fresh/path/conformance-result.json
PYTHONPATH=$PWD/src python -m pytest -q tests/test_external_conformance.py
ruff check scripts/external_conformance.py tests/test_external_conformance.py
```

The first command currently produces a measured failed-conformance report and exit 1. Never interpret its expected nonzero status as permission to discard the result. It refuses to overwrite an existing output, rejects changed protocol bytes and comparator versions, and never grants execution authority. The optional live test explicitly skips when the exact registered comparator versions are unavailable; such a skip is not conformance evidence. The executed local validation had **21 passed, zero skipped**, including the exact-version live probe; Ruff passed.

Artifacts:

- `conformance-protocol.json`: immutable preregistration.
- `conformance-result-initial.json`: first retained measured result; initial harness did not yet enumerate the serialization controls in its result.
- `conformance-result-complete.json`: full unchanged-fit protocol plus serialization/control aggregation; retains the same numerical failure.
- `conformance-attempt-01.log` and `conformance-attempt-02.log`: captured runner output.
- `execution-manifest.json`: hashes binding protocol, results, runner, inventory and tests at completion.
- `source-inventory.json`: all fifteen primary identities and decision limits.
- `checkpoint.json`: attempts, tests, resumption state and unresolved gates.

An earlier initial runner attempt exited 1 without a saved result. Its stderr was not recoverable after tool-output truncation, so its precise cause is **UNKNOWN**. Source inspection found and corrected an incorrect JSON-helper import before the retained result. This lost attempt is not counted as evidence for or against numerical conformance.

## Recovery, rollback and remaining unknowns

Resume from `checkpoint.json`, verify the protocol and artifact hashes in `execution-manifest.json`, then read the result's `failed_checks` before any additional run. Give every new run a fresh output path and retain stdout/stderr. A package upgrade, changed objective, preprocessing rule, cost convention, tolerance, fold, or solver setting requires a new protocol identity committed before execution. Preserve all earlier results and explain the change; never replace the failed record with a successful rerun.

Rollback can remove or revert the research-only script and tests while retaining the source and result evidence. This increment changes no runtime dependency group, canonical accounting, financial writer, provider credentials or execution authority. No checkpoint contains secrets.

Still unknown: provider/data entitlements; installed-wheel source equivalence; long-term maintainers/support; selected-component runtime behavior for the other fourteen candidates; lifecycle parity beyond these bounded numerical controls; prospective user-task value; realistic turnover, impact, borrow, settlement and capacity; platform installation/maintenance cost; and whether a further external integration is beneficial. These are acceptance dependencies, not implied completed work.
