# Completion and review dossier — 9 December 2026

## Delivered source and selected workflow

The selected workflow is autonomous trading with multi-asset portfolio and treasury management. The owner also authorized ordinary libraries/providers and adapting local data using prior Wallex/Nobitex findings. Those choices are resolved. Actual account facts, data bytes, empirical acceptance thresholds and financial authority remain separate inputs.

The integrated implementation is published at `2208751c3979c1d74de5173944e11ccc0b938bdb`, tree `df885b56de7d7a4d7cbb7648ad9da5f2f16750d2`, on [PR #123](https://github.com/AmirrezaFarnamTaheri/Trade/pull/123), stacked on [PR #114](https://github.com/AmirrezaFarnamTaheri/Trade/pull/114). Equivalent local source is `f52198957e0321f5f27e8a3433c0e69e4a3510be`. The publication mapping retains each incremental source commit and exact tree. An initially stale PR read was resolved by a subsequent PR read and independent Git branch-ref read; the ref update was not repeated.

### Implemented and exercised

| Capability | Result |
| --- | --- |
| Evidence-bound paper decisions | Native source evidence and explicit mandate feed arbitration, portfolio planning, independent risk, canonical FinancialStore/WorkflowOMS simulation, reconciliation and attribution. Full and unknown/partial/late-fill schedules preserve financial holds. |
| Continuous local thesis watch | Serial evaluations, ownership/heartbeat, explicit finite or continuous operation, immutable local reports and recovery of committed reports after delivery failure. |
| Independent export verifier | Standard-library verification of an external history anchor, exact SQLite image, schema, sequence, command history and all referenced artifact bytes. |
| Pinned local-data adaptation | Explicit bounded OHLCV CSV or native candle snapshot; unchanged originals; source clocks and denominations retained; dated symbol/venue spread and depth; explicit fee, lot, participation and capacity assumptions; verified immutable bundles. |
| Autonomous multi-asset portfolio/treasury research | Frozen native strategies generate targets and simulated trades after separately scoped dated liabilities and minimum cash buffers are reserved. Native archives and verified causal adapted scenarios are supported. |
| Workbench commands and examples | Strict public commands expose both execution routes, local adaptation and monitoring. The committed minute example and exact retry were independently executed through the installed CLI. |

The source and usage contracts are in [the workbench guide](../../workbench.md), [paper workflow report](../paper-decision-workflow/report.md), [autonomous report](../autonomous-paper/report.md), and [local-data report](../local-data-adaptation/report.md). `completion-final-overlay.md` maps this delivery to the preserved roadmap and separates completed finite checks from broader conditions.

## Verification

The locked local default coverage run on the fixed local source passed **4,210 tests and 35 subtests**, with 29 skips, three warnings and no failures, in 311.51 seconds. Coverage passed unchanged floors: **93.92% domain** (minimum 93%), **88.92% core** (minimum 86%) and **72.91% forward modules** (minimum 50%). Full-package Ruff, the repository complexity ratchet and `uv lock --check` passed. The full command and unchanged coverage thresholds are recorded separately under `validation/`. Hosted [Validate run 48377272438](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48377272438) passed all ten applicable jobs at this exact published source. Default Python passed 4,210 tests and the native-kernel profile passed 4,228; each passed 35 subtests, with 29 and 11 skips respectively. The two scheduled-only jobs remained skipped. Chrome accessibility, Windows Edge, Linux/Windows Rust, critical mutation, secrets/dependency audit, SBOM and cross-runner encrypted restore passed. The complete job metadata and decisive log lines are retained in `validation/published-autonomous-ci.json`. Actual installed-host qualification is not inferred from hosted jobs.

The independent semantic reviewer found and reproduced two actual native-source defects before acceptance. A path replacement could make a reader consume a different valid SQLite file after checking the original path hash; the corrected reader consumes exactly the captured verified bytes. A noncanonical timezone string could sort before its real UTC instant and admit a future specification; the corrected boundary validates native ordering clocks before temporal SQL queries. Both defects have regressions and independent passing rechecks. The final semantic run passed 29 repository cases; a separate SPEC/bridge run passed 31 cases including two independent fee and account-isolation witnesses. These overlapping counts are not added into a project-wide test count.

The local-data adapter independently passed 36 tests. Its earlier native cutoff, inherited Decimal context and loader-calibration consistency findings were corrected and retained in review records. The paper workflow's finite 11-item matrix and the autonomous coordinator's nine-item matrix pass within their declared scopes. Neither matrix substitutes for the original 161 roadmap conditions or a full repository semantic audit.

The actual CLI chain produced 60 bars, two scenarios, 60 modeled quotes, 30 target events and seven simulated fills: four BTC and three ETH. Its declared 1,000-USDT opening cash was partitioned into 200 for a liability, a 100 buffer and 700 for trading. Exact independent conservation passed. The repeated invocation returned byte-identical stdout; the experiment registry retained exactly one registration and one result. Original fixture bytes and modification times were unchanged. The full result, receipt and command arguments are retained under `autonomous-cli-example/`.

An initial earlier full-suite attempt failed because `/tmp` had less space than the existing five-GiB collector guard requires. The original failed log and outcome remain retained. Moving test temporary files to the workspace allowed the same guard to remain in force. No financial guard, test assertion, freshness limit, mutation threshold, coverage floor or authority boundary was lowered.

## Accounting, capacity and data meaning

The canonical `paper-workflow` adapter and the autonomous research coordinator reuse different existing execution routes. The former uses isolated canonical FinancialStore/WorkflowOMS state. The latter is labeled `NATIVE_PORTFOLIO_BOOKED_NOTIONAL_V1`; its native Decimal booked balances can retain fractional digits below the treasury currency's declared quanta. Exact rational reconciliation verifies those postings but does not make them canonical financial settlement.

Treasury declarations require exact whole quanta, and account/venue/currency cash is never pooled implicitly. Accounts nevertheless replay market capacity independently: the same book can be consumed in two separate scenarios. Aggregate simulated fills are not evidence of jointly executable liquidity. Liability payment fields describe modeled events; no obligation was actually paid.

The prior original databases were recorded under `D:/Github/Trade/data/live/`; their raw bytes are not present in this workspace. The adapter can consume an explicitly pinned bounded export when it is available. The retained November study CSV/JSON supplies real dated calibration evidence, with sample and source-clock limitations. Demonstration prices and all unstated fee, lot, timing and participation terms remain explicit synthetic/scenario inputs. The earlier assumed 30% Nobitex discount is excluded. No current fee tier, historical order-book ladder or account entitlement is inferred.

Hourly synthetic quotes intentionally fail the native prior-quote freshness requirement at the decision boundary. Their no-trade result is retained. The separate minute example exercises fills without interpolating observations or changing the native 120-second limit. Prospective investment benefit and real exchange execution quality are unmeasured.

## Recovery and review readiness

The continuation journal preserves failed and unfinished historical attempts, exact source identities, independent reviews and command receipts. The started export is immutable. The final export has six records, 37 distinct artifact snapshots and 42 references, with no unfinished command attempts. Independent standard-library verification passes against external head `f9bfd122032622d1b8db770fbd0ac1203532673ab75e39e6793e595df3eb3413`. Its database SHA-256 is `10759d718c643c46adadb035dfdfb319e7e038074706f4e239cedf183ecbb5f2`; the exact history hash and complete verification are in `recovery-final-receipt.json` and `recovery-final-verification.json`. A fresh final export and its externally anchored independent verification are separate artifacts; they do not recover the missing older continuation whose anchor is `f37f21b54f80a126f3af8db009e4819220f3844ea55812114fc4b5b5a27022a3`.

Every publication uses normal fast-forward ancestry with an expected-head lease. New remote trees are compared with local trees, then read back through the PR and Git ref. The final evidence commit contains this source checkpoint and recovery package. Its own current hosted checks remain discoverable on the PR, avoiding a self-referential commit hash inside its own contents. Merge, live deployment and financial operation are separate actions and have not been performed.

Verify the committed final export from the repository root without importing the application:

```bash
python3 scripts/verify_investigation_export.py \
  docs/research/2026-12-09-roadmap-implementation/workers/completion/recovery-final \
  --expected-head f9bfd122032622d1b8db770fbd0ac1203532673ab75e39e6793e595df3eb3413 \
  --expected-baseline 455ad4f84d5a47fc77138e5ecb432946f76b15a2
```

For rollback, preserve all immutable research results and source pins. Review or revert source commits normally; do not rewrite an existing request identity to change its inputs. An interrupted unfinished replay must use the original frozen source and runtime identity, while a changed request receives a new identity. A monitor restart with the same policy and destination recovers committed missing local reports before new evaluation. Local process success does not prove an installed host survives power loss, inaccessible disks or unresolved external orders.

## Remaining original conditions

The historical crosswalk remains 133 recommendations and 28 capabilities, with all original full-acceptance flags unchanged. Remaining source work includes persistent canonical working accounts, joint account capacity, nonempty opening portfolios, installed recurring trading, broader assets/product lifecycles, transfer/FX orchestration, multi-strategy arbitration and further materiality/accounting integrations. These are software extensions, not all external blockers.

Factual qualification still requires accessible real data, authentic account/venue terms, starting balances and dated liabilities, capital/risk budget, a permitted prospective evaluation with full costs, independent outcome custody and a qualified operating host. Financial authority is not created by this research request. The frozen RL no-adoption result, external-engine no-replacement decision and protected **8 February 2027** checkpoint remain intact.

The complete finite source implementation, reviews, example and validation evidence make this increment reviewable. They do not claim a live autonomous financial agent, a positive investment result, or completion of every broader roadmap condition.

## Exact export contents assessment

The independent contents review inspected every final event and all 37 distinct payloads, including the complete decompressed initial failed-test log and both large CLI JSON artifacts. It verified that the two invented input CSVs regenerate exactly, the retained CLI result matches the exact retry, and current hosted job metadata/log lines match fresh public reads. No production credential, private account record, raw user market dataset, unrelated material or unidentified payload was found. User-provided project instructions, timezone and the historical data path remain explicitly identified project context. The exact inventory and provenance assessment are in [recovery-final-content-review.md](recovery-final-content-review.md) and [recovery-final-content-review.json](recovery-final-content-review.json). This assessment does not establish human approval or independent custody; publication rests on the existing user instruction to commit implementation work and reports.
