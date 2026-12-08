# TradingGYM independent audit — recovery ledger

Status: completed available-evidence investigation and integrated reports. Final peer review and package consistency checks passed. Date: 2026-12-08 (Asia/Tehran).

Repository: https://github.com/AmirrezaFarnamTaheri/Trade
Pinned default branch: master, commit 3459570ee606ccaf9a794bd7588503891012242f.
Mandate: 00-audit-brief.md (copied from user-selected Page; 75,558 characters).
Safety boundary: review only; isolated local verification; no live orders, account funding, changes to repository, or published comments/issues.

## Workstreams

- Root: repository reconnaissance, cross-domain verification, CI/history, consolidation and final report.
- outside_in: 01-outside-in.md; independent capability baseline before repo inspection, then strategy/opportunity review.
- architecture: 02-architecture.md plus measured topology, semantic-overlap and disposition registers.
- quant: 03-quant-research.md plus isolated numerical probes, financial/strategy evidence and module scorecards.
- Root: 04-execution-security-operations.md plus CI verification, whole-repository mechanical inventory and independent probe repeats.
- outside_in comparison: 05-strategy-gaps-benchmarking.md; baseline remains frozen and unchanged.

## Recovery protocol

Every reviewer must create its report before investigation and incrementally append verified evidence, file paths and line numbers, command outputs, unresolved hypotheses and next steps. Reports are checkpointed persistently by root. Raw source remains in the local git checkout; reports and selected evidence live here. Reopen this ledger and each report to resume without repeating reconnaissance.

## Earlier checkpoint — retained as the recovery history

All 1,651 tracked files mechanically inventoried; 1,016 Python/JSON/TOML files parse. Exact SHA is locally checked out and clean. Full locked Python suite: 2,562 passed, 28 skipped, 3 warnings, 35 subtests. Initial temp-disk failures were rerun successfully on workspace storage without weakening production guards. Ruff and complexity ratchet pass. Exact-SHA remote CI provides Rust/Windows/browser/restore evidence; current weekly CI has unresolved gitleaks false-positive and mutation findings. Local actual browser and Rust execution are unavailable; exact limitations are saved.

Frozen independent reference model: 01-outside-in.md SHA-256 9ff9d9a008077afd33209745edbc126c913e90f0051cbb16af27d0d88ab668fc. It was written before repository inspection. Later comparison is separate.

High-consequence reproduced issues: checkpoint pre-entry P&L attribution; G1 freshness and Candidate-B inference omissions; forward fee defaults, mutable mark vintages, cohort identity/digest closure and bar-quality propagation; inactive qualification/DSR/Treasury/allocator helpers; Desk static/synthetic claims. No funded bypass or loss was demonstrated. Strong independent positive checks include exact risk, GRU gradients, convex oracle agreement, hash verification and account/capital invariants.

Root independently repeated the saved probes. See root-reproductions/ and root-quant-reproduction.json. At this earlier checkpoint, the remaining work was final registers, coverage reconciliation and synthesis. The completed state below supersedes that work list.

## Completed state

Start with `TradingGYM-Audit.md`. `DELIVERABLES.md` maps all 46 requested output categories; `08-executive-questions.md` answers all 40 executive questions. `findings.json` and `findings.csv` contain 32 distinct findings: seven P1, 21 P2 and four P3. These include capability, evidence and conditional advancement gaps, not just confirmed runtime defects. No P0 event, funded bypass, capital loss or credential compromise was demonstrated.

`07-roadmap.md` and the JSON/CSV roadmap contain 28 proposed work items with dependencies, acceptance and rollback. Eight consolidated strengths, 44 overlapping module assessments and 28 domain records preserve positive and negative evidence separately. Scores are not averaged into funded readiness.

Reconciled source coverage is 214 full-file semantic reads, 70 targeted reads, 13 search-only paths and 1,354 mechanical-only paths. The semantic union is 284 unique files. `package-validation.json` records a recheck of all 1,651 source hashes, the frozen baseline, a clean tracked worktree, 98 finding source locations and all key register counts.

### Additional reviewer passes

- Architecture: report 09, 44 full API/UI/runtime reads, ARCH-07, original authenticated read-only route fixture and coverage.
- Quant: report 10, 23 full domain reads plus seven targeted ancillary reads, Q12–Q14, FX/depth/covariance probes and coverage.
- Rust/operations: report 11, 34 full reads plus four targeted reads, RO-01 and synthetic manifest-binding model.
- Root: report 12, research custody/protocol and point-in-time integration, six full reads plus three targeted reads, D01 diagnostic fixture.
- Final peer integration: reports 13–15. Corrections to preview hash terminology, Q13 proceeds and fixed checkpoint timing are applied and recorded.

Every delegated reviewer created a report at the start and updated it incrementally. The frozen outside-in model remains byte-for-byte unchanged. Later comparisons and editorial corrections are separate.

## Resume or reproduce

Read the main report, this ledger and the relevant reviewer report before repeating any investigation. Use a clean checkout of the exact SHA and the repository lockfile with dev, research and verification groups. The recorded environment uses Python 3.11.18 outside the tracked repository. Report 06 and `command-log.csv` distinguish executed, blocked and source-only checks.

`root-reproduce.py`, `root-additional-probes.py`, `root-security-probes.py` and `12-data-quality-probes.py` preserve the main root corroborations. Their source constants document the original workspace; rebase audit-only paths when reproducing elsewhere. `build-root-registers.py` and `assemble-package.py` regenerate consolidated registers. `validate-audit.py` checks package consistency and source integrity. These scripts write audit artifacts only.

The final package includes reports, registers, source ledgers, probe source/results, logs and selected CI evidence including the weekly mutation archive. It excludes the virtual environment, bulky test temporary directories and reproducible fixture databases. Repository-backed source remains in Git.

## Remaining evidence limits

Actual Windows installation/principal/DPAPI/ACL state, live venue behavior, current account terms, real STOP latency, private `.pi` receipts, two raw historical archives, representative recovery and independent terminal custody remain unverified. Local Rust/PowerShell execution and a real local browser were unavailable. Some source paths have mechanical coverage only. The manifest case is a Python model plus source inspection, not an executed Windows race; the Rust fencing case is a source-derived arithmetic trace.

These are disclosed limits, not pending permission requests. The audit is complete within its documented evidence boundary. The roadmap is proposed work only. The fixed February 8, 2027 checkpoint occurs 62 calendar days after this audit; incomplete prerequisites block PASS rather than move the date. Funded authority remains zero.
