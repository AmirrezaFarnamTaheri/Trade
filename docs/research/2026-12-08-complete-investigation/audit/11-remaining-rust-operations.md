# Remaining Rust and operational boundaries

## Status and scope

- Status: COMPLETE — bounded source audit; checkpoints 0–5 retained below. Finalized 2026-12-08 UTC.
- Reviewer: outside_in; date 2026-12-08 UTC.
- Audited repository: `/workspace/scratch/d0ff2123179f/Trade`, commit `3459570ee606ccaf9a794bd7588503891012242f`; rechecked at finalization.
- Parent assigned remaining mechanically reviewed Rust executor/core/IPC/kernel/service binaries and deployment/operational scripts. Root already covered principal native effect/admission/transport/STOP/fencing paths.
- No source modifications, live calls, production setup, actual account access, deployment or external publication. Rust and PowerShell toolchains are unavailable. Source inspection, the executed independent binding model, and root-verified exact-commit CI are explicitly distinguished.
- Frozen `01-outside-in.md` and finalized `05-*` artifacts remain unchanged.

## Final assessment

This bounded extension records **38 file-level source reviews: 34 complete reads and 4 targeted reads**, with exact ranges and actual consumers in `11-coverage.csv`. It adds **one P2 potential risk, RO-01**, concerning separate mutable-path manifest reads during an explicitly elevated Windows update. Source locations and a safe synthetic A/B model establish the missing byte binding. Actual Windows interleaving and installed-host exploitability remain unverified; writable or changing staging input is a necessary precondition.

The inspected money, receipt and IPC consumers provide substantial positive evidence: exact integer money parsing, checked operations, canonical bounded frames, context-bound replies, conservative two-receipt availability, retained ambiguous order holds, independently supervised STOP startup, and fail-closed advisory admission. These are source properties with separate existing CI evidence. They are not a certification of a private installed host, a profitable strategy, or capital authority. No additional funded bypass was established in this batch.

Two contained margin-model boundary concerns are recorded below as integration follow-ups, with the hard disabled authority flag and test-only references stated. They are not promoted to significant runtime findings. Root's prior native transport, STOP, admission, custody and fencing review remains the primary record for those boundaries; this report does not replace or inflate that coverage.

The full normalized finding is in `11-findings.json`; the binding model and captured result are in `11-manifest-binding-model.py` and `11-manifest-binding-model-results.json`.

## Evidence discipline

Inventory is not semantic inspection. Coverage entries distinguish full reads, bounded targeted reads, and dependency/reference tracing. Absence of static references is not proof of dead code. Any new significant finding will include its actual consumer and scope, exact source location, expected/actual behavior, mitigations and a falsification test. A speculative attack is not a confirmed defect.

## Work plan

1. Read inventory and prior reviewer coverage to identify genuinely remaining boundaries.
2. Inspect complete small Rust modules and targeted larger paths for authority, money, parsing, reconciliation and recovery.
3. Inspect relevant operational scripts without executing setup or production operations.
4. Save findings and negative/positive evidence after each major batch.
5. Publish final coverage CSV and a new-findings JSON, empty if no significant additional defect is supported.

## Resume checkpoint

Final checkpoint: review closed at the parent’s requested bounded stopping point. Coverage CSV and normalized findings JSON are complete. No repository changes or live actions occurred. The chronological checkpoints below preserve how the evidence was accumulated; their next-step notes are historical, not outstanding work.

## Checkpoint 1 — pure money and IPC boundaries

Exact repository HEAD rechecked: `3459570ee606ccaf9a794bd7588503891012242f`. Eight previously mechanically-only modules have now been read in full and recorded in `11-coverage.csv`. No new significant defect is established in this batch.

- **Preserve the distinction between advice and authority.** `exec-core/src/execution_admission.rs:1–6,63–104,122–156` documents and implements an advisory-only model: even all favorable asserted inputs end at `MissingExecutorAuthority`, with `funded_authority=false`. `authority.rs:1–30` is a permission floor, not caller authentication. Reference tracing found these advisory entry/exit calls in core tests, not in native transport. This independently supports the root warning against treating new pure policy types as integrated money authority.
- **Conservative verified availability has a real native consumer.** `available.rs:84–155` filters exact account/asset/current fence, validates request IDs/digests/clocks and overflow, requires two paired durable receipts from separate single-flight reads, rejects balance disagreement, ages the older read with a maximum120-second bound, and subtracts open holds conservatively. `exec-svc/src/balance_receipts.rs:310` calls it. This proves inspected source constraints, not that any private account receipt is accurate. The native producer is next to inspect.
- **Money crosses the Python boundary as decimal text.** `kernel.rs` and `exec-kernel-py/src/lib.rs` use exact mantissas and checked arithmetic, explicit downward precision, and fee-denomination-specific settlement. The bridge exposes pure functions and propagates invalid decimal/overflow errors. Public Rust struct construction is more permissive than parsed strings; no reachable untrusted construction defect has been established. Do not equate implementation sharing with an independent oracle; existing independently formulated fixtures remain necessary.
- **IPC parsers reject malformed/cross-context encodings.** STOP uses a fixed40-byte frame with magic/version/length/padding checks, nonzero epoch/correlation, and semantic stop severity independent of wire discriminant (`exec-ipc/src/lib.rs:126–239`). Submit uses canonical re-encoding and binds replies to runtime/client/correlation (`submit.rs:35–58,103–136`). Review v2 separates its magic from legacy v1 and validates ticket/context before encoding/acceptance (`review_v2.rs:30–96`). These parsers explicitly do not authenticate Windows principals; OS listener checks remain a separate root-reviewed boundary.

**Tests:** none executed in this batch; Rust toolchain unavailable. Root report04 supplies separately attributed exact-commit Linux/Windows Rust and IPC/service CI evidence.

**Resume:** checkpoint1 saved; next inspect native observation/valuation/settlement producers, then bounded offline recovery and deployment scripts. Frozen01/final05 unchanged.

## Checkpoint 2 — native receipt, risk and settlement producers

Six further modules were read completely, with three bounded integration traces. No new significant defect is established in this batch. The detailed CSV now has17 entries (including new targeted inspection of an already root-covered file).

`account_observation.rs:20–81,130–264,351–418,421–638` rejects duplicate JSON keys, excessive bodies/collections, inexact monetary numbers, overfills, inconsistent nonempty fill totals, invalid identities and malformed receipt clocks. It preserves sanitized positive fill quantities, explicit fee assets, and optional venue gross sums. `native_settlement.rs:33–138` then requires those sums for settlement, reconciles cumulative fills, limit prices and reviewed envelopes, and rounds debit conservatively. Merely accepting an observation does not release a hold.

`balance_receipts.rs:95–261` serializes reads and binds them to current generation/runtime/activity. Copy/commit uncertainty poisons the receipt state; the vault treats it as a service-stop error (`credential_vault.rs:765–783`). New own order/fill progress clears the balance pair and disarms (`:786–828`). Settlement additionally requires two requests after the terminal order receipt, a matching context and zero locked amount (`balance_receipts.rs:315–347`; `native_settlement.rs:159–228`). These inspected consumers support the advertised conservative accounting boundary. They do not authenticate the real venue or an installed host in this audit.

`native_risk.rs:81–251` reconstructs exposure from reviewed own fills, reconciles the complete bounded open-order set, refuses unpriced third-asset fees, and values inventory against fresh depth after exit costs. This path does not use external deposits as profits to offset executor loss. Its inputs are freshness-checked by `vault_arm.rs:269–317`. A possible concern that settled orders expire after30seconds was **disconfirmed** by `offline_recovery/mod.rs:838–865`: freshness is required for active orders while retained historical receipts support settled history.

`ActiveHoldBook` retains active/unobserved spends, validates sequence/lifecycle/asset identity, rejects over-budget aggregation and holds unresolved amounts. `DurableOrderJournal::apply_durable` (`mod.rs:764–776`) validates a cloned next state before appending, then publishes state; no failure-then-mutated-live-state defect was established in this inspected consumer.

**Tests:** source review and caller tracing only. No compiler, actual venue query, service start, credential access or source mutation.

**Resume:** checkpoint2 saved. Next: deployment/update/recovery scripts, remaining IPC codecs and selected service/restore startup paths.

## Checkpoint 3 — deployment boundaries and a bounded new risk

Ten additional source/test/preflight entries saved. Installer/update scripts were only read; none were invoked. Both PowerShell and Rust toolchains are absent. The protected installer explicitly creates a disabled restricted-LocalService service, separates code/data rights and selected operator access, rejects preexisting roots, and derives logon identity from the OS. Recovery is an explicit elevated workflow with ambiguous outcomes retained for manual review and disabled startup restored in `finally`. The preflight carefully distinguishes staged ACL inspection from actual runtime qualification. Preserve these boundaries.

### RO-01 — Update manifest reads are not bound to one immutable snapshot

**Classification:** potential risk; source-level byte-binding gap. **Priority:** P2. **Confidence:** strongly supported by source and an independent binding model; actual Windows interleaving unverified. **Scope:** explicit elevated update of a stopped/disabled service; requires mutation of the staging manifest while the command runs. No source modification, real update, malicious executable, installed-host exploit or funded action was attempted.

`Update-ReadOnlyExecutor.ps1:84` parses expected hashes from a file path, then `:89` invokes `ManifestSignature.ps1`, whose `:36` rereads that path for signature verification. `Update:157` later copies the path again into the retained bundle manifest. The executable streams are pinned (`:108–115`), but those three manifest consumers are not bound to the same bytes. Source-path validation checks ordinary bounded files and explicit local paths; inspected preflight protects destination/SCM state rather than pinning the input manifest. Existing tests verify stable signed/tampered files and pin executable streams, not this manifest interleaving.

The safe retained model `11-manifest-binding-model.py` checks the source read sites, uses a disposable signing key and non-executable synthetic payload bytes, and interleaves A-at-parse with signed-B-at-verification. It observes: current B signature verifies; candidate A matches the earlier parsed A hashes; that signature rejects the actual selected A snapshot; retained B differs from selected A. This demonstrates the data-binding issue, **not execution of the Windows script or a real privilege escalation**. Run: `PYTHONDONTWRITEBYTECODE=1 python tradinggym-audit/11-manifest-binding-model.py`. Result: `11-manifest-binding-model-results.json`.

**Impact:** a writable/changing staging manifest can make separately successful signature/hash checks refer to different bundles, or leave inconsistent retained evidence. **Mitigations:** explicit administrator invocation, stable protected input if used, stopped/disabled service, destination ACLs, source-binary handle pinning, publication marker and rollback. **Smallest resolution:** read one bounded manifest snapshot, verify and parse exactly those bytes, and persist the same verified bytes; alternatively retain a suitable pinned manifest handle. A disposable Windows interleaving test should reject changed input or guarantee identical selected/signed/retained snapshots without publishing executable code or starting a service.

**Resume:** checkpoint3 saved with RO-01 in `11-findings.json`; next cover remaining IPC codecs, bounded service startup/binaries and restore journal paths.

## Checkpoint 4 — remaining core policy and IPC codecs

Nine more modules read in full (orders/arming initial output truncation was recovered with bounded reads). The core state machine (`orders.rs:131–328`) copies before transition, distinguishes proven-unsent from after-byte ambiguity, prohibits fill regression/overfill and does not treat cancel acknowledgment or missing list membership as terminal settlement. Legacy reservation accounting remains separately represented from ActiveHoldBook, preserving historical replay rather than silently merging incompatible semantics. `arming.rs` is a pure policy contract with bounded limits/expiry and fail-closed missing preflight; actual principal/receipt verification belongs to the native consumers.

Remaining IPC account/provision/ceiling/arm/review codecs were read completely. Fixed sizes, positive identity/version fields, exact integer scales, canonical re-encoding and request/reply binding recur consistently. Account resources cannot encode caller-selected URLs, HTTP methods or headers. Review tickets bind asset units/epochs, generation, rules/preview hashes, expiry and debit/credit envelopes; operator review remains distinct from submission. No new significant reachable parser/authority defect was established.

**Contained source follow-ups, not new high-confidence runtime findings:** `margin.rs:156` negates a signed32-bit depeg value before widening; the minimum signed value deserves a rejected-boundary fixture. `:93–94` updates accrued interest before checking combined total debt, so a failed total-debt overflow deserves an unchanged-state fixture. The hard `MARGIN_AUTHORITY_ENABLED=false` gate is present (`:8,219–220`), and inspected call references are core tests. Neither boundary was run in Rust here or demonstrated in native execution. Record bounds and atomic failure requirements before integrating this optional model; do not describe them as a funded bypass.

**Resume:** checkpoint4 saved;36 coverage entries. Next: service startup/IPC consumers, selected binaries, and offline recovery/checkpoint reads.

## Checkpoint 5 — service entrypoint and operator review consumer

Two final complete reads, performed before finalization, raise the coverage total to 38. `exec-svc/src/main.rs:187–197` checks complete publication before starting listeners. The service then derives its restricted Windows identity and configured operator binding, creates a fresh nonzero epoch, and waits for supervised listener readiness before reporting RUNNING (`:213–253,270–354`). STOP operates on its own listener thread; listener failure or panic requests service shutdown. The deliberately hung main-loop branch (`:359–362`) is an explicitly selected fault-injection drill, not ordinary startup. The source comments correctly distinguish service RUNNING from exit protection. No installed SCM, identity or STOP behavior was exercised here.

`operate_pipe.rs:17–162` implements an operator review listener with bounded fixed-size framing and read/write deadlines, an OS-verified client logon before review, bounded worker/try-lock admission, context-bound reply encoding, and failure supervision. This inspected listener performs review; it does not carry keys or directly invoke account HTTP or native order submission. These bounds complement the pure codec evidence and retain the distinction between an authentic operator review and authority to send.

### Final scope limits and stopped expansion

The parent requested closure without further expansion. `privileged_pipe.rs` and `windows_control.rs` were selected for a combined read, but its entire result was truncated before inspection; **neither is claimed as reviewed in this batch**. Remaining Windows identity/custody helpers, service CLI binaries, large offline-recovery modules outside the recorded range, test/fake modules and other operational scripts retain their prior inventory status unless another reviewer independently covered them. Main and operator-review entrypoints do not establish completeness for those downstream dependencies. The CSV lists positive coverage only and must be merged by path/range, not interpreted as exhaustive coverage of every Rust or operations file.

**Validation and evidence provenance:** the manifest model ran successfully offline and retained only synthetic observations. It uses actual inspected signing functions but is an independent sequencing model, not an invocation of PowerShell. No local Rust compilation or PowerShell execution was possible; exact-SHA CI claims belong to the separately recorded root evidence in `04-execution-security-operations.md` and `ci-evidence.json`. The final source HEAD matches the audited commit, and tracked `git status --porcelain --untracked-files=no` is empty. The frozen baseline hash remains `9ff9d9a008077afd33209745edbc126c913e90f0051cbb16af27d0d88ab668fc`; no `01-*` or final `05-*` file was modified during this batch.

**Handoff:** merge the 38 coverage rows and RO-01 into the root audit. Preserve its potential-risk classification, staging-mutation precondition and source/model/Windows distinction. Fixing or falsifying RO-01 needs one immutable manifest contract and a bounded disposable Windows fixture, not a production update. No further work is pending in this assigned bounded pass.
