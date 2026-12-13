# Independent paired-transfer barrier review

Reviewed candidate: `16067b2a075a1ab12352ac5085d43d1ad4f1b7b8`.
Corrected candidate: `59a389f`. Integrated readback: `fae3933`.

## Confirmed defect and correction

A real paired INITIATE reserves source cash in transit and leaves both accounts
at revision 2. The independent witness then appends a stray ACK batch followed
by a result marker with no native leg or state mappings. It checks the public
destination decision API, which must remain blocked while the true transfer is
unfinished. The original code admitted that decision and advanced the account.
The two parameter cases use a foreign-family marker and a same-family marker.
Both failed at the original commit. No duplicate money loss is claimed by this
witness; it proves that unlinked result existence could hide an active lifecycle
barrier.

The correction checks family/store, exact paired leg and state mappings,
native transfer lineage, native financial snapshot verification, and the
optional historical sequence boundary before recognizing completion. Invalid
or incomplete markers leave the existing barrier in place. Native
`_verified_response` does not call `pending_transfers`, so this added validation
does not recursively invoke the pending-transfer helper.

## Validation retained

The same independent test file ran without changes in all three runs:

| Source | Result | Log |
| --- | --- | --- |
| `16067b2` | 2 failed, 4.33 seconds | `baseline.log` |
| `59a389f` | 2 passed, 2.01 seconds | `corrected.log` |
| `fae3933` | 2 passed, 2.41 seconds | `integrated.log` |

The implementation owner retained these regressions in the main test suite as
`tests/test_paper_account_transfer_barrier.py`. This independent copy documents
the originally constructed counterexample. The review also inspected paired
publication atomicity, once-only operation identities, source/destination scope,
fee conservation and exact acknowledgement linkage. No additional concrete
defect was demonstrated in those inspected paths.

This is local PAPER evidence. It makes no funded execution, external venue,
authenticated operator, or unattended-host claim.
