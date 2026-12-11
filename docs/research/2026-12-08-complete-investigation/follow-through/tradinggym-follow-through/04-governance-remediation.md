# Governance and statistical remediation — incremental record

User-directed follow-through on all prior audit/research passes. Worktree: Trade-follow-through, original pin3459570. Historical reports, held-out data, frozen protocol bytes and original checkout are preserved.

## Q01 / R10 — implemented and targeted validation passed

The legacy qualification wrapper accepted NaN/missing/unaligned/benchmark-dominated evidence. It now refuses malformed clocks, finite/ranged statistics, counts, policy digests and complete aligned series before arithmetic. Each family benchmark uses the existing paired bootstrap diagnostic, including the Treasury one-benchmark case; this avoids the unrelated multi-candidate SPA exception. Benchmark domination cannot be hidden behind a positive absolute mean.

Caller-supplied booleans and arrays do not bind artifacts or verify custody. Therefore passing diagnostic checks remain NOT_ESTABLISHED / CHECKS_PASSED_UNBOUND, with no independent final evidence or funded authority. The existing prospective receipt/release workflow remains the owner of artifact-bound claims. This is the audit's explicit contained alternative, not a new qualified-evidence claim.

## Q02 / R10 — implemented and targeted validation passed

The v3 DSR helper delegates to performance.deflated_sharpe, accepts per-period Sharpe, and requires positive finite empirical cross-trial Sharpe variance for multiple trials. It no longer substitutes sample-size-derived variance. Admissible moments/counts and nonfinite inputs are checked. The published parameter example is compared with the canonical implementation and must remain below0.95.

## Tests

Dedicated test_followthrough_governance.py covers the original malformed evidence cases, domination, Treasury, DSR variance/moment failures and power alpha. Existing fixtures that encoded nonchronological timestamps and false qualification were corrected deliberately. Full command and result: governance-tests.xml. Additional root work on instant checkpoint diagnostics, exact interval accounting, operations and portable report remains active.
