# Maintenance and retention

Maintain one current owner for each runtime operation and retain the evidence that explains how it reached its present form. Removing an unused runtime wrapper, preserving a frozen reproducer, and migrating an account journal are different actions with different verification requirements. File count alone does not establish duplication or safe deletion.

## Current guidance and historical records

Current behavior starts in [current ownership](current-ownership.md), the [PAPER account guide](paper-accounts.md), and the [application documentation](../gym-core/docs/README.md). The [research index](research/README.md) separates current guidance from dated investigation packages. The [historical source index](historical-source-index.md) and [additional reference resolutions](research/reference-resolutions.md) provide navigation when source has moved.

| File or record | Default disposition | Evidence needed before changing its role |
| --- | --- | --- |
| Current guide or ownership index | Update the active command, source owner and bounded behavior together | Inspect the public parser/service and check all new local links. State the actual schema and migration path. |
| Native runtime module | Keep one authoritative owner; remove or redirect competing dispatch only when its consumers are accounted for | Inventory direct imports, public commands, action/API bindings, tests, scripts and documented entry points. Verify affected behavior at the new source. |
| Compatibility entry point | Retain until its consumer and retirement contract is explicit | Identify source, external script and installed-host consumers. Preserve signatures and receipts while supported. A name resembling an older module is insufficient evidence of redundancy. |
| Frozen investigation, protocol, decision, raw result or command log | Preserve bytes and their source/input/runtime references | Add a dated correction or navigation sidecar. Keep original failures and rejected alternatives. |
| Registered experiment reproducer | Keep isolated under its evidence collection | Reproduce in a disposable copy with recorded dependencies. A path adaptation is a new wrapper, not a silent edit to the frozen script. |
| Evidence archive and manifest | Retain together | Verify the archive hash, member paths and recorded member digests before restoring a missing file. Keep the restoration receipt. |
| Generated current audit or inventory | Regenerate from its declared source; retain the command and limits | Do not label a generated inventory as exhaustive semantic review. Distinguish current and historical references. |
| Temporary tool cache or disposable test output | Remove when it has no required consumer or retained evidence role | Confirm it is outside live/demo stores, native ledgers, credentials, backups, immutable runs and signed recovery evidence. |

Do not change a protocol's acceptance threshold to match an observed result. The original recommendation/capability crosswalk, its 143 pinned sources, the reinforcement-learning no-adoption decisions, and the funded-path checkpoint retain their own authority. A cleanup does not grant strategy qualification or convert declared PAPER facts into authenticated observations.

## Keep the design small

Use the existing domain contract, service and storage owner when they can express the new behavior. Prefer a direct function or a small extension over a new layer, factory, generic framework or configurable abstraction for one use case. Add a module only when its responsibility and change boundary are genuinely distinct; consolidate tiny forwarding helpers and duplicate constants when their consumers are known. Apply this at every scale: architecture, module boundaries, classes, functions, data structures, validation, tests, comments and documentation. Compare the maintenance cost of alternatives, not only line count. Complexity is warranted when it materially improves correctness, safety, performance or maintainability; keep financial invariants, recovery paths, required tests and supported interfaces even when a shorter implementation would weaken them. Avoid speculative abstractions, unnecessary options, redundant validation and duplicated explanation.

Maintain one current operational guide and ownership map. Record verification in the existing checkpoint delivery or commit receipt; do not create another overlapping report or copy a complete historical package into the repository for each increment.

## Names, comments and compatibility

Name modules for the capability they own, types for the contract they represent, and helpers for their observable operation. Keep orchestration separate from domain rules. Prefer direct imports from the authoritative owner; compatibility modules should re-export the same implementation rather than wrap or copy it. Remove a private one-call wrapper when no supported consumer depends on it. Do not rename serialized identifiers, strategy names, command flags, record types or source-pinned protocol fields as cosmetic cleanup.

Comments explain constraints, units, non-obvious decisions and failure behavior, not editing history or conversations. Keep current instructions in the current guides. Preserve frozen reports, independent findings and acceptance receipts in their dated collections; write a concise correction or index rather than rewriting the evidence. Run the [interface inventory](../scripts/inventory_public_interfaces.py) before retiring aliases; inspect observed repository references and verify any real external consumers separately.

## Journal and archive ownership

Use the [storage guide](../gym-core/docs/storage.md) for schema-specific procedures. Operational journals use SQLite transactions; collector raw segments retain their compressed original bytes and SQL references; portable research results remain immutable files. These formats have different jobs and do not require a universal JSON-to-SQL migration.

Canonical PAPER accounts, their action registrations/results, paged financial snapshots and research receipts share the experiment journal. Paired transfer legs belong to one atomic operation. Snapshot pages may be referenced by multiple retained manifests and accounts within the same store. Do not remove an apparently old state, result, page or manifest based only on age or one account's latest revision. No garbage-collection command is introduced by this cleanup.

The explicit PAPER history migration is additive. Legacy state/report identities remain readable; later revisions use content-addressed pages and bounded lazy history. A completed migration does not turn finite capacity into unlimited history. Use the native storage inspection command to verify lineage and referenced page hashes, and retain its stated limits. Pending operations keep their original request/source/runtime identity through migration; resume the exact request when the native contract permits it.

Secondary journals (external observations, venue facts, probe budgets, offline reviews, trial attempts, public fair-price marks and holdout looks) use the same fixed-DDL layout validator as the primary storage owners. Reject substituted guards, missing required objects and foreign layouts before changing journal settings. Preserve existing schema versions, including the historical unversioned holdout ledger. Do not repair unknown layouts by silently creating missing triggers. A structural check does not authenticate stored facts or cover every table constraint.

For backups of active SQLite stores, use SQLite's backup API or the established backup service. Copying only the main file while a writer is active can omit committed WAL frames. Preserve raw-segment manifests, archived segment locations and dataset pins with the data they reference. A decryptable archive alone does not establish independent retention or successful recovery on the intended host.

## Offline documentation audit

From repository root:

```sh
python scripts/audit_documentation.py --output /tmp/tradinggym-documentation-audit.json --verify-pins --strict
```

The [audit script](../scripts/audit_documentation.py) inventories tracked and nonignored Markdown plus documentation/evidence artifacts, hashes each included file, assigns a retention disposition, checks ordinary local Markdown links and supported heading/source-line anchors, and reports standalone inline-code source paths separately. The output excludes itself to avoid a recursive hash dependency. The retained [documentation review](research/2026-12-10-review-completion/workers/documentation-hygiene/report.md) identifies the audited source and actual results.

Strict mode fails for broken current Markdown navigation or mismatched available traceability source bytes. Historical links with a verified sidecar mapping retain that mapping. Unresolved historical references and inline-path advisories remain in the JSON register; they are not silently counted as valid current links. The parser covers ordinary inline/reference Markdown and ATX headings, ignores fenced examples, and does not validate arbitrary generated HTML or every Markdown extension.

Pin verification reads local Git objects with lazy network fetching disabled. A shallow or partial checkout can report an unavailable historical object; that is an explicit evidence limitation, not a hash match. The audit does not fetch external URLs, run reproduction code, inspect operator databases, authenticate a report, certify an installation or verify trading readiness. Run it again on the final integrated checkout after source moves and documentation merges.

## Recording a safe maintenance change

Record the old owner or artifact, the proposed disposition, its consumers, the source/version boundary, and the verification performed. Keep current navigation accurate without making dated evidence pretend to describe the latest checkout. When a missing historical file is recovered, require the original bytes or a matching recorded digest. If the original artifact cannot be recovered, retain the limitation and a truthful pointer; do not synthesize a replacement receipt.

## Local content-addressed historical staging

The [staging and restore tool](../scripts/stage_historical_evidence.py) verifies the frozen publication manifest against an independently supplied SHA-256, stores payloads by digest, and restores to a fresh destination without changing the source. Use `stage`, `verify` and `restore` with `--help` for the exact parameters. Work only in dedicated directories on a trusted filesystem without concurrent untrusted writers. Archive members are verified without extracting them. The [roadmap continuation receipt](research/2026-12-10-roadmap-closure/README.md) records the exact collection and actual restore. Local staging alone does not permit pruning: obtain independent custody, retention/rights review and tested recovery before any deletion.

## Current structural inspection

Run `python scripts/audit_repository_structure.py --output /tmp/tradinggym-structure.json` from repository root. The [structural audit](../scripts/audit_repository_structure.py) includes tracked source, scripts, native code and task entry points. It identifies exact bytes and normalized Python bodies, including a separate advisory for shorter substantive bodies and possible imports in module/class execution. Deferred edges, dynamic imports, semantic overlap and external consumers need separate investigation. See the [current architecture checkpoint](research/2026-12-10-architecture-ownership/README.md) for the actual scoped outcome. Do not remove a migration or a historical duplicate solely to make counts smaller.
