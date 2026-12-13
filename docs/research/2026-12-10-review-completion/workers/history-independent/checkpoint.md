# Independent durable history review

Reviewed durable history implementation `0dedf6b03a414bd0c1c2b4c899971ad3b4fb3d25` and its integration at `a17d7d0`. The latter includes the legacy decode-bound correction and horizon service.

## Confirmed and corrected integration failures

The same two public-service tests fail before the correction and pass afterwards:

1. After migration and one native account revision, publishing a horizon review fails because its saved parent was read without the registry required to resolve paged snapshots.
2. A settled transfer between two migrated accounts remains in `pending_account_operations` for both accounts because native terminal-state validation catches the missing-registry error and treats a real completion as unfinished.

The correction supplies the current registry to `_verified_response` at the two raw-state readers. Other paired-transfer calls obtain records through `AccountHistory` or `_append_state`, which already bind snapshots. No snapshot lifetime escapes the transaction; no financial state or legacy event is rewritten.

Reproduction: `PYTHONPATH=gym-core/src:gym-core /workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest gym-core/tests/test_paper_history_integration.py -q`.

`baseline-integration.log` retains the two original failures. `corrected-integration.log` records the unchanged assertions passing (2 tests). Ruff subsequently formatted only the test import block. Further independent page isolation, substitution, and short recovery checks are in progress.
