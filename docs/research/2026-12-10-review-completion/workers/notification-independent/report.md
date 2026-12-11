# Independent notification outbox and command review

Reviewed source: `3082963`. The retained source receipt hashes eight relevant
modules, including the outbox, reducer, HTTPS adapter, public command adapter,
saved review binding, paged snapshot verifier and journal lock.

## Result

No new notification implementation defect was demonstrated in this pass. Ten
new adversarial witnesses pass against the unchanged application source:
**10 passed in 7.49 seconds**. Ruff passes for the added test file. This review
did not send any external message or open a real network connection. Tests use
synthetic canonical PAPER accounts, declared source evidence, fixture clocks and
local transport/DNS doubles.

The work adds `tests/test_notification_independent.py` and review evidence only.
It does not alter the outbox implementation or broaden transport architecture
during source freeze. Earlier owner/root cohorts overlap; their counts are not
added to this independent count.

## New witnesses

| Boundary | Observed behavior |
| --- | --- |
| Saved review of a migrated account | Public queue, read and dispatch validate the page-backed revision and preserve the financial account |
| Referenced page corruption after enqueue | Both public read and new dispatch reject; no transport call or new attempt is recorded |
| External acceptance followed by uncommitted local outcome | The attempt survives as uncertain, exact retry does not send again, and explicit reconciliation restores accepted status |
| Two different authorized dispatch IDs racing for one notification | Exactly one transport call and one attempt; the losing request is rejected after accepted state becomes visible |
| Opposite reconciliation declarations racing for one attempt | Exactly one new reconciliation event; the loser cannot reverse the immutable winner |
| Acceptance observed after notification expiry | The outcome is retained as accepted, status separately shows expiry, and historical retry does not send again |
| Invalid endpoint or bearer values through public CLI | Commands reject before an attempt; invocation secret sentinels are neither echoed nor retained |
| DNS blocked until after expiry | Readonly status remains available, other outbox writes wait on the same root's lock, and no expired payload is sent when resolution returns |
| Public CLI readonly status | A supported DELETE-mode journal remains byte-identical; committed live WAL queue records remain visible |

The page-corruption test deliberately damages only its own synthetic fixture
after first obtaining a valid native paged state and review. It restores the
retention trigger definition, so the refusal exercises referenced content
verification instead of merely detecting a missing trigger.

The interrupted-outcome test covers the other side of the owner's earlier
lost-commit-acknowledgement witness: here an accepted local transport response is
followed by an outcome transaction that never commits. Treating that attempt as
uncertain prevents automatic duplicate delivery.

## Source review conclusions

Queue identity binds the native review record, report hash, account/owner/mandate,
destination pin and bounded validity interval. The saved review verifier supplies
the explicit registry context needed by paged snapshots. Its payload identifies
a dated review and saved account state; it does not claim a current financial
instruction or authenticated documentary evidence.

The service commits an attempt before invoking transport. Exact operation retries
resolve saved identity before requiring invocation credentials or invoking the
adapter. An interrupted or ambiguous attempt prevents another send until explicit
operator reconciliation. The same payload idempotency key is retained across
permitted retries, while recipient deduplication remains explicitly unverified.
Reported human acknowledgement is distinct from HTTP acceptance and retains its
unauthenticated status.

The HTTPS adapter pins a validated public address while checking the original
TLS hostname. It rejects redirects by treating non-2xx responses as uncertain,
does not consume/retain response bodies, and persists neither endpoint nor bearer
credential. New send authorization is explicit in the request. The command
adapter obtains invocation secrets from named environment variables and uses
bounded strict JSON requests. Public status uses the shared readonly experiment
opener and a coherent read transaction.

## Documented transport limitation confirmed

Operating-system DNS resolution has no hard wall-clock bound from this adapter's
socket timeout. The outbox author already disclosed this in its report; it is
not presented here as a newly undisclosed defect. Because dispatch holds the
notification lock while resolving and sending, a slow resolver delays other
outbox mutations in the same root, including notifications for other accounts.
Readonly status can still report the committed uncertain attempt. The local
witness explicitly confirms that behavior, then releases resolution after
expiry and verifies that the payload is not transmitted.

No cache, resolver fallback, background dispatch worker or new cancellation
mechanism was added. A future strict end-to-end deadline would need bounded
outstanding resolver/transport work and the same conservative once-only recovery
rules; a nominal socket timeout alone would not establish it. This pass does not
claim live endpoint availability, recipient deduplication, human delivery,
authenticated acknowledgement or unattended-host operation.

## Evidence

`final.log` is the complete ten-witness result; `witness.log` retains the first
nine-witness run before the additional public readonly command witness.
`quality.log` records Ruff. `source-receipt.json` identifies the reviewed source
files. Test fixtures are under the private
`/workspace/scratch/3774ab1f4c05/notification-independent-final` base directory.
