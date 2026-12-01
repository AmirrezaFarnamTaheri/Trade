# Expanded market and timeframe study

Monthly membership supplied 59 candidate USDT markets. 51 generated qualifying observations. The union of event timestamps spans January 2024 through November 24, 2026. Membership is reconstructed from historical candles available in the current database. Historical receipt-time availability is unverified.

| Bar length | Markets with observations |
|---|---:|
| 5m / 15m / 30m | 25 / 8 / 0 |
| 1h / 2h / 3h / 4h | 51 / 51 / 51 / 50 |
| 6h / 8h / 12h / 24h | 49 / 45 / 43 / 34 |

We compared high volatility alone, recovery after a negative shock, a pressure-confirmed breakout, and breakout after quiet trading. Entries used the following open and a one-bar additional delay. Positions were evaluated over three bars. The minute-derived studies have November 2026 coverage only. Missing constituent bars invalidate a resampled candle.

For each directional family, clock selection used the delayed-entry early sample, removed the two strongest weeks, and purged returns crossing July 1, 2025. The later sample used the chosen clocks. Each week receives equal weight. Results are event returns with 80 bp round-trip friction. Overlapping signals do not represent independent funded positions.

| Selected signal | Later weeks | Mean net bp | Net bp excluding best two weeks | Stressed weekly-bootstrap 95% interval, bp |
|---|---:|---:|---:|---:|
| Quiet ignition, 12h | 52 | -103.1 | -163.2 | -262.4 to -46.9 |
| Shock recovery, 6h | 58 | -47.6 | -78.3 | -163.0 to -37.7 |
| Pressure breakout, 4h | 59 | -127.8 | -142.7 | -235.6 to -117.4 |

Stress charges 130 bp round trip and assigns a 10% adverse move to unresolved outcomes. The bootstrap resamples individual weeks and can understate uncertainty under persistent regimes. Shock recovery improved by 40.5 bp over available same-market, same-week high-volatility controls, but still lost after costs. Quiet ignition's high-volatility control differs in starting regime. These results support keeping all three triggers out of the engine. They do not establish a profitable short or an executable fill, and do not change portfolio return estimates.

Run wide_patterns.py then wide_selection.py. Event-level observations and both summary tables are indexed in experiments.json.
