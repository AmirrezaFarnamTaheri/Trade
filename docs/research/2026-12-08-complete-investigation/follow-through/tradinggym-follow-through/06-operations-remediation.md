# Operations and integrity follow-through

## E02 / R18 — code and native regression verified

Authenticated fencing anchors now require a nonnegative ordered time window. Negative configured ages, negative timestamps and future-dated anchors refuse explicitly; inclusive freshness boundary remains valid. Rust fixtures cover future, exact-age, expired, negative and integer-extreme cases with correctly authenticated payloads.

An isolated Rust 1.96.0 toolchain was subsequently installed. Native Linux workspace verification passed 257 tests, including the authenticated fencing boundary regression. Formatting and Clippy passed. This result was repeated after the dependency fixes; see `12-rust-workspace-patched.log` and `12-rust-clippy-patched.log`. Windows and installed service integration remain distinct scopes.

## RO-01 / R28 — immutable manifest snapshot implemented

Read-ManifestBytes acquires one bounded file snapshot while denying write/delete sharing. Parsing, signature verification and retained manifest publication consume that same byte array. Existing source-executable stream pinning, stopped/disabled preflight, ACLs, marker and rollback remain. Compatibility Test-ManifestSignature delegates to the byte-based verifier.

SelfTest now replaces the staging path after acquisition and checks parsing/retention against the original snapshot. A native Windows signature regression also replaces the source and checks that the original bytes verify, the changed path does not, and retention is byte-identical. CI's Windows test selection includes publication self-checks, DPAPI/ACL vault tests and the Windows worker Job Objects test, in addition to launcher previews and native signature verification.

PowerShell/Windows are unavailable locally. Python signing tests can run; native snapshot/Windows interleaving acceptance remains pending. No installer/updater/service/account command was executed on a host.

## O01 / R08 — scan execution isolation implemented

Dependency setup/audit steps now run independently even after another scan fails, preserving their own failing exit status. Exact source SHA and separate Python/Rust/kernel logs are uploaded with always-run artifact collection. Full-history secret scanning remains enabled. No blanket ignore or continue-on-error was added. The three historical findings were reviewed as digest/prose false positives and ignored by exact commit/path/rule/line fingerprint only. Gitleaks 8.24.2 then scanned 770 hydrated historical commits with zero unignored findings. Python dependency audit passed. RustSec identified three newly published serde_json advisories; serde_json was raised to 1.0.157 and yanked pin-project-lite 0.2.17 to 0.2.19, after which both Rust lockfiles audit cleanly. Extended mutation triage and fresh remote final-commit validation are tracked separately.
