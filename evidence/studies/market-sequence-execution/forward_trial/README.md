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

## Weekly protocol and feed readiness

The paper input producer in the working tree (`gym-core/scripts/produce_pilot_input.py`) defaults to Wallex. These controls were replayed on Binance spot data. A forward trial needs a venue-specific input adapter with decision-time candle availability, quote timestamps, actual fees and lot rules, and a consistent definition of a usable slot. A healthy collector endpoint alone does not establish that it captures the intended Binance inputs.

The trial design accepts `WEEKLY_MONDAY_UTC` with both cohort endpoints aligned to Monday 00:00 UTC. The local demo registry has a frozen weekly protocol covering the four arms, venue, amounts, rule source hashes, and the published regular spot fee used in paper. The readiness command writes the registry event ID and a separate feed result. It leaves the scoring calendar unset.

On 8 December 2026, the public Binance server clock, depth and symbol-rule endpoints returned HTTP 451 with a restricted-location response. The registry command reproduced that refusal on the clock endpoint and recorded it as `BLOCKED`. The paper protocol is registered, with its forward scoring window still unopened. [Official public market-data endpoints](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md) · [Published spot fees](https://www.binance.com/en/fee/trading)

The adapter verifies exact symbol rules, retains exchange notional filters, and uses completed daily closes for the same strategy votes. The public REST best bid and ask carry a local request interval and receipt time. The exchange event timestamp is absent from that endpoint. A weekly scoring worker would capture an eligible execution quote after each declared entry boundary and preserve missed and partial fills. Establish a usable native feed before assigning the scoring calendar. A Wallex arm would require its own venue-specific declaration and matched inputs. [Prospective comparison](../../../../gym-core/src/gym/services/prospective_comparisons.py)

## Reproduce

From the parent study directory, run the module with the project Python environment, `gym-core/src` on `PYTHONPATH`, and the cached development bar archives.

```text
python -m forward_trial.preflight --base <bar-cache> --out <preflight.json>
python -m forward_trial.register --registry-root <local-demo-registry> --out <readiness.json>
```

The registration command exits with status 2 when the feed is blocked and still records the protocol and readiness receipt.

## Separate Wallex trial

The Wallex runner uses decision-time daily candle revisions and historical lot rules from the Wallex store, and the first usable recorded bid and ask from five to seven minutes after the slot. The shared planner caps paper fills at the recorded displayed size. Accounts start with 100 USDT per asset per arm. The modeled fee is 0.20% per fill, based on the Wallex account-fee API example. The private fee endpoint was not used. [Wallex API reference](https://api-docs.wallex.ir/)

The September 14 through December 7, 2026 retrospective replay had **one complete matched weekly slot out of 13**. On November 23, buy-and-hold filled three simulated orders and marked at **299.1967 USDT** from 300. The cost was **0.4916 USDT in paper fees** and **0.3124 USDT in spread**. The other arms did not order at that slot. The remaining weeks failed the recorded candle, rule, or quote checks. This is execution evidence for a single slot. The cohort cannot support a strategy-performance comparison. [Wallex replay results](wallex-replay-results.json)

The local demo registry reserves 12 prospective slots from December 14, 2026 through March 1, 2027, with March 8 as the exclusive endpoint. The reservation matches event `a2a4dbea7d2c7e6f850c3f056c66a97022fe28a6ffd40b14e0a20db085781fbf`. The runner reads the frozen definition and scores only elapsed slots. The first slot was still in the future at registration.

```text
python -m forward_trial.wallex_trial --db <market.db> --registry-root <registry> --out <progress.json> --start 2026-12-14T00:00:00Z --end 2027-03-08T00:00:00Z --reservation-id <event-id>
```
