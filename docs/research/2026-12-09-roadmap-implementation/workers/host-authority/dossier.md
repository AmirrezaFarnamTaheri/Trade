# W11/W12 host, continuity and authority dossier

## Decision and evidence boundary

As of **9 December 2026 (Asia/Tehran)**, this is a source-mapped qualification package. **Installed-host qualification, actual account rights, operator coverage, prospective evidence and independent authorized approval are UNOBSERVED. No financial authority is granted.** The accompanying JSON is a deliberately incomplete evidence template, not an accepted arm-policy or arm-evidence file.

Source reviewed: integration commit `9b7eea4e441a506a17bad0988734003812cc792b`. `source-inventory.json` pins the exact bytes inspected. No installer, SCM change, credential operation, host drill, account API, venue order or arming action was executed for this dossier. A passing unit test or generic Windows runner is not an observation of the intended installed machine.

The native privileged approval path **already exists** in `executor/exec-svc/src/arm_control.rs`, `vault_arm.rs` and `owner_evidence.rs`; it must not be described as absent. The unprivileged workspace checklist in `gym-core/src/gym/services/arm_preflight.py` at the pinned review source contains legacy wording about a “future” path and deliberately reports missing STOP/reconciliation evidence. A subsequent wording-only amendment corrects that stale implementation claim while retaining every blocking condition. The inventory preserves the originally inspected bytes. Treat that checklist as a local diagnostic, not native authority or a complete current service-state report. Neither a source-code capability nor an owner assertion proves external venue permission or profitable operation.

## Evidence required before a qualified host decision

| Dossier field | Exact evidence needed | Present status |
|---|---|---|
| Artifact identity | Reviewed Git commit, signed release/lock manifests, installer hash, all nine installed executable hashes, binary provenance and configuration digest | UNOBSERVED |
| Machine and runtime | Machine identity, OS/build, service executable path, SCM start/state/account, restricted service SID, runtime epoch, process identity and observation time | UNOBSERVED |
| Protected custody | Actual file/ancestor ownership and ACLs, isolated service SID, current DPAPI generation, credential scope attestation and recovery receipt; no secret bytes in reports | UNOBSERVED |
| Operator identity | OS-issued user and logon SIDs from the actual selected unelevated logon, corresponding protected binding and PID, distinct administrator and negative-probe principal | UNOBSERVED |
| STOP and containment | Four correlated STOP acknowledgements within the script's one-second bound, same-runtime binding, hard containment within ten seconds, observed stopped/disabled/disarmed end state | UNOBSERVED |
| Native reconciliation | Authoritative journal/sequence, outstanding and uncertain orders, reservations, actual balances, discrepancy disposition and fresh available-resource evidence | UNOBSERVED |
| Venue and instruments | Exact legal owner/account/venue/product scope; account-issued permissions excluding withdrawals; actual fee/lot/denomination/session/finality/exit contracts and data rights | UNOBSERVED |
| Continuity | Qualified backup and independent restore of the exact evidence and custody scope, operator staffing/on-call/incident coverage, recovery time and unprotected interval | UNOBSERVED |
| Economic scope | Owner-approved objective, benchmark, capital/reserve and cumulative-risk budget; full costs, stressed exits and capacity, loss and stop criteria | UNOBSERVED |
| Protected prospective decision | Authorized evidence custody, frozen protocol, eligible observations and independent decisions; exact artifact bytes/hash | UNOBSERVED |
| Owner approval | Authenticated independent owner decision bound to exact policy, credential generation, runtime and expiry, with a retained refusal/approval record | UNOBSERVED |

Use the existing native implementations for enforcement. Do not add a second authorizer that turns this table, CI status, research score or agent-written JSON into permission.

## Existing command and side-effect map

All Windows paths below are relative to the repository root. Read the script at the pinned commit before using it on a qualified host. These are preparation instructions; no host result is claimed here.

| Entry point and verified parameters | Purpose and execution boundary |
|---|---|
| `scripts/windows/Test-ReadOnlyExecutor.ps1 [-MigrationPreflight]` | Nonmutating audit of a staged **DISABLED, STOPPED** Windows service, path/ancestor ownership and ACLs, SCM descriptor and restricted SID. The migration switch permits specific absent newer helpers; it does not qualify the full installation. Does not prove runtime token isolation or STOP timing. |
| `scripts/windows/Assert-ExecutorDrillManifest.ps1 -Path <protected-manifest> [-SelfTest]` | Validates only the fixed protected `installed-host-drill.json` or `operator-qualification.json` locations, bounded regular file, ownership and ancestor mutation rules. `-SelfTest` tests local policy logic; it is not host qualification. |
| `scripts/windows/Test-ExecutorInstalledHost.ps1 -Stage SelfTest` | Local synthetic report-validation checks, returned before host service operations. No installed-host evidence. |
| `scripts/windows/Test-ExecutorOperator.ps1 -SelfTest` | In-memory exact-u64/frame/correlation checks; returns before helper or service use. No real operator evidence. |
| `scripts/windows/Test-UnprivilegedExecutorAccess.ps1` | Actual nonadministrator negative access probe on a staged **DISABLED, STOPPED** service. Requests read/write and SCM capabilities, uses a new canary path if a bad ACL permits it, and fails on inappropriate access. This is a bounded host probe, not a pure text inspection. A filtered administrator token is refused. |
| `scripts/windows/Test-UnprivilegedExecutorAccess.ps1 -CheckStopPipeOnly -ExpectedLogonSid <sid> -ExpectedUserSid <sid>` | Distinct-principal active-pipe rejection probe requiring a running Manual service and a staged `StopClient.exe`. Attempts a framed PAUSE to prove refusal. Use only in the authorized disposable drill; it is not an ordinary passive diagnostic. |
| `scripts/windows/Install-ReadOnlyExecutor.ps1 -BinaryPath <staging-exe> -OperatorAccount <account> -OperatorProcessId <pid>` | Elevated installation with `SupportsShouldProcess`; copies reviewed helpers, creates SCM/ACL/bindings and leaves service disabled. Refuses existing service/install roots. Requires a real reviewed artifact and actual operator process; never populate these from fictional template values. |
| `scripts/windows/Test-ExecutorInstalledHost.ps1 -Stage Custody -BinaryDirectory <reviewed-directory>` | Elevated, synthetic-only fresh-empty-vault provisioning/restart/corruption/refusal/recovery drill. Changes service/custody state and creates protected evidence; refuses existing vault content. Uses bytes containing NUL to prevent a valid API header. |
| `scripts/windows/Test-ExecutorInstalledHost.ps1 -Stage Bind` | Elevated stage that runs a parked service loop with disabled startup; **Contain remains mandatory afterward**. Same reviewed binaries and protected previous-stage manifest are required. |
| `scripts/windows/Test-ExecutorInstalledHost.ps1 -Stage Operator -OperatorReportPath <new-local-path>` | Actual selected unelevated logon checks same-runtime user/logon/PID and measures `status`, `pause`, `exit-only`, `halt`. Writes a new receipt; never overwrite a failed receipt. |
| `scripts/windows/Test-ExecutorInstalledHost.ps1 -Stage Contain -OperatorReportPath <operator-receipt>` | Elevated, same-process suspend/hard-contain/restart drill. Mutates service state, preserves history, and verifies stopped/disabled end state. Do not interrupt the sequence and assume safety; inspect/contain the exact observed runtime. |
| `scripts/windows/Test-ExecutorOperator.ps1 -ReportPath <new-path>` | Uses protected current-runtime zero-budget `operator-qualification.json`, writes synthetic review/prepare/duplicate-refusal/revoke records and four STOP acknowledgements. No account API or venue order, but **native state is mutated**. Requires the actual unelevated operator and fresh authorized host attestation. |
| `scripts/windows/Invoke-ExecutorCredentialRecovery.ps1 -SecretFile <protected-file>` | Elevated custody recovery with service restart and a real replacement credential. Not part of ordinary evidence collection. Never run from an agent-generated template or copy secret material into a report. Requires a separately authorized custody operation and records uncertain acknowledgements for inspection. |

Safe source/diagnostic examples, without installing a policy or changing service state:

```powershell
# On a suitable Windows inspection environment, from the repository root:
powershell -NoProfile -File scripts/windows/Test-ExecutorInstalledHost.ps1 -Stage SelfTest
powershell -NoProfile -File scripts/windows/Test-ExecutorOperator.ps1 -SelfTest
powershell -NoProfile -File scripts/windows/Assert-ExecutorDrillManifest.ps1 -SelfTest
# Only after the exact disabled/stopped staged host has been identified:
powershell -NoProfile -File scripts/windows/Test-ReadOnlyExecutor.ps1
```

```bash
# From gym-core, against an explicit disposable/copied data root:
uv run --no-sync gymctl --data /absolute/copied-data-root arm-policy list --demo
uv run --no-sync gymctl --data /absolute/copied-data-root arm-preflight --demo
```

`arm-preflight` returns exit 1 for BLOCKED and does not arm. `arm-policy set` is deliberately excluded from the inspection examples because it writes an owner policy. The Python `DEFAULT_POLICY` and option files are examples, not evidence that an owner selected a budget. A copied diagnostic root does not attest the live account or host.

## Native authority acceptance and refusal

The native `ArmPolicy` validates the currently supported Wallex/USDT-or-TMN scope, explicit symbol list, positive exact caps, per-day order bound, kill limits and expiry. `ArmEvidence` originates service-side, checks runtime and freshness, requires actual available resources/feed/loss/open-order/reconciliation evidence, and retains missing permission, backup, prospective and incident blockers. A policy lease must remain valid through the venue-effect boundary; changing its file or runtime is not a harmless reporting change.

`OwnerEvidence` binds the protected evidence file hash, exact policy hash, nonzero credential generation and runtime epoch, review and expiry times, permission assertion and the independently supplied prospective artifact hash. Its current protocol requires the **8 February 2027 UTC** checkpoint and the `proceed_with_bounded_probe` decision. **That date is in the future as of this dossier.** Do not move it, predate a receipt, fabricate an artifact or write a passing claim to bypass the gate. Even after the date, it is an evidence-and-decision gate, not calendar activation. The authenticated owner assertion remains different from venue-issued rights or established efficacy.

Any missing, contradictory, stale, changed, wrong-runtime, unacknowledged or unsupported evidence leaves the relevant stage blocked. STOP/reduction/observation/reconciliation and flat-and-settled are distinct states; stopping new risk does not erase outstanding obligations. A credential or backup result does not close instrument, fee, settlement, incident, economic or permission gaps.

## Validation and recoverable handoff

Source review and template validation are the only acceptance claimed for this package. Native behavior has separate existing tests, including `executor/exec-svc/tests/privileged_arming.rs`, `owner_evidence.rs`, `identity_policy.rs`, `credential_provisioning.rs`, `offline_order_recovery.rs` and `windows_stop_security.rs`; workspace diagnostics have `gym-core/tests/test_arm_preflight.py`, `test_arm_policy_action.py` and Windows/backup tests. Listing a test is not a new execution receipt or installed-host result. Consult the coordinator's exact-head validation record for executed tests and remote CI; skipped native integration remains open.

To resume: verify the source inventory against the intended integration commit; copy `evidence-template.json` to a new run directory; register the scope, named authorized roles and exact planned commands before execution. After each stage append command, principal, UTC timestamps, exit status, artifact hash and observed state. Preserve STARTED/FAILED/ABORTED as such until actual evidence exists. Seal sensitive receipts in the appropriate access-controlled custody; publish only redacted references. Export checkpoints, verify durable readback and recover them from a second process before considering continuity established. Never edit the original receipts or convert UNOBSERVED fields into defaults.
