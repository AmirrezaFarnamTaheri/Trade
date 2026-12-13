# Documentation hygiene and retention review

## Delivered changes

The [research index](../../../README.md) now distinguishes current operating guides from dated investigations and their source-bound results. The [maintenance and retention guide](../../../../maintenance-and-retention.md) defines the owners and evidence needed for source retirement, journal migration, archive restoration and documentation updates. The November 25 roadmap heading and opening notice identify its reported host state as historical; its research findings and checkpoint decisions are unchanged.

The [offline documentation audit](../../../../../scripts/audit_documentation.py) records a per-file hash and retention disposition for documentation/evidence artifacts, checks local Markdown navigation and supported anchors, and separately reports inline source-path advisories. It verifies all 143 frozen traceability source files against their recorded Git snapshot without enabling lazy network fetching. This inventory is a mechanical audit and retention register, not a claim of exhaustive semantic review of every historical statement.

## Historical recovery and navigation

One missing file was recovered exactly: `autonomous-finance/agents/02-portfolio/contracts.ts` from the retained complete research/reproducibility archive. Its 6,961 bytes have SHA-256 `95f637b9ae17b823bfda9d04e17027fed163786f6e15923b98e14211419e5340`, which matches the original specialist handoff manifest. The file remains a historical typed contract design and is not a runtime module.

The [reference-resolution sidecar](../../../reference-resolutions.md) and [machine-readable mapping](../../../reference-resolutions.json) add 13 exact navigation resolutions: seven canonical retained files matching archive members and six source-line anchors at the review's stated commit `6f2abe50d28773cd92a3d542c33056d0ceaf35dc`. This repairs copied package indexes and shortened current-source anchors without changing the historical reports. Uncommitted review-time differences remain unknown.

| Changed file group | Disposition and evidence |
| --- | --- |
| Research README | New current navigation that links each dated collection and preserves its qualification scope. |
| Maintenance and retention guide | New active guidance based on the native ownership, migration and immutable artifact contracts. |
| Reference-resolution Markdown and JSON | Additive historical navigation. Local targets are byte-matched to retained archive members; source anchors are checked at exact commits. |
| Restored portfolio contract design | Exact archive recovery, verified against the original handoff SHA-256. No reconstruction or new implementation claim. |
| Application roadmap notice and heading | Date the existing November 25 process/host claims; preserve the remaining original text. |
| Documentation audit script | Reproducible offline inventory and link/source-reference check. External URLs are not fetched; incomplete historical objects are reported explicitly. |
| Per-file audit output and this review receipt | Retain exact audited source, script identity, counts, current-link errors, mapping verification and all per-file dispositions. |

## Audit interpretation

The final JSON output retains every included file's path, byte count, SHA-256, category and disposition, plus each detected reference and its result. Current Markdown navigation is a strict gate. Fenced examples are ignored; unresolved bracket syntax is ordinary Markdown text unless its reference label is defined. Inline code paths are advisory because a report can intentionally name a removed module, future artifact, operator-local output or historical package layout.

The current unresolved inline-path cases were inspected. Mentions of the retired experiments README explain its retirement; the dated secret-scan record cites an original historical path; the future February checkpoint decision is a requested output rather than a present artifact; and the historical campaign's continuation plan is an operator-local recorded output. None should be replaced with fabricated files merely to make a path-existence counter green.

The existing historical-source register's 59 source mappings retain their original verified URLs and hashes. Some original Git objects are unavailable in an offline partial checkout; the new audit labels them `HISTORICAL_PIN_UNAVAILABLE_OFFLINE` instead of declaring a fresh verification. The 143 traceability source pins and 13 new resolutions are checked separately. A valid link or byte match does not revalidate the claim in the linked source.

The audit also detected the storage guide's new relative link to `paper-accounts.md` resolving under `gym-core/docs/` instead of the canonical repository `docs/`. Its owner received the concrete correction. The storage schema/ownership content remains owned by the persistence consolidation change; this task did not fork that guide.

## Reproduction and preserved boundaries

```sh
python scripts/audit_documentation.py --output /tmp/tradinggym-documentation-audit.json --verify-pins --strict
```

Run the command on the final integrated checkout after all documentation commits. The [retained audit](audit.json) and [validation receipt](validation.json) identify the actual run and parser limits. The script's output excludes itself from its own file inventory. Later code or documentation changes require a new run; a prior receipt is not promoted to a later source.

No historical report, frozen protocol, crosswalk input/output, reinforcement-learning decision, or protected checkpoint was edited to change an outcome. No evidence archive or raw failed result was removed. No live/demo data, native ledger, secret, backup or runtime database was moved. The 133 recommendation and 28 capability acceptance conditions remain distinct from this software and documentation cleanup.
