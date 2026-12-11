# Historical secret-scan finding review — 8 December 2026

The scheduled validation at base commit `3459570ee606ccaf9a794bd7588503891012242f` reported three `generic-api-key` matches. Each exact historical blob and line was reviewed locally with `git show`. The ignore file contains only those three commit/path/rule/line fingerprints. It excludes no directory, rule, pattern, future commit, or whole history.

| Historical commit | File and line | Observed content | Disposition |
|---|---|---|---|
| `e0ae38553c884e09348199fb5a7156b5cb49e0ca` | `evidence/studies/v3-adaptive-engine/venue-clocks-cadence-and-breakeven-receipt.json`, 94 | A 64-character hexadecimal `sealed_key_sha256` digest field, not the sealed key contents | Exact false-positive fingerprint retained in `.gitleaksignore` |
| `00fb8596fdcca9ac3737d704cd0582f5db684bd0` | Same file and line | Identical historical blob and digest metadata | Same narrow disposition |
| `5ef7b23579bfc74dabd99f675beeda2fe47fc850` | `evidence/2026-11-21-fresh-audit-roadmap.md`, 325 | A prose table comparing independent research custody with a local append-only database or salted hash | Exact false-positive fingerprint retained |

The first two reviewed blobs have SHA-256 `d0c36e3c7dc4e0d4ea80d60c3d5aa678ded0b3d4bbedcfaf9af888075a672a5e`; the third has SHA-256 `7f145c07d2c48de8419a8c0d19fa7418a7e5a95d5906784d059879e937663b68`. These hashes identify the reviewed documents and are not credentials.

Gitleaks documents exact fingerprint ignores in its [official README](https://github.com/gitleaks/gitleaks#gitleaksignore). History scanning remains enabled with a full checkout. Python and both Rust dependency scans now run independently even if another scan fails; their exit status and logs remain visible. A complete local history scan subsequently ran with Gitleaks 8.24.2 after hydrating the partial clone. It scanned 770 commits (114.91 MB) and reported zero unignored findings. The exact fingerprint exceptions above remained the only exclusions. This result covers the historical references available to that scan; new changes require their own scan. Native Linux Rust tests, formatting and Clippy also ran successfully after the dependency remediation. Windows execution and a remote CI run for the final commit remain separate validation requirements; neither is implied by these local receipts.
