# Independent recurring PAPER controller review

## Result

Nine independently authored cross-layer scenarios pass on source
`fa052d447fbc057517cd88b0b2dd98f192cd12ba`. The review identified one real
admission defect, demonstrated by two unchanged failing witnesses. Author fix
`57658ce` corrects that defect. This receipt does not establish profitable
strategy behavior, external venue execution, authenticated producer rights, or
an installed long-running host.

## Pins and retained failures

- Original combined source: `ff0cd4debadc968c4b8f05a61ba0e1b88e5e334e`.
- Author correction `57658ce`, cherry-picked independently as
  `aeda0bdafcb8796372da9f01746f00915cdb33e3`.
- Treasury chronology correction `561ce6d`, cherry-picked as
  `fa052d447fbc057517cd88b0b2dd98f192cd12ba` before the extended review.
- `initial-freshness-witnesses.py` preserves the original two witnesses.
- `baseline-witnesses.log`: both fail on the original source (5.33 seconds).
- `freshness-corrected-witnesses.log`: both pass unchanged after the author
  correction (3.09 seconds).
- `final-witnesses-v3.log`: all nine extended cases pass (20.20 seconds).

The confirmed defect occurred after PREPARED had been saved but before native
DECISION registration. On resume, the prepared branch did not revalidate the
source's maximum age or declared rights expiry. An input could therefore expire
while paused and still cause a new canonical account effect. The correction
rechecks those conditions before first native registration. A separate witness
confirms that an already committed native effect remains recoverable after
expiry without repeating its economics.

## Independent scenarios

| Scenario | Expected behavior | Result |
|---|---|---|
| PREPARED, no native registration, source age expires | Refuse before native effect; preserve original account | Pass |
| PREPARED, no native registration, source rights expire | Refuse before native effect; preserve original account | Pass |
| Acquired input removed from producer inbox | Recover original acquired bytes and digest from canonical journal | Pass |
| Treasury reserve change interleaves after preparation | Reject stale account revision without registering a native decision | Pass |
| Pending treasury transfer | Refuse trading before registration; later explicit ACK remains usable | Pass |
| Native commit precedes controller-result crash | Recover original result after two days without repeating native execution | Pass |
| Manual decision at exact rolling-window boundary | Expire its count; exclude treasury actions from trading decision count | Pass |
| Two instruments with fractional principal rounding | Total actual gross principal stays within 200000 quote quanta | Pass |
| Bridge plus manual decisions before controller cycle | Charge both canonical decisions and actual prior principal to shared budget | Pass |

The two-instrument test uses an independent integer bound of 199000–200000
quote quanta rather than repeating the implementation's sizing formula. The
shared-budget test reconstructs gross principal from committed native fill
quanta, requires both prior state IDs, and leaves exactly 2000000 quote quanta
of capacity for the next controller cycle. Fees are explicitly excluded by the
current principal-budget contract and are checked as such.

## Fixture corrections, kept visible

The extended fixture initially provided a nine-decimal price to a strict
six-decimal quote contract, reused the bridge's request ID for a separate manual
decision, and scheduled a new decision before the simulated predecessor's
financial journal was through. These fixture errors were corrected with valid
six-decimal prices, a distinct request ID, and a decision clock after the actual
predecessor journal-through time. An intermediate correction imported a time
parser from the wrong module; it now uses `datetime.fromisoformat`. Earlier
logs are retained (`expanded-witnesses.log`, `bridge-budget-witness.log`,
`final-witnesses.log`, `final-witnesses-v2.log`). None of these corrections
weakened the final assertions or changed production code.

## Scope and reproducibility

The independent scenarios invoke the actual controller cycle and native account
services through the author's inline worker test seam. This keeps the reviewed
checkout authoritative; the production isolated child uses `python -I`, which
does not honor a checkout's `PYTHONPATH`. Actual isolated-process and CLI
coverage remains the responsibility of the combined-source integration suite.
The review does not duplicate that claim.

From `gym-core` in this review checkout:

```bash
TMPDIR=/workspace/scratch/ccc213fb78bf/test-tmp \
PYTHONPATH=/workspace/scratch/ccc213fb78bf/Trade-controller-independent/gym-core/src:/workspace/scratch/ccc213fb78bf/Trade-controller-independent/gym-core \
/workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q \
../docs/research/2026-12-10-continuation-next/workers/controller-independent-review/witnesses.py
```

Review also traced account-wide rolling history, scope/identity binding,
consumed signal IDs, acquired-input retention, native-result recovery before
freshness, and expected-revision protection. No additional confirmed controller
defect remains from this independent review. Treasury corrections were authored
by this reviewer and independently reviewed by a different worker; this receipt
does not claim independence for treasury implementation.
