# Canonical PAPER order continuity implementation receipt

## Result and source

Runtime freeze: `e756e28`, on top of `21b49f4`, `7d8e666` and contract checkpoint
`cd0670f`. The worktree began at combined source `62bf4c7`. The public API is
`gym.services.paper_order_actions.apply_paper_order_action`; the exact schema and
supported operations are documented in `contract.md`.

Orders now persist as native pending account state across revisions. The slice
uses the existing planner, risk policy, capital leases, `WorkflowOMS`, FIFO lots,
and `FinancialStore`. It introduces neither a second financial ledger nor an
external trading transport. Normal decisions still refuse unresolved orders
before registering a new operation.

The current source implements:

- One explicitly proposed native order at admission, with bounded lease and
  fill count, current treasury/access binding, original source/evidence capture,
  and immutable account/predecessor/request identity.
- Working, unknown-send, known-unsent, partial-fill, cancellation, terminal,
  settlement and safe-unsent-void lifecycle steps across separate revisions.
- Cancellation acknowledgment that preserves holds; terminal and balance/fill
  reconciliation that releases only the exact residual.
- Same-instrument, same-side replacement only after native CLOSED/SETTLED state,
  with fresh evidence, risk, account capital and access checks.
- Exact cumulative BUY-ceiling/SELL-floor principal, per-fill fee ceiling, and
  native FIFO basis and clearing for partial sales.
- Native quarantine retention in an explicitly versioned snapshot format;
  impossible observed economics cannot mint funds or release holds.
- Public pending order IDs and native lifecycle, cancellation, settlement,
  residual-hold and reconciliation detail derived from the verified snapshot.
- Controller rolling history that charges one admitted decision and only newly
  committed partial-fill principal. Acknowledgments and historical cumulative
  fill reports do not create turnover.
- Revision headroom so optional observations cannot consume the minimum steps
  needed to close an admitted order within the current account bound.

## Validation and retained witnesses

| Source or stage | Evidence | Result |
|---|---|---|
| Initial contract/implementation | `initial-tests.log` | 1 passed, 6 fixture failures from a locked bid/ask book |
| First runtime checkpoint | `core-tests.log` | 7 passed in 29.77 seconds |
| Recovery/access extension before TTL correction | `lifecycle-recovery-tests.log` | 17 passed, 1 real lease-expiry failure |
| Actual native TTL correction | `lease-correction-tests.log` | Both short/normal lease cases passed in 8.60 seconds |
| Frozen `21b49f4`, all order and selected existing regressions | `focused-regression-tests.log` | 72 passed in 127.92 seconds |
| Hostile coherent FILL-lineage baseline | `fill-lineage-baseline.log` | Failed as expected on `21b49f4` |
| Corrected lineage source, original witness plus all 25 new cases | `transition-binding-tests.log` | 26 passed in 81.21 seconds |

The 72-case run covered new order contracts/lifecycles/recovery, persistent
accounts and their recovery, treasury reserves/access, controller policy budgets
and native OMS invariants. The final targeted run covers all changed order
semantics plus the exact hostile witness. Counts overlap and are not additive.

Meaningful independent arithmetic expectations include a 1 BTC buy at 100 USDT
with a 0.1% fee: 100000000 principal quote quanta, 100000 fee quanta, and
100100000 lot-basis quanta. A 0.75 BTC sale from a 2 BTC lot with 150 USDT basis
leaves 125000000 base quanta and 93750000 basis quanta; its 74925000 net quote
quanta remain in clearing until settlement. Two 0.25 BTC fills at 1.000001 USDT
produce principal quanta 250001 and 250000, with 251 fee quanta each. These
expected integers are explicit in the tests.

Recovery tests interrupt after a private native fill commit, after canonical
publication but before returning, and race both identical and different
requests. They verify one authoritative revision/effect, frozen historical
consumption, blocked interleaving while registration is unfinished, and exact
completed recovery without rerunning the engine. A reduced test-only revision
budget verifies that optional observations are refused while terminal and
settlement closure remain possible; the production bound was not increased or
weakened.

## Defects found and corrected

The first implementation passed `lease_seconds` to expected lock duration while
retaining the previous adapter's 60-second lease TTL. The 1-second lease witness
showed that a later known-NOT_SENT resend was incorrectly permitted. The actual
native `CapitalBudgetRequest.lease_ttl_seconds` now uses the declared value for
explicit orders. Normal synchronous decisions retain their existing TTL.

The initial lineage verifier bound scope, original admission, request digest and
planned report hash, but did not compare the claimed operation against the
native before/after effect. The retained hostile witness appends a coherently
hashed new FILL request claiming 2 BTC while reusing an earlier 1 BTC fill's
account snapshot/report. The read incorrectly accepted it. The correction
reuses the native lifecycle transition function, requires new native transaction
growth, and checks exact new fill quantity, principal, fee, observation identity,
consumption and receipt. Non-fill actions cannot charge old principal, and
quarantine must preserve prior economics while adding a native break.
`fill-lineage-witness.py` is preserved unchanged; an identical copy is in
`gym-core/tests/test_paper_order_lineage.py` for routine regression coverage.

No native invariant, access gate, precision rule or test threshold was relaxed.
The earlier locked-book fixture was changed to a valid explicit spread. It was
not a production defect.

## Static checks and remaining scope

Scoped Ruff passes for every changed source and test. The complete complexity
ratchet reports zero functions above its unchanged ceiling of 20. Whole-tree
Ruff detects one pre-existing import-order problem in
`scripts/refresh_hourly_candles.py`, present unchanged at `62bf4c7`; the original
failure is preserved in `final-ruff.log` and the file was not edited in this
slice. `scoped-ruff.log` and `final-complexity.log` retain the passing checks.

This contract remains explicit local PAPER simulation: fills use the admitted
limit and declared quote fee, source authenticity is not established, and no
venue account, transport, live fund authority or profitable strategy is
qualified. Quarantines remain blocking; the protected signed-resolution system
has not been weakened with caller-declared per-request keys. Broader crypto and
USDT/TMN execution dependencies are recorded separately in
`instrument-extension-audit.md`. The current 128-revision bound is unchanged by
this slice; subsequent durable-history work must preserve native ancestry,
quarantines, operation identities and the closing-capacity invariant.

## Reproduction

From `gym-core` in this checkout, using the restored pinned root environment:

```bash
TMPDIR=/workspace/scratch/ccc213fb78bf/test-tmp \
PYTHONPATH=/workspace/scratch/ccc213fb78bf/Trade-paper-order-continuity/gym-core/src:/workspace/scratch/ccc213fb78bf/Trade-paper-order-continuity/gym-core \
/workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q \
tests/test_paper_order_actions.py tests/test_paper_order_recovery.py \
tests/test_paper_order_lineage.py
```
