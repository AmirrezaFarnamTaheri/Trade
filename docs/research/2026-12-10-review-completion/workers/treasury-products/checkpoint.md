# Treasury product implementation checkpoint

Baseline: `d6148a96f7b22cd7c5d7832b47784dae272a1373`.

The earlier treasury lifecycle already supplies reserve changes, payment
initiation/acknowledgement/return and one-account outbound transfer legs. The new
increment adds a paired destination-credit lifecycle through those same canonical
accounting and immutable account mechanisms. No historical record/schema was
rewritten. New account-transfer record types carry explicit counterpart identity.

The initial public-API test failed because the paired service did not exist. The
first executable attempt then exposed a missing request-ID field in the native
posting adapter; it was corrected. The initial two settlement/return witnesses and
the subsequent eight atomicity/retry/bypass witnesses passed unchanged. Further
adversarial contract and existing treasury/order regression checks are recorded in
the final validation receipt.

The final durable-history integration must use
`paper_history_storage.require_revision_capacity(registry, previous, additional=2)`
for initiation and `additional=1` for acknowledgement. This branch preserves the
baseline 128-revision check until that independently owned storage change is merged.
The paired pending-operation barrier reserves the remaining acknowledgement slot.

Independent review and final combined runtime validation remain coordinator gates.
See `contract.md` for the exact delivered scope and outstanding product semantics.
