# Final quantitative integration check

Status: completed 2026-12-08. Scope: bounded review of the integrated TradingGYM-Audit.md, 08-executive-questions.md and consolidated findings.json against the saved quantitative evidence. No new expansion, broad testing or edits to the main report or tracked source.

## Findings

No material quantitative integration blocker found. One minor Q13 proceeds-wording correction is recommended below. The consolidated classifications, operational reach, numerical examples and limits remain consistent with the saved quantitative evidence.

## Resume checkpoint

Complete. Parent may apply the Q13 wording correction and persist the canonical package. No new expansion or tests are pending.

## Checkpoint 1 — integrated scope and numerical reconciliation

Read the 288-line main report and all 163 lines of the executive questions. Compared the consolidated Q01–Q14 substantive fields with both original quantitative registers; no differences were introduced in classification, severity, confidence, expected/actual behavior, impact, caller reach, mitigations, resolution, acceptance or residual risk. Inspected condensed actual-behavior/reach summaries for the other 18 findings, including the previously cross-checked future fencing timestamp issue.

Recomputed package counts from existing JSON/CSV only: 32 findings = 7 P1 + 21 P2 + 4 P3; inventory 1,651 paths = 214 full + 70 targeted + 13 search-only + 1,354 mechanical-only. These match the main report. Compared reported numerical examples with saved probe results: +99.55% versus −0.299775%; 864,000-second lag; NAV 999.90 versus 998.30 with 16 bps; frozen journal −0.01% versus +99.98%; changed gold targets/same registration; 55-minute parent completeness; 100 × 64 exact-risk corners; four ADMM cases/max objective gap 8.10646e−10; 58 GRU parameters per task/max error 3.99951e−10; 22 manifest files and 366 recorded parity transitions; Q12/Q13/Q14 dimensions and scope. No material numerical contradiction found.

The main report preserves the key distinctions: Q12 constructors found only in tests; Q13 offline helper versus conservative canonical margin; Q14 optional HY helper versus active aligned coarse-bar covariance; reported historical strategy economics versus freshly executed synthetic/oracle checks; missing edge evidence versus proof of no possible edge; source/test controls versus host qualification; zero-fill committed receipts versus future filled-cohort fee exposure. Executive answer 19 now correctly requires independent terminal custody rather than claiming it already exists.

One minor precision issue is inherited from my Q13 source register: its actual_behavior sentence grammatically describes all modeled 1,980.198 TMN proceeds as invented. Of that total, 100 TMN is supported by the displayed one-unit bid; the unsupported extrapolated portion is 1,880.198 TMN. The main narrative table correctly states the unsupported 18.80198-unit quantity and does not make the proceeds error. Recommend clarifying the structured field and matching original Q13 wording; this does not change severity, root cause or scope.


## Recommended correction

**Location:** `findings.json:2096`, Q13 `actual_behavior`; matching wording originated in `10-findings.json` / `10-register-findings.py` and the checkpoint-2 paragraph of `10-remaining-domain-quant.md`.

**Replace the proceeds clause with:**

> A 19.80198-unit position with only 1 unit displayed at 100 is fully closed at 100, assuming fills for 18.80198 unsupported units. Total modeled proceeds are 1,980.198 TMN versus 100 TMN supported by displayed depth: an unsupported extrapolation of 1,880.198 TMN. The result is CLOSED_AT_HORIZON with equity 980.198; offline macro stress still reports maintenance survival true and funded authority false.

This is arithmetic precision in wording, not a new finding or an inference that actual proceeds beyond visible depth must be zero. All source and caller caveats should stay as currently integrated. No changes were made to the reviewed artifacts or source.

## Source and consistency checks

All 14 main-report commit-pinned blob references resolve to existing paths in the checkout, use the audited commit, and have valid line bounds where ranges are given. External CI, legal/data-rights and product-documentation URLs were not fetched again; this was a bounded quantitative integration check, not a repetition of their independent reviews. No scientific or market fact was newly asserted from an external source.

The earlier integration corrections are present: absent common timestamps rather than empty return samples; independent custody required rather than established; explicit probe artifact references for GRU/risk/ADMM; separate references for v2 scores and the 18-strategy DSR report. Q05 remains a missing-evidence judgment. No false full-repository semantic audit or current installed-host qualification claim was found. The normalized findings retain the conditional/service/test-only reach of the Rust future-anchor defect that I previously cross-checked from source.

## Reviewed snapshots

- `TradingGYM-Audit.md`: 288 lines; SHA-256 `447ecd31725fd878eb0badff7fa32947f44541ae9dc2b6ad769a19bf23858e0f`.
- `08-executive-questions.md`: 163 lines; SHA-256 `6ce8206c1eff03ab472cf2cfd73eb6c3c2dd98acbe84d2f46d4a16069658ac23`.
- `findings.json`: 2,831 lines; SHA-256 `c262105863b3052c333d2da937ace3aa7dd0c87ae971185b996300f287129f3e`.

These hashes identify the reviewed snapshots; later parent edits may intentionally change them. Review operations were read-only except this incrementally saved note. No broad test suite or new numerical probe was run.

## Root integration resolution

Root resolution: Q13 now distinguishes total modeled proceeds (1,980.198 TMN), displayed-depth support (100 TMN), and unsupported extrapolation (1,880.198 TMN). Corrected the reviewer report, register and generator; consolidated output regenerated.
