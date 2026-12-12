# Recovered source and historical order lookup correction

## Source recovery

The Library recovery checkpoint was materialized, its SHA-256 verified against its receipt, and all 3,682 listed file payloads rechecked. The 3,513 repository files reconstruct Git tree `b0cd78faa11c8edeb2edcd2e0486b8004bc026d0` exactly. The standalone recovered snapshot commit is `22b70a3ebeda7e50e1a9b4074d91aabd9517a8d8`. The original commit `5874ab31c61e3ba95eeef2e2fec6ef6c0c7ba477` and its original parents and metadata were not recovered. These are distinct commit objects with the same tree. See the [recovery receipt](checkpoint-tree-recovery.json).

The archived native Python run reported 4,888 tests and 35 subtests passing, 11 skips, three warnings, exit 0 on `0e2a9975fe428913d812d203248ec2bead6cadc9`. All 3,512 files from its inventory matched the recovered snapshot; the only additional path was `consolidation.html`. This is retained pre-correction validation, not a fresh run or a final-head pass. The original default run was interrupted; the browser could not launch. No current hosted validation of the recovered tree is claimed.

## Recovered failing witness

The independent order review's last retained run (`resumed-witnesses.log` in the recovery archive) reported 23 passes and one failure: `test_later_unrelated_duplicate_origin_does_not_replace_saved_historical_fill`. A contradictory admission appended after a completed fill made `order_origin` search the entire journal and refuse even exact retrieval of the committed result. Current account inspection should still reject that inconsistency.

Historical result verification now selects admissions through the immutable result-state sequence. It checks the cutoff's account, store, family, record type and digest. A missing or foreign cutoff fails closed. Current lineage and new admission checks still search the complete journal. The persistent account family identifier is now defined once in the domain contract and imported by account, history, transfer and order modules; existing service-level imports remain available. No persisted identifier or journal schema changes.

The public API witness is included in `gym-core/tests/test_paper_order_lineage.py`. The new `gym-core/tests/test_paper_order_origin_cutoff.py` directly exercises the production SQL using the native SQLite schema and canonical identities. The same six tests failed against the pre-fix query after the behavior-preserving family-constant extraction, and passed against the corrected query. The database seam avoids unavailable market-data dependencies; it does not replace the required integration witness.

## Current-session evidence

| Check | Result |
| --- | --- |
| Exact reconstructed Git tree | PASS; original metadata unavailable |
| [Query red](query-red.log) | Six expected failures against pre-fix query |
| [Query green](query-green.log) | Six passed |
| [Available finance cohort](available-financial-tests.log) | 15 passed including the six query tests; Python 3.13 environment |
| [Node UI tests](node-ui.log) | 30 passed; no real browser |
| [Locked default invocation](locked-default-preflight.log) | BLOCKED before tests: missing Python 3.11 in offline environment |
| Public API integration witness | Added; collection blocked by missing zstandard dependency |

Before publication or integration, run the original locked default/coverage and native-kernel suites, the public API witness and real-browser checks against the actual restored final source. Retain the prior failing logs. Do not mark the independent order-review or all original acceptance flags complete based on the focused tests alone. No GitHub publication, merge, deployment, funded action or real notification occurred.
