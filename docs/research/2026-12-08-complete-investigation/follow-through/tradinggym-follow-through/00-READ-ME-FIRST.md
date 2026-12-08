# TradingGYM follow-through — final evidence package

Date: 8 December 2026. Start with TradingGYM-Follow-Through-Report.pdf or the matching Markdown narrative. The complete 157-item disposition ledger is supplied in CSV, JSON and Markdown. The 48 closed scoped records and 109 conditional records overlap; these are not independent defect or completed-study counts.

## Authoritative final receipts

- 17-accepted-verification.json: passing default and native-kernel whole suites, final coverage and the separately re-executed test-only assertion update.
- 17-accepted-source-manifest.json: final source/test/config hashes.
- 09-final-mutation-summary.json and09-final-mutation-ledger.json/.csv: complete 1,425-ID historical mutation review; no missing, duplicate or untriaged ID.
- 09-final-ledger-validation.json: ID union,CSV/JSON parity and evidence/hash verification.
- 05-forward-data-results.json and05-forward-engine-manifest.json: final 449-file source/runtime identity and affected tests.
- 10-documentation-verification.json and10-software-license-evidence.zip: current/historical documentation checks and retained license evidence.
- 15-independent-integration-review.md/.json: independent before/after financial-statistical boundary probes.
- 19-delivery-record.json: final local code commit,tree andpatch/bundle hashes.
- 19-remote-approval-block.json: GitHub publishing was rejected with “user rejected MCP tool call”; no remote branch or CI was created.

Earlier failed,partial and intermediate receipts are retained for chronology. In particular,17-final-verification.json is the earlier mixed-environment attempt, explicitly superseded for acceptance by 17-accepted-verification.json. Read the latter for final results. The actual initial failures were diagnosed and retained; they were not relabeled passing.

## Code

The complete code change is supplied separately as TradingGYM-Follow-Through.patch and TradingGYM-Follow-Through.bundle. Local branch: research/follow-through-2026-12-08. Final commit: 3ffad5a060a6a8b62f13c30b3d04fdda9f98f78a. Base: 3459570ee606ccaf9a794bd7588503891012242f. The bundle preserves the exact commit and requires that base. No source changes from the later autonomous-system investigation are included.

In a clone that already contains the base, import the bundle into a new review branch:

```bash
git fetch /path/to/TradingGYM-Follow-Through.bundle HEAD:review/tradinggym-follow-through
git switch review/tradinggym-follow-through
```

Alternatively, apply the two-commit patch on a new branch at the base:

```bash
git switch -c review/tradinggym-follow-through 3459570ee606ccaf9a794bd7588503891012242f
git am /path/to/TradingGYM-Follow-Through.patch
```

The reports and analysis artifacts are preserved here. Rebuildable environments, build caches,working mutant clones and the Git-backed code delivery are excluded from this evidence archive. Exact mutated expressions,patches, hashes, logs and the relevant experimental frozen references remain included. The nine source records used by the 157-item reconciliation are also included at their original relative paths.

## Remaining conditions

Native Windows, real browser and same-head remote CI are unverified. Actual market rights, fresh independent observations, owner recovery/custody, user-task observations, policy choices, the 8 February 2027 checkpoint and funded authority remain explicit conditions. The negative external-engine comparison, GRU representation test and queue telemetry are synthetic/bounded results with declared limits.
