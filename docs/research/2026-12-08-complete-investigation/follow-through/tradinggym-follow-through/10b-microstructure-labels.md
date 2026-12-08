# G3-R5 microstructure naming and VWAP correction — completed local follow-through

Status: scoped implementation and verification complete, 8 December 2026.

## Exact recommendation and preserved scope

Read `tradinggym-research/05-microstructure-recommendations.md` G3-R5 and its backlog: calculation names must distinguish weighted mid, contemporaneous flow and observed-aggressor bucket imbalance from estimated future-price or informed-trading probability claims. Actual predictive usefulness requires untouched time blocks, completion/queue-aware markouts, realistic costs and label/bucket sensitivity; that empirical study remains open.

The source now exposes `weighted_mid`, with `stoikov_microprice` retained as its compatibility entrypoint. The original weighted-mid arithmetic AST is unchanged. Existing RichSnapshot/MicrostructureBar field names and constructor shape remain unchanged; dataclass field metadata states the calculation and unvalidated/calibration status. Legacy `microprice`, OHLC `*_micro`, `vpin`, constructor arguments and private accessor remain available. No fitted dynamic micro-price or calibrated informed-trading model was introduced.

## Confirmed additional VWAP defect and authorized correction

While reading, an independent cashflow fixture found that one BUY unit at 100 plus one UNKNOWN-side unit at 200 produced VWAP 300. The numerator counted both trades while the denominator counted only classified volume. The independent all-trade value is 150; classified-only accounting would be 100, so 300 satisfied neither population.

Root explicitly authorized this bounded production correction. VWAP and `MicrostructureBar.total_trade_vol` now include the identical population of positive, finite price/quantity prints, including unknown aggressors. BUY/SELL aggregates and the VPIN-like bucket statistic still use only classified prints. Nonfinite, zero and negative price/quantity observations are ignored before changing counters or notional. Resetting a bar resets the unknown volume with the other flow totals. No public field was added or removed; the affected value semantics are corrected and identified in metadata.

## Verification

- Before correction, the new independent regression file produced **8 failures and 6 passes**, including mixed/unknown-only VWAP and nonfinite contamination. Receipt: `10b-microstructure-before-pytest.log`.
- After correction, the existing framework tests and 14 new oracle cases produced **18 passes in 0.13 seconds**. Receipt: `10b-microstructure-after-pytest.log`.
- Weighted-mid arithmetic AST and all serialized dataclass field names match the prechange receipt. Three positive/zero-size function compatibility examples pass. The original 300 VWAP probe now yields 150. Before/after JSON files preserve exact source hashes and metadata.
- Scoped Ruff and diff checks pass. No empirical model, real-market data use, new data rights, funded authority or installed-host qualification is claimed.

## Files and reproduction

Changed `gym-core/src/gym/domain/microstructure.py`; added `gym-core/tests/test_followthrough_microstructure.py`. Run the audit virtualenv interpreter with the isolated-worktree PYTHONPATH, `-B -m pytest -q -p no:cacheprovider tests/test_trading_framework.py tests/test_followthrough_microstructure.py`, and a dedicated basetemp below the follow-through test-tmp directory.

No local labeling/VWAP task remains. Margin mutation oracles are the next assigned bounded task, logged separately in `09-margin-mutation-review.md/.json`.
