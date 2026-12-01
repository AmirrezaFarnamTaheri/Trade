> Historical investigation at a5e4086. See REPORT.md for current disposition after concurrent commits; R02 and the R03 fee-basis defect were repaired. Historical evidence is preserved here.

# Security, protected executor, and API due-diligence evidence

Assessment date: 2026-11-26. Source baseline supplied by parent: `a5e408686555f423191f5753e5dd8164604aa945` plus existing working-tree changes. Assessment only: no service installation/start, credential access, order submission, remote mutation, or application-source modification. This report distinguishes source review, local reproduction, historical documentation, and installed-host unknowns.

## Conclusion

The protected executor has a materially stronger authority model than a typical trading script: research, operator intent, elevated arming, native account evidence, durable reservations, and venue effects are separate boundaries. It should remain a separately qualified subsystem. The source does not establish permission, reliable cancellation, protective liquidation, profitability, or installed-host readiness. No demonstrated authentication bypass or funded-authority escalation was found in the reviewed paths. This is a bounded review conclusion, not proof that none exists.

One current, independently reproduced API reliability defect is actionable now: a read of the offline-review journal can block the shared asyncio event loop for the SQLite busy timeout. The larger strategic gaps are qualification automation, recovery outside the host, and reducing the audit cost of the large recovery module.

## Asset and dependency inventory

| Asset | Purpose and dependencies | Criticality / observed maturity | Risks and opportunities |
|---|---|---|---|
| `executor/exec-core` | Pure authority, arming, exact arithmetic, order lifecycle, reservation/availability rules; serde and sha2 | Critical; explicit state machines and extensive test files | Keep pure and deterministic; make policy/state invariants the cross-language contract |
| `executor/exec-ipc` | Bounded binary STOP, credential, arm, submit, account, installation-ceiling, and operator-review codecs; serde | Critical; versioned canonical frames and golden fixtures | Every new protocol must preserve identity binding and independently reject noncanonical frames |
| `executor/exec-store` | Exclusive-writer SQLite event ledger, exact-byte hash chain, checkpoints, audit, backup; rusqlite bundled SQLite, fs2, sha2 | Critical; durable implementation with dedicated corruption/scale tests | Local integrity is not off-host tamper evidence or disaster recovery; qualify restore separately |
| `executor/exec-svc` | Windows SCM host; privileged, operate and independent STOP pipes; DPAPI vault; native observations/admission/send/settlement | Critical; substantial source and tests, latest send path unpublished/unqualified according to current documentation | Windows identity, ACLs, DPAPI, WinHTTP, clock, vault and SQLite form the trusted computing base; preserve independent STOP |
| `executor/exec-kernel-py` | Optional exact-money kernel extension for research; exec-core and PyO3 | High; independent maturin workspace | Main executor deliberately does not link Python; maintain separate build/ABI evidence |
| `contracts/v1`, `contracts/v2`, `contracts/arm-policy` | Wire descriptions, exact-money and review fixtures, policy examples | High; explicit shared contracts | Digest/fixture parity proves contract agreement, not venue correctness |
| `gym-core/src/gym/api` | aiohttp loopback UI API, research dispatch, diagnostics, offline/native review relay | High; explicit token and host checks; 1 MiB global request cap plus smaller route caps | Synchronous journal work remains in one async read path; private routes should remain default-deny |
| Native helper binaries | `gym-arm`, `gym-submit`, `gym-review`, `gym-ceiling`, provisioning/account-read, STOP/hardstop/chaos | Critical where elevated; interactive and authenticated boundaries implemented | Qualification must enumerate exact installed binary hashes, role, logon, runtime, and allowed operations |
| Credential material | Service-owned DPAPI ciphertext, generation metadata, key held briefly in zeroed native buffers | Critical; protected ACL and service identity checks in source | No actual key inspected; actual trade/no-withdraw permission remains an attestation/venue qualification concern |
| Owner approval evidence | Hash-bound `arm-policy.json`, adjacent `arm-evidence.json`, referenced prospective artifact | Critical; file leases, hashes, generation/runtime/checkpoint/expiry checks | Owner attestation cannot independently prove venue permission, research validity, or installed-host qualification |
| `OfflineReviewJournal` | Immutable local previews and hash-chained offline decisions; SQLite | Medium; strong reconstruction and integrity checks | Repeated complete scans and an immediate transaction on opening make GET expensive and blocking |

Inventory procedure enumerated all 111 executor files and 19 contract files, then reviewed the package manifests, API route modules, protocol validation, native admission/send/settlement, custody/transport/identity interfaces, ledger implementation and security-status/runbook material. The 2,604-line recovery module was mapped by public transitions and event families and inspected at critical interfaces; this was not a claim of line-by-line verification of every branch. Test files were inventoried and selected assertions/contracts examined. Parent ran the full Cargo suite centrally; this agent did not duplicate it.

## Critical workflows and failure behavior

### Browser and research boundary

`server.make_app` installs `guard(token)` and a 1 MiB request cap (`gym-core/src/gym/api/server.py:520`). The middleware checks loopback Host, makes only a fixed set of reads public, and requires a constant-time-compared token for every other `/api/` operation (`gym-core/src/gym/api/__init__.py:23`, `:42`, `:49`). Token rotation invalidates the prior token. The token is deliberately omitted from HTML and delivered by URL fragment (`server.py:81`). CSP disallows external scripts/objects/framing and API responses are noncached (`api/__init__.py:12`, `:81`).

The native review relay additionally requires an exact same-origin POST, limits request bytes, validates the versioned review codec, serializes work and waits for durable completion across client cancellation (`api/operator_reviews.py:24`, `:43`, `:48`, `:55`). The relay cannot encode arming or submission. Uncertain completion explicitly says the operation may have committed and forbids automatic retry (`:56`). Research actions share the service dispatch, restrict raw-archive path selection to CLI, separate inspection from serialized mutation, and bound result delivery (`api/research.py:35`, `:37`, `:39`, `:61`). The input token is a local-session capability, not a multiuser authorization/tenant system; exposing this server beyond its designed loopback deployment requires a new security design.

### Native approval to effect

1. Versioned operator tickets validate identity names, nonzero epochs/digests, decimal scale bounds and cash-envelope arithmetic (`executor/exec-ipc/src/review.rs:43`). Canonical decode re-encodes and compares exact bytes (`:172`).
2. The durable journal records approval/preparation and consumes identities; the reviewed immutable ticket is the only native order description (`exec-svc/src/native_admission.rs:83`).
3. Submit checks service identity, selected operator user/logon, runtime, arm revision and startup mode (`exec-svc/src/vault_submit.rs:26`, `:35`, `:85`). Owner evidence binds policy, credential generation, runtime and prospective date and is held under file leases (`exec-svc/src/owner_evidence.rs:118`).
4. Admission requires native fees, market freshness, a consistent balance context, inventory from own fills, existing holds, installation capital ceiling and a policy lease. It computes exact cash and fee amounts and persists the reservation before returning an admitted order (`native_admission.rs:91`, `:129`, `:170`, `:189`, `:209`, `:247`).
5. The effect path writes `BeginSend` durably before transport; immediately before WinHTTP can send bytes it checks the lease again (`native_effect.rs:35`, `service_account.rs:184`). HTTPS uses a fixed origin, disables redirects, cookies and automatic authentication, and bounds transport/body handling (`service_account.rs:139`, `:150`, `:163`, `:170`, `:217`).
6. Proven before-send failure consumes/abandons the identity and releases the hold; uncertain or post-first-byte failure retains the hold (`native_effect.rs:41`). Acknowledgement is not settlement. Each send attempt invalidates earlier balance evidence and disarms (`vault_submit.rs:60`, `:165`).
7. Settlement checks exact ticket identity, full cumulative fills, fee currency, price/debit/proceeds envelopes, fresh evidence and later unlocked balance pairs before atomic release (`native_settlement.rs:33`, `:104`, `:191`). Restart/unknown outcome must never cause a blind retry.

### Custody, STOP and recovery

The vault validates protected ownership/DACLs, uses service identity for DPAPI, forbids impersonated-client DPAPI, and clears secret buffers on drop (`credential_vault.rs:21`, `:65`, `:179`, `:197`). STOP uses a separately served named pipe with explicit SDDL, client logon verification and deadlines (`windows_pipe.rs:39`, `:107`, `:149`, `:170`). Privileged failure stops the host; fresh startup is disarmed (`exec-svc/src/lib.rs:134`).

The SQLite ledger takes an exclusive writer lock, requires WAL plus synchronous FULL, verifies the chain, and enforces append-only triggers (`exec-store/src/lib.rs:272`, `:289`, `:312`, `:336`; `exec-store/schema.sql`). These safeguards limit accidental mutation and detect inconsistent retained history. They do not prove resilience to an administrator able to replace the complete local history, and they do not make a backup on the same disk an independent recovery copy.

## Findings and opportunities

### API-01 — Offline-review GET blocks the entire asyncio loop under ordinary database contention

**Description:** The async GET handler opens and scans the journal directly on the event-loop thread. Journal construction starts `BEGIN IMMEDIATE` and allows a five-second busy wait. A concurrent writer therefore delays unrelated requests and collector coroutine scheduling. Every successful GET also performs complete integrity/canonical scans three times (constructor, `tickets`, `review_events`) and returns unbounded lists, including a per-ticket status query.

**Evidence:** `gym-core/src/gym/api/offline_reviews.py:22`; `gym-core/src/gym/services/offline_review_journal.py:86`, `:92`, `:103`, `:123`, `:203`, `:214`. Isolated reproduction in `tmp/dd-offline-api-repro.py` created an empty temporary journal, held a second SQLite `BEGIN IMMEDIATE`, then called the actual installed route. Result in `tmp/dd-offline-api-repro.json`: HTTP 503 after **5.503 s**, with an unrelated **50 ms** asyncio heartbeat delayed **5.502 s**. No production data or remote calls were involved.

**Root cause:** A correctness-oriented journal constructor is reused as a synchronous read service inside an async handler; connection initialization/migration, full verification, projection and transport are coupled.

**Impact:** Technical/operational/reliability: shared-loop stall and delayed health/market processing; scalability: repeated O(history) scans plus per-ticket queries and unbounded response size; business: confusing apparent outage when reviewing an offline queue. Security impact is availability within the authenticated local session, not a demonstrated external or funded-authority bypass.

**Category / priority:** Incremental improvement; medium severity; high confidence; effort S–M; high ROI.

**Recommendation:** Move the complete connection/transaction/read/serialization lifecycle to a worker thread, then introduce a readonly snapshot/projection path, bounded cursor pagination and a single verification per consistent snapshot. Keep integrity verification; avoid weakening it merely to improve latency. A later checkpoint/verified projection design can bound work as history grows.

**Validation:** Retain the contention reproduction as a meaningful regression: unrelated heartbeat and `/api/health` remain responsive while the review read waits/fails. Add large-history pagination/latency checks and corruption tests proving no false clean projection is served.

### SEC-OPP-01 — Build a reproducible release qualification bundle for the privileged boundary

**Description/evidence:** Current native-order documentation explicitly labels the send path locally tested source and installed-host unqualified (`executor/docs/native-order-lifecycle.md:3`). Security status distinguishes current source from older installed evidence and leaves actual permissions, account behavior and isolated restore open (`executor/docs/service-security-status.md:13`, `:95`, `:99`). A rules hash is carried and nonzero-validated (`exec-ipc/src/review.rs:63`); native admission validates cash/freshness but is not an independent venue catalogue certification (`native-order-lifecycle.md:26`). This is a qualification gap, not a defect for the declared paper-only product.

**Root cause:** A sophisticated set of source safeguards and historical host drills has outgrown a unified, exact-build operational acceptance process.

**Impact:** Technical/governance: risk of treating compatible unit tests or an older installation as proof for a new binary; operations/security: identity, ACL, publication and actual venue contracts may drift; business: unreliable readiness estimates. The present disarmed posture substantially contains funded risk.

**Category/value/confidence/effort/ROI:** High-leverage improvement; high strategic value before any authority expansion; high confidence; M–L; high ROI.

**Recommendation:** Produce a signed or protected release manifest binding source revision, Cargo.lock, compiler, hashes of every helper/service, fixture version, policy hash, host identity/logon, ACL probe results, actual venue contract version and restore result. Gate promotion on exact-manifest evidence; keep owner attestation distinct from machine-verified conditions. Include precision/lot rules and rejection semantics before calling a method venue-qualified.

**Validation:** A different binary, operator logon, key generation, rule version, or stale evidence must invalidate qualification. A clean-room Windows VM drill must exercise denial paths, restart, uncertain-send holds, corruption, STOP responsiveness and restore without real capital; subsequent bounded account-specific validation needs separate authorization and gates. No live probe performed here.

### REL-OPP-02 — Extend backup evidence beyond same-host recovery

**Evidence:** `executor/docs/native-order-lifecycle.md:48` explicitly states the pre-arm local verified custody backup has no schedule/off-machine copy and does not require a second-host restore; `executor/docs/service-security-status.md:99` leaves isolated restore open. The implementation exposes backup and chain verification (`exec-store/src/lib.rs:544`, `:562`) and owner evidence binds a local artifact (`owner_evidence.rs:151`).

**Root cause:** Current implementation verifies a local recovery artifact, while host-loss recovery and ongoing operations are separate unfinished capabilities.

**Impact:** Reliability/operations/business: a host/disk loss can remove both authoritative ledger and local backup; machine-bound DPAPI recovery needs deliberate reprovisioning. Security/governance: history lacks an independently retained anchor if the whole host is compromised. No present backup failure is claimed.

**Category/value/confidence/effort/ROI:** High-leverage improvement; high strategic value; high confidence; M; high ROI before funded operation.

**Recommendation:** Define RPO/RTO by journal class; export encrypted, immutable, independently retained backups and ledger anchors; automate restore validation on an isolated Windows host; explicitly recover disarmed and reprovision credentials without plaintext export. Preserve evidence that each restored history matches its external anchor.

**Validation:** Remove access to the original host in a drill, restore the exact chain and reservations, demonstrate disarmed startup and absent spend authority, and measure RPO/RTO. Current source tests and local backup hashes cannot substitute for that drill.

### ARCH-OPP-03 — Separate durable event codecs, replay and projections while preserving the kernel

**Evidence:** `executor/exec-svc/src/offline_recovery.rs` is 2,604 lines and owns credential metadata, installation ceilings, reviews, reservations, account observations, checkpoint pages/audit, replay, and event append APIs. Event families are declared at lines 20–41; transition APIs run from lines 2203–2597. In contrast, exact arithmetic, IPC and transport already have clear package boundaries.

**Root cause:** Multiple safety features accumulated around one recovery authority object to preserve atomic state transitions. That choice has real correctness benefits but increases the amount a reviewer must hold in mind.

**Impact:** Engineering/governance: slow review and higher change-interaction risk; operations/reliability: migration and replay regressions are hard to diagnose; scalability: checkpoint and identity-retention policies need independent capacity evidence. No correctness failure is inferred from file size alone.

**Category/value/confidence/effort/ROI:** High-leverage improvement; medium strategic value; high confidence in structure, medium in projected benefit; M–L; medium/high ROI.

**Recommendation:** Extract versioned pure event codecs and replay reducers into internal modules, retain one transaction coordinator, and expose read projections through narrow interfaces. Avoid a distributed-services rewrite: the single-host protected authority and SQLite transaction are valuable simplifications. Preserve exact stored bytes and fixture compatibility.

**Validation:** Replay old fixture journals byte-for-byte, fuzz codecs/reducers, compare every projection before/after refactoring, and run corruption, checkpoint, uncertain-send and reservation tests. A refactor is accepted only if historical evidence and fail-closed behavior remain identical.

## Boundaries, rejected findings, and unknowns

- Missing cancellation/protective exit is an explicitly declared capability ceiling (`native-order-lifecycle.md:74`, `:88`), not a hidden defect. It is a mandatory future product/readiness gate and a reason not to market autonomous funded trading.
- Owner permission/prospective fields are explicitly attestations, not venue-issued permission or profitability proof (`native-order-lifecycle.md:44`). Hash binding proves the reviewed bytes, not the truth of a claim.
- Public market/paper reads are a deliberate allowlist. No evidence supports calling them a private-account disclosure; account and operator operations are not in that list.
- Hash chains and immutable triggers are valuable tamper evidence within the defined custody model; they are not cryptographic authentication against a fully privileged host attacker. No such attacker was simulated.
- Unknowns: current installed binary hashes/SCM ACLs and account/logon binding, actual key permission and native venue responses, remote/hosted CI freshness, restore behavior outside the original host, operating-system clock behavior under failure, and actual large-ledger capacity on the target hardware. None were promoted from historical documentation into current verification.
- This assessment inventories secret **categories and custody paths**, never secret values. No durable memory was written.

## Suggested ownership and ordering

1. API/backend owner: fix API-01 and add contention/large-history regression evidence.
2. Security/platform owner: assemble exact-build qualification manifest and reproducible Windows drills; retain disarmed default.
3. Operations owner: independently retained backups/anchors and measured isolated restore.
4. Executor maintainer: extract event/replay modules only after compatibility evidence is captured.

The first item improves the current research product immediately. The others increase the credibility and safety of any future operational expansion; they do not themselves create trading edge or authorize capital.
