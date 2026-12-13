# Independent workspace and portfolio-evidence review

Reviewed source: initial workspace/controller integration `fe3ba1a`, updated intelligence and treasury integration `ff0cd4d`. Independent read-surface witnesses were authored in an isolated worktree. The workspace author repaired the confirmed defects in `f965152`; the reviewer applied that unchanged correction as `f280377`.

## Findings and correction

Four independent witnesses failed on the reviewed source:

1. A treasury assessment with ACTIVE access remained labelled current after the explicitly declared access expiry, while the broader assessment expiry remained in the future.
2. A clock moved back to after assessment consumption but before its immutable publication still labelled the assessment current.
3. An assessment whose original facts exceeded their declared observation-age limit remained current under the longer request expiry.
4. An interrupted, registered treasury instruction before state promotion blocked native trading but was absent from the workspace's pending-decision and pending-movement view.

The correction bounds current status by actual consumption/publication, access expiry and observation age without rewriting the historical report. It also exposes the existing native common pending-operation guard, including treasury instructions, and counts all pending operations in the UI. The original trade-only field remains available.

The unchanged seven baseline witnesses pass after correction. An additional integration witness confirms a posted payment remains split into available cash, protected reserve and in-transit principal. Its exact integer oracle is 699,999,998 available +199,999,999 reserved +100,000,001 in transit =999,999,998 quote quanta after a two-quantum fee. No in-transit balance is relabelled available or silently credited to a destination. Final independent result: **8 passed**. Both existing UI tests also pass, checking escaped values, large exact decimal display, historical/current labels, request selection races and failed refreshes.

## Reviewed behavior without another confirmed defect

The portfolio-evidence path keeps native receipt availability and source-use checks separate from user declarations. Source conflicts and withdrawal produce evidence gaps. Exact old receipt retrieval remains historical, while a fresh request sees a later withdrawal. Gross holding exposure includes available/reserved/transit/unsettled assets and excludes balanced-ledger contra accounts; it explicitly does not claim spendable cash or net NAV. Missing marks leave total/share unknown and unknown exposure remains visible in declared review queues, including zero-capacity waiting lists. Overlapping event exposures are not summed as independent losses. No financial target netting or STRAT-04 qualification is granted.

The workspace checks owner/mandate scope against initialized native accounts and reads a single journal snapshot under the canonical account lock. It preserves per-asset units and classes instead of fabricating cross-asset values. The UI escapes account, status, balance and retained evidence text in text contexts and invalidates outstanding responses when the form selection changes. The evidence-review publication transaction rechecks its exact canonical source state after source resolution, refusing a raced financial revision.

This review covers the named read surfaces and their temporal, cash, source and rendering interactions. It is not a full audit of every historic module, an authenticated account statement, actual provider rights verification or installed-host qualification. Baseline failures, unchanged witnesses and corrected logs are retained alongside this report.
