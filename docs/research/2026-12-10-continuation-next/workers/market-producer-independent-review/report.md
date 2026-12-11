# Independent native market producer review

## Final status

**All 19 independent cases pass in 13.68 seconds** against final author
correction `0a31caaa48e1f2f4a240757c81005e8dc53fa4b4`, independently applied as
`f4c28eb80fac932c1304e92e6ebe896b8d14de93`. The full receipt is retained in
`final-witnesses.log`; `receipt.json` pins the runtime manifest, source files,
four unchanged witness files and every retained failure/correction log.

The final source contains the producer corrections `b016736`, `ef813e7` and
`0a31caa`, shared controller correction `dccc830`, and the declared
order-projection dependencies `cd0670f`/`7d8e666`. These producer tests exercise
those dependencies only with their initial empty order state; they are not an
independent qualification of the new order-lifecycle implementation.

All confirmed findings in this report are corrected. Fresh acquisition again
validates the entire source path before freezing. Historical redelivery can
use the exact saved envelope without reopening retired market/evidence
directories. Final publication compares the already verified account head
and pending-operation state in the same SQL transaction, without reacquiring
the public account file lock. The request, source context, result scope,
original clocks and native observation IDs are bound to their original
registered derivation.

No production source was edited by the reviewer. All four final witness files
are byte-identical to their retained baseline commits. All work used
disposable local synthetic market/evidence/account fixtures. No network or
connected account operation was performed, no runtime guard or floor was
changed, and no broad-suite or trading-performance claim follows from these
19 finite cases.

## Current review status

The original source-kind defect is corrected by author commit `b016736`.
The reviewer independently applied producer implementation `a708fa2` and
source correction `b016736` as local commits `3720bd1` and `a2ad7d9`.
All six unchanged source witnesses pass in **0.27 seconds**, retained in
`source-corrected.log`.

The subsequent independent integration witnesses against that source produced
**6 failures and 3 passes in 13.26 seconds**. The baseline is retained in
`integration-baseline.log`. The author was notified and no implementation
files were edited by the reviewer.

Author correction `ef813e7ef53a57c336ea0c35eae90ea78191992d`, applied as local
`77b29b7` after shared controller correction `dccc830`, passes all **17
unchanged independent cases in 12.46 seconds**. This includes the six source,
nine integration and two missing-directory recovery cases. The passing log is
`corrected-witnesses.log`. Two additional correction-boundary cases exposed
the path and lock-order regressions documented below; the final 19-case run
independently verifies their correction as well.

## Source slice baseline

Pinned source: `cacdc7e` (`Derive bounded native closed-bar signals from original
market receipts`). Six independent source witnesses produced **1 failure and
5 passes in 0.33 seconds**. No author fixture was imported and no production
source was changed by the reviewer. The baseline uses the native `MarketDB`,
its instrument/book APIs, an actual published watermark, and its immutable
frozen snapshot.

### Confirmed instrument-kind defect

The producer accepts a Wallex `BTCUSDT` row whose stored instrument kind is
`FUTURE`, despite requiring spot instruments. `DataPortal.instrument` creates
an `InstrumentId.wallex` from the row's base/quote values and assigns the
default `SPOT` kind, so checking that derived object's kind does not verify
the archived declaration. The same adverse Nobitex row is refused correctly.

The existing autonomous market preflight explicitly compares the stored
instrument kind with `SPOT`; the producer should require the same exact
stored declaration. This also avoids silently inventing an instrument from
the Wallex fallback when metadata survives without an instrument row.
The finding concerns native archive interpretation, not a claim that either
named venue currently offers this synthetic instrument type.

### Positive witnesses

Five positive cases confirm that:

- An explicitly non-spot Nobitex instrument is refused.
- Original market clocks survive evaluation. The last closed bar ends at
  09:05 UTC and closes at exact synthetic mid-price `129.5`; the quote at
  09:05 has bid `130` and original event time two seconds earlier. The quote
  at the bar boundary does not change the already closed bar. Existing BTC
  inventory changes the declared EMA action to `HOLD` without inventing
  historical fills.
- A missing minute is not interpolated into a continuous bar window.
- Duplicate native quote receipt timestamps are refused as ambiguous.
- A new evaluation cannot refresh an expired original closed bar.

## Reproduction

```bash
PYTHONPATH=/workspace/scratch/ccc213fb78bf/Trade-market-producer-review/gym-core/src \
TMPDIR=/workspace/scratch/ccc213fb78bf/test-tmp \
/workspace/scratch/ccc213fb78bf/Trade/gym-core/.venv/bin/python -m pytest -q \
docs/research/2026-12-10-continuation-next/workers/market-producer-independent-review/source_witnesses.py --tb=short
```

The original failure output is retained in `source-baseline.log`. The complete
producer service and its account/input recovery integration were not part of
that initial pinned source slice. Their subsequent review follows below.

## Integration findings

All adverse integration records retain real native registry hashes and
ordinary immutable storage. The witnesses interpose at record publication;
they do not edit an existing journal entry, disable retention triggers or
claim that an unmodified validated input file can directly forge a receipt.
The issue is semantic consistency across separately stored native contracts.

### A derived signal can be rebound to changed canonical capital

The producer first registers its frozen source/derivation for account state A.
After the final current-account preflight, the witness interposes once at
envelope construction. It advances the canonical account through an ordinary
no-action decision to state B, then substitutes B's state ID and revision in
the outgoing `source_context`. The producer saves the envelope with valid
report/input hashes. The controller admits this input and completes a native
BUY against B, although the original producer registration and holding
evaluation are bound to A.

`verify_producer_input` compares current capital to the outgoing context and
compares the envelope to its saved result, but does not compare the context
to the original producer registration. `_response` checks report hashes only.
The shared readback/admission boundary must require the registered account
state/revision rather than permit a consistent result/context pair to replace
them. The witness accepts refusal either at producer publication or at native
controller admission, and requires that capital not advance beyond B.

### Source provenance and time controls can diverge from the derivation

Three separately parametrized witnesses alter a single outgoing context field
at first envelope construction: the frozen market snapshot hash, original
closed-bar availability timestamp, or maximum bar-age budget. Each mutated
envelope is saved with valid hashes and returned without refusal. The exact
context must be derived from and checked against the registered source,
request and original bar clocks. Having an internally consistent envelope
hash does not establish that it describes those original records.

### A result can carry another producer or account identity

Two publication witnesses retain the correct result parent and report but
change the result's `producer_id` or `account_id`. The producer returns both
as successful saved output. Result identity must be bound to the registration
and its canonical account independently of matching family, type and store.

## Positive integration witnesses

One test completes the native path from a real frozen synthetic market through
native EMA computation, a native evidence receipt, producer delivery,
controller acquisition and one canonical BUY. Producing the input leaves the
financial account exactly unchanged. After the BUY, available USDT plus the
exact filled principal and fees equals the original 200 USDT, and credited
BTC equals the exact filled base quantity. Recovering the completed cycle two
days later after deleting its source snapshot causes no second financial
effect or evidence receipt.

A second test loses input delivery after saving the producer result, then
deletes the mutable market database and moves the clock beyond expiry. Exact
delivery recovery returns the original envelope and publication clock without
refreezing, adding evidence or changing the account.

The third test uses two instruments with different last closed-bar times.
BTC's original bar is current while ETH's original bar is one minute older,
although both have fresh quotes. The producer preserves the older bar time in
the consumer context. Two seconds later, the controller refuses the input
under the original 61-second bar-age bound and leaves capital unchanged.

An initial run (`integration-initial-fixture-log.txt`) had two reviewer fixture
failures because a read-only evidence query ordered by an absent `seq` column.
The query now orders by observation ID. No product assertion changed, and the
six semantic failures persisted in the corrected baseline.

Integration reproduction uses the same environment as above with
`integration_witnesses.py` in place of `source_witnesses.py`.

## Separate original-directory recovery finding

Two additional independent cases in `directory_recovery_witnesses.py` produced
**1 failure and 1 pass in 1.29 seconds** against the same `b016736` runtime.
The saved-output test first loses delivery after the producer result is
durably written. It then removes the original mutable market directory and
moves the clock two days forward. Exact redelivery fails before looking up
the saved result because `produce_paper_controller_input` requires the
original market directory to exist while normalizing paths. The immutable
saved envelope is already sufficient for historical redelivery, so this
unnecessary external-directory dependency is a recovery defect.

The separate first-acquisition test verifies the appropriate opposite
boundary: a never-registered request must refuse an absent market directory
and create no producer registration. Recovery should not weaken that initial
acquisition rule, change the original source path identity or refresh clocks.
`directory-recovery-baseline.log` preserves both outcomes. This check uses
only disposable local fixture directories and no network or connected
account operation.

No trading performance, strategy qualification, data authenticity, live venue
execution or funded authority is established by these finite PAPER tests.

## Correction-boundary findings at ef813e7

Two narrow independent cases in `corrective_boundary_witnesses.py` fail in
**2.85 seconds**, as retained in `corrective-boundary-baseline.log`.

First, deferring source-directory normalization for historical recovery also
removed the initial-acquisition `safe_path` check. A new producer request now
accepts a symlinked market directory because the freezer checks the final
`market.db` file but not its ancestors. The witness renames its own local
synthetic source directory, inserts a directory link, and expects the same
first-acquisition refusal that existed before this correction. Allowing old
saved-result delivery without a source directory must not weaken new-source
path admission.

Second, the new atomic result publication opens `BEGIN IMMEDIATE`, then calls
the public account reader, which acquires `persistent-paper.lock`. Ordinary
native writers acquire that file lock before beginning their SQLite
transaction. The witness reproduces the reversed order with another local
thread that holds the canonical file lock and attempts only a SQLite write
transaction followed by rollback. It makes no financial entry or account
request. Under the correction, that writer fails with
`OperationalError: database is locked` while the producer waits for its file
lock. The witness uses a bounded 250 ms SQLite wait to expose this lock cycle
promptly; production lock/timeout settings are unchanged. Final publication
must use a consistent lock order or compare the current head inside the
existing SQL transaction without reacquiring the public account file lock.
