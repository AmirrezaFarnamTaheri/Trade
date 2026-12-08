# Results — execution obligations and fill identifiability

## Result and interpretation

All **17 supported synthetic outcomes** agreed with the independent Fraction/analytical oracle across **244 declared field comparisons**, including event-prefix fields. There were zero mismatches. **Three unsupported requests remained unsupported.** A second run reproduced six deterministic output files byte-for-byte; run timestamps/metadata are intentionally separate. The implementation uses Python Decimal with precision 50; the oracle is independent code using Fraction and family-specific closed-form or tabulated expectations. It does not import implementation functions.

This establishes arithmetic/state consistency for the frozen fixture set and an explicit non-identifiability counterexample. It does not establish statistically calibrated fill probabilities, venue correctness, production resilience, market impact, capacity or profitability. The 244 comparisons are not244 independent observations. The six queue histories are a finite illustrative scenario set, not a sampled probability distribution.

## Exact outcomes

| Family | Result | Financial meaning |
|---|---|---|
| Six hidden FIFO cancellations | Identical public10→6→2 depth trace and4 X print; own fill 0 X in three histories or2 X in three | L2 aggregate observations do not identify which orders canceled ahead/behind. Neither a guaranteed full-fill nor guaranteed no-fill point prediction is supported. Bounds[0,2] cover this defined scenario set. |
| IOC, request5 X; offers2@100 and1@101 | Fill3 X, spend301.301 USD including0.301 fee;2 X residual canceled | Actual inventory is3 X, not requested 5 X. |
| GTC, same depth | Fill3 X; retain2 X order; reserve202.202 USD; available496.497 USD | Open residual remains a future financial obligation. |
| FOK / crossing post-only | Both fill 0; FOK cancels, crossing post-only rejects | These are explicitly defined synthetic contracts, not universal exchange implementations. |
| Quote fee 0.001 |2 X received; cash799.8 USD | Fee 0.2 USD debits quote. |
| Base fee 0.001 |1.998 X received; cash800 USD | Fee 0.002 X reduces inventory; a gross quantity cannot stand in for spendable base. |
| Quote rebate-0.0002 |2 X received; cash800.04 USD | Signed 0.04 USD rebate becomes a fact only at the fill. |
| Fill before terminal cancel acknowledgment | Final 3 X; cash 698.699 USD; no remaining hold after economic detail complete | Duplicate final fill changes no balance. |
| Terminal acknowledgment before delayed fill detail | At canceled status: booked 2 X, notified 3 X; reserve 101.101 USD remains. After delayed unique fill:3 X and698.699 USD, hold 0 | Terminal order status alone does not close an unbooked known execution obligation. |
| Two venue legs, buy3@100 / sell2@101 | Net +1 X and -98.502 USD; incremental marked wealth +1.498 USD at 100 or-18.502 USD at 80 | Matched spread 1.598 USD does not make the entire route riskless; residual acquisition cost 100.1 USD remains exposed. |
| Sell stop-limit gap | Trigger reached, but best bid 93 below limit 94;0 fills,2 X inventory and hold remain | A trigger is not an exit guarantee. |

All USD/X units here are abstract fixture units; no actual instrument/venue/fee recommendation is implied. Cross-venue wealth is measured against the initial portfolio at the same mark, so it isolates incremental exposure. It is not total account realized PnL.

## Negative controls and unsupported cases

The strong comparator is the deterministic conservative resource policy checked by exact independent economics. Diagnostic omitted-rule controls overstated inventory by 2 X for fictitious depth and0.002 X for base-fee blindness; overstated available quote by 303.303 USD after a cancel request and 101.101 USD after terminal acknowledgment before missing fill detail; and overstated stress incremental wealth by 20.1 USD when treating only the matched spread as the whole route outcome.

Unsupported requests were an exact unprotected market fill beyond observed depth, an exact private fill from the common public L2 trace, and atomic completion of independent cross-venue legs. These were refused rather than given synthetic certainty.

## Frozen inputs and reproducibility

`protocol-freeze.json` binds protocol.md and cases.json before implementation/execution and before project/prior-receipt inspection. `code-freeze.json` binds implementation.py, oracle.py and run_study.py before the first run. Baseline freeze is in the parent directory. `raw-run-001` is the authoritative immutable output; `raw-run-002` is the repeat. Each contains full actual outcomes/event prefixes, oracle outcomes, comparisons, checks, summary and runtime/source/output hashes. Console logs preserve exit status. `rerun-comparison.json` records exact repeat equality.

Run from a separate/new output directory with Python 3 standard library only:

```bash
python /workspace/scratch/d0ff2123179f/tradinggym-autonomous-investigation/agents/06-execution/experiment/run_study.py --out /path/to/new/output-directory
```

The command refuses to overwrite an existing output directory. Original outputs and frozen files must not be edited. The independent validator was given paths and asked to challenge separate copies. Any challenge finding belongs in a separate amendment with provenance.

## Limits and stop condition

The oracle is deliberately fixture-specific, not a generalized matching engine. No price rounding beyond the declared terminating inputs, malformed external messages, missing/lying cumulative quantities, trade corrections, fees after settlement, margin, debt, funding, exercise, reorgs, gas or live connectivity are modeled. A terminal cumulative quantity is assumed authoritative in the synthetic contract; if it is absent or untrusted, retaining more of the original hold is necessary. A displayed-depth snapshot is neither a liquidity guarantee nor a counterfactual impact model. No further optional cases were added after the frozen study and repeat.

## Independent challenge amendment

The independent reviewer confirmed 70 derived fields and 12 cancel prefixes on copies and found two outside-fixture intake gaps: negative fill price acceptance and no discrepancy state for contradictory terminal cumulative quantity followed by an additional fill. See ../reviewer-amendment.md. Original artifacts are unchanged; production intake/general simulator readiness is explicitly unsupported.
