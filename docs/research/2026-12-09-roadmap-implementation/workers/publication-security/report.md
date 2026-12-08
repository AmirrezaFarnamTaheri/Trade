# W01 INT-01/INT-02 publication and security repair

## Verified cause and scope

PR #114 Validate run `48171732937`, job `147851168726`, used Gitleaks 8.24.3 over the three published commits. A local reproduction with the same version/range returned the exact same set of **179 fingerprints**. Each historical blob and indicated line was independently checked:

- 21 CSV rows contain ordinary test-retention prose.
- 3 copies of INV-07 contain an ordinary asset-scope sentence about governance/utility tokens and LP/lending/staking claims.
- 155 entries are source-file SHA-256 metadata. **Every one of these 155 digests was recomputed from its named file at either original master `3459570ee606ccaf9a794bd7588503891012242f` or publication baseline `8f66cfeb0b6f6840718a6f274c2640f9177a9714` and matched.**

`ci-findings-metadata.json` contains the exact fingerprints, historical report blob identities, dispositions and matching source commits. No credential values are copied. The reviewed 179 findings establish false positives in these exact historical lines; this is not a claim that arbitrary future content is safe.

## Changes

`.gitleaksignore` now includes only these exact historical commit/path/rule/line fingerprints, in addition to the three previously reviewed exceptions. No directory, pattern, rule or future commit is excluded. Historical publication files remain byte-for-byte unchanged.

The workflow explicitly pins `GITLEAKS_VERSION: 8.24.3` and disables only PR comments because its token intentionally has `contents: read`. This removes the separate 179 “Resource not accessible by integration” comment warnings without broadening token privileges. Scan failures, logs and SARIF remain enabled.

The general `data/` ignore rule accidentally covered the published `agents/10-validation/working-copies/data/protocol.md`. A narrowly placed `.gitignore` restores this one file to the tracked-file contract. Other files under that archived `data` folder, and runtime `gym-core/data`, remain ignored. The protocol is not renamed, removed or altered, preserving archived references and byte identities.

## Validation and controls

- Downloaded the official Gitleaks 8.24.3 Linux x64 release; archive SHA-256 `9991e0b2903da4c8f6122b5c3186448b927a5da4deef1fe45271c3793f4ee29c` matches its official release checksum.
- Baseline scan: 179 findings; exact match to the CI fingerprint set.
- Repaired scan of the same range through the parent implementation checkpoint: zero findings, four commits and about 69.19 MB scanned.
- Full reachable history at `4f6b7851eef83d1b88540794ced9c9b519c5686e`: **776 commits, 184,282,666 bytes, zero unignored findings, exit 0**.
- `git ls-files -ci --exclude-standard`: empty.
- `test_regressions_safety_boundaries.py::test_no_tracked_file_is_also_ignored`: 1 passed.
- Positive control in a separate disposable Git repository: a new opaque synthetic detector fixture at the **same historical path and line 669**, with the complete new ignore file copied in, remains detected (`generic-api-key`, scanner exit 2). Thus an unrelated new commit cannot inherit a historical exception.
- The first positive-control string included an explicit synthetic/example label and did not trigger the default scanner. That unsuccessful fixture was retained in the scratch control repository; replacing it with an opaque non-credential fixture demonstrated the intended detector behavior. No production credential was generated or used.

The final committed-range scan and tracked-ignore result are recorded in `verification.json`. Remote CI on the integrated branch remains the coordinator's gate. Full installed-host qualification and the independent executive-PDF provenance discrepancy remain separate work; this change does not adjudicate them.

## Reproduction

Use the checksum-verified Gitleaks 8.24.3 binary and run from the repository root:

```sh
gitleaks detect --source . --redact --exit-code 2 --report-format json --report-path /tmp/publication-findings-redacted.json --log-opts='--no-merges --first-parent 4f42313eb19f699fca4246da575013a29a2e5413^..HEAD'
git ls-files -ci --exclude-standard
cd gym-core
uv run --no-sync pytest -q tests/test_regressions_safety_boundaries.py::test_no_tracked_file_is_also_ignored
```

Compare each manifest digest in `ci-findings-metadata.json` against `git show <digest_matches_source_at>:<digest_target_path>` with SHA-256. Do not remove historical exceptions unless the corresponding historical content is no longer scanned, or add future exceptions without a new adjudication.

## Primary references

- [CI job](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/48171732937/job/147851168726)
- [Gitleaks exact fingerprint documentation](https://github.com/gitleaks/gitleaks#gitleaksignore)
- [Gitleaks action comment configuration](https://github.com/gitleaks/gitleaks-action/blob/master/README.md)
- [Pinned scanner release and checksums](https://github.com/gitleaks/gitleaks/releases/tag/v8.24.3)
