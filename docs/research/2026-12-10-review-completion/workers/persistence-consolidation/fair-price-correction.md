# Independent review correction: fair-price schema ownership

The independent review of `c3bb153` found that `FairPriceJournal` still accepted
an unrelated table when the file claimed user_version 1. This predated the
consolidation: the version preflight checked foreign tables only for version 0.
Opening that file changed its journal mode to WAL instead of rejecting it.

The correction validates the exact supported observations table and both named
immutable/retention triggers for version 1. It retains the existing version,
record identities, public API and normal read/write behavior. The readonly
preflight rejects a foreign current-version file before journal-mode changes;
the authoritative initialization inspection repeats under the write lock.

The independent author's unchanged witness file from `4432a4f`, the complete
initialization cohort and fair-price tests pass: **42 passed in 0.65 seconds**.
The actual retained log is `independent-correction-valid.log`; its duration is
authoritative if rounded timing differs. The first cross-worktree pytest attempt
failed collection because the two `tests` packages conflicted; rerunning with
pytest importlib mode resolved collection without changing witness code.

Fair-price read commands still use their existing writing constructor. This
correction does not alter that API's missing-journal semantics or claim that the
writer constructor is a readonly inspection surface.
