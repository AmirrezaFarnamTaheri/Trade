# Forward data and diagnostic remediation — working checkpoint

Date: 8 December 2026. Owner: remaining_ledger / forward-data implementation.

Scope: Q06 explicit forward fee policy; Q07 immutable event-time marks; Q08 complete configuration/code identity; Q09 child-clock completeness; D01 diagnostic cutoff and effective rule interval. These implement local slices of R04/R05/R25. Worktree: Trade-follow-through, original pin3459570ee606ccaf9a794bd7588503891012242f. Historical journals/reports and original checkout remain unchanged.

Contract: old cohorts missing proof stay explicitly legacy/unqualified. New schemas/identities must not manufacture historical source availability or actual account fees. Diagnostic output remains read-only and carries no funded authority. Root owns governance; Desk agent owns forward/research_dashboard.py and dashboard_charts_js.py.

Current step: inspect exact source/callers/tests/probes, define compatibility behavior, then implement scoped regressions. Use audit venv with explicit worktree PYTHONPATH and workspace basetemp. No external writes or commits.

## Implementation checkpoint 1

Implemented new forward-paper contract schema 2 with explicit paper fee assumptions (never account-verified), canonical full config IDs, immutable registration validation, and source/runtime manifest. Legacy registration files are refused for in-place upgrades; changed model, source paths, weights, fee or code requires a distinct cohort. New slots and prior-state readers are cohort-scoped. Both CLIs require a new explicit fee assumption or resume the frozen one and score only the matching cohort.

Scorer now reads no candle database at score time and has no reverse `sys.modules` facade. Only recorded causal quotes can mark a position. Missing held-position marks make the path provisional and skip that rebalance; missing historical fee assumptions with fills make net NAV unavailable. Illustrative last-marked/gross values are separately labeled. The retained sequential calculation explicitly remains an unqualified diagnostic. v2 declines to use unavailable prior NAV/peak for its governor.

Exact distinct child-clock completeness now replaces permissive child counts; diagnostic queries are upper bounded by the requested clock and rule validity uses the half-open effective interval.

Verification: 26 existing tests passed in 0.61s across test_champion_forward_journal.py, test_forward_cohort_and_health.py, test_champion_v2.py, and test_market_quality_and_diagnostics_api.py with the specified worktree PYTHONPATH, audit venv, and isolated workspace basetemp. New audit-counterexample regression tests and final source checks remain in progress. No actual market/model training, historical journal modification, or funded/account operation was performed.

## Final local implementation receipt

**Result:** the local corrections for Q06, Q07, Q08, Q09 and D01 are implemented and verified in the isolated worktree. The final integration run passed **100 tests in 2.66 seconds**, including **38 new regression cases** and the affected existing forward, causality, timeframe, diagnostic and manifest tests. Scoped Ruff checks and `git diff --check` passed. A prior integration attempt exposed one existing test that expected a missing journal mark to be reconstructed from a mutable candle; that single expectation was changed to unavailable/provisional, while its separate toy mean-zero algebra assertion was retained.

| Source item | Implemented behavior | Verification / practical limit |
|---|---|---|
| Q06 / R04 | Both writers and CLIs require a new explicit fee assumption or resume the identical registered assumption. Scoring and the v2 drawdown governor consume the same cohort's registered per-filled-leg fee policy. Missing legacy fees with actual fills cannot produce net NAV, fee totals or sequential inference. | Synthetic buy/sell oracle: five units bought at 101, sold at 99, with a registered 100 bps fee gives total fees 10 and terminal NAV 980 from initial cash 1000. Both CLI entry functions carry the fee into registration and score the chosen cohort. This is a declared **uniform USDT paper assumption with floating shadow arithmetic**, not reconstructed account-specific fees, fee assets or settlement quanta. |
| Q07 / R04 | Scoring never opens the candle database. Stored receipt and exchange clocks govern quote freshness. Missing marks for held positions skip that event's rebalance and make the valuation path provisional. Later fresh marks do not manufacture the missing historical path or its peak. | Mutable-candle revisions and future appends cannot repair or rewrite the journal's historical mark. `paper_nav`, `peak_nav`, `cum_ret_pct`, and `e_process` are null for the incomplete path; separately labeled `last_marked_nav` is diagnostic. v2 refuses unavailable prior accounting before consuming new market data. |
| Q08 / R05 | Version 2 contracts bind exact normalized weights, gold/universes, market-source paths, model hash, fee/fill/mark policies, thresholds and a conservative package/runtime manifest. Registration is locked and immutable. Source/config changes refuse append; strict scoring also refuses a different current engine. | Gold, near-identical weights, source path, fee and transitive source/runtime changes alter the identity. Both prior-state readers and slot deduplication are cohort-scoped. Legacy registrations cannot be upgraded in place. The manifest includes **all package Python**, recursive entry scripts, pyproject/lock and declared runtime versions; this intentionally also invalidates cohorts for unrelated Python changes. It is not a trusted build or installed-binary attestation. |
| Q09 / R05 | A complete bucket requires every unique expected child timestamp, one symbol, complete child flags and causally closed children. Minute/hour and higher-timeframe aggregation share that contract. | 55/59-minute hours, duplicate substitutes, incomplete children, premature and late children remain incomplete and ineligible; flags propagate to the 2-hour parent. Partial bars retained for diagnostics cannot authorize entries. |
| D01 / R25 | Calendar, trade, anomaly, latest-quote and liquidity queries use the same upper cutoff. Freshness excludes negative ages. Rule selection enforces `valid_from <= cutoff < valid_to` and refuses overlapping active vintages. | Future-only data, future appends, exact expiry and clock rollback have explicit blocking results. Quote-count coverage is labeled `OBSERVED_QUOTES_NOT_BARS`; `bar_coverage_established=false` and the diagnostic-only scope prevent those counts being presented as verified bar history. The existing read-only API already passes one captured clock, so no endpoint code change was necessary. |

### New-cohort and compatibility contract

New journal schemas are `champion-forward-journal/2` and `champion-v2-forward-journal/2`; registration is `prospective-forward-registration/2`; configuration is `forward-paper-contract/2`. The complete contract digest is the cohort ID, with no lossy four-decimal weight truncation. Registration has a stored engine manifest and file hash receipt. Records carry the contract, configuration hash, registration hash, recorded clock and capture mode. Explicit caller-supplied `as_of` captures are flagged non-prospective and cannot pass strict evidence scoring.

Use a new registration path and a new cohort when the model, code/runtime, source selection, gold asset, fee assumption or exact configuration changes. Existing historical registration/journal bytes are preserved. The CLI's `--leg-fee-bps` is mandatory for a fresh registration and optional only when resuming an existing matching version-2 registration. Existing registered models cannot be silently re-trained or replaced by the CLI. No actual forward cohort, fit, account fee schedule or prospective observation was created by this implementation task.

The scorer keeps `db_path` and legacy helper imports only as compatibility interfaces. Bare candle arrays passed to the old mark helper are intentionally ignored because they carry no event-known immutable proof. Historical structural `CLEAN_SINGLE_COHORT` labels remain distinguishable from the new `evidence_status`; structural IDs alone do not qualify old data. Strict mode returns `EVIDENCE_UNQUALIFIED` for incomplete contracts, clock problems, engine mismatch, policy overrides, corrupt records or conflicting slots.

### Scorer/UI interface delivered to the desk agent

- `evidence_status`: `RECORDED_CONTRACT_BOUND` or `UNQUALIFIED_OBSERVATIONS` (with detailed `evidence_issues`).
- `valuation_status`: `COMPLETE_RECORDED_MARKS` or `PROVISIONAL_STALE_MARKS`.
- `accounting_status`: `COMPLETE_PAPER_ACCOUNTING` or `PROVISIONAL_ACCOUNTING`.
- Nullable `paper_nav`, `peak_nav`, `cum_ret_pct`, `e_process` and, when fee cashflows are unknown, `cash_usdt` and `total_fees_usdt`.
- Diagnostic `last_marked_nav` plus `last_marked_nav_basis`; `unvalued_holdings` and event-specific missing-mark receipts.
- `qualified_for_inference=false`, `actual_account_fees_verified=false`, `e_process_is_valid_e_value=false`, and `inference_status=DIAGNOSTIC_ONLY_UNRATIFIED_SEQUENTIAL_PROTOCOL` remain explicit.

The desk agent confirmed that unavailable values render as unavailable, genuine zero stays zero, and last-marked values are separately labeled. No new statistical qualification is asserted by an accounting contract.

### Additional assigned semantic correction and architecture closure

New v2 model metadata uses `seed_score_history` and calls the parent-owned `use_score_rank` API. New records describe the raw-forecast percentile heuristic without a coverage guarantee. Reading a frozen legacy `seed_conformal_scores` field is supported only with `LEGACY_RAW_FORECAST_SCORE_HISTORY` labeling. No original model bytes were rewritten and no fit or holdout was consumed.

Removing the score-time candle lookup also removed the scorer's reverse `sys.modules` facade. This closes the seventh forward-owned member of the R12 architecture inventory; the financial agent owns the other six migrations and their cross-module import-order tests.

### Evidence and remaining real-world qualifications

Machine-readable receipt: `05-forward-data-results.json`. JUnit receipt: `05-forward-test-results.xml`. Manifest snapshot: `05-forward-engine-manifest.json`. The manifest snapshot is explicitly a capture during coordinated remediation; the root integration process must regenerate/check final package identity after all parallel source changes settle.

Remaining dependencies are real prospective observation under a separately registered corrected cohort; a chosen and supported owner-specific fee policy if account-economics claims are desired; installed-host/source-custody qualification; and a properly ratified sequential/statistical protocol. The existing historical records cannot be upgraded to supply those facts. The local code defects are corrected; actual future evidence and these external qualifications have not been fabricated or relabeled complete.

## Final compatibility and complexity check

The scorer now separates cohort deduplication, evidence collection, and spread extraction into meaningful leaf helpers; the complexity ratchet reports zero functions above20 and zero problems without changing its baseline. The100-test affected suite passed again after this extraction and virtual-state metadata clarification. Registration, scoring receipts and the v2 unavailable branch retain DISARMED as a virtual paper label with `executor_state_scope=VIRTUAL_PAPER_ONLY` and `installed_executor_state=UNOBSERVED`; no installed-host observation is implied. Source hashes, JUnit metadata and the local engine manifest above were refreshed after these changes. Any later root production-source change requires comparing the final manifest again.

## Final coordinated source capture

The affected suite was rerun after the final statistical, policy-budget and governance repairs: **100 passed**, with zero failures, errors or skips. The exact final JUnit receipt is `05-forward-test-final-results.xml`. The conservative manifest is now `9f6751bd80fb98afe668f36b086c5e18068a09438bab682ce590f44a5ba93325` across 449 files; the earlier snapshot is retained in `05-forward-engine-manifest-pre-final.json`. This verifies local source/runtime identity only. Existing historical cohorts are not retroactively upgraded, and installed-host, account-fee, prospective-data and statistical qualifications remain unobserved.
