# Rust Executor

The source starts **DISARMED** and includes a separately gated, elevated-owner path for one-shot
LIMIT submission (ADR 0007). Source implementation does not establish installed-host qualification or
funded authority. The last dated installed evidence describes a read-only bundle; it does not establish current
host state. No certified cancellation or protective-exit transport is claimed.
Stages: [capabilities](../gym-core/docs/capabilities.md#stages).

- `exec-core`: authority/stop policies, exact order/reservation state and seeded Fake Venue scenarios.
- `exec-store`: single-writer SQLite WAL ledger with FULL-synchronous commits and stored-byte hash verification.
- `exec-ipc`: bounded stop, credential provisioning, account, operator-review, arming and submission contracts.
- `exec-svc`: restricted LocalService host, independent authenticated STOP listener,
  elevated provisioning/account-read pipe, service-context DPAPI custody and explicit recovery startup.

The protected account helper makes only fixed-origin GET requests. Its output is
an unparsed observation; key permissions, settlement and spendable balances are
not established by a successful read. Python can normalize those observations
with `gymctl account --source service --record`, from a separate elevated console.
The operator cannot read the service credential.

The new reviewed source adds `gym-account-read open-orders <page> <per-page>`
and `order-history <page> <per-page>` (pages 1..1000, sizes 1..100), using only
the fixed GET origin and existing privileged admission. These new builds are
not yet installed or qualified against a real account. The shared order journal
also retains cancellation intent, uncertain delivery and acknowledgement separately
from order lifecycle/settlement; cancelled orders retain late fills and holds.
That durable offline contract does not add a real DELETE transport.

`gym-ceiling` adds administrator-only exact installation-limit recording, retained
history and stale-update rejection. Increases require a different user SID from
the configured operator. It grants no money authority; the current protected
installation has not been updated. See [installation capital limit](docs/installation-ceiling.md).

From the repository root:

```powershell
cargo fmt --all --check
cargo test --locked --workspace --all-targets
cargo clippy --locked --workspace --all-targets -- -D warnings
```

Current source ownership is recorded in the [repository ownership map](../docs/current-ownership.md) and the
[control-client ownership guide](docs/control-client-ownership.md). Merging code does not certify a money path. See
[service security status](docs/service-security-status.md) for implemented
boundaries and installed-host/venue gates, and
[Windows setup](docs/windows-service-bootstrap.md) for protected installation.

## Signed updates

1. In an offline signing session: `gymctl release-keygen --private <offline>\update.key --public update.pub`.
   Keep the private key and its passphrase offline.
2. As administrator, copy `update.pub` to `%ProgramFiles%\TradingGYM\Executor\update-signing.pub` and seal it like the
   other code files. From then on an update without a valid signature is refused.
3. For each bundle: `gymctl release-sign bundle.sha256 --key <offline>\update.key`, then
   `Update-ReadOnlyExecutor.ps1 -BinaryDirectory <dir> -HashManifest <dir>\bundle.sha256 -Signature <dir>\bundle.sha256.sig`.
   The script verifies with .NET's ECDSA only (no user-writable code) and keeps the manifest as `bundle.sha256`, against
   which the Python adapters re-hash `gym-account-read.exe` and `gym-review.exe` before every launch.

## Mounted source and retained recovery contracts

`exec_ipc::review_v2` (TGREVW02) is mounted by `operate_pipe`. Native balance receipt validation uses
`exec_core::available`; owner-evidence and arming services use `exec_core::arming`; durable order recovery uses
`exec_core::holds`. These source consumers retain their independent authority and evidence checks.

`offline_recovery::reserve_prepared_intent` remains an exported offline/test entry point into the shared reservation
implementation. Native admission uses `reserve_prepared_with_hold` to include the conservative outgoing-base fee.
Both contracts and legacy replay remain because stored histories and reviewed callers use their distinct semantics.
See the [native lifecycle](docs/native-order-lifecycle.md) for source behavior and the dated installed-host limits.
