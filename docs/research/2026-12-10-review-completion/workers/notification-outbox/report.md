# Portfolio notification outbox

## Implemented scope

The outbox connects an existing immutable portfolio evidence review to an explicit notification destination. Queue intent, attempts, outcomes, reconciliation and reported human acknowledgement are ordinary immutable events in the existing `ExperimentRegistry`. No new database, financial ledger, background sender or automatic subscription is introduced.

Each notification pins the native review record, report hash, owner, mandate, account, destination identity and endpoint hash. The payload contains the dated review identity, source account revision, event statuses and selected event IDs. It excludes source document text, excerpts, holdings amounts, credentials and the endpoint itself. The notification states that it is a dated review receipt, not a current financial instruction.

The public services are in `gym.services.portfolio_notifications`:

| API | Behavior |
| --- | --- |
| `enqueue_portfolio_notification(root, request, store="demo")` | Verify the native review and create one immutable queued intent. Exact retry returns the original queue receipt. |
| `read_portfolio_notification(root, notification_id, store="demo")` | Verify the history in a read-only SQLite snapshot and expose the exact payload preview, status, attempts, deadline and remaining budget. |
| `dispatch_portfolio_notification(root, request, endpoint=None, bearer_token=None, store="demo")` | Explicitly authorize and perform at most one new attempt. Completed or interrupted exact retries never send again. The endpoint and optional bearer token are invocation-only. |
| `reconcile_portfolio_notification(root, request, store="demo")` | Record declared operator evidence resolving an uncertain attempt as accepted or not accepted. This function never sends. |
| `acknowledge_portfolio_notification(root, request, store="demo")` | Record reported human acknowledgement of the exact accepted payload. The report does not authenticate a human or prove that a review was performed. |

The internal `transport` injection exists for controlled verification. It is not selected from serialized requests and must not be exposed as an arbitrary public configuration field.

## Delivery and recovery contract

1. An authorized attempt is committed before invoking the transport. Its immutable payload and idempotency key survive a process interruption.
2. A successful HTTP response produces `TRANSPORT_ACCEPTED`. This is distinct from `HUMAN_ACKNOWLEDGEMENT_REPORTED`.
3. A failure established before any HTTP request bytes are sent produces `DEFINITELY_NOT_SENT`. Another explicitly requested attempt can run after the configured retry interval.
4. A timeout during or after writing, an interrupted process, an untrusted adapter exception, an invalid adapter receipt, and every non-2xx HTTP response produce or retain `DELIVERY_OUTCOME_UNKNOWN`. They require explicit reconciliation before another attempt. A 500 response does not establish that the remote application had no effect.
5. Every retry uses the original idempotency key. Receiver-side deduplication is not assumed or verified. A mistaken operator reconciliation can still cause duplicate external delivery; the software cannot provide exactly-once delivery across an uncoordinated external service.
6. The configured maximum is 1–10 attempts, with a 1–3,600 second retry interval. Notification validity is at most seven days and cannot exceed the native review's validity. Already completed attempts and acknowledgements remain readable after expiry.
7. A clock rollback after sending cannot create a backdated successful outcome. The committed attempt remains uncertain for later recovery.

The HTTPS adapter validates port 443 and refuses URL user information, fragments and control characters. DNS results must all be public unicast addresses; private, mixed, translated and tunneled destinations are rejected. The TLS connection uses the chosen validated address while verifying the original hostname. It does not use environment proxies, follow redirects or retain response bodies. Both the endpoint and bearer credential stay outside journal records. The socket timeout is bounded; DNS resolver latency is controlled by the operating system and is not claimed to have the same hard wall-clock bound. A deadline check after connecting prevents transmitting a payload that expired during connection setup.

No real notification was sent during this implementation. Tests inject fake transports and sockets. An actual authorized destination, credential if needed, receiver behavior and human acknowledgement remain external integration facts.

## Request contracts

Queue schema `tradinggym-portfolio-notification/1` requires:

```json
{
  "schema": "tradinggym-portfolio-notification/1",
  "request_id": "queue-1",
  "notification_id": "risk-note-1",
  "owner_id": "declared-owner",
  "mandate_id": "research-mandate",
  "account_id": "case-1",
  "review_record_id": "<verified native review SHA-256 ID>",
  "report_sha256": "<verified native review report SHA-256>",
  "destination": {
    "destination_id": "operator",
    "endpoint_sha256": "<SHA-256 of the exact ASCII HTTPS endpoint>",
    "transport": "HTTPS_WEBHOOK"
  },
  "as_of": "<causal timestamp at or after review publication>",
  "expires_at": "<timestamp no later than the review expiry>",
  "max_attempts": 3,
  "retry_seconds": 60
}
```

Dispatch schema `tradinggym-notification-dispatch/1` requires `request_id`, `notification_id`, `destination_id`, `as_of`, and `authorization: "DELIVER_THIS_NOTIFICATION_TO_PINNED_DESTINATION"`. The endpoint and token are separate invocation arguments. This declaration requests the specified action; it is not an authentication mechanism or a grant of financial authority.

Reconciliation schema `tradinggym-notification-reconciliation/1` requires `request_id`, `notification_id`, `destination_id`, `attempt_id`, `outcome` (`CONFIRMED_ACCEPTED` or `CONFIRMED_NOT_ACCEPTED`), `observed_at`, `known_at`, `evidence_ref`, and `basis: "DECLARED_OPERATOR_RECONCILIATION"`.

Acknowledgement schema `tradinggym-notification-acknowledgement/1` requires `request_id`, `notification_id`, `destination_id`, `payload_sha256`, `observed_at`, `known_at`, `evidence_ref`, and `basis: "DECLARED_HUMAN_ACKNOWLEDGEMENT"`.

## Validation

The final focused cohort passed **129 tests in 21.81 seconds**. It combines the new outbox and HTTPS transport cases with existing portfolio-review contracts and services. These counts overlap earlier checks and are not additional independent trials.

Covered cases include exact queue and dispatch retries; concurrent dispatch; lost acknowledgement after commit; process interruption before an outcome; ambiguous timeout; immutable destination/payload identity; invalid adapter results; fixed idempotency keys; retry delay and attempt exhaustion; source/report/scope mismatch; late retrieval; invalid credentials and authorization; expiry before a new attempt and expiry during connection setup; clock rollback after send; metadata endpoint/private/mixed/translated address rejection; original-host TLS verification; no HTTP redirects; and read-only missing/empty-store behavior.

Changed-file Ruff passed. The existing complexity ratchet passed with zero functions above twenty and zero problems. The full combined repository suite and remote checks are integrator responsibilities. The source manifest in `validation.json` identifies the tested new files without borrowing unrelated prior validation.

## Structural decisions

- Contract validation lives in one domain module; the HTTPS side effect lives in one adapter; history verification and public service orchestration are separate service modules.
- The existing immutable experiment schema remains authoritative. A notification lookup index is additive; readers never create it or initialize the store.
- The existing native portfolio review verifier supplies provenance. Notification delivery does not duplicate materiality, valuation, routing or financial logic.
- The existing local thesis report-file delivery remains a different contract. It creates local artifacts, while this outbox records explicitly requested external attempts; neither is renamed to claim the other's behavior.
- No protected executor, funded authority, original roadmap acceptance flag, historical evidence or frozen research decision changes.
