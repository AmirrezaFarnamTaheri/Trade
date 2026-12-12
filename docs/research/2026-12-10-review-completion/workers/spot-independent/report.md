# Independent versioned spot contract review

Reviewed original source: `48d52765f33119c085bf0fc5691877914b255a2c`.
Corrected source verified: `6a35833`.

The review follows the new account/decision `/2` contracts through declared
instrument decoding, opening inventory, canonical simulation, native admission,
fill observations, FIFO accounting, cancellation/settlement, evidence capture and
historical state readback. Source modification belongs to the coordinator; this
review supplied independent public-API counterexamples and retained their original
assertions.

## Spec findings

### S1: invalid immediate simulation contracts registered before failing

Two independent cases were reproduced: a contract valid at the decision cutoff
but expiring one second later, before modeled settlement; and a declared
one-fill instrument used with the two-fill late-delivery simulation. Both calls
raised after appending a persistent `DECISION` registration and `FAILED_ATTEMPT`.
Financial state stayed unchanged, but the unfinished invalid request blocked new
account operations and could never succeed on exact retry. The unchanged witness
asserts that rejection leaves the complete event sequence unchanged.

The correction checks immediate-simulation contract duration and fill capacity
before new persistent or isolated registration. It deliberately keeps native
durable order admission separate: an order admitted while the terms are valid
can still record actual later fills and settlement against those original terms.
Both original failures now pass. Two additional isolated public-API witnesses
confirm no registration is created by these invalid requests.

### S2: instrument exponent exceeded the canonical planner's bound

The original decoder admitted `base_exponent=19` during initialization although
the downstream planner accepts only zero through eighteen. The account therefore
accepted terms that ordinary decisions could not use. The underlying scale
primitive itself has no maximum, so the new boundary also needed a finite upper
bound before computing powers of ten. The independent witness uses harmless
nineteen; no resource-exhaustion experiment was run.

The correction rejects unsupported exponents before scale/quanta arithmetic or
journal creation. The unchanged initialization witness now passes. The
coordinator separately added negative, boolean and very-large-exponent cases.

### S3: valid high-precision fills could not reach terminal settlement

An eighteen-decimal asset at a one-USDT ask admitted exactly
`100502512562814070000` base quanta. Two legal fill observations committed that
entire quantity. The next terminal observation failed because the old observation
schema capped total filled quantity at `10**20`; its settlement field had the
same cap. The new instrument contract therefore admitted a working order that
its continuation contract could not close.

The correction aligns the bounded fill, terminal, settled and residual quantities
with supported canonical amounts. The unchanged public-API witness now admits,
fills, reports terminal and settles the original quantity, leaving no pending
order. Native order validation still enforces each actual admitted quantity and
hold, rather than treating the larger input bound as funding permission.

All three reported defects are corrected at `6a35833` within the reviewed scope.

## Standards and retained boundaries

No additional documented-standard violation was found in the reviewed change.
The implementation uses the existing instrument-reality, venue-feasibility,
capital-lease, OMS and canonical accounting components. The workspace retains
its recursive conversion of unsafe JavaScript integers for display; no new
precision defect was found there.

Additional independent passing checks reject a same-asset pair even if its two
scale exponents differ, reject a current fee that conflicts with pinned terms
before registration, and allow previously admitted native obligations to finish
after term expiry. The latter is a material compatibility requirement of the
preflight correction.

This is a scoped semantic review of the instrument increment and its corrective
paths. It is not a complete review of every historical PR file or proof of
authenticated venue terms, execution quality, real account access or profitability.
Multi-quote sizing, FX and non-spot financial lifecycles remain outside this code.

## Reproduction and receipts

Use the repository's existing development runtime with
`PYTHONPATH=gym-core/src:gym-core` and run pytest against `witnesses.py` and
`isolated_witnesses.py` in this directory. Original logs retain four failed cases
and three passing boundary cases on `48d5276`. On `6a35833`, all seven unchanged
witnesses passed in 8.63 seconds; the two additional isolated witnesses passed
in 0.24 seconds. These are nine distinct review cases; they overlap the
coordinator's copied regression cases and should not be added to those counts
as independent unique coverage.
