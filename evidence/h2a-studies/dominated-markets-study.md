# Formal Strictly Dominated Markets & Pareto Frontier Audit

**Generated (UTC):** `2026-12-17T12:50:40Z`
**Definition:** Market `B` is *strictly dominated* by `A` if `corr(A, B) >= 0.85` (or `>= 0.70` cross-asset), `RT_cost(A) <= RT_cost(B)`, and `L5_fit_250(A) >= L5_fit_250(B)` with at least one strict advantage.

## 1. Same-Asset / High-Correlation (`rho >= 0.85`) Strictly Dominated Venues & Pairs

| Dominated Market | Dominated By | `rho` | `$250` RT Cost | `$250` Fit |
| --- | --- | ---: | ---: | ---: |
| _None_ | - | - | - | - |

## 2. Illiquid / Unfit Markets (`$250` Two-Sided Fit < 50%)

| Market | Reason | `$250` Fit | `$250` RT | Action |
| --- | --- | ---: | ---: | --- |
| _None_ | - | - | - | - |

## 3. Nobitex Liquid Universe (`>= 70%` Fit): Cost vs BTC Correlation vs Sharpe

| Symbol | `$250` RT Cost | `$250` Fit | 24h Vol (USDT) | `corr(BTC)` | 5y Sharpe | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `BTCUSDT` | `37.3 bps` | `98.3%` | `$2,956,615` | `+1.00` | `0.21` | PARETO CORE |
| `ETHUSDT` | `40.5 bps` | `95.1%` | `$723,725` | `+0.85` | `-0.15` | DOMINATED by `BTCUSDT` |
| `TRXUSDT` | `42.9 bps` | `90.1%` | `$81,558` | `+0.41` | `0.50` | PARETO CORE |
| `XRPUSDT` | `44.1 bps` | `86.3%` | `$174,383` | `+0.65` | `0.11` | PARETO CORE |
| `XAUTUSDT` | `44.3 bps` | `92.5%` | `$176,316` | `+0.52` | `-0.90` | PARETO CORE |
| `NEARUSDT` | `47.4 bps` | `96.0%` | `$133,939` | `+0.66` | `-0.23` | PARETO CORE |
| `SOLUSDT` | `47.9 bps` | `89.4%` | `$176,939` | `+0.75` | `-0.13` | DOMINATED by `BTCUSDT` |
| `BNBUSDT` | `50.2 bps` | `91.3%` | `$76,763` | `+0.73` | `0.12` | DOMINATED by `BTCUSDT` |
| `LTCUSDT` | `50.9 bps` | `99.8%` | `$58,246` | `+0.68` | `-0.27` | PARETO CORE |
| `DOGEUSDT` | `51.6 bps` | `89.7%` | `$170,131` | `+0.73` | `-0.19` | DOMINATED by `BTCUSDT,ETHUSDT` |
| `PAXGUSDT` | `52.5 bps` | `95.1%` | `$31,749` | `+0.17` | `0.80` | PARETO CORE |
| `ADAUSDT` | `58.1 bps` | `99.0%` | `$49,469` | `+0.73` | `-0.46` | PARETO CORE |
| `LINKUSDT` | `58.1 bps` | `80.3%` | `$26,275` | `+0.71` | `-0.12` | DOMINATED by `BTCUSDT` |
| `UNIUSDT` | `62.7 bps` | `99.1%` | `$8,979` | `+0.64` | `-0.18` | PARETO CORE |
| `AAVEUSDT` | `65.8 bps` | `90.9%` | `$16,131` | `+0.69` | `-0.14` | PARETO CORE |
| `AVAXUSDT` | `66.7 bps` | `98.5%` | `$13,921` | `+0.73` | `-0.57` | DOMINATED by `ADAUSDT` |
| `DOTUSDT` | `88.9 bps` | `99.7%` | `$10,343` | `+0.70` | `-0.84` | DOMINATED by `LTCUSDT` |
| `BCHUSDT` | `89.4 bps` | `96.0%` | `$7,206` | `+0.67` | `-0.10` | PARETO CORE |
| `FILUSDT` | `100.3 bps` | `98.3%` | `$13,340` | `+0.62` | `-0.75` | PARETO CORE |
| `ATOMUSDT` | `272.1 bps` | `75.3%` | `$2,887` | `+0.66` | `-0.75` | DOMINATED by `ADAUSDT,AVAXUSDT` |
