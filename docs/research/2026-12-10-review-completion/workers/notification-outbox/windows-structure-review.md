# Rust and Windows structure review

## Concrete cleanup

The `gym-arm` and `gym-review` helpers duplicated the authenticated fixed-frame transport already implemented by `windows_control::exchange_control` and consumed by `gym-submit`. This pass routes both helpers through that owner and removes their copies of Windows handle creation, authentication and exact write/read logic. Arm correlation generation also uses the existing shared system-RNG owner. The original codecs and client deadlines stay at the callers.

The executor README had two stale current-source statements: it pointed current combined work at PR #18, and described V2 operator review, holds, arming and available-balance validation collectively as unmounted. The current source demonstrably consumes those components. The README now distinguishes mounted consumers from the exported offline `reserve_prepared_intent` wrapper, and directs current responsibilities to maintained ownership maps. Historical source/host reports and protected wire fixtures were not rewritten.

## Review findings retained as separate contracts

- Ceiling/account-read use a stronger process-object pin; account-read also consumes variable-length body bytes. Neither is a semantic duplicate of the fixed-size read-only-pinned control helper.
- STOP and hard containment have independent timing and trust requirements. Their paths remain separate.
- `review_v2` intentionally reuses V1 decoding mechanics under distinct version headers and new-command identity rules. Deleting V1 or collapsing versions would lose compatibility and rejection semantics.
- `legacy_reservations` and checkpoint replay have explicit retained-history tests. Their names do not establish that their data is dead.
- Forward study scheduler wrappers name different frozen registrations and output identities. Deleting one based on overlapping import structure would alter existing continuity rather than clean stale code.
- Ledger and research backups use different archives and restore contracts. No schedule was created; the accepted off-machine-backup exception remains unchanged.

## Evidence and limits

The existing Python publication, service-access and hosted-VM source checks pass: **15 passed, 2 Windows-only skips in 0.17 seconds**. The updated publication assertion verifies that the shared owner authenticates before writes and after reads and that review, arm and submit use it. `git diff --check` and changed-file Ruff pass.

No `cargo`, `rustc` or `rustfmt` executable was found in the inspected current runtime. No native Windows compile or installed-host test is claimed for this cleanup. The parent integrator must retain the repository's Linux/Windows Rust, formatting, Clippy and hosted checks on the published source. No access mask, wire codec, service listener, arming policy or financial admission logic was changed.

This was a targeted structural review of the native client boundary and related Windows wrappers, not a complete semantic audit of every Rust function or a finding that the repository has no remaining duplication.
