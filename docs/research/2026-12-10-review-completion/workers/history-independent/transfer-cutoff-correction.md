# Historical transfer cutoff correction

A follow-up witness found that `pending_transfers(..., through_seq=cutoff)` bounded its initial queries but not the nested transfer lineage reads. After a valid paired settlement, a later malformed same-family completion marker made the earlier saved cutoff appear pending again. This changed a historical observation without changing any event at or before that cutoff.

`transfer-cutoff-baseline.log` preserves the failure. The witness first verifies a completed pair, records its registry boundary, appends the later invalid marker, and checks both interpretations: current state must quarantine the conflicting completion, while the earlier cutoff must retain its completed status.

The correction propagates the existing optional cutoff through the transfer record, child, predecessor, origin and complete-pair queries. Current callers retain their unbounded present-state verification and still quarantine the conflicting marker. Native account validation and the requirement for both exact settlement effects remain intact. No financial state, request identity, account revision or prior event is rewritten.

The focused cohort passes **50 tests in 34.83 seconds**: the new cutoff witness, migrated-account integration, stray-marker barriers, paired transfer conservation/retries and all horizon review cases. Ruff then formatted only the witness's import block, and the same witness passed again. The retained corrected cohort log is `transfer-cutoff-corrected.log`; the source/test digest receipt is `transfer-cutoff-receipt.json`.

Reproduction from repository root:

```sh
PYTHONPATH=gym-core/src:gym-core python -m pytest gym-core/tests/test_paper_transfer_history_cutoff.py gym-core/tests/test_paper_history_integration.py gym-core/tests/test_paper_account_transfer_barrier.py gym-core/tests/test_paper_account_transfers.py gym-core/tests/test_portfolio_horizon_review.py -q
```

This is a historical-observation integrity correction. It does not grant execution, source authenticity or strategy qualification. Root's previously running full-suite source remains a separate receipt; the corrected source requires its own final integration validation.
