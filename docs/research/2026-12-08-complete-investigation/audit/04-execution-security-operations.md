# Execution, security, operations and verification

Status: available source and CI review completed; installed-host and live-account qualification remain UNVERIFIED. Pinned commit 3459570ee606ccaf9a794bd7588503891012242f. Review date 2026-12-08, Asia/Tehran. Earlier checkpoints are retained below as a record of how conclusions were established; the final checkpoint supersedes their pending items.

## Environment and constraints

Linux x86_64; Python 3.12.16; uv present; rustc and cargo absent. No Windows host access, installation evidence, account credentials or permission for live actions. Source is a clean git clone. Reports, environments and probe outputs are outside the source tree. No tracked modifications authorized.

## Initial independently observed evidence

- Root README and executor README explicitly describe observation/paper operation and DISARMED / NOT CERTIFIED execution with zero funded-loss budget. These are source claims, not installed-host observations.
- README is dated 2026-11-25 while audited commit is 2026-12-02 and contains substantial later changes; exact drift needs verification.
- GitHub push Validate run 46877534731 at pinned SHA concluded success. Its 11 applicable jobs succeeded; scheduled-only extended mutation was skipped. Includes Linux+Windows Rust, Python, Windows+Chrome browser, critical mutation, dependency audit, SBOM, Windows SCM access-control and Linux-to-Windows synthetic restore.
- Later scheduled Validate run 47811604209 (2026-12-07) concluded failure at same SHA. Diagnosing failed job; do not describe current CI as all green.
- One open issue was returned, #13: B1 release acceptance for credential isolation, active STOP and real Wallex manual lifecycle.
- master branch returned protected=true; branch-protection specifics not yet inspected. Sixteen branches returned; releases/tags discovery pending.

## Commands

- git clone --filter=blob:none --single-branch --branch master: succeeded.
- git status --short: clean.
- git rev-parse HEAD: exact audited SHA.
- UV_PROJECT_ENVIRONMENT=<audit>/.venv uv sync --locked --group dev --group research --group verification: in progress.
- cargo/rustc: not installed; Rust verification will be attributed to exact-SHA CI unless a safe local toolchain is available.

## Checkpoint 2 — verified CI, local guard behavior and source authority boundary

### O01 — current scheduled CI has unresolved failures (P2, verified; not evidence of leaked keys)

Scheduled Validate run [47811604209](https://github.com/AmirrezaFarnamTaheri/Trade/actions/runs/47811604209) at this exact SHA failed on 2026-12-07. Job 146603146568 gitleaks reported three findings: two occurrences of the same `sealed_key_sha256` digest in historical receipt commits, and a prose reference to a signed/anchored receipt. Inspecting the actual fields/line confirms apparent false positives, not plaintext API credentials. Narrow reviewed fingerprint suppressions are appropriate; broad exclusion of evidence/history is not. The dependency-audit steps in that job are skipped after the scan fails, so current security dependencies were not freshly audited by that run. Preserve secret scanning and isolate failure reporting so one known false positive does not obscure dependency status.

Job 146603146716 completed the extended weekly mutation cohort after 5h38m with **3,482 mutants: 2,057 killed, 1,421 survived, 4 timed out**, exit 6. These are tool outcomes, not 1,421 confirmed behavioral defects: equivalent mutations and the explicitly selected test runner need triage. The smaller critical-cohort gate passed. Both facts must appear together. The weekly workflow intentionally preserves failing evidence; fix meaningful survivors or maintain a documented equivalent-mutant disposition without lowering money/statistics acceptance. Relevant source: `.github/workflows/validate.yml:210-252` (verify line numbers in final). Parsed remote receipts are in `ci-evidence.json`.

### Local verification checkpoint

Locked dependency sync succeeded outside source using Python 3.11.18 and all dev/research/verification groups. Ruff passed; complexity ratchet reported zero functions above 20 and zero problems.

Initial complete pytest run: **2,462 passed, 89 failed, 11 errors, 28 skipped, 35 subtests passed**, 207.03 seconds. XML inspection attributes 99 cases directly to the production `DiskLow` guard and one subprocess wrapper to the same guard. `/tmp` is a 4.9GB filesystem, smaller than the 5GiB safety floor. This is an environmental limitation and a successful refusal behavior, not 100 confirmed implementation defects. A second full run is in progress with real temp files on the 18GB-free workspace volume, preserving the guard unmodified. Raw logs and JUnit results for both attempts are preserved.

### E01 — funded execution remains BLOCKED; new lifecycle contracts do not implement cancellation transport (P1 advancement blocker, verified source reachability)

The native effect path is `vault_submit.rs` -> `native_admission.rs` -> `native_effect.rs` -> `service_account.rs`. It durably reserves and records intent before transport, checks a short-lived gate/policy lease immediately before bytes, retains holds for ambiguous post-send results, and disarms after one submit attempt. `service_account.rs` selects only GET or POST and uses fixed `api.wallex.ir`; no native DELETE or protective-close path is present. `exec-core/spot_lifecycle.rs` evaluates cancellation policy and `stop_modes.rs` models seven STOP progress stages, but repository references place these in core tests, not the native service transport. The README's cancellation absence is therefore still accurate; the new Desk lifecycle text must not be interpreted as runtime integration.

`owner_evidence.rs` binds policy hash, credential generation, runtime epoch, expiry and artifact hash, and refuses pre-2027-02-08 timestamps. `vault_arm.rs` begins with explicit missing blockers; native measured balances, market data, risk/reconciliation, owner review and backup evidence are required to clear them. Calendar eligibility or an owner-supplied artifact is not independent proof of economic edge. Installed build, actual account permissions, venue behavior, principal isolation and emergency lifecycle qualification remain UNVERIFIED here. The open release issue #13 explicitly requires actual-host and real manually initiated lifecycle evidence. No funded operation was attempted.

### Confirmed strengths to preserve

- Rust ledger (`exec-store/src/lib.rs`) acquires a process-lifetime exclusive writer lock; demands WAL and FULL synchronous commits; validates schema and append-only trigger presence; checks contiguous sequences, exact stored-byte hashes and head consistency before append; preserves ambiguity in financial journal contracts. Hash chains detect corruption against a trusted head; they do not prove source truth or defeat an attacker who can rewrite the entire chain and its anchor.
- Dedicated STOP listener (`exec-svc/src/windows_pipe.rs`) obtains OS client user/logon identities through impersonation, reverts before action/await, aborts on failed reversion, bounds frames/time/concurrency and runs independently of the money loop. This is much stronger than a UI-only stop button. Tests/CI support these contracts; installed-host effectiveness is a separate gate.
- Fixed-origin WinHTTP disables redirects, cookies, ambient authentication and retries, enforces TLS1.2/1.3 and revocation, bounds response sizes/time and rejects credential echo (`service_account.rs`).
- API `guard` enforces loopback Host, Origin and Fetch-Site checks, constant-time per-run token comparison, rotation rate limit and restrictive CSP/no-store headers; tests enumerate public routes. Local-user compromise remains within the documented user-scope trust model.

### S01 — incident scrubber leaves common credential field names intact (P2, verified; no actual leak observed)

`gym-core/src/gym/services/trading/desk_projections.py:23-90` promises to redact credentials/secrets from any incident export but accepts arbitrary dictionaries and uses a small exact-key denylist. A synthetic probe preserved `client_secret`, `access_token`, and `headers.X-API-Key`, while correctly redacting `api_key`. Generic free-text and unknown credential formats cannot be safely covered by this regex. The authenticated endpoint returns the supplied payload to the same caller; the current UI submits only a static safe note. Thus no credential theft, external transmission or actual user-secret leak was demonstrated. The risk is reliance on a misleading scrubbed-export contract by future/alternate callers.

Use a versioned allowlisted incident schema that never receives secret-bearing fields, normalize known header/field variants and test nested containers; label supplemental free text as user-reviewed. Include synthetic regression fixtures. Preserve authenticated access and do not send any bundle externally as part of this audit.

### Evidence availability

Complete tracked inventory: **1,651 files, 53,806,672 bytes, 689,327 physical text lines** (generated datasets dominate; not code LOC). All 1,016 Python/JSON/TOML files parse successfully. Inventory differentiates binary, historical, source, tests, contracts and scripts; manual review is recorded separately.

`evidence/INDEX.json` lists 12 local host receipt paths; zero are present under `.pi` in this clean checkout. `scripts/evidence_index.py --verify` reports those mismatches because the underlying private host receipts are unavailable, not because tampering is established. Separately, quant reviewer verified 22/22 public replay manifest hashes. Final claims must distinguish hash verification, reproducibility and authentic source provenance.

## Final verification checkpoint

The second full Python run completed successfully without changing the source or relaxing the disk safety guard: **2,562 passed, 28 skipped, 3 warnings, 35 passing subtests**, in 164.13 seconds. The 28 skips are explicit: 18 need the separately compiled Rust Python kernel; 5 are Windows DPAPI; 2 require Windows scheduled-task tools; 2 require Windows PowerShell publication self-checks; 1 requires Windows Job Objects. Warnings are aiohttp's deprecated floating `receive_timeout` argument. They do not account for any test failure.

The pinned scheduled CI independently reports 2,562 Python passes and 28 skips; its Rust-kernel job reports 2,569 passes and 13 skips. Linux and Windows Rust, Chrome/Edge synthetic browser smoke, critical mutation, Windows service-isolation tests and synthetic cross-host restore succeeded. Their results are **remote exact-commit CI evidence**, not freshly executed Rust/Windows/browser checks in this Linux audit workspace. The critical mutation cohort completed 49 fingerprinted mutants. Domain line coverage in the fetched CI log is 93.25%; package coverage is 88% rounded. These are execution coverage measures, not correctness certificates. Current scheduled CI remains failed for O01.

The extended-mutation artifact was downloaded through the GitHub connector, its advertised SHA-256 independently verified (`c92885519b452b3ade287ff4032854ec0ab54b8c18196e5ca658d41e074d3f19`), and its SQLite cache read without modifying source. Cache statuses agree with 2,057 killed, 1,421 survived, four timed out. Surviving mutations occur in margin (287), performance (356), portfolio policy (339) and simulation (439). The mutation runner deliberately selects a subset of tests, so survivors require semantic triage and a justified runner scope. No mutated source was applied during this audit.

The architecture reviewer attempted the real browser smoke with a synthetic store and an isolated script. The Chromium launcher is installed but its actual binary is missing; a bounded Playwright browser download then failed at the CDN. A Node DOM-contract probe is recorded as such, never as visual, screen-reader or real-browser validation. Local Rust compilation was unavailable because cargo/rustc are absent. These environmental limits are not project defects.

Root independently repeated the numerical probes in `root-reproduce.py`. Results in `root-reproductions/` reproduce the checkpoint accounting error, stale G1 and weak Candidate-B decision, omitted forward fees, mutable historical marks, incomplete bar flags, incomplete cohort identity, Treasury missing-mark behavior and digest-closure omissions. The same repeats support the GRU numerical gradients, exact risk-corner check, replay manifest hashes and small convex-oracle comparisons. The base qualification/DSR/Treasury/allocator probes were independently rerun into `root-quant-reproduction.json`. No live account or external venue was involved.

Repository discovery confirms master is marked protected, but exact branch-protection rules were not retrieved. Sixteen branches, two local tags (`pre-cleanup`, `v0.2.0`) and no GitHub releases were observed. A protected flag alone is not proof of required independent reviews or signed deployments. The audited head includes the Nov 28 and Dec 2 due-diligence repair series; fixes must be judged by present behavior, not by their commit messages.

## Threat model and trust boundaries

| Threat / failure | Observed protection | Remaining exposure or qualification need | Audit disposition |
| --- | --- | --- | --- |
| Remote webpage invokes the local API | Loopback Host/Origin/Fetch-Site checks, per-run token, restrictive headers, negative tests | Real installed browser configuration and same-user compromise are different assumptions | Strong source/test boundary; preserve |
| Browser/research process asks to spend | Research paths return no funded authority; elevated Rust review/admission separation | Exact installed binaries, Windows principal and ACL behavior need real host receipts | BLOCKED for funded advancement |
| Venue request times out after bytes may have left | Durable intent and reservation precede send; ambiguous outcome retains holds; no automatic retry | Exchange reconciliation and late fills under actual venue behavior not independently exercised here | Strong modeled contract, operationally unverified |
| Money loop hangs during STOP | Dedicated bounded listener, OS-issued user/logon identity, independent STOP handling | Real service under hung-loop load must meet its latency acceptance; open issue #13 | Source and CI support, host gate remains open |
| STOP is mistaken for flattening | Submit gating and explicit lifecycle states | Native cancel/protective-exit transport is absent; STOP cannot be called a complete liquidation facility | E01 advancement blocker |
| Database partially writes/crashes | WAL, FULL synchronization, process lock, transaction atomicity, sequence/hash replay | Power-loss/cross-device/operator restore effectiveness needs representative retained receipts | Supported primitive; no universal durability claim |
| An attacker rewrites all evidence and its head | Hash chains and external-anchor designs detect some corruption | A hash is not source authenticity; trustworthy independent custody/anchor and host isolation still matter | Trust boundary, not a proven exploit |
| A historical data revision changes prospective results | Strong bitemporal/canonical paths exist | Champion fallback does not bind historical mark vintage | Confirmed Q07 |
| Export is assumed safe for sharing | Authenticated local endpoint, limited redaction, current static UI payload | Arbitrary caller fields evade denylist; no actual secret leak observed | Confirmed S01 contract weakness |
| Secret-scanner false positive blocks dependency visibility | History scan runs; old push passed | Current scheduled pip/cargo audits skipped after scan failure | O01 reporting/verification gap |
| Restore silently expands authority | Explicit source/host distinctions, default disarmed, synthetic restore CI | Actual off-machine backup, key escrow, service identity and restore drill not available | Missing operational evidence, no automatic policy change |

The attacker model does not assert resistance to an administrator controlling the Windows host, the signing/owner keys, all evidence storage and its external anchors. The current documented user-scope DPAPI model also does not isolate a secret from every process already running as that same user. A separate service principal, installation ACLs and actual credential-read permissions must be demonstrated at the installed boundary; source design alone does not establish them.

## Backup, recovery and operational evidence

`gym-core/src/gym/services/encrypted_backup.py` was inspected through its encryption/snapshot and header-validation paths. It uses scrypt-derived AES-256-GCM, SQLite's backup API, integrity/hash checks, bounded KDF settings, authenticated payloads and non-overwriting publication. `research_backup.py` includes database snapshots, archives and manifests, excludes credential/process-lock artifacts and checks filesystem/path assumptions. Encryption protects the backed-up bytes; it does not prove that the correct data was captured, a key can be recovered, every cross-store state is consistent, or the real owner can restore within a measured RTO/RPO.

`services/alerts.py` uses bounded HTTPS webhook behavior without redirects, a Windows notification mechanism without interpolating free-form shell fragments, and escalation memory keyed to successful delivery. Actual notification delivery, unattended scheduled-task continuity, disk growth, source outages and owner response time were not observed in this session. Keep these operational states UNKNOWN until measured receipts exist.

The checkpoint protocol itself discloses a previous off-machine-backup cancellation exception. This audit does not enable backups or alter that owner policy. Before any funded-host proposal, resolve the policy explicitly and produce a full isolated restore receipt with source/build/database hashes, journal head, credential-exclusion check and default-disarmed state. The minimum read-only observatory still benefits from recovery and operator continuity; that value does not depend on profitable trading.

## Resolution detail for root findings

| ID | Expected vs actual | Root cause / downstream impact | Resolution and alternative | Effort / dependency / acceptance / residual |
| --- | --- | --- | --- | --- |
| E01 | A proposed funded lifecycle needs submission, ambiguity handling, cancellation, reconciliation and recovery evidence. Current source provides restricted submit/STOP contracts but lacks native cancellation transport and installed-host qualification. | Policy contracts and source tests have progressed farther than native lifecycle integration and actual-host evidence. Affected: service admission, stop/cancel claims, release acceptance. | Keep funded state blocked. Design/verify a complete native lifecycle only after economic and governance gates; alternatively remain a research-only product indefinitely. | Large and uncertain, dependent on independent venue/Windows qualification and separate authorization. Done only with exact-build/principal/STOP/ambiguous-order/late-fill/settlement/restore receipts. Residual exchange/network/host risks remain. |
| O01 | Current scheduled verification should expose both security dependency status and a triaged mutation outcome. Actual scan failures skip dependencies and 1,421 survivors remain without audit triage here. | Coupled CI steps plus a broad mutation cohort whose survivors are not dispositioned. Affected: assurance reporting and regression confidence. | Review and narrowly allowlist confirmed false-positive fingerprints; run audits as independently reported steps; triage semantic mutants and strengthen meaningful oracles. Alternative separate jobs preserve failure visibility. | Small CI fix, medium-to-large semantic triage. Acceptance: exact-SHA completed scans and categorized non-equivalent survivors killed without lowering financial gates. Residual undetected defects remain even at 100% measured mutation score. |
| S01 | A scrubbed-export contract should not retain common secret field classes. Actual arbitrary nested input preserves client_secret/access_token/X-API-Key. | Small denylist/regex applied to arbitrary schema. Affected: incident-export consumers; current UI only sends a static note. | Versioned allowlisted schema, normalized keys and synthetic nested fixtures; alternative remove arbitrary payload export and export server-owned non-secret fields only. | Small, dependent on intended export schema. Acceptance: unknown fields rejected/omitted, relevant synthetic cases redacted, no unsupported guarantee for free text. Residual human-supplied free-text risk disclosed. |

## Final scope limit

### E02 — Future-dated fencing anchor can satisfy the helper's freshness check

**Classification:** Confirmed source-level freshness-contract defect; **P2**; confidence verified in source, **native Rust execution UNVERIFIED**. `executor/exec-core/src/fencing.rs:49–82` returns `Fresh` after checking signature, epoch/head and only whether `now_ms.saturating_sub(signed_at_ms) > max_anchor_age_ms`. Both clocks are signed `i64`; saturating subtraction does not clamp ordinary negative ages to zero. With `now=1,000,000`, `signed_at=2,000,000`, `max_age=10,000`, age is −1,000,000 and the stale predicate is false. A correctly authenticated future-dated anchor with matching head/epoch therefore reaches `Fresh`. A legitimate signer clock error or verifier clock regression suffices; no signature forgery is assumed.

Root and quant independently inspected this control flow. References found are the definition/export and `exec-core/tests/spot_lifecycle_c01_c15.rs`; the protected service does not call it. `exec-store::verify_anchor` is a different mechanism and must not be conflated. No actual anti-rollback bypass of the native service was shown. The supplied `root-security-probes.py` records a mathematical trace and explicitly labels it **not executed Rust**.

Require a nonnegative age limit, reject future timestamps beyond an explicit permitted skew and test future clocks, rollback, exact boundary and overflow. A monotonic external freshness protocol is an alternative if wall-clock availability is inappropriate. Use a standard reviewed MAC/signature construction before operational integration; the current suffix-key SHA-256 helper is not a standard HMAC despite its field name. No cryptographic forgery is demonstrated or inferred from that observation. Effort is small for validation, larger for production freshness/anchor custody; residual trusted-clock and external-anchor availability assumptions must be explicit.

This is an independent source-and-evidence audit, not a penetration-test certificate, legal opinion, proof of profitable trading or installed-host release authorization. No actual credential compromise, funded loss, unauthorized order or native custody bypass was demonstrated. Missing receipts remain missing evidence; successful synthetic tests remain synthetic. Those distinctions are part of the result, not a reason to grant advancement.
