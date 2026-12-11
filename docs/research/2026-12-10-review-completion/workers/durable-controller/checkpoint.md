# Durable account history checkpoint

Baseline: `d6148a96f7b22cd7c5d7832b47784dae272a1373`.

The earlier durable-history worktree was clean at `dd64901`; it contained no
uncommitted storage implementation to recover. This track adds an explicit,
additive migration. It retains original inline snapshots, state IDs and reports,
then stores future SQLite snapshots as content-addressed page and manifest
events in the existing immutable experiment journal. Page publication and
account-state publication use the same SQLite transaction.

The normal history accessor retains at most four full records and a bounded
list of revision IDs. Slices remain lazy. Semantic lineage verification still
visits every revision; no mutable verification cache is trusted. Read latency
and long-duration acceptance therefore remain measurements, not assumptions.

Public seams: `migrate_paper_history`, `inspect_paper_history_storage`,
`initialize_paper_account`, `persistent_paper_decision`, `read_paper_account`,
native treasury/order actions, and recurring-controller cycle continuation.

The focused cohort passed 92 tests, including 130 NO_ACTION decisions to revision
131, preserving capital and exact historical retry. This is evidence for
continuation and storage reuse, not active-trading duration. Follow-up coverage
passed 68 cases but two isolated workers correctly refused the inherited
environment's old source path. With a private interpreter environment pointing
at this exact checkout, the same two tests and eight storage cases passed:
10 passed, one long witness deselected, 10.99 seconds. Full-package Ruff passes.

One preliminary long run was interrupted by source changes during
execution and correctly refused its changed runtime pin; it is not counted as
a storage failure or a passing acceptance result.

Legacy accounts retain their 128-revision/8 MiB bounds until explicitly
migrated. Migrated accounts have explicit 65,536-revision and 128 MiB current
snapshot bounds. No account events are deleted and no financial capital is
reset. Future compaction or retention must preserve immutable retry identity.

New operations are refused before registration when the current raw snapshot
lacks four MiB of reserved capacity. Already admitted order closure and treasury
acknowledgements retain their separate paths; every capture still enforces the
hard byte limit. The reserve is a conservative admission policy, not a proof of
arbitrary future lifecycle growth. An additive migration is permitted while an
exact operation is pending because it preserves account revision, predecessor,
frozen evidence and engine identity. Its pending IDs are retained in the
migration record. A forced legacy snapshot-cap failure followed by migration
and exact retry passes without repeating a financial effect.

The repeated long witness completed under a private base directory. Its retained
revision-131 account was copied and continued through public BUY, SELL, RESERVE
and RELEASE actions to revision 135 and financial transaction head 19. The source
databases remained byte-for-byte unchanged. Full measurements and bounded claims
are in `report.md` and `measurement-receipt.json`; the retained evidence archive
is identified by `evidence-archive.json`. No current data or account facts were
used.
