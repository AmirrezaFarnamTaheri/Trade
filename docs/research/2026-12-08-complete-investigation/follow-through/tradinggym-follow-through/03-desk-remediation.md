# Desk, export, venue comparison and review queue remediation

Status: IMPLEMENTED; TARGETED TESTS PASSED, 8 December 2026. Owner: /root/desk_remediation.

Scope: ARCH-01/02/04/06/07 and S01, roadmap R06/R07. Worktree: /workspace/scratch/d0ff2123179f/Trade-follow-through. Historical audit and research outputs are immutable.

Plan: inspect exact findings and current contracts; fix false evidence/assumption displays, allocator catalog parity, dynamic EN/FA results, comparable venue timestamps, incident export schema, and newest-first stable review pagination; verify auth, identity, translation, financial display and queue regressions. No funded actions, external writes, new dependencies or invented integration/user evidence.

Owned source areas: desk_projections.py; forward/research_dashboard.py; offline_review_journal.py; api/offline_reviews.py; api/desk.py; ui/desk-workspace.js; ui/operations.js; ui/workspace-config.js; narrowly necessary tests. Other owners must coordinate changes to these files.

## Checkpoints

- Created recoverable scope and status before source changes.

- Implemented source corrections for all six finding IDs. Incident schema v2 exports only fixed server-owned fields and omits arbitrary caller fields entirely. Allocator modes derive from the domain enum; integration is IMPLEMENTED with no verification receipt and readiness UNKNOWN. The illustrative calculator exposes all effective/defaulted inputs, fixed coefficients and no data lineage.
- Added newest-first rowid cursor pagination with an initial append-only membership boundary. Canonical verification and immutable triggers remain. UI requests bounded pages, exposes continuation and can traverse older previews; review states are current at each page read.
- Added receipt-age/skew policy and optional event-time validation for venue basis. Invalid, stale, future and excessively skewed observations suppress comparison. Exact Decimal basis text and source clocks are exposed. Display thresholds are 120 seconds age / 30 seconds skew for the recorder's default 30-second cadence; these are display policy, not validated execution eligibility.
- Added translated Desk/result/assumption labels, cached language-refresh rendering that preserves draft form elements, and stale asynchronous-result rejection. Added dedicated Python/API/Node regression fixtures, including 501 previews with a concurrent append and review.
- Targeted pytest run started; full log in 03-desk-pytest.log. No browser/layout success is claimed by the Node contract.

- Initial focused suite passed 38 tests. Nullable forward displays were then integrated with the ledger contract: no default NAV/cash/e-process, preserved zero, explicit qualification/valuation labels, separately labeled last mark. The 11-test new regression module passed after that integration. Ruff passed all seven owned Python files.
- Review found automatic Account polling would reset expanded review history; added explicit newest-refresh and pinned history traversal to preserve the cursor until user refresh. Node regression covers automatic poll retention and explicit reset.
- Chromium exists at /usr/bin/chromium. Extended the existing browser smoke Desk block for populated EN/FA results, 1280/375px overflow, label/live-region semantics, draft/focus preservation and bounded incident fields. Full smoke execution is being checked; no browser success claim yet.

## Final scoped handoff

All six assigned findings have source fixes and meaningful regressions. Final focused run: **38 passed in 2.74s**. Ruff passed seven owned Python files; owned-file diff whitespace check and browser smoke JavaScript syntax check passed. The new Node contract executes production Desk/queue and forward score functions, including null/zero valuation and pinned-history polling behavior.

Real Chromium smoke was attempted and failed before CDP startup: the launcher calls missing `/usr/lib/chromium/chromium` and exits 127. This is a concrete environment blocker, not a passed layout/accessibility result. The expanded browser assertions remain in `tests/browser_smoke.cjs` for a working host.

### Changed files

- `gym-core/src/gym/services/trading/desk_projections.py`
- `gym-core/src/gym/services/offline_review_journal.py`
- `gym-core/src/gym/api/offline_reviews.py`
- `gym-core/src/gym/services/forward/research_dashboard.py`
- `gym-core/src/gym/services/forward/dashboard_charts_js.py`
- `gym-core/src/gym/ui/desk-workspace.js`
- `gym-core/src/gym/ui/operations.js`
- `gym-core/src/gym/ui/operator-events.js`
- `gym-core/src/gym/ui/workspace-overview.js`
- `gym-core/src/gym/ui/workspace-config.js`
- `gym-core/tests/test_desk_projections.py`
- `gym-core/tests/test_desk_followthrough.py`
- `gym-core/tests/desk_followthrough_contract.cjs`
- `gym-core/tests/browser_smoke.cjs`

### Deliberate boundaries and limits

- Chromium launcher exists but its /usr/lib/chromium/chromium binary is missing; full browser smoke failed before CDP and UI assertions. No real-browser, axe, layout, or user-study validation is claimed.
- Venue age/skew limits are explicit conservative display policy (120s/30s), not calibrated execution eligibility; missing source event timestamps remain unknown.
- Incident v2 intentionally excludes all arbitrary caller fields and free text. Consumers expecting v1 payload copying must use the bounded v2 schema.
- Queue membership remains stable across append, while review state reflects each page read. Full historical integrity verification remains O(history) per page.
- Desk arithmetic remains synthetic and cannot establish strategy performance, prospective evidence, runtime readiness, or funded authority.

No git commit or external write was performed. Root owns integration and final delivery.

- Final ledger-agent contract confirmed. Forward presentation now also shows accounting_status, inference_status and last_marked_nav_basis; the diagnostic e-process is explicitly not a validated e-value. The combined 45-test portable/research/Desk run includes production forward renderer regression and passed.

- Later root verification installed Chromium141, but native startup failed at process-singleton socket creation with Operation not permitted (exit-6). See root receipt12-browser-startup-probe.json. Browser validation remains blocked; the earlier missing-binary observation describes only the initial attempt.
