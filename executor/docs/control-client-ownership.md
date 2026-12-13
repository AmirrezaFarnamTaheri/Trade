# Native control-client ownership

Source review: **10 December 2026**. This guide describes current code responsibilities. It does not certify an installed Windows service, venue behavior or funded operation.

## Shared fixed-size exchange

[`windows_control::exchange_control`](../exec-svc/src/windows_control.rs) owns the fixed-size operator/admin control exchange for the existing provision and review pipe names. It retains the data-only access mask, identification-only SQOS, read-only SCM pin, and service/PID authentication before request bytes and after reply bytes. Request and reply sizes are bounded before opening a pipe. Callers still own typed codec validation, deadlines and outcome interpretation.

| Helper | Shared transport | Retained caller responsibility |
| --- | --- | --- |
| [`gym-review`](../exec-svc/src/bin/gym-review.rs) | `exchange_control` | Bound stdin, decode TGREVW02, correlate and validate the typed reply, expose unacknowledged outcomes without automatic retry |
| [`gym-arm`](../exec-svc/src/bin/gym-arm.rs) | `exchange_control` and `random_correlation` | Inspect exact owner-file hashes, require interactive approval, decode the arm reply, enforce the five-second client deadline |
| [`gym-submit`](../exec-svc/src/bin/gym-submit.rs) | `exchange_control` and `random_correlation` | Inspect prepared identity, bind runtime/review/arm revision, require interactive confirmation and preserve uncertain submission outcomes |

The arm and review helpers previously copied the same handle-open/authenticate/write/read/authenticate sequence. They now use the existing owner already consumed by submission. This removes duplicated Windows unsafe code without changing the wire formats or native service admission policy.

## Deliberately distinct clients

| Helper or component | Reason to retain its separate path |
| --- | --- |
| `gym-ceiling` | Uses the stronger administrator process-object pin and verifies the exact updated ceiling/sequence. Replacing it with the ordinary read-only pin would change its trust contract. |
| `gym-account-read` | Reads a bounded header followed by a variable-length observation body, verifies its digest and retains the stronger process-object pin. A fixed-size exchange alone cannot represent this contract. |
| `gym-stopctl` | Implements its independent stop-only channel and shared 900 ms deadline, runtime discovery and explicit acknowledgement. It is intentionally outside the money loop. |
| `gym-hardstop` | Retains and verifies the exact kernel process object for containment; it cannot use a request/reply abstraction as a replacement. |
| `gym-provision` | Handles bounded secret custody and explicit provisioning outcomes. Its secret lifecycle is not a general control message. |
| `review` / `review_v2` codecs | V2 uses an explicit wire version and stricter new-submission identity rules while retaining compatible legacy reads. Stored records and decode rejection tests need both. |
| Legacy reservations and checkpoint replay | Existing identities and canonical encodings must remain recoverable. An unused new-write entry point is not evidence that old records can be deleted. |

## Scheduling and qualification boundaries

The Windows research schedulers share installation mechanics but schedule distinct registered studies and artifact identities. Mix V1/V2 and champion V1/V2 cannot be combined merely because their files look similar. The ledger backup and research-store backup also have different formats, restore checks and time budgets. Their installer availability does not restore the canceled off-machine backup schedule.

Hosted disposable-VM checks, intended-host drills and ordinary syntax/source tests are different evidence. The control consolidation preserves the existing security-source regression: all three shared clients use the common exchange, whose authentication checks bracket writes and reads. Windows compilation, helper tests and operating-system checks remain separate validation gates.
