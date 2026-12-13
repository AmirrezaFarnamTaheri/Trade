# Independent persistence consolidation review

## Result

Reviewed `c3bb1538c7c10b981f97043f728a8aec72a83552` against `da8620a`, concentrating on initialization atomicity, schema inspection under the migration lock, and caller-owned read transactions. Five independent witnesses initially produced **four passes and one failure**. The failure exposed an existing fair-price schema gap that remained in the new preflight: a foreign database with `user_version=1` was accepted and switched to WAL.

The author corrected the fair-price version-one table and retention-trigger check in `0d7ca8905e118bc546152a38bd147b71200b4085`. The unchanged independent tests now produce **five passes**. `baseline.log` retains the original failure; `corrected.log` retains the readback. These five witnesses overlap the author's correction run and must not be added to it as distinct coverage.

## Checked boundaries

| Witness | Observed result |
| --- | --- |
| Interrupt probe initialization after the immutable limit row has actually been inserted | DDL, user version and the initial row all roll back. The same native initializer then succeeds with the declared budget. |
| Interrupt experiment initialization after completed DDL and the integrity check, before final commit | No table, trigger or schema-version change is published. A subsequent native initializer succeeds. |
| Open the shared read-only registry, start the caller's own `BEGIN`, then append through another live WAL connection | The caller retains its original read snapshot, sees the later committed event after ending that snapshot, and cannot append through the read-only connection. The constructor leaves no open transaction. |
| Open a foreign version-one file through the experiment owner | It rejects before journal-mode or file-byte mutation. |
| Open the same foreign version-one shape through the fair-price owner | The original source accepted it; the correction rejects it without changing its bytes or DELETE journal mode. |

## Source review

The shared fixed-DDL executor does not call `executescript`, so it does not silently release the caller's initialization transaction. Constructors acquire `BEGIN IMMEDIATE` before the authoritative schema decision and commit only after the complete initialization contract. The separate experiment preflight protects an already unsupported file before WAL conversion; its second check remains under the write lock. Failure cleanup now includes `BaseException` for the touched initialization paths.

The experiment schema has one owner shared by writable and read-only construction. Read-only verification uses a short read transaction and closes it before returning, allowing existing consumers to open their own coherent snapshot. Thesis queue and monitor readers now reuse this owner instead of duplicating schema checks. Event identity, family/store validation, monetary calculations and strategy qualification were not changed by this consolidation.

This is a bounded review of the changed initialization and inspection seams. It does not claim exact SQL-definition attestation for every legacy journal, arbitrary hostile-database repair, or installed-host validation. Fair-price action routing still uses its established journal owner for reads; this review does not label every historical research read surface mutation-free. The current persistence changes preserve their explicit public semantics.

Reproduction from repository root:

```sh
PYTHONPATH=gym-core/src:gym-core python -m pytest gym-core/tests/test_persistence_independent.py -q
```

The companion receipt records the exact corrected source and test hashes and interpreter used. The original author-wide 291-test result remains in its own source-bound report.
