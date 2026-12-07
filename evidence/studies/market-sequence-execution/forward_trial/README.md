# Weekly paper trial preflight

The four fixed controls now run through TradingGYM's shared spot planner and paper settlement ledger. The adapter takes the study's existing causal targets for weekly consensus and the fixed equal blend. It creates a separate 100 USDT paper sleeve per asset and per arm. Cash and buy-and-hold use the same observations and accounting. The target uses the completed mark and current holdings. The execution proxy arrives five minutes later and uses the configured model spread, fee, and quote-turnover cap. All fills go through shared lot rounding and received-asset fee accounting.

## What ran

The development preflight uses the 2023 Binance BTC/ETH/XRP spot archives. The simulated quote uses the later bar open and modeled book size. The lot rule uses eight decimal places and a 1 USDT floor for the preflight. Those values do not substitute for observed venue rules. Returns are on terminal marked holdings. Drawdown uses the weekly sampled marks and the terminal mark.

| Arm | Fills | Marked return | Marked drawdown |
|---|---:|---:|---:|
| Cash | 0 | 0.00% | 0.00% |
| Buy-and-hold | 3 | +108.41% | 22.14% |
| Weekly consensus | 51 | +43.16% | 21.84% |
| Fixed equal blend | 24 | +36.75% | 11.84% |

This is development replay on an already reviewed year. It verifies the allocation-to-ledger path and shows that the new plumbing does not produce a profitable qualification result by itself. Fee equivalents, modeled spread, balances, quantities, turnover, and rejected intents are recorded by sleeve. The report reproduced byte for byte. [Machine-readable results](preflight-results.json)

## Forward registration requirements

The paper input producer in the working tree (`gym-core/scripts/produce_pilot_input.py`) defaults to Wallex. These controls were replayed on Binance spot data. A forward trial needs a venue-specific input adapter with decision-time candle availability, quote timestamps, actual fees and lot rules, and a consistent definition of a usable slot. A healthy collector endpoint alone does not establish that it captures the intended Binance inputs.

The trial design in the working tree (`gym-core/src/gym/services/governance/trial_design.py`) recognises daily opening and closing clocks. The prospective comparison accepts candidates from the registered strategy catalogue. The weekly portfolio controls need a supported weekly schedule and candidate registration before using that path. Freeze the four arms and venue assumptions before opening a forward scoring calendar. A later report should compare paired net returns and drawdown and preserve costs and missed fills per arm. [Prospective comparison](../../../../gym-core/src/gym/services/prospective_comparisons.py)

## Reproduce

From the parent study directory, run the module with the project Python environment, `gym-core/src` on `PYTHONPATH`, and the cached development bar archives.

```text
python -m forward_trial.preflight --base <bar-cache> --out <preflight.json>
```
