# ADR: retain review evidence in Git; version future bulk artifacts separately

**Decision date:** 10 December 2026, Asia/Tehran.  
**Status:** Policy adopted for this continuation; no artifact was moved, deleted, uploaded or replaced.  
**Scope:** Repository maintainability and reproducible research evidence. This does not select or claim an operating external storage service.

## Reason for the decision

The supplied progress review explicitly asks whether large evidence archives, generated results and reproducibility datasets belong in the main Git history. An exact-tree measurement at published commit `e561097c81826bcf780c8f7f6849464e76d5350e`, tree `78569d47e46b801f5819bb0423de5c1c55c727a7`, counts 3,091 tracked blobs totaling **216,279,471 bytes**. The `docs/research/` prefix accounts for 1,311 blobs and **160,463,058 bytes** (74.2%). Its three largest ZIP archives alone total **84,288,718 bytes**. These are sums of uncompressed blob sizes in one tree; they are not clone size, compressed pack size, deduplicated history size or network cost. The reproducible inventory is [evidence-storage-inventory.json](evidence-storage-inventory.json).

Keeping every new bulk dataset in the same history would make routine source checkout carry more material that most code edits do not need. Moving existing approved evidence now would break paths and create a new custody and retrieval obligation without an already qualified destination.

## Decision

Keep source, tests, readable reports, protocols, experiment registrations, failure and review receipts, acceptance decisions, crosswalks, content-hash manifests and retrieval instructions in Git. Preserve the user's instruction to commit all reports. Existing approved archives, logs, database exports and their original anchors remain at their present paths and exact bytes. This decision authorizes neither history rewriting nor removal of a historical negative result.

For **future** bulk raw data, repetitive machine output and packaged archives, prefer an explicitly selected immutable, versioned artifact backend once its retrieval and retention contract is proved. A proposed artifact above 5 MiB, or a proposed batch above 25 MiB, triggers a documented storage review; these are review thresholds, not limits that silently exclude a required report or discard evidence. Until a suitable backend is selected and verified, retain the necessary artifacts in the existing repository or the already authorized durable destination and record why. A hash-only placeholder is insufficient.

Each future external artifact must have a committed manifest recording its purpose, source/experiment identity, exact byte length and SHA-256, media and encoding, immutable backend object/version identity, access requirements, retention owner, retrieval procedure and independently retained anchor. A packaged export additionally records the package digest and every member's path, length and digest. A changed artifact receives a new identity; an existing key must never be overwritten. Reports link to the manifest and explain which bulk bytes support which claims.

## Retrieval and verification contract

First obtain the expected artifact digest and investigation-history head from a previously retained trusted receipt or independent reviewer, not by accepting an unverified downloaded manifest's own claim. Retrieve the exact version into a disposable local directory; enforce manifest size and safe regular-file/member paths, then compare actual length and SHA-256 before any consumption. For a historical Git artifact, retrieve the file at the recorded commit, rather than a moving branch. A future backend must document an equally precise object/version retrieval command.

For a supported investigation export, retain both `investigation.sqlite3` and `history.json`, compare their manifest digests, and run the existing independent verifier from the pinned source:

```bash
python scripts/verify_investigation_export.py /absolute/path/to/verified-export \
  --expected-head "$externally_retained_head" \
  --expected-baseline "$registered_baseline_commit"
```

The verifier checks captured bytes, SQLite integrity and schema, event sequence and canonical hashes, predecessor chain, exact external head, artifact references and snapshots, and agreement with the history JSON. It does not authenticate the truth of self-reported claims or prove independent custody. Publication content review remains the separate [existing procedure](../../../2026-12-09-roadmap-implementation/workers/completion/recovery-publication-review-procedure.md). The still missing original export anchored at `f37f21b54f80a126f3af8db009e4819220f3844ea55812114fc4b5b5a27022a3` cannot be replaced with a new export or storage location.

## Acceptance before relying on an external backend

1. A clean checkout plus the committed recipe retrieves every required exact version, verifies its bytes and reproduces the relevant report or documented bounded analysis.
2. Tampered, missing, truncated, wrong-version and unavailable objects fail explicitly; redirects or mutable aliases cannot silently substitute newer bytes.
3. Retention, access rights, backup/restore and a second independent retrieval are demonstrated with retained receipts. Credentials are excluded from manifests and reports.
4. The intended source CI profile works from its declared inputs; optional research data is neither silently downloaded nor mistaken for an always available dependency.
5. Any later migration proposal inventories every existing link, anchor and manifest, proves exact-byte parity and rollback, and obtains authorization for the concrete migration. No migration is implemented by this ADR.

This closes the storage-design assessment in the supplied review. It does not claim that external hosting, migration, independent archival custody or long-term availability has been established.
